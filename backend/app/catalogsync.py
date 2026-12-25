"""Download, validate and store the filament catalog mirror.

Sources publish Spoolman's external-database format: one JSON record per
purchasable spool. All sources are downloaded before any database write, so no
transaction waits on the network. Rows are upserted by their stable reference.
"""

import http.client
import json
import logging
import os
import re
import socket
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from typing import Any

from sqlalchemy import String, cast, delete, func, insert, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import models as m
from .db import engine
from .net import NoRedirect

logger = logging.getLogger(__name__)

DEFAULT_URLS = (
    "https://api.openfilamentdatabase.org/spoolman/filaments.json",
    "https://donkie.github.io/SpoolmanDB/filaments.json",
)
MAX_BYTES = 64 * 1024 * 1024
READ_CHUNK = 1024 * 1024
TIMEOUT_SECONDS = 30
DEADLINE_SECONDS = 180
MAX_REDIRECTS = 5
CHECK_SECONDS = 3600
WRITE_CHUNK = 2000
# Waiting SQLite writers look again at most every 0.1 s. Without a longer gap
# between chunks they can miss each one and fail with "database is locked".
WRITE_PAUSE = 0.15
# A feed with less than this share of its stored rows is treated as broken.
SHRINK_LIMIT = 0.5
DIAMETERS = (1.75, 2.85)
HEX = re.compile(r"^[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$")
REDIRECTS = (301, 302, 303, 307, 308)
FAILURES = (OSError, ValueError, TypeError, http.client.HTTPException)
running = threading.Lock()


def urls() -> list[str]:
    """Configured HTTPS sources in priority order; empty disables the catalog."""
    raw = os.getenv("CATALOG_URLS")
    if raw is None:
        return list(DEFAULT_URLS)
    found = [u.strip() for u in raw.split(",") if u.strip().startswith("https://")]
    return list(dict.fromkeys(found))


def interval() -> float:
    return float(os.getenv("CATALOG_HOURS", "24"))


def source_keys(configured: list[str]) -> dict[str, str]:
    """Stable source ids: the host name, plus the path where hosts repeat."""
    parts = {u: urllib.parse.urlsplit(u) for u in configured}
    hosts = Counter(p.hostname for p in parts.values())
    return {
        u: (p.hostname or u) if hosts[p.hostname] == 1 else f"{p.hostname}{p.path}"
        for u, p in parts.items()
    }


OPENER = urllib.request.build_opener(NoRedirect)


def open_url(url: str) -> Any:
    for _ in range(MAX_REDIRECTS + 1):
        if urllib.parse.urlsplit(url).scheme != "https":
            raise ValueError("catalog sources must use https")
        request = urllib.request.Request(url, headers={"User-Agent": "Spulenheld"})
        try:
            return OPENER.open(request, timeout=TIMEOUT_SECONDS)
        except urllib.error.HTTPError as exc:
            location = exc.headers.get("Location") if exc.code in REDIRECTS else None
            exc.close()
            if not location:
                raise
            url = urllib.parse.urljoin(url, location)
    raise ValueError("too many redirects")


def fetch_bytes(url: str, limit: int | None = None) -> bytes:
    """Download at most limit (default MAX_BYTES) bytes within DEADLINE_SECONDS."""
    limit = MAX_BYTES if limit is None else limit
    deadline = time.monotonic() + DEADLINE_SECONDS
    chunks: list[bytes] = []
    size = 0
    with open_url(url) as response:
        # A receive may wait TIMEOUT_SECONDS and chunk headers are read
        # byte by byte, so a watchdog cuts the connection at the deadline.
        cut = threading.Event()
        watchdog = threading.Timer(
            max(0.0, deadline - time.monotonic()), stop, (response, cut)
        )
        watchdog.daemon = True
        watchdog.start()
        try:
            # read1 returns what one receive brings instead of a whole chunk.
            while chunk := response.read1(READ_CHUNK):
                size += len(chunk)
                if size > limit:
                    raise ValueError("download too large")
                if time.monotonic() > deadline:
                    raise TimeoutError("download too slow")
                chunks.append(chunk)
        except OSError as exc:
            if cut.is_set():
                raise TimeoutError("download too slow") from exc
            raise
        finally:
            watchdog.cancel()
        if cut.is_set():
            raise TimeoutError("download too slow")
    return b"".join(chunks)


