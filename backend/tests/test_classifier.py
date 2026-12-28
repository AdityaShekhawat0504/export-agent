from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.core.config import settings
from app.services import classifier
from app.services.classifier import Candidate, Classification, Concern


@pytest.fixture
def parse(monkeypatch):
    """Mock of the OpenAI call."""
    mock = AsyncMock()
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    client = SimpleNamespace(responses=SimpleNamespace(parse=mock))
    monkeypatch.setattr(classifier, "_client", lambda: client)
    return mock


async def test_no_key_means_no_suggestion():
    assert await classifier.classify("Electric motor") is None


async def test_nonexistent_codes_are_dropped(parse):
    parse.return_value = SimpleNamespace(output_parsed=Classification(
        candidates=[
            Candidate(hs_code="8517.12", reason="old"),
            Candidate(hs_code="8517.13", reason="new"),
        ],
        missing_details=[],
        concerns=[Concern(category="dual_use", reason="encryption")],
    ), usage=SimpleNamespace(input_tokens=390, output_tokens=330))
    result = await classifier.classify("Smartphone")
    assert [c["hs_code"] for c in result["candidates"]] == ["8517.13"]
    assert "smartphones" in result["candidates"][0]["official_description"]
    assert result["concerns"] == [{"category": "dual_use", "reason": "encryption"}]
    assert result["tokens"] == {"input": 390, "output": 330}
    assert parse.await_args.kwargs["input"] == "Smartphone"
    assert parse.await_args.kwargs["model"] == settings.openai_model


async def test_api_error_means_no_suggestion(parse):
    parse.side_effect = RuntimeError("network down")
    assert await classifier.classify("Pump") is None


async def test_refusal_means_no_suggestion(parse):
    parse.return_value = SimpleNamespace(output_parsed=None, usage=None)
    assert await classifier.classify("Pump") is None
