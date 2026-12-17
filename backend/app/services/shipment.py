from app.models.models import ExportShipment
from app.services.decision_engine import classify_with_intelligence
from app.services.risk_engine import evaluate_risk


class ShipmentService:
    async def create(self, data, db) -> ExportShipment:
        # 1. Classify (memory, then AI).
        decision = await classify_with_intelligence(db, data.description)

        # 2. Risk evaluation is a separate, deterministic engine.
        risk = evaluate_risk(
            data.destination_country,
            decision["confidence"],
            hs_code=decision["hs_code"],
            counterparty_name=data.counterparty_name,
        )

        # 3. Stage the shipment; the route commits the whole request once.
        shipment = ExportShipment(
            description=data.description,
            destination_country=data.destination_country,
            counterparty_name=data.counterparty_name,
            status=risk["status"],
            blocked=risk["blocked"],
            decision_reason=f"{risk['reason']} ({decision['source']})",
            hs_code=decision["hs_code"],
            confidence=decision["confidence"],
            source=decision["source"],
        )
        db.add(shipment)
        return shipment


shipment_service = ShipmentService()
