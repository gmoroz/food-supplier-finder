from pydantic import BaseModel, ConfigDict, RootModel

from app.enums import CategoryMatch, RegionMatch, SupplierType


class FactLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str
    fragments: list[int]


class SiteLabel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_match: CategoryMatch
    region_match: RegionMatch
    supplier_type: SupplierType
    name: FactLabel | None
    offering: FactLabel | None
    city: FactLabel | None
    address: FactLabel | None
    work_region: FactLabel | None
    min_order: FactLabel | None
    price: FactLabel | None
    delivery: FactLabel | None
    documents: FactLabel | None


class Labels(RootModel[dict[str, SiteLabel]]):
    pass
