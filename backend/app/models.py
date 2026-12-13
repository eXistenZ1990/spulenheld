import base64
import hashlib
import os
from datetime import UTC, date, datetime

from cryptography.fernet import Fernet
from sqlalchemy import JSON, CheckConstraint, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped as M
from sqlalchemy.orm import mapped_column as col

from .db import Base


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
    minimum: M[int] = col(server_default="0")
    shop: M[str] = col(server_default="")


class Limits(Entity):
    __tablename__ = "limits"
    grams: M[int]
    humidity: M[int]
    days: M[int]


class Location(Entity):
    __tablename__ = "locations"
    name: M[str]
    parent_id: M[int | None] = col(ForeignKey("locations.id"))
    description: M[str]
    humidity_note: M[str]


class Printer(Entity):
    __tablename__ = "printers"
    name: M[str]
    model: M[str]
    serial: M[str] = col(unique=True)
    host: M[str]
    encrypted_code: M[bytes]
    status: M[str]
    firmware: M[str]
    extruders: M[int]

    certificate: M[bytes | None]
    verify: M[bool] = col(default=True, server_default="1")
    use_remain: M[bool] = col(default=False, server_default="0")
    revision: M[int] = col(default=1, server_default="1")

    def cipher(self) -> Fernet:
        key = os.getenv("SECRET_KEY", "")
        if len(key) < 32:
            raise ValueError("SECRET_KEY too short")
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))

    def set_code(self, code: str) -> None:
        self.encrypted_code = self.cipher().encrypt(code.encode())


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


class Event(Entity):
    __tablename__ = "events"
    spool_id: M[int] = col(index=True)
    user_id: M[int | None] = col(ForeignKey("users.id"))
    created: M[datetime] = col(default=lambda: datetime.now(UTC).replace(tzinfo=None))
    kind: M[str]
    source: M[str]
    data: M[dict] = col(JSON)
