"""Stock value over time, filament and energy costs, derived from spool events.

Every event stores the remaining weight after the change and, since the costs
feature, the price per gram that applied at that moment. Consumption is the
drop in remaining weight between two events of the same spool; rises (wrong
booking corrected, AMS estimate went up) count as negative consumption so the
sum always equals the real weight loss.
"""

import os
import threading
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from . import models as m
from . import reports
from .auth import DB, Viewer
from .pricing import unit_price

router = APIRouter(tags=["Costs"])

INACTIVE = ("archived", "empty")
RUNWAY_DAYS = 30
RUNWAY_LIMIT = 8
MONTHS = 12
BREAKDOWN_LIMIT = 8


def zone(name: str | None) -> ZoneInfo:
    """The requested time zone, else TZ from the environment, else UTC."""
    for candidate in (name, os.getenv("TZ")):
        if not candidate:
            continue
        try:
            return ZoneInfo(candidate)
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return ZoneInfo("UTC")


def local_day(moment: datetime, tz: ZoneInfo) -> date:
    """Server timestamps are naive UTC."""
    return moment.replace(tzinfo=UTC).astimezone(tz).date()


def day_start(day: date, tz: ZoneInfo) -> datetime:
    """Naive UTC moment at which a local day begins."""
    start = datetime.combine(day, datetime.min.time(), tz)
    return start.astimezone(UTC).replace(tzinfo=None)


def number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


@dataclass(frozen=True)
class Use:
    """Weight that left one spool with one event."""

    day: date
    spool_id: int
    grams: float
    price: float | None
    job_id: int | None
    # Printer of external bookings, which have no job; the name stays once
    # the printer is deleted.
    printer_id: int | None = None
    printer_name: str | None = None

    @property
    def cost(self) -> float:
        return self.grams * self.price if self.price is not None else 0.0


@dataclass(frozen=True)
class State:
    """Remaining weight of a spool from one moment on."""

    moment: datetime
    remaining: float
    price: float | None
    active: bool


@dataclass(frozen=True)
class Ledger:
    uses: list[Use]
    states: dict[int, list[State]]


def ledger(db, tz: ZoneInfo, spools: dict, products: dict) -> Ledger:
    uses: list[Use] = []
    states: dict[int, list[State]] = defaultdict(list)
    last: dict[int, float] = {}
    status: dict[int, str] = {}
    changed: set[int] = set()
    for e in db.scalars(select(m.Event).order_by(m.Event.created, m.Event.id)):
        data = e.data if isinstance(e.data, dict) else {}
        remaining = number(data.get("remaining"))
        if remaining is None:
            continue
        spool = spools.get(e.spool_id)
        price = number(data.get("price"))
        if price is None and spool is not None:
            price = unit_price(spool, products.get(spool.product_id))
        if isinstance(data.get("status"), str):
            status[e.spool_id] = data["status"]
        elif e.kind == "loaded":
            status[e.spool_id] = "active"
        previous = last.get(e.spool_id)
        moved = previous is not None and previous != remaining
        # The first AMS estimate of a spool calibrates its weight (a new RFID
        # spool reports 62 %); it is not filament that was printed.
        calibration = e.kind == "estimated" and e.spool_id not in changed
        if moved:
            changed.add(e.spool_id)
        if moved and previous is not None and not calibration:
            job = data.get("job_id")
            printer, name = data.get("printer"), data.get("printer_name")
            # The filament that left was bought at the price before this event;
            # a save that changes weight and price at once must not reprice it.
            before = states[e.spool_id][-1].price
            uses.append(
                Use(
                    local_day(e.created, tz),
                    e.spool_id,
                    round(previous - remaining, 2),
                    before if before is not None else price,
                    job if isinstance(job, int) else None,
                    printer if isinstance(printer, int) else None,
                    name if isinstance(name, str) else None,
                )
            )
        last[e.spool_id] = remaining
        active = e.kind != "deleted" and status.get(e.spool_id) not in INACTIVE
        states[e.spool_id].append(State(e.created, remaining, price, active))
    return Ledger(uses, dict(states))


