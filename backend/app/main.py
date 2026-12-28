import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.api.routes import router
from app.core.config import settings
from app.core.database import Base, engine
from app.services.screening import load_sanctions

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    if load_sanctions() is None:
        logger.warning("No sanctions list: run `python -m app.sync_sanctions`. "
                       "Until then every shipment goes to review.")
    if not settings.openai_api_key:
        logger.warning("OPENAI_API_KEY is not set: reviewers get no suggestions.")
    yield
    await engine.dispose()


app = FastAPI(title="Export Compliance Agent", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
def health():
    sanctions = load_sanctions()
    return {
        "status": "ok",
        "ai_model": settings.openai_model if settings.openai_api_key else None,
        "sanctions_list": {
            "names": len(sanctions.entries),
            "downloaded_at": sanctions.downloaded_at,
            "stale": sanctions.is_stale,
            "sources": sanctions.sources,
        } if sanctions else None,
    }


@app.get("/", include_in_schema=False)
def ui():
    return FileResponse(STATIC_DIR / "index.html")