def stop(response: Any, cut: threading.Event) -> None:
    """Shut down the socket under a response, which ends a waiting receive."""
    cut.set()
    raw = getattr(getattr(response, "fp", None), "raw", None)
    sock = getattr(raw, "_sock", None)
    if sock is None:
        return
    # shutdown ends a waiting receive on Linux, close on Windows.
    for end in (lambda: sock.shutdown(socket.SHUT_RDWR), sock.close):
        try:
            end()
        except OSError:
            pass


def fetch(url: str) -> list[Any]:
    data = json.loads(fetch_bytes(url))
    if not isinstance(data, list):
        raise TypeError("catalog is not a list")
    return data


def text(value: Any, limit: int = 150) -> str:
    """Trimmed text that every supported database can store, else ""."""
    if not isinstance(value, str):
        return ""
    value = value.strip()[:limit]
    if "\x00" in value:
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:  # lone surrogates
        return ""
    return value


def number(value: Any, low: float, high: float) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if low <= value <= high else None


def temps(item: dict, key: str, low: int, high: int) -> tuple[int | None, int | None]:
    span = item.get(key + "_range")
    if isinstance(span, list) and len(span) == 2:
        first, last = number(span[0], low, high), number(span[1], low, high)
        if first is not None and last is not None and first <= last:
            return int(first), int(last)
    single = number(item.get(key), low, high)
    return (int(single), int(single)) if single is not None else (None, None)


def colors(item: dict) -> list[str]:
    raw = item.get("color_hexes") or [item.get("color_hex")]
    if not isinstance(raw, list):
        return []
    return [
        "#" + c[:6].lower() for c in raw[:12] if isinstance(c, str) and HEX.match(c)
    ]


def parse(source: str, item: Any) -> dict | None:
    """Turn one Spoolman-format record into a catalog row, or None if unusable."""
    if not isinstance(item, dict):
        return None
    ref = text(item.get("id"), 200)
    maker, name = text(item.get("manufacturer")), text(item.get("name"))
    material = text(item.get("material"))
    density = number(item.get("density"), 0.01, 30)
    weight = number(item.get("weight"), 1, 1e6)
    diameter = number(item.get("diameter"), 1, 4)
    hexes = colors(item)
    if not (ref and maker and name and material and density and weight and hexes):
        return None
    if diameter is None or round(diameter, 2) not in DIAMETERS:
        return None
    nozzle = temps(item, "extruder_temp", 100, 500)
    bed = temps(item, "bed_temp", 0, 200)
    finish = text(item.get("finish"), 50)
    return {
        "source": source,
        "ref": f"{source}:{ref}",
        "aliases": [],
        "manufacturer": maker,
        "name": name,
        "material": material,
        "density": density,
        "weight": weight,
        "spool_weight": number(item.get("spool_weight"), 0, 1e5),
        "diameter": round(diameter, 2),
        "colors": hexes,
        "nozzle_min": nozzle[0],
        "nozzle_max": nozzle[1],
        "bed_min": bed[0],
        "bed_max": bed[1],
        "finish": finish,
        "translucent": item.get("translucent") is True,
        "glow": item.get("glow") is True,
        "search": f"{maker} {name} {material} {finish}".lower(),
    }


# Everything a picked entry copies into the inventory; equal rows are merged.
VISIBLE = (
    "manufacturer",
    "name",
    "material",
    "finish",
    "diameter",
    "weight",
    "spool_weight",
    "density",
    "colors",
    "nozzle_min",
    "nozzle_max",
    "bed_min",
    "bed_max",
    "translucent",
    "glow",
)


def norm(value: str) -> str:
    """Manufacturer key: case-folded Unicode letters and digits only."""
    folded = unicodedata.normalize("NFKC", value).casefold()
    return "".join(c for c in folded if c.isalnum()) or folded


