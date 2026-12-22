"""Read public German Bambu product pages. Never request a user-provided URL."""

import io
import json
import logging
import re
import threading
import urllib.request
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from html import unescape

from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from . import models as m
from . import reports
from .db import engine
from .net import NoRedirect

ROOT = "https://eu.store.bambulab.com/de/"
REFRESH_HOURS = 6
CHECK_SECONDS = 300
# After a refresh that produced no data, wait longer before asking the shop again.
RETRY_SECONDS = 1800
# A photo request gives up instead of blocking a worker thread behind a slow CDN.
IMAGE_WAIT_SECONDS = 8
logger = logging.getLogger(__name__)
running = threading.Lock()
opener = urllib.request.build_opener(NoRedirect)


image_slots = threading.BoundedSemaphore(2)


class Busy(Exception):
    """All image download slots stayed occupied; the client should retry later."""


def photo_url(value) -> str:
    if isinstance(value, str) and re.fullmatch(
        r"https://store\.bblcdn\.(?:eu|com)/[a-zA-Z0-9_./%()~+-]+", value
    ):
        return value
    return ""


@lru_cache(maxsize=320)
def thumbnail(url: str) -> bytes:
    if not photo_url(url):
        raise ValueError("invalid photo host")
    if not image_slots.acquire(timeout=IMAGE_WAIT_SECONDS):
        raise Busy
    try:
        return download_thumbnail(url)
    finally:
        image_slots.release()


