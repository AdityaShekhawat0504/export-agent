"""The workflow: submit a shipment, review it, remember what the reviewer confirmed.

Functions stage changes on the session; the API route commits once per request.
"""
import hashlib
from datetime import UTC, datetime

from fastapi.concurrency import run_in_threadpool

from app.models.models import Product, Shipment
from app.schemas.schemas import Finding, ReviewRequest, ShipmentCreate
from app.services import classifier, rules
from app.services.screening import load_sanctions


class ReviewConflict(Exception):
    """The review cannot be applied. Carries the findings that still stand in the way."""

    def __init__(self, message: str, findings: list[Finding] | None = None):
        super().__init__(message)
        self.message = message
        self.findings = findings or []


def product_id(description: str) -> str:
    """Same text apart from case and spacing means same product. Nothing fuzzier: a
    near-match could hand a confirmed code to a different product."""
    return hashlib.sha256(" ".join(description.casefold().split()).encode()).hexdigest()


async def _check_destination_and_party(shipment) -> tuple[list[Finding], str | None]:
    def run():
        sanctions = load_sanctions()
        findings = [
            *rules.check_destination(shipment.destination_country),
            *rules.check_party(shipment.counterparty_name, sanctions),
        ]
        return findings, sanctions.downloaded_at.isoformat() if sanctions else None

    # Matching ~50,000 names is CPU work; keep it off the event loop.
    return await run_in_threadpool(run)


def _classification_findings(ai: dict | None) -> list[Finding]:
    """An unconfirmed product always goes to a human, whatever the AI says."""
    if ai and ai["candidates"]:
        message = f"New product. AI suggests {ai['candidates'][0]['hs_code']}; nobody confirmed it."
    else:
        message = "New product, and no AI suggestion is available."
    return [
        Finding(
            code="CLASSIFICATION_UNCONFIRMED", severity="review", message=message,
            action="Confirm the HS code and whether the product is export-controlled.",
        ),
        *_ai_concerns(ai),
    ]


def _ai_concerns(ai: dict | None) -> list[Finding]:
    return [
        Finding(
            code=f"AI_CONCERN_{concern['category'].upper()}", severity="review", source="ai",
            message=concern["reason"],
            action="Check this concern; the AI can be wrong in both directions.",
        )
        for concern in (ai or {}).get("concerns", [])
    ]


async def submit(data: ShipmentCreate, db) -> Shipment:
    findings, list_date = await _check_destination_and_party(data)
    product = await db.get(Product, product_id(data.description))
    ai = None

    findings += rules.check_goods(
        description=data.description,
        end_use=data.end_use,
        country=data.destination_country,
        hs_code=product.hs_code if product else None,
        export_controlled=product.export_controlled if product else False,
    )
    # A blocked shipment needs no classification, so nothing is sent to the AI.
    if product is None and rules.status_for(findings) != "blocked":
        ai = await classifier.classify(data.description)
        findings += _classification_findings(ai)

    shipment = Shipment(
        **data.model_dump(),
        status=rules.status_for(findings),
        hs_code=product.hs_code if product else None,
        findings=[f.model_dump() for f in findings],
        ai=ai,
        sanctions_list_date=list_date,
    )
    db.add(shipment)
    return shipment


async def review(shipment: Shipment, data: ReviewRequest, db) -> Shipment:
    if shipment.status != "review":
        raise ReviewConflict(f"This shipment is already {shipment.status}.")

    findings: list[Finding] = []
    if data.decision == "approve":
        # Run every rule again with the confirmed code and today's sanctions list, so
        # neither a reviewer nor a wrong AI suggestion can get past a block.
        findings, list_date = await _check_destination_and_party(shipment)
        findings += rules.check_goods(
            description=shipment.description,
            end_use=shipment.end_use,
            country=shipment.destination_country,
            hs_code=data.hs_code,
            export_controlled=data.export_controlled,
        )
        findings += _ai_concerns(shipment.ai)

        if rules.status_for(findings) == "blocked":
            raise ReviewConflict("A rule blocks this shipment; it cannot be approved.", findings)
        if {f.code for f in findings} - set(data.acknowledged):
            raise ReviewConflict("Check every finding before approving.", findings)

        await db.merge(Product(
            id=product_id(shipment.description),
            description=shipment.description,
            hs_code=data.hs_code,
            export_controlled=data.export_controlled,
            confirmed_by=data.reviewer,
            confirmed_at=datetime.now(UTC),
        ))
        shipment.hs_code = data.hs_code
        shipment.sanctions_list_date = list_date

    shipment.status = "approved" if data.decision == "approve" else "rejected"
    shipment.review = {
        "decision": data.decision,
        "reviewer": data.reviewer,
        "note": data.note,
        "reviewed_at": datetime.now(UTC).isoformat(),
        "findings_checked": [f.model_dump() for f in findings],
    }
    return shipment
