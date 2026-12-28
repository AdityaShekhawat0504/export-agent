import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def _now() -> datetime:
    return datetime.now(UTC)


class Shipment(Base):
    __tablename__ = "shipments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    description: Mapped[str] = mapped_column(Text)
    destination_country: Mapped[str] = mapped_column(String(2))
    counterparty_name: Mapped[str] = mapped_column(Text)
    end_use: Mapped[str | None] = mapped_column(Text)

    status: Mapped[str] = mapped_column(String(20), index=True)
    # Set only once a human has confirmed the code; AI suggestions stay in `ai`.
    hs_code: Mapped[str | None] = mapped_column(String(7))

    # Audit record: why the status was given, what the AI said, who decided.
    findings: Mapped[list] = mapped_column(JSON)
    ai: Mapped[dict | None] = mapped_column(JSON)
    sanctions_list_date: Mapped[str | None] = mapped_column(String(40))
    review: Mapped[dict | None] = mapped_column(JSON)


class Product(Base):
    """A product whose HS code and control status a human has confirmed."""

    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # description fingerprint
    description: Mapped[str] = mapped_column(Text)
    hs_code: Mapped[str] = mapped_column(String(7))
    export_controlled: Mapped[bool]
    confirmed_by: Mapped[str] = mapped_column(Text)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