def appearance(row: dict) -> tuple:
    return tuple(tuple(row[k]) if k == "colors" else row[k] for k in VISIBLE)


def combine(group: list[dict]) -> dict:
    """One row for spools listed under several ids, independent of feed order."""
    refs = sorted({r["ref"] for r in group} | {a for r in group for a in r["aliases"]})
    base = min(group, key=lambda r: r["ref"])
    return {**base, "ref": refs[0], "aliases": refs[1:]}


def merge(sources: list[list[dict]]) -> list[list[dict]]:
    """Keep each manufacturer from the first source that lists it.

    Sources name the same spools differently ("PLA Matte Azure" versus "Azure"),
    so a later source only adds manufacturers the earlier ones do not cover.
    """
    covered: set[str] = set()
    refs: set[str] = set()
    merged = []
    for rows in sources:
        groups: dict[tuple, list[dict]] = {}
        for row in rows:
            if norm(row["manufacturer"]) in covered or row["ref"] in refs:
                continue
            refs.add(row["ref"])
            groups.setdefault(appearance(row), []).append(row)
        fresh = [combine(group) for group in groups.values()]
        covered.update(norm(r["manufacturer"]) for r in fresh)
        merged.append(fresh)
    return merged


COLUMNS = [c.key for c in m.CatalogEntry.__table__.columns if c.key != "id"]


def stored(db: Session, source: str | None = None) -> list[dict]:
    query = select(m.CatalogEntry.id, *[getattr(m.CatalogEntry, c) for c in COLUMNS])
    if source is not None:
        query = query.filter_by(source=source)
    keys = ["id", *COLUMNS]
    return [dict(zip(keys, row, strict=True)) for row in db.execute(query)]


def kept(db: Session, source: str) -> list[dict]:
    return [{k: v for k, v in r.items() if k != "id"} for r in stored(db, source)]


def counts(db: Session) -> dict[str, int]:
    query = select(m.CatalogEntry.source, func.count()).group_by(m.CatalogEntry.source)
    return {source: count for source, count in db.execute(query)}


def expected(db: Session, keys: dict[str, str]) -> dict[str, int]:
    """Rows per source to compare a feed with.

    An interrupted refresh leaves fewer rows than the last complete one had.
    """
    recorded = {
        keys[s.url]: s.count
        for s in db.scalars(select(m.CatalogSource))
        if s.url in keys
    }
    present = counts(db)
    return {
        source: max(recorded.get(source, 0), present.get(source, 0))
        for source in keys.values()
    }


def download(url: str, source: str, previous: int, force: bool) -> tuple:
    """Fetch and validate one source; on failure return None and the reason."""
    try:
        items = fetch(url)
    except FAILURES as exc:  # network, TLS, HTTP, JSON or size errors
        logger.warning("catalog source %s failed: %s", source, exc)
        return None, (str(exc) or type(exc).__name__)[:300]
    rows = [r for r in (parse(source, i) for i in items) if r]
    if not rows:
        return None, "no valid records" if items else "empty feed"
    if not force and len(rows) < previous * SHRINK_LIMIT:
        return None, f"feed shrank from {previous} to {len(rows)} entries"
    return rows, ""


def chunks(items: list, size: int = WRITE_CHUNK):
    for start in range(0, len(items), size):
        yield items[start : start + size]


def release(db: Session) -> None:
    """Commit a chunk and give waiting writers their turn."""
    db.commit()
    time.sleep(WRITE_PAUSE)


