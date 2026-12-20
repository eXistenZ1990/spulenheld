"""Mirror the printer models of the OrcaSlicer profile library.

The library keeps one `<vendor>.json` per manufacturer under
`resources/profiles`, each with a `machine_model_list`. Cover pictures sit next
to them as `<vendor>/<model>_cover.png`; they are downloaded on first view and
kept in the database. Rows are upserted by `<vendor>/<model>` so printers keep
their link across refreshes.

Bambu Studio uses the same layout and lists new Bambu Lab models weeks before
OrcaSlicer does. Its models the main library lacks are added under the same
reference, so a printer keeps its link once OrcaSlicer lists the model too.
"""

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import catalogsync as cs
from . import models as m
from .db import engine

logger = logging.getLogger(__name__)

DEFAULT_REPO = "OrcaSlicer/OrcaSlicer@main"
DEFAULT_BAMBU_REPO = "bambulab/BambuStudio@master"
REPO = re.compile(r"^[A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*(@[\w./-]+)?$")
BAMBU = "BBL"
# Vendors whose printers Spulenheld can connect to, and over which protocol.
PROTOCOLS = {BAMBU: "bambu", "Prusa": "prusalink"}
CONNECTABLE = frozenset(PROTOCOLS)
# Profile folders that hold no manufacturer of their own.
SKIP = frozenset({"Custom", "OrcaArena", "OrcaFilamentLibrary", "blacklist"})
# Bambu discovery reports these older names instead of the profile model id.
DEVICE_ALIASES = {"3DPrinter-X1-Carbon": "BL-P001", "3DPrinter-X1": "BL-P002"}
INDEX_BYTES = 4 * 1024 * 1024
IMAGE_BYTES = 2 * 1024 * 1024
PNG = b"\x89PNG\r\n\x1a\n"
WORKERS = 8
# After a failed refresh, wait this long before the next automatic attempt.
RETRY_SECONDS = 6 * 3600
IMAGE_DOWNLOADS = threading.BoundedSemaphore(4)
SERIES = re.compile(r"^([A-Za-z]+)-?\d")
running = threading.Lock()
attempted: float | None = None  # monotonic time of the last automatic attempt


def setting(name: str, default: str) -> str:
    """A valid `owner/name@branch` from the environment, else empty."""
    raw = os.getenv(name, default).strip()
    return raw if REPO.match(raw) and ".." not in raw else ""


def repo() -> str:
    """Configured `owner/name@branch`; empty disables the printer catalog."""
    return setting("PRINTER_CATALOG_REPO", DEFAULT_REPO)


def bambu_repo() -> str:
    """The Bambu Studio repository; empty adds no Bambu models of its own."""
    return setting("PRINTER_CATALOG_BAMBU_REPO", DEFAULT_BAMBU_REPO)


def parts(configured: str) -> tuple[str, str]:
    name, _, branch = configured.partition("@")
    return name, branch or "main"


def listing_url(configured: str) -> str:
    name, branch = parts(configured)
    return (
        f"https://api.github.com/repos/{name}/contents/resources/profiles"
        f"?ref={urllib.parse.quote(branch, safe='')}"
    )


def raw_url(configured: str, path: str) -> str:
    name, branch = parts(configured)
    return (
        f"https://raw.githubusercontent.com/{name}/{branch}/resources/profiles/"
        + urllib.parse.quote(path)
    )


def load(url: str) -> Any:
    return json.loads(cs.fetch_bytes(url, INDEX_BYTES))


def manufacturer(vendor: str, label: str, names: list[str]) -> str:
    """The leading words all model names share that spell the vendor's name."""
    first = names[0].split()
    shortest = min(len(n.split()) for n in names)
    wanted = {cs.norm(vendor), cs.norm(label)}
    for size in range(1, min(4, shortest)):
        prefix = first[:size]
        if cs.norm("".join(prefix)) in wanted and all(
            n.split()[:size] == prefix for n in names
        ):
            return " ".join(prefix)
    return label or vendor


def series_of(name: str) -> str:
    """Model family from the first word: "P1S" -> "P", "Ender-3 V3" -> "Ender"."""
    token = (name.split() or [name])[0]
    found = SERIES.match(token)
    return found.group(1) if found else token