def download_thumbnail(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Spulenheld/1.0"})
    with opener.open(request, timeout=10) as response:
        data = response.read(12_000_001)
    if len(data) > 12_000_000:
        raise ValueError("oversize photo")
    with Image.open(io.BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
        if image.width * image.height > 18_000_000:
            raise ValueError("oversize image")
        image.thumbnail((448, 448), Image.Resampling.LANCZOS)
        result = io.BytesIO()
        ImageOps.exif_transpose(image).save(result, "WEBP", quality=85)
        return result.getvalue()


def fetch(path: str) -> str:
    req = urllib.request.Request(
        ROOT + path, headers={"User-Agent": "Spulenheld/1.0 (filament price monitor)"}
    )
    with opener.open(req, timeout=15) as response:
        data = response.read(10_000_001)
        if len(data) > 10_000_000:
            raise ValueError("oversize page")
        return data.decode()


def fragments(chunks):
    # One malformed chunk must not hide the rest of the page.
    for chunk in chunks:
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(value, str):
            yield value


def arrays(page: str, key: str):
    # Reassemble JSON string fragments, without evaluating shop scripts.
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page)
    text = "".join(fragments(chunks))
    for match in re.finditer(f'"{key}":' + r"(?=\[)", text):
        try:
            yield json.JSONDecoder().raw_decode(text[match.end() :])[0]
        except ValueError:
            continue


def listings(page: str) -> set[str]:
    paths = {
        p["seoCode"]
        for group in arrays(page, "products")
        if isinstance(group, list)
        for p in group
        if isinstance(p, dict)
        and p.get("bulkSaleText")
        and isinstance(p.get("seoCode"), str)
        and re.fullmatch("[a-z0-9-]{1,90}", p["seoCode"])
    }
    # Also follow the individual technical filaments on the campaign page.
    paths.update(
        re.findall(
            r'href="/de/products/((?:tpu|paht|abs|petg|pla|asa|pa|pc|pva)[a-z0-9-]{0,75})[?"]',
            page,
        )
    )
    return {
        p for p in paths if not re.search("bundle|pack|trial|box|set|lithophane", p)
    }


def cents(value) -> int:
    number = Decimal(str(value))
    if not 0 < number < 10000:
        raise ValueError("invalid price")
    return int((number * 100).to_integral_value(rounding="ROUND_HALF_UP"))


def same_price(value, price: int) -> bool:
    # The shop mixes numbers and strings for the same amount.
    try:
        return cents(value) == price
    except (ValueError, ArithmeticError):
        return False


def volume_tiers(detail: dict, price: int) -> dict[str, int]:
    tiers: dict[str, int] = {}
    for tier in detail.get("gradientDiscountSkus") or []:
        if not isinstance(tier, dict):
            continue
        qty = tier.get("thresholdValue")
        if not (
            isinstance(qty, int)
            and 1 < qty <= 1000
            and tier.get("gradientDiscountPrice")
        ):
            continue
        try:
            unit = cents(tier["gradientDiscountPrice"])
        except (ValueError, ArithmeticError):
            continue
        if unit < price:
            tiers[str(qty)] = unit
    return tiers


def variant(v: dict, group: dict, details: dict, slug: str) -> dict | None:
    sku = str(v["sku"])
    offer = v["offers"]
    state = str(offer.get("availability", "")).split("/")[-1]
    if (
        offer.get("priceCurrency") != "EUR"
        or not re.fullmatch("[0-9]{5,25}", sku)
        or state not in ("InStock", "OutOfStock", "SoldOut")
    ):
        return None
    price = cents(offer["price"])
    detail = details.get(sku, {})
    activity = detail.get("gradientDiscountActivityId")
    tiers = (
        volume_tiers(detail, price)
        if activity
        and same_price(detail.get("price"), price)
        and not detail.get("discountPrice")
        else {}
    )
    media = detail.get("mediaFile")
    return {
        "sku": sku,
        "photo": photo_url(v.get("image"))
        or photo_url(media.get("url") if isinstance(media, dict) else None),
        "swatch": next(
            (
                photo_url(prop["colorUrl"])
                for prop in (detail.get("productSkuPropertyList") or [])
                if isinstance(prop, dict) and prop.get("colorUrl")
            ),
            "",
        ),
        "name": unescape(str(v["name"])),
        "series": str(group["name"]),
        "slug": slug,
        "price": price,
        "available": state == "InStock",
        "activity": str(activity) if tiers else "",
        "tiers": tiers,
        "url": ROOT + "products/" + slug + "?id=" + sku,
    }


def product_groups(page: str):
    for raw in re.findall(
        r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.DOTALL
    ):
        try:
            group = json.loads(raw)
        except ValueError:
            continue
        if isinstance(group, dict) and group.get("@type") == "ProductGroup":
            yield group


def variants(page: str, slug: str) -> dict:
    details = {
        str(p["id"]): p
        for group in arrays(page, "productSkuList")
        if isinstance(group, list)
        for p in group
        if isinstance(p, dict) and "id" in p
    }
    result = {}
    skipped = 0
    for group in product_groups(page):
        for v in group.get("hasVariant") or []:
            # Isolate each variant, so one odd entry keeps its siblings.
            try:
                row = variant(v, group, details, slug)
            except (KeyError, TypeError, AttributeError, ValueError, ArithmeticError):
                skipped += 1
                continue
            if row:
                result[row["sku"]] = row
    if skipped:
        logger.warning("Skipped %d malformed shop variants: %s", skipped, slug)
    if not result:
        raise ValueError("missing variants")
    return result


def merge(old, fresh, now, keep=frozenset()):
    """Fold fresh rows into the history. Rows of slugs in keep failed to load
    this time and stay as they were instead of turning stale."""
    stamp = int(now.timestamp())
    cutoff = stamp - 365 * 86400
    rows = {}
    for sku, item in fresh.items():
        previous = old.get(sku, {})
        history = previous.get("history", [])
        # Preserve the price in effect at the start of the window.
        while len(history) > 1 and history[1][0] <= cutoff:
            history = history[1:]
        if history and history[0][0] < cutoff:
            history = [[cutoff, history[0][1]], *history[1:]]
        if not history or history[-1][1] != item["price"]:
            history = [*history, [stamp, item["price"]]]
        back = (
            stamp
            if previous.get("available") is False and item["available"]
            else previous.get("back", 0)
        )
        rows[sku] = {**item, "history": history, "checked": stamp, "back": back}
    for sku, item in old.items():
        if sku in rows or item["checked"] < cutoff:
            continue
        rows[sku] = item if item.get("slug") in keep else {**item, "stale": True}
    return rows


def scrape(stop):
    """Return (fresh rows, failed slugs, error count), or None when stopped."""
    fresh: dict = {}
    failed: set[str] = set()
    try:
        paths = listings(fetch("pages/filament-sale"))
        if not paths or len(paths) > 60:
            raise ValueError("invalid listings")
    except Exception:  # noqa: BLE001 - isolate failures in external data and retry
        logger.warning("Shop index unavailable")
        return fresh, failed, 1
    for slug in sorted(paths):
        if stop.wait(0.5):
            return None
        try:
            fresh.update(variants(fetch("products/" + slug), slug))
        except Exception:  # noqa: BLE001 - isolate failures in external data and retry
            failed.add(slug)
            logger.warning("Shop product unavailable: %s", slug)
    return fresh, failed, len(failed)


def refresh(stop) -> bool | None:
    """Refresh the cache. False means nothing could be read and the caller
    should back off; None means another refresh ran or shutdown began."""
    if not running.acquire(blocking=False):
        return None
    try:
        result = scrape(stop)
        if result is None:
            return None
        fresh, failed, errors = result
        with reports.lock, Session(engine) as db:
            cache = db.get(m.ShopCache, 1)
            if fresh:
                cache = cache or m.ShopCache(id=1)
                cache.offers = merge(
                    cache.offers or {}, fresh, datetime.now(UTC), keep=failed
                )
                cache.checked = m.utcnow()
            elif cache is None:
                cache = m.ShopCache(id=1, offers={}, checked=m.utcnow())
            # A total failure keeps the last good data and its time stamp.
            cache.errors = errors
            db.add(cache)
            db.commit()
            reports.changed(inventory=True)
        return bool(fresh)
    finally:
        running.release()


def due(cache) -> bool:
    if not cache:
        return True
    if cache.checked + timedelta(hours=REFRESH_HOURS) <= m.utcnow():
        return True
    if cache.errors:
        # Nothing was ever read: try again after the back-off.
        return not cache.offers
    return any("photo" not in r and not r.get("stale") for r in cache.offers.values())


def loop(stop):
    while not stop.is_set():
        delay = CHECK_SECONDS
        try:
            with Session(engine) as db:
                pending = due(db.get(m.ShopCache, 1))
            if pending and refresh(stop) is False:
                delay = RETRY_SECONDS
        except Exception:  # noqa: BLE001 - isolate failures in external data and retry
            logger.warning("Shop refresh failed")
            delay = RETRY_SECONDS
        stop.wait(delay)