# The newest ledger per time zone: the browser's and TZ usually differ.
_cache: dict[str, tuple[tuple, Ledger]] = {}
ZONES_CACHED = 4
_cache_lock = threading.Lock()


def cached_ledger(db, tz: ZoneInfo, spools: dict, products: dict) -> Ledger:
    """The ledger for the current events and prices; reused until one changes.

    The costs page refreshes every minute per client and Home Assistant asks on
    every publish, while events only grow when weights change.
    """
    newest, count = db.execute(select(func.max(m.Event.id), func.count())).one()
    key = (
        id(db.get_bind()),
        # Printer telemetry leaves the ledger alone; restores raise this too.
        reports.stock,
        tz.key,
        newest,
        count,
        tuple(
            # remaining: external bookings extend an event in place, which
            # changes neither the newest id nor the count.
            sorted(
                (s.id, s.price, s.initial, s.product_id, s.remaining)
                for s in spools.values()
            )
        ),
        tuple(sorted((p.id, p.price) for p in products.values())),
    )
    with _cache_lock:
        hit = _cache.get(tz.key)
        if hit and hit[0] == key:
            return hit[1]
    book = ledger(db, tz, spools, products)
    with _cache_lock:
        _cache.pop(tz.key, None)
        _cache[tz.key] = (key, book)
        while len(_cache) > ZONES_CACHED:
            _cache.pop(next(iter(_cache)))
    return book


def value_at(states: list[State], moments: list[datetime], end: datetime) -> float:
    index = bisect_right(moments, end) - 1
    if index < 0:
        return 0.0
    state = states[index]
    if not state.active or state.price is None or state.remaining <= 0:
        return 0.0
    return state.remaining * state.price


def value_series(
    book: Ledger, spools: dict, products: dict, days: list[date], tz: ZoneInfo
) -> list[float]:
    """Stock value at the end of each day; spools without events count as now."""
    constant = 0.0
    for spool in spools.values():
        if spool.id in book.states or spool.status in INACTIVE:
            continue
        price = unit_price(spool, products.get(spool.product_id))
        if price is not None and spool.remaining > 0:
            constant += spool.remaining * price
    timelines = [(s, [x.moment for x in s]) for s in book.states.values()]
    totals = []
    for d in days:
        end = day_start(d + timedelta(days=1), tz)
        total = constant + sum(value_at(s, moments, end) for s, moments in timelines)
        totals.append(round(total, 2))
    return totals


def energy_cost(job: m.Job, printer: m.Printer | None, kwh: float | None) -> float:
    if not (job.ended and printer and printer.watts and kwh):
        return 0.0
    hours = max(0.0, (job.ended - job.started).total_seconds() / 3600)
    return printer.watts * hours / 1000 * kwh


def job_prices(db, jobs: list[m.Job]) -> dict[tuple[int, int], float]:
    """Locked price per gram for each (job, spool) booking."""
    ids = [j.id for j in jobs]
    if not ids:
        return {}
    prices: dict[tuple[int, int], float] = {}
    query = (
        select(m.Event)
        .where(m.Event.data["job_id"].as_integer().in_(ids))
        .order_by(m.Event.id)
    )
    for e in db.scalars(query):
        price = number(e.data.get("price"))
        if price is not None:
            # The first booking locks the price; later corrections keep it.
            prices.setdefault((e.data["job_id"], e.spool_id), price)
    return prices


def job_costs(db, jobs: list[m.Job]) -> dict[int, dict]:
    """Filament cost (booked grams at the locked price) and energy cost per job."""
    prices = job_prices(db, jobs)
    spools = {s.id: s for s in db.scalars(select(m.Spool))}
    products = {p.id: p for p in db.scalars(select(m.Product))}
    printers = {p.id: p for p in db.scalars(select(m.Printer))}
    limits = db.get(m.Limits, 1)
    kwh = limits.kwh_price if limits else None
    out = {}
    for job in jobs:
        filament = 0.0
        unpriced = False
        for entry in job.usage:
            sid, grams = entry.get("spool_id"), number(entry.get("grams"))
            if not sid or not grams:
                continue
            price = prices.get((job.id, sid))
            if price is None and sid in spools:
                price = unit_price(spools[sid], products.get(spools[sid].product_id))
            if price is None:
                unpriced = True
                continue
            filament += grams * price
        energy = energy_cost(job, printers.get(job.printer_id), kwh)
        out[job.id] = {
            "filament": round(filament, 2),
            "energy": round(energy, 2),
            "cost": round(filament + energy, 2),
            "unpriced": unpriced,
        }
    return out


