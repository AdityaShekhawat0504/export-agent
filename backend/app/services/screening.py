"""Screen a counterparty name against the official EU and OFAC sanctions lists.

The lists are downloaded by `python -m app.sync_sanctions`. An identical name
(ignoring case, accents, punctuation and legal form) blocks; a similar one goes to a
human, because only a person can tell a namesake from a listed party.
"""
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process

from app.core.config import settings

SIMILARITY_THRESHOLD = 88  # 0..100

LEGAL_FORMS = frozenset(
    "gmbh ag kg co corp corporation company inc ltd limited llc plc sa srl bv nv jsc ojsc pjsc "
    "cjsc ooo oao zao pao ao ао оао зао пао ооо the".split()
)


def normalise(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name.casefold())
    letters = "".join(c for c in decomposed if not unicodedata.combining(c))
    words = re.sub(r"[^\w]|_", " ", letters).split()
    return " ".join(w for w in words if w not in LEGAL_FORMS)


@dataclass(frozen=True)
class SanctionsList:
    downloaded_at: datetime
    entries: dict[str, str]  # normalised name -> "Listed name (SOURCE)"
    sources: dict[str, dict]  # per publisher: url, published, number of names

    @property
    def is_stale(self) -> bool:
        max_age = timedelta(days=settings.sanctions_max_age_days)
        return datetime.now(UTC) - self.downloaded_at > max_age


@dataclass(frozen=True)
class Match:
    listed: str
    exact: bool


@lru_cache(maxsize=1)
def _load(path: Path, mtime_ns: int) -> SanctionsList:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries: dict[str, str] = {}
    for source, names in data["names"].items():
        for name in names:
            if key := normalise(name):
                entries.setdefault(key, f"{name} ({source})")
    return SanctionsList(
        datetime.fromisoformat(data["downloaded_at"]), entries, data.get("sources", {})
    )


def load_sanctions() -> SanctionsList | None:
    """The current list, re-read when the file changes. None if never downloaded."""
    path = settings.sanctions_file
    if not path.exists():
        return None
    return _load(path, path.stat().st_mtime_ns)


def _similarity(a: str, b: str, *, score_cutoff: float | None = None) -> float:
    """Word order is ignored; a multi-word name fully contained in the other one counts."""
    words_a, words_b = set(a.split()), set(b.split())
    shorter = min(words_a, words_b, key=len)
    if len(shorter) >= 2 and shorter == words_a & words_b:
        return 100.0
    return fuzz.token_sort_ratio(a, b, score_cutoff=score_cutoff)


def screen(name: str, sanctions: SanctionsList) -> Match | None:
    key = normalise(name)
    if key in sanctions.entries:
        return Match(sanctions.entries[key], exact=True)
    best = process.extractOne(
        key, sanctions.entries.keys(), scorer=_similarity, score_cutoff=SIMILARITY_THRESHOLD
    )
    return Match(sanctions.entries[best[0]], exact=False) if best else None
