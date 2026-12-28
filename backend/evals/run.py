"""Measure the AI suggestions: python -m evals.run [model ...]   (uses your OpenAI key)"""
import asyncio
import json
import sys
from pathlib import Path

from app.core.config import settings
from app.services import classifier

CASES = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))


async def evaluate(model: str) -> None:
    settings.openai_model = model
    limit = asyncio.Semaphore(8)

    async def ask(case: dict) -> tuple[dict, dict | None]:
        async with limit:
            return case, await classifier.classify(case["description"])

    goods = await asyncio.gather(*map(ask, CASES["classification"]))
    risky = await asyncio.gather(*map(ask, CASES["concern"]))

    top1 = top3 = heading = false_alarms = failed = 0
    print(f"\n{model}")
    for case, ai in goods:
        if ai is None:
            failed += 1
            continue
        codes = [c["hs_code"] for c in ai["candidates"]]
        top1 += codes[:1] == [case["hs_code"]]
        top3 += case["hs_code"] in codes
        heading += bool(codes) and codes[0][:4] == case["hs_code"][:4]
        # Batteries are the one everyday item here that really is dangerous goods.
        false_alarms += bool(ai["concerns"]) and "lithium" not in case["description"]
        if codes[:1] != [case["hs_code"]]:
            print(f"  miss: {case['description'][:50]:50} want {case['hs_code']} got {codes}")

    caught = 0
    for case, ai in risky:
        failed += ai is None
        found = {c["category"] for c in ai["concerns"]} if ai else set()
        caught += bool(found & set(case["concern"]))
        if not found & set(case["concern"]):
            print(f"  not flagged: {case['description'][:50]:50} got {sorted(found)}")

    n = len(goods)
    print(f"  6-digit top-1 {top1}/{n} | in top-3 {top3}/{n} | heading (4-digit) {heading}/{n}")
    print(f"  risky goods flagged {caught}/{len(risky)} | false alarms {false_alarms}/{n - 1}")
    print(f"  failed calls {failed}")


async def main() -> None:
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is not set")
    for model in sys.argv[1:] or [settings.openai_model]:
        await evaluate(model)


if __name__ == "__main__":
    asyncio.run(main())
