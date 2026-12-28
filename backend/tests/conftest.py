"""Tests never touch Postgres, OpenAI or the real sanctions lists."""
import json
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.services import classifier


@pytest.fixture
def write_sanctions(tmp_path, monkeypatch):
    path = tmp_path / "sanctions.json"
    monkeypatch.setattr(settings, "sanctions_file", path)

    def write(downloaded_at=None):
        path.write_text(json.dumps({
            "downloaded_at": (downloaded_at or datetime.now(UTC)).isoformat(),
            "names": {
                "OFAC": ["MAHAN AIR", "ISLAMIC REPUBLIC OF IRAN SHIPPING LINES"],
                "EU": ["АО Рособоронэкспорт"],
            },
        }), encoding="utf-8")

    return write


@pytest.fixture(autouse=True)
def safe_defaults(write_sanctions, monkeypatch):
    write_sanctions()
    monkeypatch.setattr(settings, "openai_api_key", "")


@pytest.fixture
def ai(monkeypatch):
    """Replace the AI. Edit `ai.answer` to change it; `ai.calls` records the input."""

    class FakeAI:
        def __init__(self):
            self.calls = []
            self.answer = {
                "model": "fake",
                "candidates": [
                    {"hs_code": "9401.39", "reason": "r", "official_description": "Seats"}
                ],
                "missing_details": [],
                "concerns": [],
            }

        async def classify(self, description):
            self.calls.append(description)
            return self.answer

    fake = FakeAI()
    monkeypatch.setattr(classifier, "classify", fake.classify)
    return fake


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def override():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()
