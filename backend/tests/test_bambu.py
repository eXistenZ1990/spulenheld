import json
from datetime import UTC, datetime, timedelta

from app import bambu, offers
from app import models as m


def flight(data):
    return (
        "<script>self.__next_f.push([1,"
        + json.dumps(json.dumps(data, separators=(",", ":")))
        + "])</script>"
    )


def test_public_prices_and_tiers():
    sale = flight(
        {
            "products": [
                {"seoCode": "pla-basic", "bulkSaleText": "sale"},
                {"seoCode": "../bad", "bulkSaleText": "sale"},
            ]
        }
    )
    assert bambu.listings(sale) == {"pla-basic"}
    raw = {
        "@type": "ProductGroup",
        "name": "PLA Basic",
        "hasVariant": [
            {
                "sku": "123456",
                "name": "PLA Basic - Weiß (10100) / Nachfüllung / 1 kg",
                "offers": {
                    "price": 16.99,
                    "priceCurrency": "EUR",
                    "availability": "https://schema.org/InStock",
                },
            }
        ],
    }
    page = (
        '<script type="application/ld+json">'
        + json.dumps(raw)
        + "</script>"
        + flight(
            {
                "productSkuList": [
                    {
                        "id": "123456",
                        "price": 16.99,
                        "gradientDiscountActivityId": "42",
                        "gradientDiscountSkus": [
                            {"thresholdValue": 4, "gradientDiscountPrice": 12.7425}
                        ],
                    }
                ]
            }
        )
    )
    rows = bambu.variants(page, "pla-basic")
    assert rows["123456"]["tiers"] == {"4": 1274}
    p = m.Product(name="Basic", material="PLA", variant="", color_name="10100", shop="")
    assert offers.match(p, "Bambu Lab", rows) == "123456"
    assert offers.match(p, "Other", rows) is None
    assert offers.match(p, "Bambu Lab", {**rows, "other": rows["123456"]}) is None


def test_restock_and_stale(monkeypatch):
    monkeypatch.setenv("BAMBU_SHOP", "1")
    now = datetime.now(UTC)
    old = bambu.merge(
        {}, {"1": {"price": 1000, "available": False}}, now - timedelta(days=1)
    )
    fresh = bambu.merge(
        old, {"1": {"price": 800, "available": True, "name": "Silk"}}, now
    )
    assert len(fresh["1"]["history"]) == 2
    cache = m.ShopCache(offers=fresh, checked=m.utcnow())

    class Store:
        def scalars(self, *args):
            return [m.ShopWatch(sku="1", target=900, restock=True)]

        def get(self, *args):
            return cache

    assert len(offers.shop_alerts(Store(), False)) == 2
    cache.offers = bambu.merge(fresh, {}, now)
    assert not offers.shop_alerts(Store(), False)


def test_thumbnail_is_small_cached_and_restricted(monkeypatch):
    import io

    import pytest
    from PIL import Image

    source = io.BytesIO()
    Image.new("RGB", (1200, 900), "green").save(source, "PNG")
    calls = []

    def download(request, timeout):
        calls.append(request.full_url)
        return io.BytesIO(source.getvalue())

    monkeypatch.setattr(bambu.opener, "open", download)
    url = "https://store.bblcdn.eu/s8/test/example.png"
    bambu.thumbnail.cache_clear()
    with pytest.raises(ValueError):
        bambu.thumbnail("https://store.bblcdn.eu.example.com/fake.png")
    with Image.open(io.BytesIO(bambu.thumbnail(url))) as image:
        assert image.size == (448, 336)
        assert image.format == "WEBP"
    bambu.thumbnail(url)
    assert calls == [url]
    bambu.thumbnail.cache_clear()


def product_page(variants, details=None):
    raw = {"@type": "ProductGroup", "name": "PLA Basic", "hasVariant": variants}
    page = '<script type="application/ld+json">' + json.dumps(raw) + "</script>"
    if details is not None:
        page += flight({"productSkuList": details})
    return page