def store(db: Session, rows: list[dict]) -> None:
    """Upsert by reference so unchanged entries keep their id and row.

    Commits after each chunk: one transaction for the whole feed would lock
    SQLite for seconds and hold up every save in the meantime. The caller
    marks the sources as unsynced first, so an interrupted refresh is repeated.
    """
    old = {r["ref"]: r for r in stored(db)}
    new = {r["ref"]: r for r in rows}
    gone = [r["id"] for ref, r in old.items() if ref not in new]
    changed = [
        {**row, "id": old[ref]["id"]}
        for ref, row in new.items()
        if ref in old and {k: old[ref][k] for k in COLUMNS} != row
    ]
    added = [row for ref, row in new.items() if ref not in old]
    for ids in chunks(gone):
        db.execute(delete(m.CatalogEntry).where(m.CatalogEntry.id.in_(ids)))
        release(db)
    for part in chunks(changed):
        db.execute(update(m.CatalogEntry), part)
        release(db)
    for part in chunks(added):
        db.execute(insert(m.CatalogEntry), part)
        release(db)


def record(db: Session, url: str, message: str, count: int | None = None) -> None:
    row = db.scalar(select(m.CatalogSource).filter_by(url=url)) or m.CatalogSource(
        url=url, synced=None, count=0
    )
    if count is not None:
        row.count = count
    row.message = message
    row.status = "error" if message else "ok"
    if not message:
        row.synced = time.time()
    db.add(row)


def unsynced(db: Session, fetched: list[str]) -> None:
    """Make these sources due until their refresh is complete."""
    db.execute(
        update(m.CatalogSource)
        .where(m.CatalogSource.url.in_(fetched))
        .values(synced=None)
    )
    db.commit()


def write(db: Session, configured: list[str], results: list[tuple]) -> None:
    keys = source_keys(configured)
    # A failed source keeps its previous rows.
    merged = merge(
        [kept(db, keys[url]) if rows is None else rows for url, rows, _ in results]
    )
    try:
        unsynced(db, [url for url, rows, _ in results if rows is not None])
        store(db, [row for rows in merged for row in rows])
        for (url, fetched, message), rows in zip(results, merged, strict=True):
            # A failed source keeps the size of its last complete refresh.
            record(db, url, message, None if fetched is None else len(rows))
        db.execute(
            delete(m.CatalogSource).where(m.CatalogSource.url.not_in(configured))
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("storing the catalog failed")
        for url in configured:
            record(db, url, f"database error: {type(exc).__name__}")
        db.commit()


def sync(db: Session, force: bool = False) -> bool:
    """Refresh all sources; returns False when another sync is running.

    force accepts feeds that shrank by more than SHRINK_LIMIT.
    """
    if not running.acquire(blocking=False):
        return False
    try:
        configured = urls()
        if not configured:
            return True  # disabled: keep the mirror, never clear it implicitly
        keys = source_keys(configured)
        previous = expected(db, keys)
        db.rollback()  # release the connection while downloading
        results = [
            (url, *download(url, keys[url], previous[keys[url]], force))
            for url in configured
        ]
        write(db, configured, results)
        logger.info("catalog synced")
        return True
    finally:
        running.release()


# After a failed refresh, wait this long before the next automatic attempt.
RETRY_SECONDS = 6 * 3600
attempted: float | None = None  # monotonic time of the last automatic attempt


def due(db: Session) -> bool:
    """A source is older than CATALOG_HOURS; failing ones wait RETRY_SECONDS.

    A refused source keeps its old sync time, so without the wait every
    hourly check would download all feeds again.
    """
    limit = time.time() - interval() * 3600
    rows = {s.url: s for s in db.scalars(select(m.CatalogSource))}
    stale = [
        u for u in urls() if ((rows[u].synced if u in rows else None) or 0) < limit
    ]
    if not stale:
        return False
    failing = all(u in rows and rows[u].status == "error" for u in stale)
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
            logger.exception("catalog sync failed")
        stop.wait(CHECK_SECONDS)


def find(db: Session, ref: str) -> m.CatalogEntry | None:
    """The entry for a reference, also when it became an alias of another."""
    entry = db.scalar(select(m.CatalogEntry).filter_by(ref=ref))
    if entry is not None:
        return entry
    pattern = cast(m.CatalogEntry.aliases, String).contains(
        json.dumps(ref), autoescape=True
    )
    for candidate in db.scalars(select(m.CatalogEntry).where(pattern)):
        if ref in candidate.aliases:
            return candidate
    return None
