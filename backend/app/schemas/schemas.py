from pydantic import BaseModel, Field


class ShipmentCreate(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    destination_country: str = Field(
        pattern=r"^[A-Za-z]{2}$", description="ISO 3166-1 alpha-2 code, e.g. DE"
    )
    counterparty_name: str = Field(min_length=1, max_length=300)


class FeedbackRequest(BaseModel):
    description: str = Field(min_length=1, max_length=2000)
    hs_code: str = Field(pattern=r"^\d{4}\.\d{2}$", description="6-digit HS code, e.g. 8507.60")