def label(product: m.Product | None) -> str:
    if product is None:
        return ""
    parts = (product.material, product.name, product.color_name)
    return " ".join(x for x in parts if x)


def ranked(groups: dict) -> list[dict]:
    rows = [
        {**dict(key), "grams": round(grams, 2), "cost": round(cost, 2)}
        for key, (grams, cost) in groups.items()
        if grams > 0
    ]
    return sorted(rows, key=lambda r: (-r["cost"], -r["grams"]))[:BREAKDOWN_LIMIT]


def breakdown(uses: list[Use], spools, products, jobs, printers) -> dict:
    """Consumption grouped by material, filament and printer (None = manual).

    Prints have a job; external printers book without one and name the printer
    in the event.
    """
    groups: dict[str, dict] = {
        name: defaultdict(lambda: [0.0, 0.0])
        for name in ("material", "product", "printer")
    }
    for use in uses:
        spool = spools.get(use.spool_id)
        product = products.get(spool.product_id) if spool else None
        job = jobs.get(use.job_id) if use.job_id else None
        pid = job.printer_id if job else use.printer_id
        printer = printers.get(pid) if pid else None
        name = printer.name if printer else use.printer_name
        color = product.colors[0] if product and product.colors else ""
        keys = {
            "material": (("key", product.material if product else None),),
            "product": (("key", label(product) or None), ("color", color)),
            "printer": (("key", name),),
        }
        for name, key in keys.items():
            groups[name][key][0] += use.grams
            groups[name][key][1] += use.cost
    return {name: ranked(group) for name, group in groups.items()}


def month_key(d: date) -> str:
    return f"{d.year:04}-{d.month:02}"


def month_keys(today: date) -> list[str]:
    keys = []
    year, month = today.year, today.month
    for _ in range(MONTHS):
        keys.append(f"{year:04}-{month:02}")
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return list(reversed(keys))


def months(book: Ledger, spools, products, today: date, tz: ZoneInfo) -> list[dict]:
    """Money spent on spools against the value printed, last twelve months."""
    spent: dict[str, float] = defaultdict(float)
    used: dict[str, float] = defaultdict(float)
    for spool in spools.values():
        price = spool.price
        if price is None:
            product = products.get(spool.product_id)
            price = product.price if product else None
        bought = spool.purchased
        if bought is None and book.states.get(spool.id):
            bought = local_day(book.states[spool.id][0].moment, tz)
        if price is not None and bought is not None:
            spent[month_key(bought)] += price
    # Deleted spools keep their events: their first state is the purchase, at
    # the locked price per gram, so the comparison is not skewed by deleting.
    for sid, states in book.states.items():
        first = states[0] if states else None
        if sid in spools or first is None or first.price is None:
            continue
        spent[month_key(local_day(first.moment, tz))] += first.price * first.remaining
    for use in book.uses:
        used[month_key(use.day)] += use.cost
    return [
        {"month": k, "spent": round(spent[k], 2), "used": round(used[k], 2)}
        for k in month_keys(today)
    ]


def runway(uses: list[Use], spools, products, today: date) -> list[dict]:
    """How many days the stock of each filament lasts at the pace of 30 days."""
    since = today - timedelta(days=RUNWAY_DAYS - 1)
    pace: dict[int, float] = defaultdict(float)
    for use in uses:
        spool = spools.get(use.spool_id)
        if spool and use.day >= since:
            pace[spool.product_id] += use.grams
    stock: dict[int, float] = defaultdict(float)
    for spool in spools.values():
        if spool.status not in INACTIVE and spool.remaining > 0:
            stock[spool.product_id] += spool.remaining
    rows: list[dict[str, Any]] = [
        {
            "product_id": pid,
            "name": label(products.get(pid)),
            "grams": round(stock[pid], 2),
            "per_day": round(grams / RUNWAY_DAYS, 2),
            "days": round(stock[pid] / (grams / RUNWAY_DAYS), 1),
        }
        for pid, grams in pace.items()
        if grams > 0
    ]
    return sorted(rows, key=lambda r: r["days"])[:RUNWAY_LIMIT]


