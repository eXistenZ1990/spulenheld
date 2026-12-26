from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)
]
Weight = Annotated[float, Field(ge=0, le=1e7)]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Barcode = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{8,14}$")
]


def not_future(value: date) -> date:
    """Refuse dates after tomorrow.

    One day of slack: browsers east of the server are already a day ahead.
    """
    if value > date.today() + timedelta(days=1):
        raise ValueError("future")
    return value


PastDate = Annotated[date, AfterValidator(not_future)]


def gtin(code: str) -> str:
    """Compare codes as GTIN-14 so a UPC-A and its EAN-13 form are equal."""
    return code.zfill(14)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_max_length=5000)


class Login(Input):
    username: Name
    password: str = Field(min_length=10, max_length=256)


class Account(Login):
    role: Literal["admin", "user", "reader"]


class Brand(Input):
    name: Name
    website: str = ""
    tare: Weight = 0


class EmptySpool(Input):
    name: Name
    tare: float = Field(gt=0, le=1e7)
    notes: str = ""


class Product(Input):
    brand_id: int
    name: Name
    material: Name
    variant: str = ""
    color_name: str = ""
    colors: list[Color] = Field(min_length=1, max_length=12)
    diameter: float = 1.75
    density: float = Field(default=1.24, gt=0, le=30)
    nozzle_min: int | None = None
    nozzle_max: int | None = None
    bed_min: int | None = None
    bed_max: int | None = None
    drying_temp: int | None = None
    drying_hours: Weight | None = None
    tray_info_idx: Name | None = None
    price: Weight | None = None
    notes: str = ""
    image_url: str = ""
    minimum: int = Field(default=0, ge=0, le=100000)
    shop: str = Field(default="", pattern=r"^(https?://[^\s]+)?$")
    barcodes: list[Barcode] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def ranges(self):
        if self.diameter not in (1.75, 2.85):
            raise ValueError("diameter")
        if len({gtin(code) for code in self.barcodes}) != len(self.barcodes):
            raise ValueError("barcodes")
        for low, high, field in [
            (self.nozzle_min, self.nozzle_max, "nozzle_max"),
            (self.bed_min, self.bed_max, "bed_max"),
        ]:
            if low is not None and high is not None and low > high:
                raise ValueError(field)
        return self


class Location(Input):
    name: Name
    parent_id: int | None = None
    description: str = ""
    humidity_note: str = ""
    dry: bool = False


class Spool(Input):
    product_id: int
    location_id: int | None = None
    initial: float = Field(gt=0, le=1e7)
    tare: Weight
    empty_spool: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=150)
    ] = ""
    remaining: Weight
    purchased: date | None = None
    opened: date | None = None
    dried: date | None = None
    supplier: str = ""
    price: Weight | None = None
    batch: str = ""
    status: Literal["new", "active", "empty", "archived"] = "new"
    tray_uuid: Name | None = None
    tag_uid: Name | None = None
    nfc_id: Name | None = None
    notes: str = ""


class SpoolIn(Spool):
    # Checked on input only: stored data is shown and exported as it is.
    dried: PastDate | None = None


class SpoolEdit(SpoolIn):
    # The remaining weight the form was loaded with. Saved unchanged, the stored
    # value is kept, so usage booked meanwhile (external printers, AMS) is not
    # undone by a form that only changed other fields.
    loaded_remaining: Weight | None = None


class BrandOut(Brand):
    id: int


class EmptySpoolOut(EmptySpool):
    id: int


class LocationOut(Location):
    id: int


class ProductOut(Product):
    id: int


class BarcodeIn(Input):
    code: Barcode


class SpoolOut(Spool):
    id: int
    number: str
    percent: float
    meters: float
    slot_id: int | None
    exposed_days: float
    dry_limit_days: int | None
    dry_due: bool


class MobileEdit(Input):
    operation: str = Field(pattern="^[a-f0-9-]{36}$")
    spool_id: int | None = Field(default=None, gt=0)
    # loaded_remaining is the weight the app's copy held when it was edited.
    spool: SpoolEdit


class Receipt(Input):
    id: int