def offer(sku, price="16.99"):
    return {
        "sku": sku,
        "name": f"PLA Basic - Weiß ({sku[-5:]}) / Nachfüllung / 1 kg",
        "offers": {
            "price": price,
            "priceCurrency": "EUR",
            "availability": "https://schema.org/InStock",
        },
    }


def test_tiers_survive_string_and_number_prices():
    details = [
        {
            "id": "123456",
            "price": 16.99,
            "gradientDiscountActivityId": "42",
            "gradientDiscountSkus": [
                {"thresholdValue": 4, "gradientDiscountPrice": "12.7425"}
            ],
        }
    ]
    rows = bambu.variants(product_page([offer("123456", "16.99")], details), "pla")
    assert rows["123456"]["tiers"] == {"4": 1274}
    assert rows["123456"]["activity"] == "42"


def test_one_malformed_variant_keeps_its_siblings():
    broken = [{"name": "no sku"}, offer("223456", "abc"), offer("323456", None)]
    page = product_page([*broken, offer("123456")])
    page = '<script>self.__next_f.push([1,"\\x"])</script>' + page
    assert set(bambu.variants(page, "pla")) == {"123456"}


def test_merge_keeps_rows_of_products_that_failed_to_load():
    now = datetime.now(UTC)
    row = {"price": 1000, "available": True, "slug": "pla-basic"}
    other = {"price": 900, "available": True, "slug": "petg-hf"}
    old = bambu.merge({}, {"1": row, "2": other}, now - timedelta(hours=7))
    rows = bambu.merge(old, {}, now, keep={"pla-basic"})
    assert rows["1"] == old["1"]
    assert rows["2"]["stale"]


def test_refresh_keeps_data_when_the_shop_is_down(tmp_path, monkeypatch):
    import threading

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.db import Base

    engine = create_engine(f"sqlite:///{tmp_path / 'shop.db'}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(bambu, "engine", engine)
    stop = threading.Event()
    index = flight({"products": [{"seoCode": "pla-basic", "bulkSaleText": "x"}]})
    pages = {
        "pages/filament-sale": index,
        "products/pla-basic": product_page([offer("123456")]),
    }

    def down(path):
        raise OSError("offline")

    monkeypatch.setattr(stop, "wait", lambda seconds: False)
    monkeypatch.setattr(bambu, "fetch", down)
    assert bambu.refresh(stop) is False
    with Session(engine) as db:
        cache = db.get(m.ShopCache, 1)
        assert cache.errors == 1 and not cache.offers
        assert bambu.due(cache)

    monkeypatch.setattr(bambu, "fetch", pages.__getitem__)
    assert bambu.refresh(stop) is True
    with Session(engine) as db:
        cache = db.get(m.ShopCache, 1)
        checked = cache.checked
        assert cache.errors == 0 and "123456" in cache.offers

    monkeypatch.setattr(bambu, "fetch", down)
    assert bambu.refresh(stop) is False
    with Session(engine) as db:
        cache = db.get(m.ShopCache, 1)
        assert cache.errors == 1 and cache.checked == checked
        assert not cache.offers["123456"].get("stale")
        assert not bambu.due(cache)


def test_opt_out_is_never_a_sku():
    p = m.Product(name="Basic", material="PLA", variant="", color_name="", shop="")
    p.bambu_sku = "-"
    assert offers.match(p, "Bambu Lab", {}) is None
    p.bambu_sku = "123456"
    assert offers.match(p, "Bambu Lab", {}) == "123456"


def test_busy_photo_slots_answer_503(client, monkeypatch):
    row = {"photo": "https://store.bblcdn.eu/a.png", "name": "x"}
    monkeypatch.setattr(offers, "live", lambda cache: {"12345": row})

    def busy(url):
        raise bambu.Busy

    monkeypatch.setattr(bambu, "thumbnail", busy)
    response = client.get("offers/12345/photo")
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
