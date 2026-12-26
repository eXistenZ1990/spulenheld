import base64
import hashlib
import os
from datetime import UTC, date, datetime

from cryptography.fernet import Fernet
from sqlalchemy import (
    JSON,
    CheckConstraint,
    ForeignKey,
    UniqueConstraint,
    event,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.orm import Mapped as M
from sqlalchemy.orm import mapped_column as col

from .db import Base


def cipher() -> Fernet:
    key = os.getenv("SECRET_KEY", "")
    if len(key) < 32:
        raise ValueError("SECRET_KEY too short")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class Entity(Base):
    __abstract__ = True
    id: M[int] = col(primary_key=True)


class User(Entity):
    __tablename__ = "users"
    username: M[str] = col(unique=True)
    password: M[str]
    role: M[str]
    founder: M[bool | None] = col(unique=True)


class Credential(Entity):
    __tablename__ = "credentials"
    user_id: M[int] = col(ForeignKey("users.id"))
    digest: M[str] = col(unique=True)
    expires: M[float]
    api: M[bool]


class Brand(Entity):
    __tablename__ = "brands"
    name: M[str] = col(unique=True)
    website: M[str]
    tare: M[float]


class EmptySpool(Entity):
    """An empty spool of the user's own, such as a printed one for refills."""

    __tablename__ = "empties"
    # Ids are never reused, so a stale page cannot change another entry.
    __table_args__ = ({"sqlite_autoincrement": True},)
    name: M[str] = col(unique=True)
    tare: M[float]
    notes: M[str]


class ShopWatch(Entity):
    __tablename__ = "shop_watches"
    sku: M[str] = col(unique=True)
    name: M[str]
    target: M[int | None]
    restock: M[bool]


class ShopItem(Entity):
    __tablename__ = "shop_items"
    sku: M[str] = col(unique=True)
    name: M[str]
    url: M[str]
    quantity: M[int]


class ShopCache(Entity):
    __tablename__ = "shop_cache"
    offers: M[dict] = col(JSON)
    checked: M[datetime]
    errors: M[int]


class Product(Entity):
    __tablename__ = "products"
    brand_id: M[int] = col(ForeignKey("brands.id"))
    name: M[str]
    material: M[str]
    variant: M[str]
    color_name: M[str]
    colors: M[list[str]] = col(JSON)
    diameter: M[float]
    density: M[float]
    nozzle_min: M[int | None]
    nozzle_max: M[int | None]
    bed_min: M[int | None]
    bed_max: M[int | None]
    drying_temp: M[int | None]
    drying_hours: M[float | None]
    tray_info_idx: M[str | None]
    price: M[float | None]
    notes: M[str]
    image_url: M[str]
    bambu_sku: M[str | None]
    shopping_extra: M[int] = col(server_default="0")
    minimum: M[int] = col(server_default="0")
    shop: M[str] = col(server_default="")
    # Manufacturer EAN/UPC codes; one physical product may carry several (spool sizes).
    barcodes: M[list[str]] = col(JSON, default=list, server_default="[]")
    # Set when the product was taken over from the filament catalog.
    catalog_ref: M[str | None] = col(index=True)


class CatalogEntry(Entity):
    """One purchasable spool from a community filament database (read-only)."""

    __tablename__ = "catalog"
    source: M[str]
    ref: M[str] = col(unique=True)
    # Further source ids of the same spool; products may reference any of them.
    aliases: M[list[str]] = col(JSON, default=list, server_default="[]")
    manufacturer: M[str] = col(index=True)
    name: M[str]
    material: M[str]
    density: M[float]
    weight: M[float]
    spool_weight: M[float | None]
    diameter: M[float]
    colors: M[list[str]] = col(JSON)
    nozzle_min: M[int | None]
    nozzle_max: M[int | None]
    bed_min: M[int | None]
    bed_max: M[int | None]
    finish: M[str]
    translucent: M[bool]
    glow: M[bool]
    search: M[str]  # lower-case text for substring search


class CatalogSource(Entity):
    __tablename__ = "catalog_sources"
    url: M[str] = col(unique=True)
    synced: M[float | None]  # unix time of the last successful download
    count: M[int]
    status: M[str]  # ok | error
    message: M[str]


class PrinterModel(Entity):
    """One printer model from the OrcaSlicer profile library (read-only)."""

    __tablename__ = "printer_catalog"
    ref: M[str] = col(unique=True)  # "<vendor folder>/<model name>"
    vendor: M[str]  # profile folder, also part of the image path
    manufacturer: M[str] = col(index=True)
    series: M[str]
    name: M[str]  # model name without the manufacturer
    full_name: M[str]  # model name as the profile library spells it
    # Bambu Lab device code (e.g. C12 for the P1S), reported by discovery.
    model_id: M[str | None] = col(index=True)
    connectable: M[bool]
    search: M[str]
    image: M[bytes | None] = col(deferred=True)
    image_status: M[str] = col(default="", server_default="")  # "" | ok | missing


class PrinterCatalogSource(Entity):
    __tablename__ = "printer_catalog_sources"
    url: M[str] = col(unique=True)
    synced: M[float | None]
    count: M[int]
    status: M[str]  # ok | error
    message: M[str]


class Limits(Entity):
    __tablename__ = "limits"
    grams: M[int]
    humidity: M[int]
    days: M[int]
    # Electricity price in EUR per kWh for print energy costs.
    kwh_price: M[float | None]
    # Safety margin of the filament check at print start: the larger one applies.
    reserve_pct: M[int] = col(default=10, server_default="10")
    reserve_grams: M[int] = col(default=10, server_default="10")


class Location(Entity):
    __tablename__ = "locations"
    name: M[str]
    parent_id: M[int | None] = col(ForeignKey("locations.id"))
    description: M[str]
    humidity_note: M[str]
    # A dry box or a bag with desiccant: time here does not count as time in air.
    dry: M[bool] = col(default=False, server_default="0")


class CloudAccount(Entity):
    """A Bambu Cloud login. Tokens are encrypted; the password is never stored."""

    __tablename__ = "cloud_accounts"
    # Autoincrement: a deleted account's id is never reused by a new login.
    __table_args__ = (
        UniqueConstraint("email", "region"),
        {"sqlite_autoincrement": True},
    )
    email: M[str]
    region: M[str]  # eu | us | cn
    username: M[str]  # MQTT user, u_{uid}
    client_id: M[str]
    encrypted_token: M[bytes]
    encrypted_refresh: M[bytes | None]
    expires: M[float]
    status: M[str] = col(default="connecting")
    message: M[str] = col(default="")
    retry_at: M[float | None]
    revision: M[int] = col(default=1)

    def token(self) -> str:
        return cipher().decrypt(self.encrypted_token).decode()

    def refresh_token(self) -> str:
        if not self.encrypted_refresh:
            return ""
        return cipher().decrypt(self.encrypted_refresh).decode()

    def set_tokens(self, token: str, refresh: str, expires: float) -> None:
        self.encrypted_token = cipher().encrypt(token.encode())
        self.encrypted_refresh = cipher().encrypt(refresh.encode()) if refresh else None
        self.expires = expires


class Printer(Entity):
    __tablename__ = "printers"
    registered_at: M[datetime] = col(default=utcnow)
    # Legacy confirmation kept for backups predating the service log.
    serviced_at: M[datetime | None]
    purchased: M[date | None]
    meter_hours: M[float | None]
    meter_at: M[datetime | None]
    service_checklist: M[list[str]] = col(JSON, default=list, server_default="[]")
    service_days: M[int] = col(default=180, server_default="180")
    service_hours: M[int] = col(default=500, server_default="500")
    name: M[str]
    model: M[str]
    # Printers without a connection get a hidden placeholder ("none-..."):
    # making the column nullable would rebuild the table on SQLite.
    serial: M[str] = col(unique=True)
    host: M[str]
    encrypted_code: M[bytes]
    status: M[str]
    firmware: M[str]
    extruders: M[int]

    certificate: M[bytes | None]
    verify: M[bool] = col(default=True, server_default="1")
    use_remain: M[bool] = col(default=False, server_default="0")
    files: M[bool] = col(default=True, server_default="1")
    revision: M[int] = col(default=1, server_default="1")
    connection: M[str] = col(default="local", server_default="local")
    account_id: M[int | None] = col(ForeignKey("cloud_accounts.id"))
    # Set when the model was picked from the printer catalog.
    catalog_ref: M[str | None]
    # Average power draw while printing, for energy costs.
    watts: M[int | None]
    # Address code of an external printer (Klipper, OctoPrint): /d/<code>.
    external_code: M[str | None] = col(unique=True, index=True)
    # PrusaLink user for HTTP Digest; empty sends the secret as X-Api-Key.
    login: M[str | None]

    def cipher(self) -> Fernet:
        return cipher()

    def set_code(self, code: str) -> None:
        self.encrypted_code = self.cipher().encrypt(code.encode())


class PrinterService(Entity):
    __tablename__ = "printer_services"
    __table_args__ = ({"sqlite_autoincrement": True},)
    printer_id: M[int] = col(ForeignKey("printers.id", ondelete="CASCADE"), index=True)
    performed: M[date]
    hours: M[float | None]
    notes: M[str]
    # Only confirmations made at the time of service have an exact UTC timestamp.
    confirmed_at: M[datetime | None]
    checklist: M[list[dict]] = col(JSON, default=list, server_default="[]")


class Ams(Entity):
    __tablename__ = "ams"
    __table_args__ = (UniqueConstraint("printer_id", "unit_index"),)
    printer_id: M[int] = col(ForeignKey("printers.id"))
    kind: M[str]
    unit_index: M[int]
    humidity: M[float | None]
    temperature: M[float | None]


class Slot(Entity):
    __tablename__ = "slots"
    __table_args__ = (UniqueConstraint("ams_id", "slot_index"),)
    ams_id: M[int] = col(ForeignKey("ams.id"))
    report: M[dict] = col(JSON, default=dict, server_default="{}")
    active: M[bool] = col(default=False, server_default="0")
    slot_index: M[int]


class Spool(Entity):
    __tablename__ = "spools"
    __table_args__ = (
        CheckConstraint("location_id IS NULL OR slot_id IS NULL"),
        {"sqlite_autoincrement": True},
    )
    removed: M[bool] = col(default=False, server_default="0")
    product_id: M[int] = col(ForeignKey("products.id"))
    location_id: M[int | None] = col(ForeignKey("locations.id"))
    slot_id: M[int | None] = col(ForeignKey("slots.id"), unique=True)
    initial: M[float]
    tare: M[float]
    # Name of the own empty spool the tare was taken from, a copy like the tare.
    empty_spool: M[str] = col(default="", server_default="")
    remaining: M[float]
    purchased: M[date | None]
    opened: M[date | None]
    dried: M[date | None]
    supplier: M[str]
    price: M[float | None]
    batch: M[str]
    status: M[str]
    tray_uuid: M[str | None] = col(unique=True)
    tag_uid: M[str | None] = col(unique=True)
    nfc_id: M[str | None] = col(unique=True)
    notes: M[str]
    # Hours in humid air since opening or the last drying (see drying.py).
    exposed_hours: M[float] = col(default=0.0, server_default="0")
    # When exposed_hours was last set by hand (drying, opening, import). Samples
    # never add time from before it, so a reset cannot regain a gap the
    # sampler has not counted yet, such as downtime.
    exposed_from: M[datetime | None]


class Event(Entity):
    __tablename__ = "events"
    spool_id: M[int] = col(index=True)
    user_id: M[int | None] = col(ForeignKey("users.id"))
    created: M[datetime] = col(default=utcnow)
    kind: M[str]
    source: M[str]
    data: M[dict] = col(JSON)
    # The app's operation id, so a replayed sync is found without scanning JSON.
    operation: M[str | None] = col(index=True)


class Job(Entity):
    """One print. seen lists {slot_id, spool_id} pairs active while printing."""

    __tablename__ = "jobs"
    printer_id: M[int] = col(ForeignKey("printers.id"), index=True)
    name: M[str]
    file: M[str]
    task: M[str]
    prusa_host: M[str | None]
    state: M[str]  # running | finished | failed
    booking: M[str]  # open | pending | booked | review
    progress: M[int] = col(default=0)
    started: M[datetime] = col(default=utcnow)
    ended: M[datetime | None]
    seen: M[list] = col(JSON, default=list)
    usage: M[list] = col(JSON, default=list)
    # Filament check at print start: {status, reason?, items}. None until checked.
    check: M[dict | None] = col(JSON)


class Channel(Entity):
    __tablename__ = "channels"
    kind: M[str]  # webhook | ntfy | email
    name: M[str]
    target: M[str]
    secret: M[bytes | None]
    enabled: M[bool] = col(default=True)
    status: M[str] = col(default="")
    checked: M[datetime | None]


class Notice(Entity):
    """An alert key that was already sent. Resolved alerts are removed."""

    __tablename__ = "notices"
    key: M[str] = col(unique=True)
    created: M[datetime] = col(default=utcnow)


class Drying(Entity):
    """One drying of a spool. Spool.dried mirrors the newest date."""

    __tablename__ = "dryings"
    # Ids are never reused, so a stale page cannot delete another drying.
    __table_args__ = ({"sqlite_autoincrement": True},)
    spool_id: M[int] = col(ForeignKey("spools.id", ondelete="CASCADE"), index=True)
    user_id: M[int | None] = col(ForeignKey("users.id", ondelete="SET NULL"))
    date: M[date]
    hours: M[float | None]
    temp: M[int | None]
    dryer: M[str] = col(default="", server_default="")
    created: M[datetime] = col(default=utcnow)


class DryingLimit(Entity):
    """Days a spool of this material may spend in humid air before drying."""

    __tablename__ = "drying_limits"
    material: M[str] = col(unique=True)
    days: M[int]


class DryingClock(Entity):
    """The time of the last exposure sample (one row, not backed up)."""

    __tablename__ = "drying_clock"
    tick: M[datetime]


class IdFloor(Base):
    """The highest id a table ever handed out, for tables SQLite would reuse.

    Without AUTOINCREMENT, SQLite gives the next row the highest id in use + 1,
    so deleting the newest place hands its id, and its printed label, to the
    next one. Rebuilding these tables is not possible while spools and
    products reference them, so new rows start above this floor instead.
    PostgreSQL sequences never reuse ids.
    """

    __tablename__ = "id_floors"
    name: M[str] = col(primary_key=True)
    value: M[int]


def _floor(connection, name: str) -> int | None:
    return connection.scalar(select(IdFloor.value).where(IdFloor.name == name))


def _above_floor(mapper, connection, target) -> None:
    if connection.dialect.name != "sqlite" or target.id is not None:
        return
    table = mapper.local_table
    top = connection.scalar(select(func.max(table.c.id))) or 0
    floor = _floor(connection, table.name) or 0
    if floor > top:
        target.id = floor + 1


def _reserve(connection, name: str, value: int) -> None:
    floor = _floor(connection, name)
    if floor is None:
        connection.execute(insert(IdFloor).values(name=name, value=value))
    elif value > floor:
        connection.execute(
            update(IdFloor).where(IdFloor.name == name).values(value=value)
        )


def _raise_floor(mapper, connection, target) -> None:
    if connection.dialect.name == "sqlite":
        _reserve(connection, mapper.local_table.name, target.id)


FLOORED: tuple[type[Entity], ...] = (Brand, Product, Location)


def reserve_ids(connection) -> None:
    """Keep all ids in use reserved before a restore empties the tables."""
    if connection.dialect.name != "sqlite":
        return
    for model in FLOORED:
        top = connection.scalar(select(func.max(model.id)))
        if top:
            _reserve(connection, model.__tablename__, top)


for _model in FLOORED:
    event.listen(_model, "before_insert", _above_floor)
    event.listen(_model, "after_delete", _raise_floor)
