"""Decide an HS code: trusted memory first, then the AI classifier."""
import logging

from app.services.classifier import classify_product
from app.services.memory import find_memory, record_hit, save_memory

logger = logging.getLogger(__name__)

# AI results are stored with confidence 0.9, so only human-confirmed codes
# (or anything a human raised to >= 0.95) are reused without asking the AI again.
TRUSTED_MEMORY_CONFIDENCE = 0.95


async def classify_with_intelligence(db, description: str) -> dict:
    memory = await find_memory(description, db)

    if memory:
        trusted = memory.source == "human_feedback"
        if trusted or memory.confidence >= TRUSTED_MEMORY_CONFIDENCE:
            record_hit(memory)
            return {
                "hs_code": memory.hs_code,
                "confidence": memory.confidence,
                "source": "memory",
            }
        logger.info("Memory for %r is below the trust threshold; asking the AI", description)

    result = await classify_product(description)

    # Never store a non-answer.
    if result["hs_code"] != "UNKNOWN":
        await save_memory(description, result["hs_code"], result["confidence"], db)

    return {"hs_code": result["hs_code"], "confidence": result["confidence"], "source": "ai"}
