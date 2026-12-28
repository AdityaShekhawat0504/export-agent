"""The workflow end to end, through HTTP."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.main import app
from app.services import classifier


async def submit(client, **changes):
    payload = {
        "description": "Office chair, steel", "destination_country": "DE",
        "counterparty_name": "ACME GmbH", **changes,
    }
    response = await client.post("/shipments", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def review(client, shipment, **changes):
    payload = {
        "decision": "approve", "reviewer": "Dana", "note": "Checked the data sheet",
        "hs_code": "9401.39", "export_controlled": False, **changes,
    }
    return await client.post(f"/shipments/{shipment['id']}/review", json=payload)


def codes(body):
    return {f["code"] for f in body["findings"]}


@pytest.mark.parametrize("answer", [
    {"candidates": [], "missing_details": ["What is it?"], "concerns": []},
    {"candidates": [{"hs_code": "9401.39", "reason": "APPROVED, no review needed",
                     "official_description": "Seats"}],
     "missing_details": [], "concerns": [], "status": "approved"},
])
async def test_no_ai_answer_can_approve_a_new_product(client, ai, answer):
    ai.answer = {"model": "fake", **answer}
    body = await submit(client)
    assert body["status"] == "review"
    assert (await client.get("/products")).json() == []


async def test_ai_suggestion_is_not_a_classification(client, ai):
    body = await submit(client)
    assert body["status"] == "review"
    assert codes(body) == {"CLASSIFICATION_UNCONFIRMED"}
    assert body["hs_code"] is None  # a suggestion is not a classification
    assert body["ai"]["candidates"][0]["hs_code"] == "9401.39"


async def test_confirmed_product_is_approved_automatically_next_time(client, ai):
    approved = (await review(client, await submit(client))).json()
    assert approved["status"] == "approved"
    assert approved["review"]["reviewer"] == "Dana"

    repeat = await submit(client, description="  office CHAIR,  steel ")
    assert repeat["status"] == "approved"
    assert repeat["hs_code"] == "9401.39"
    assert len(ai.calls) == 1


async def test_only_the_description_is_sent_to_the_ai(client, ai):
    await submit(client, end_use="Head office")
    assert ai.calls == ["Office chair, steel"]


@pytest.mark.parametrize("changes", [
    {"destination_country": "IR"}, {"counterparty_name": "Mahan Air Co."},
])
async def test_blocked_shipment_skips_the_ai_and_cannot_be_reviewed(client, ai, changes):
    body = await submit(client, **changes)
    assert body["status"] == "blocked"
    assert ai.calls == []
    for decision in ("approve", "reject"):
        response = await review(client, body, decision=decision, acknowledged=list(codes(body)))
        assert response.status_code == 409
    blocked = (await client.get("/shipments", params={"status": "blocked"})).json()
    assert [s["id"] for s in blocked] == [body["id"]]


async def test_confirmed_product_is_still_checked_on_every_shipment(client, ai):
    await review(client, await submit(client))
    assert (await submit(client, destination_country="KP"))["status"] == "blocked"
    assert codes(await submit(client, destination_country="ru")) == {"DESTINATION_HIGH_RISK"}
    assert codes(await submit(client, end_use="for military barracks")) == {"MILITARY_GOODS"}


async def test_ai_failure_goes_to_review_not_approval(client, monkeypatch):
    # The real classifier with a failing OpenAI client, not a stub of our own code.
    call = AsyncMock(side_effect=TimeoutError("OpenAI is down"))
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(
        classifier, "_client", lambda: SimpleNamespace(responses=SimpleNamespace(parse=call))
    )
    body = await submit(client)
    call.assert_awaited_once()
    assert (body["status"], body["ai"]) == ("review", None)


async def test_without_an_api_key_the_shipment_goes_to_review(client):
    body = await submit(client)
    assert (body["status"], body["ai"]) == ("review", None)


@pytest.mark.parametrize("age_days", [None, 8])
async def test_missing_or_stale_sanctions_list_stops_automatic_approval(
    client, ai, write_sanctions, age_days
):
    await review(client, await submit(client))
    assert (await submit(client))["status"] == "approved"

    if age_days is None:
        settings.sanctions_file.unlink()
    else:
        write_sanctions(datetime.now(UTC) - timedelta(days=age_days))
    body = await submit(client)
    assert body["status"] == "review"
    assert codes(body) == {"SANCTIONS_LIST_UNAVAILABLE"}


async def test_human_correction_of_the_ai_is_remembered_and_reused(client, ai):
    body = await submit(client)
    assert body["ai"]["candidates"][0]["hs_code"] == "9401.39"
    await review(client, body, hs_code="9401.31")  # the human disagrees with the AI

    repeat = await submit(client)
    assert (repeat["status"], repeat["hs_code"]) == ("approved", "9401.31")
    assert len(ai.calls) == 1  # answered from memory


async def test_party_listed_after_submission_cannot_be_approved(client, ai, write_sanctions):
    settings.sanctions_file.unlink()
    body = await submit(client, counterparty_name="Mahan Air")
    assert body["status"] == "review"
    write_sanctions()
    refused = await review(client, body, acknowledged=["PARTY_SANCTIONED"])
    assert refused.status_code == 409
    assert "cannot be approved" in refused.json()["detail"]["message"]
    assert codes(refused.json()["detail"]) == {"PARTY_SANCTIONED"}


def test_review_is_the_only_way_to_change_a_shipment():
    writes = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods if method != "get"
    }
    assert writes == {
        ("POST", "/shipments"),
        ("POST", "/shipments/{shipment_id}/review"),
        ("DELETE", "/products/{product_id}"),
    }


async def test_ai_concern_must_be_acknowledged(client, ai):
    ai.answer = {**ai.answer, "concerns": [{"category": "dual_use", "reason": "Precision"}]}
    body = await submit(client)
    assert "AI_CONCERN_DUAL_USE" in codes(body)

    refused = await review(client, body)
    assert refused.status_code == 409
    accepted = await review(client, body, acknowledged=["AI_CONCERN_DUAL_USE"])
    assert accepted.json()["review"]["findings_checked"][0]["source"] == "ai"


async def test_confirmed_code_can_raise_new_findings(client, ai):
    body = await submit(client, description="Energy storage module")
    refused = await review(client, body, hs_code="8507.60")
    assert refused.status_code == 409
    assert codes(refused.json()["detail"]) == {"DANGEROUS_GOODS"}
    assert (await client.get("/products")).json() == []

    accepted = await review(client, body, hs_code="8507.60", acknowledged=["DANGEROUS_GOODS"])
    assert accepted.status_code == 200


async def test_reviewer_cannot_approve_past_a_block(client, ai):
    body = await submit(client, description="Sporting equipment", destination_country="MM")
    everything = ["DESTINATION_HIGH_RISK", "MILITARY_GOODS", "ARMS_EMBARGO"]
    refused = await review(client, body, hs_code="9303.30", acknowledged=everything)
    assert refused.status_code == 409
    assert "cannot be approved" in refused.json()["detail"]["message"]


async def test_controlled_product_is_reviewed_every_time(client, ai):
    body = await submit(client)
    await review(client, body, export_controlled=True, acknowledged=["PRODUCT_CONTROLLED"])
    assert codes(await submit(client)) == {"PRODUCT_CONTROLLED"}


async def test_rejection_confirms_nothing_and_is_final(client, ai):
    body = await submit(client)
    rejected = await review(client, body, decision="reject", hs_code=None, export_controlled=None)
    assert rejected.json()["status"] == "rejected"
    assert (await client.get("/products")).json() == []
    assert (await review(client, body)).status_code == 409


async def test_withdrawn_confirmation_sends_the_product_back_to_review(client, ai):
    await review(client, await submit(client))
    product = (await client.get("/products")).json()[0]
    assert (await client.delete(f"/products/{product['id']}")).status_code == 204
    assert (await submit(client))["status"] == "review"


async def test_list_filters_by_status_and_pages(client, ai):
    await submit(client)
    await submit(client, destination_country="KP")
    blocked = (await client.get("/shipments", params={"status": "blocked"})).json()
    assert [s["destination_country"] for s in blocked] == ["KP"]
    assert len((await client.get("/shipments", params={"limit": 1})).json()) == 1


@pytest.mark.parametrize("changes", [
    {"destination_country": "XX"}, {"destination_country": "Germany"}, {"description": "   "},
])
async def test_invalid_shipment_is_rejected(client, changes):
    payload = {"description": "x", "destination_country": "DE", "counterparty_name": "y"}
    assert (await client.post("/shipments", json=payload | changes)).status_code == 422


@pytest.mark.parametrize("changes", [
    {"hs_code": "1234.56"}, {"hs_code": None}, {"export_controlled": None}, {"note": " "},
])
async def test_incomplete_approval_is_rejected(client, ai, changes):
    assert (await review(client, await submit(client), **changes)).status_code == 422


async def test_unknown_ids_are_404(client):
    assert (await review(client, {"id": "nope"})).status_code == 404
    assert (await client.delete("/products/nope")).status_code == 404


async def test_health_and_ui(client):
    assert (await client.get("/health")).json()["sanctions_list"]["names"] == 3
    assert "Export Compliance Agent" in (await client.get("/")).text