def daily_series(span, values, uses, jobs, costs, tz) -> list[dict]:
    daily: dict[date, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0])
    for use in uses:
        daily[use.day][0] += use.grams
        daily[use.day][1] += use.cost
    for job in jobs:
        daily[local_day(job.ended, tz)][2] += costs[job.id]["energy"]
    return [
        {
            "date": d.isoformat(),
            "value": values[i],
            "grams": round(daily[d][0], 2),
            "cost": round(daily[d][1], 2),
            "energy": round(daily[d][2], 2),
        }
        for i, d in enumerate(span)
    ]


def top_job(finished: list[m.Job], costs: dict) -> dict | None:
    """The most expensive completed print; failed ones are counted elsewhere."""
    done = [j for j in finished if j.state != "failed"]
    top = max(done, key=lambda j: costs[j.id]["cost"], default=None)
    if top is None or not costs[top.id]["cost"]:
        return None
    grams = round(sum(u.get("grams") or 0 for u in top.usage), 2)
    return {"id": top.id, "name": top.name, "grams": grams, **costs[top.id]}


def report(db, days: int, tz_name: str | None = None) -> dict:
    # Imported here: overview pulls in the printer stack, which imports consumption.
    from . import overview

    tz = zone(tz_name)
    today = datetime.now(tz).date()
    span = [today - timedelta(days=n) for n in range(days - 1, -1, -1)]
    spools = {s.id: s for s in db.scalars(select(m.Spool))}
    products = {p.id: p for p in db.scalars(select(m.Product))}
    printers = {p.id: p for p in db.scalars(select(m.Printer))}
    book = cached_ledger(db, tz, spools, products)
    window = [u for u in book.uses if u.day >= span[0]]
    finished = list(
        db.scalars(select(m.Job).where(m.Job.ended >= day_start(span[0], tz)))
    )
    jobs = {j.id: j for j in finished}
    missing = {u.job_id for u in window if u.job_id and u.job_id not in jobs}
    if missing:
        jobs |= {
            j.id: j for j in db.scalars(select(m.Job).where(m.Job.id.in_(missing)))
        }
    costs = job_costs(db, finished)
    summary = overview.summarize(db)
    values = value_series(book, spools, products, span, tz)
    values[-1] = summary["value"]
    series = daily_series(span, values, window, finished, costs, tz)
    cost = sum(row["cost"] for row in series)
    energy = sum(row["energy"] for row in series)
    failed = sum(costs[j.id]["cost"] for j in finished if j.state == "failed")
    limits = db.get(m.Limits, 1)
    return {
        "currency": "EUR",
        "value": summary["value"],
        "unpriced": summary["unpriced"],
        "kwh_price": limits.kwh_price if limits else None,
        "days": series,
        "totals": {
            "grams": round(sum(row["grams"] for row in series), 2),
            "cost": round(cost, 2),
            "energy": round(energy, 2),
            "per_day": round((cost + energy) / days, 2),
            "failed": round(failed, 2),
            "unpriced_grams": round(sum(u.grams for u in window if u.price is None), 2),
        },
        "top_job": top_job(finished, costs),
        "breakdown": breakdown(window, spools, products, jobs, printers),
        "months": months(book, spools, products, today, tz),
        "runway": runway(book.uses, spools, products, today),
    }


def today_costs(db) -> dict:
    """Short numbers for Home Assistant: total cost today and in the last 30 days."""
    data = report(db, RUNWAY_DAYS)
    today = data["days"][-1]
    totals = data["totals"]
    return {
        "cost_today": round(today["cost"] + today["energy"], 2),
        "cost_30d": round(totals["cost"] + totals["energy"], 2),
    }


@router.get("/costs")
def costs(
    user: Viewer,
    db: DB,
    days: int = Query(default=30, ge=1, le=366),
    tz: str | None = Query(default=None, max_length=64),
):
    return report(db, days, tz)
