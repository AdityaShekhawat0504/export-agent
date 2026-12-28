from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.services.nomenclature import COUNTRIES, hs_description


def _country(value: str) -> str:
    value = value.upper()
    if value not in COUNTRIES:
        raise ValueError("not an ISO 3166-1 alpha-2 country code")
    return value


def _hs_code(value: str) -> str:
    if hs_description(value) is None:
        raise ValueError("not a 6-digit HS 2022 code (format XXXX.XX)")
    return value


def _text(max_length: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    ]


Country = Annotated[
    str, StringConstraints(strip_whitespace=True), AfterValidator(_country)
]
HSCode = Annotated[str, StringConstraints(strip_whitespace=True), AfterValidator(_hs_code)]


class Finding(BaseModel):
    """One reason a shipment is blocked or needs a human."""

    code: str
    severity: Literal["block", "review"]
    source: Literal["rule", "ai"] = "rule"
    message: str
    action: str


class ShipmentCreate(BaseModel):
    description: _text(2000)
    destination_country: Country = Field(description="ISO 3166-1 alpha-2, e.g. DE")
    counterparty_name: _text(300)
    end_use: _text(1000) | None = None


class ReviewRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reviewer: _text(200)
    note: _text(2000)
    hs_code: HSCode | None = None
    export_controlled: bool | None = None
    acknowledged: list[str] = Field(
        default=[], description="Codes of the findings the reviewer has checked"
    )

    @model_validator(mode="after")
    def approval_needs_classification(self):
        if self.decision == "approve" and (
            self.hs_code is None or self.export_controlled is None
        ):
            raise ValueError("approval needs hs_code and export_controlled")
        return self


class ShipmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    created_at: datetime
    description: str
    destination_country: str
    counterparty_name: str
    end_use: str | None
    status: Literal["approved", "review", "blocked", "rejected"]
    hs_code: str | None
    findings: list[Finding]
    ai: dict | None
    sanctions_list_date: str | None
    review: dict | None


class ProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    description: str
    hs_code: str
    export_controlled: bool
    confirmed_by: str
    confirmed_at: datetime