def model_id(configured: str, vendor: str, sub_path: str) -> str | None:
    """The device code of a model; a failed download fails the whole vendor.

    Otherwise one flaky file would erase a stored code until the next refresh.
    """
    try:
        data = load(raw_url(configured, f"{vendor}/{sub_path}"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    found = cs.text(data.get("model_id"), 32) if isinstance(data, dict) else ""
    return found or None


def vendor_name(name: str) -> bool:
    """A single, real path segment."""
    return bool(name.strip(".")) and "/" not in name and "\\" not in name


def safe(path: str) -> bool:
    """Remote names become URL paths: refuse parent segments."""
    return ".." not in path.split("/")


def parse_vendor(
    configured: str, vendor: str, data: Any, skip: frozenset[str] = frozenset()
) -> list[dict]:
    """Rows of a vendor index, leaving out the model names in skip."""
    if not isinstance(data, dict) or not isinstance(
        data.get("machine_model_list"), list
    ):
        raise TypeError("vendor index without machine_model_list")
    listed = [
        (cs.text(x.get("name")), cs.text(x.get("sub_path"), 300))
        for x in data["machine_model_list"]
        if isinstance(x, dict)
    ]
    models = {
        name: path if safe(path) else ""
        for name, path in listed
        if name and "/" not in name and name != ".."
    }
    if not models:
        if listed or data["machine_model_list"]:
            # Malformed entries only: keep the vendor's stored models.
            raise TypeError("vendor index without valid models")
        return []
    maker = manufacturer(vendor, cs.text(data.get("name")), list(models))
    connectable = vendor in CONNECTABLE
    rows = []
    for full, sub_path in models.items():
        if full in skip:
            continue
        short = full[len(maker) :].strip() if full.startswith(maker + " ") else full
        code = (
            model_id(configured, vendor, sub_path)
            if PROTOCOLS.get(vendor) == "bambu" and sub_path
            else None
        )
        rows.append(
            {
                "ref": f"{vendor}/{full}",
                "vendor": vendor,
                "manufacturer": maker,
                "series": series_of(short),
                "name": short,
                "full_name": full,
                "model_id": code,
                "connectable": connectable,
                "search": f"{maker} {full}".lower(),
            }
        )
    return rows


def vendors(configured: str) -> list[str]:
    items = load(listing_url(configured))
    if not isinstance(items, list):
        raise TypeError("profile listing is not a list")
    found = [
        x["name"].removesuffix(".json")
        for x in items
        if isinstance(x, dict)
        and x.get("type") == "file"
        and isinstance(x.get("name"), str)
        and x["name"].endswith(".json")
    ]
    return sorted(v for v in found if v not in SKIP and vendor_name(v))


def download(configured: str) -> tuple[dict[str, list[dict] | None], str]:
    """Rows per vendor (None when its index failed) and an error summary."""
    names = vendors(configured)

    def one(vendor: str) -> list[dict] | None:
        try:
            return parse_vendor(
                configured, vendor, load(raw_url(configured, f"{vendor}.json"))
            )
        except cs.FAILURES as exc:
            logger.warning("printer vendor %s failed: %s", vendor, exc)
            return None

    with ThreadPoolExecutor(WORKERS) as pool:
        results = dict(zip(names, pool.map(one, names), strict=True))
    failed = [v for v, rows in results.items() if rows is None]
    message = f"{len(failed)} vendors failed: {', '.join(failed)}" if failed else ""
    return results, message[:300]


@dataclass(frozen=True)
class Supplement:
    """Bambu Studio's models the main library lacks."""

    configured: str
    rows: list[dict] | None  # None when its index failed
    message: str


def supplement(primary: list[dict] | None) -> Supplement | None:
    """None when disabled or when the main Bambu index failed.

    After such a failure the stored Bambu models stay anyway, and without the
    main list the missing models cannot be told apart.
    """
    configured = bambu_repo()
    if not configured or primary is None:
        return None
    known = frozenset(r["full_name"] for r in primary)
    try:
        data = load(raw_url(configured, f"{BAMBU}.json"))
        rows = parse_vendor(configured, BAMBU, data, skip=known)
    except cs.FAILURES as exc:
        logger.warning("Bambu Studio profiles failed: %s", exc)
        return Supplement(configured, None, (str(exc) or type(exc).__name__)[:300])
    return Supplement(configured, rows, "")


def combine(
    results: dict[str, list[dict] | None], extra: Supplement | None
) -> dict[str, list[dict] | None]:
    if extra is None or not extra.rows:
        return results
    return {**results, BAMBU: (results.get(BAMBU) or []) + extra.rows}


COLUMNS = (
    "ref",
    "vendor",
    "manufacturer",
    "series",
    "name",
    "full_name",
    "model_id",
    "connectable",
    "search",
)


def stored(db: Session) -> dict[str, dict]:
    query = select(m.PrinterModel.id, *[getattr(m.PrinterModel, c) for c in COLUMNS])
    keys = ("id", *COLUMNS)
    rows = [dict(zip(keys, row, strict=True)) for row in db.execute(query)]
    return {r["ref"]: r for r in rows}


def merge(
    old: dict[str, dict],
    results: dict[str, list[dict] | None],
    partial: frozenset[str] = frozenset(),
) -> list[dict]:
    """New rows, keeping the previous rows of vendors whose index failed.

    For vendors in partial a second source failed: their previous rows stay
    unless the new rows replace them.
    """
    fresh = [r for rows in results.values() if rows for r in rows]
    refs = {r["ref"] for r in fresh}
    failed = {v for v, rows in results.items() if rows is None}
    kept = [
        {k: r[k] for k in COLUMNS}
        for r in old.values()
        if r["vendor"] in failed or (r["vendor"] in partial and r["ref"] not in refs)
    ]
    return fresh + kept


def store(db: Session, old: dict[str, dict], rows: list[dict]) -> None:
    """Upsert by reference so unchanged models keep their id and picture."""
    new = {r["ref"]: r for r in rows}
    gone = [r["id"] for ref, r in old.items() if ref not in new]
    changed = [
        {**row, "id": old[ref]["id"]}
        for ref, row in new.items()
        if ref in old and {k: old[ref][k] for k in COLUMNS} != row
    ]
    added = [{**row, "image_status": ""} for ref, row in new.items() if ref not in old]
    if gone:
        db.execute(delete(m.PrinterModel).where(m.PrinterModel.id.in_(gone)))
    if changed:
        db.execute(update(m.PrinterModel), changed)
    if added:
        db.execute(insert(m.PrinterModel), added)
    # Pictures may have been added upstream since the last attempt.
    db.execute(
        update(m.PrinterModel)
        .where(m.PrinterModel.image_status == "missing")
        .values(image_status="")
    )


def record(db: Session, url: str, message: str, count: int | None = None) -> None:
    row = db.scalar(
        select(m.PrinterCatalogSource).filter_by(url=url)
    ) or m.PrinterCatalogSource(url=url, synced=None, count=0)
    if count is not None:
        row.count = count
    row.message = message
    row.status = "error" if message else "ok"
    if not message:
        row.synced = time.time()
    db.add(row)
    # Drop sources no longer configured.
    current = {u for u in (repo(), bambu_repo()) if u} | {url}
    db.execute(
        delete(m.PrinterCatalogSource).where(m.PrinterCatalogSource.url.not_in(current))
    )


def supplied(db: Session, extra: Supplement | None) -> int:
    """How many of the rows Bambu Studio supplied: kept ones after a failure."""
    if extra is None:
        return 0
    if extra.rows is not None:
        return len(extra.rows)
    count = db.scalar(
        select(m.PrinterCatalogSource.count).filter_by(url=extra.configured)
    )
    return count or 0


def write(
    db: Session,
    configured: str,
    rows: list[dict],
    message: str,
    extra: Supplement | None = None,
) -> None:
    try:
        store(db, stored(db), rows)
        studio = supplied(db, extra)
        record(db, configured, message, len(rows) - studio)
        if extra:
            # A failed index keeps its stored rows and their count.
            count = studio if extra.rows is not None else None
            record(db, extra.configured, extra.message, count)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("storing the printer catalog failed")
        record(db, configured, f"database error: {type(exc).__name__}")
        db.commit()


def refuse(db: Session, configured: str, message: str) -> bool:
    """Keep the stored mirror and remember why the refresh was not taken."""
    record(db, configured, message)
    db.commit()
    return True


def sync(db: Session, force: bool = False) -> bool:
    """Refresh the mirror; returns False when another refresh is running.

    force accepts a library that shrank below SHRINK_LIMIT of the stored rows.
    """
    if not running.acquire(blocking=False):
        return False
    try:
        configured = repo()
        if not configured:
            return True  # disabled: keep the mirror, never clear it implicitly
        old = stored(db)
        db.rollback()  # release the connection while downloading
        try:
            results, message = download(configured)
        except cs.FAILURES as exc:
            logger.warning("printer catalog listing failed: %s", exc)
            return refuse(db, configured, (str(exc) or type(exc).__name__)[:300])
        extra = supplement(results.get(BAMBU, []))
        partial = frozenset({BAMBU}) if extra and extra.rows is None else frozenset()
        rows = merge(old, combine(results, extra), partial)
        if not rows:
            return refuse(db, configured, "no printer models")
        if not force and len(rows) < len(old) * cs.SHRINK_LIMIT:
            shrank = f"library shrank from {len(old)} to {len(rows)} models"
            return refuse(db, configured, shrank)
        write(db, configured, rows, message, extra)
        logger.info("printer catalog synced")
        return True
    finally:
        running.release()


def due(db: Session) -> bool:
    """Refresh when stale, but retry a failing library only every few hours."""
    row = db.scalar(select(m.PrinterCatalogSource).filter_by(url=repo()))
    synced = row.synced if row and row.synced else 0
    if synced >= time.time() - cs.interval() * 3600:
        return False
    failing = row is not None and row.status == "error"
    waited = attempted is None or time.monotonic() - attempted >= RETRY_SECONDS
    return not failing or waited


def loop(stop: threading.Event) -> None:
    global attempted
    while not stop.is_set():
        try:
            with Session(engine, expire_on_commit=False) as db:
                if due(db):
                    attempted = time.monotonic()
                    sync(db)
        except Exception:
            logger.exception("printer catalog sync failed")
        stop.wait(cs.CHECK_SECONDS)


def cover(configured: str, vendor: str, full_name: str) -> bytes | None:
    """The PNG cover picture, or None when no library has one.

    Bambu models only Bambu Studio lists have their picture there.
    """
    path = f"{vendor}/{full_name}_cover.png"
    data = picture(raw_url(configured, path))
    studio = bambu_repo()
    if data is None and vendor == BAMBU and studio:
        data = picture(raw_url(studio, path))
    return data


def picture(url: str) -> bytes | None:
    with IMAGE_DOWNLOADS:
        try:
            data = cs.fetch_bytes(url, IMAGE_BYTES)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            raise
    if not data.startswith(PNG):
        raise ValueError("cover is not a PNG")
    return data


def match(db: Session, printer: m.Printer) -> tuple[int, str] | None:
    """Catalog id and ref for a printer: its picked model, else its reported one."""
    columns = select(m.PrinterModel.id, m.PrinterModel.ref)
    if printer.catalog_ref:
        found = db.execute(columns.filter_by(ref=printer.catalog_ref)).first()
        if found:
            return found.id, found.ref
    code = DEVICE_ALIASES.get(printer.model, printer.model)
    found = db.execute(
        columns.where(
            (m.PrinterModel.model_id == code)
            | (func.lower(m.PrinterModel.full_name) == printer.model.lower())
        )
        .order_by(m.PrinterModel.id)
        .limit(1)
    ).first()
    if found:
        return found.id, found.ref
    # Older profiles may store only the short model name (e.g. P1S).
    # Never choose between manufacturers sharing that name.
    matches = db.execute(
        columns.where(
            func.lower(m.PrinterModel.name) == printer.model.strip().lower()
        ).limit(2)
    ).all()
    return (matches[0].id, matches[0].ref) if len(matches) == 1 else None
