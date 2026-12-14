"""Price per gram of a spool; kept free of other app imports to avoid cycles."""

from . import models as m


def unit_price(spool: m.Spool, product: m.Product | None) -> float | None:
    """Price per gram: the spool's own price, else the product's list price."""
    price = spool.price
    if price is None and product is not None:
        price = product.price
    if price is None or not spool.initial:
        return None
    return price / spool.initial


def price_lock(db, spool: m.Spool) -> dict:
    """Event data field that freezes the price per gram at the time of the event."""
    price = unit_price(spool, db.get(m.Product, spool.product_id))
    return {} if price is None else {"price": round(price, 6)}
