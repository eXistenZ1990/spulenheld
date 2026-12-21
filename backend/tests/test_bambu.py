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
