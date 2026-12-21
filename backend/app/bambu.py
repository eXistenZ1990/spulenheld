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
logger = logging.getLogger(__name__)
running = threading.Lock()
opener = urllib.request.build_opener(NoRedirect)


image_slots = threading.BoundedSemaphore(2)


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
    with image_slots:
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


def arrays(page: str, key: str):
    # Reassemble JSON string fragments, without evaluating shop scripts.
    chunks = re.findall(r'self\.__next_f\.push\(\[1,(".*?")\]\)</script>', page)
    text = "".join(json.loads(c) for c in chunks)
    for match in re.finditer(f'"{key}":' + r"(?=\[)", text):
        try:
            yield json.JSONDecoder().raw_decode(text[match.end() :])[0]
        except ValueError:
            continue


def listings(page: str) -> set[str]:
    paths = {
        p["seoCode"]
        for group in arrays(page, "products")
        for p in group
        if isinstance(p, dict)
        and p.get("bulkSaleText")
        and re.fullmatch("[a-z0-9-]{1,90}", p.get("seoCode", ""))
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


def variants(page: str, slug: str) -> dict:
    details = {
        str(p["id"]): p
        for group in arrays(page, "productSkuList")
        for p in group
        if isinstance(p, dict) and "id" in p
    }
    result = {}
    for raw in re.findall(
        r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.DOTALL
    ):
        group = json.loads(raw)
        if not isinstance(group, dict) or group.get("@type") != "ProductGroup":
            continue
        for v in group["hasVariant"]:
            sku = str(v["sku"])
            offer = v["offers"]
            name = unescape(v["name"])
            state = offer.get("availability", "").split("/")[-1]
            if (
                offer.get("priceCurrency") != "EUR"
                or not re.fullmatch("[0-9]{5,25}", sku)
                or state not in ("InStock", "OutOfStock", "SoldOut")
            ):
                continue
            price = cents(offer["price"])
            detail = details.get(sku, {})
            activity = detail.get("gradientDiscountActivityId")
            tiers = {}
            if (
                activity
                and detail.get("price") == offer["price"]
                and not detail.get("discountPrice")
            ):
                for tier in detail.get("gradientDiscountSkus") or []:
                    if not isinstance(tier, dict):
                        continue
                    qty = tier.get("thresholdValue")
                    if (
                        isinstance(qty, int)
                        and 1 < qty <= 1000
                        and tier.get("gradientDiscountPrice")
                    ):
                        unit = cents(tier["gradientDiscountPrice"])
                        if unit < price:
                            tiers[str(qty)] = unit
            result[sku] = {
                "sku": sku,
                "photo": photo_url(v.get("image"))
                or photo_url(
                    (detail.get("mediaFile") or {}).get("url")
                    if isinstance(detail.get("mediaFile"), dict)
                    else None
                ),
                "swatch": next(
                    (
                        photo_url(prop["colorUrl"])
                        for prop in (detail.get("productSkuPropertyList") or [])
                        if isinstance(prop, dict) and prop.get("colorUrl")
                    ),
                    "",
                ),
                "name": name,
                "series": group["name"],
                "slug": slug,
                "price": price,
                "available": state == "InStock",
                "activity": str(activity) if tiers else "",
                "tiers": tiers,
                "url": ROOT + "products/" + slug + "?id=" + sku,
            }
    if not result:
        raise ValueError("missing variants")
    return result


def merge(old, fresh, now):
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
        if sku not in rows and item["checked"] >= cutoff:
            rows[sku] = {**item, "stale": True}
    return rows


def refresh(stop):

    if not running.acquire(blocking=False):
        return
    try:
        fresh = {}
        errors = 0
        try:
            paths = listings(fetch("pages/filament-sale"))
            if not paths or len(paths) > 60:
                raise ValueError("invalid listings")
            for slug in sorted(paths):
                if stop.wait(0.5):
                    return
                try:
                    fresh.update(variants(fetch("products/" + slug), slug))
                except Exception:  # noqa: BLE001 - isolate failures in external data and retry
                    errors += 1
                    logger.warning("Shop product unavailable: %s", slug)
        except Exception:  # noqa: BLE001 - isolate failures in external data and retry
            errors += 1
            logger.warning("Shop index unavailable")
        with Session(engine) as db:
            cache = db.get(m.ShopCache, 1) or m.ShopCache(id=1)
            cache.offers = merge(cache.offers or {}, fresh, datetime.now(UTC))
            cache.checked = m.utcnow()
            cache.errors = errors
            db.add(cache)
            db.commit()
            reports.changed(inventory=True)
    finally:
        running.release()


def loop(stop):
    while not stop.is_set():
        try:
            with Session(engine) as db:
                cache = db.get(m.ShopCache, 1)
                due = (
                    not cache
                    or cache.checked + timedelta(hours=6) <= m.utcnow()
                    or (
                        not cache.errors
                        and any(
                            "photo" not in r and not r.get("stale")
                            for r in cache.offers.values()
                        )
                    )
                )
            if due:
                refresh(stop)
        except Exception:  # noqa: BLE001 - isolate failures in external data and retry
            logger.warning("Shop refresh failed")
        stop.wait(300)
