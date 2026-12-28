"""The workflow end to end, through HTTP."""
import pytest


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


async def test_new_product_is_never_approved_by_the_ai(client, ai):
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
    assert (await review(client, body)).status_code == 409


async def test_confirmed_product_is_still_checked_on_every_shipment(client, ai):
    await review(client, await submit(client))
    assert (await submit(client, destination_country="KP"))["status"] == "blocked"
    assert codes(await submit(client, destination_country="ru")) == {"DESTINATION_HIGH_RISK"}
    assert codes(await submit(client, end_use="for military barracks")) == {"MILITARY_GOODS"}


async def test_without_ai_the_shipment_goes_to_a_human(client):
    body = await submit(client)
    assert (body["status"], body["ai"]) == ("review", None)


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
