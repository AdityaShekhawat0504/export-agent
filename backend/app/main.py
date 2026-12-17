import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.database import Base, engine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception:
        logger.exception("Database startup failed")
        raise
    logger.info("Database ready")
    yield


app = FastAPI(title="Export Compliance Agent", lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


app.include_router(router)
