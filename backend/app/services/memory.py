"""Product memory: classifications keyed by a fingerprint of the description.

Functions here only stage changes on the session. The API route owns the
transaction and commits once, so a request is saved completely or not at all.
"""
import hashlib

from sqlalchemy import select

from app.models.models import ProductMemory


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.lower().strip().encode()).hexdigest()


async def find_memory(description: str, db) -> ProductMemory | None:
    result = await db.execute(
        select(ProductMemory).where(ProductMemory.fingerprint == fingerprint(description))
    )
    return result.scalar_one_or_none()


async def save_memory(description: str, hs_code: str, confidence: float, db, source: str = "ai"):
    """Store a classification. Re-classifying a known product counts as an
    observation, not as a memory hit: hits are only counted when memory answers."""
    existing = await find_memory(description, db)
    if existing:
        existing.total_observations += 1
        existing.hs_code = hs_code
        existing.confidence = confidence
        existing.source = source
        return existing

    fp = fingerprint(description)
    entry = ProductMemory(
        id=fp,
        fingerprint=fp,
        normalized_name=description.lower().strip(),
        hs_code=hs_code,
        confidence=confidence,
        source=source,
        total_observations=1,
        memory_hits=0,
    )
    db.add(entry)
    return entry


def record_hit(memory: ProductMemory) -> None:
    memory.memory_hits += 1
