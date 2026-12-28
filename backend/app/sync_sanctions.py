"""Download the official EU and OFAC sanctions lists: make update-sanctions

(or `python -m app.sync_sanctions` in backend/). Sources and terms: docs/DATA_SOURCES.md

Run it daily (cron). If a download fails or looks truncated, the existing file is kept
and the command exits with an error; the app flags the list once it is too old.
"""
import csv
import io
import json
from datetime import UTC, datetime

import httpx

from app.core.config import settings

OFAC = "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports"
# The token is the public one from the EU's open-data listing, not a secret.
EU_URL = (
    "https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content"
    "?token=dG9rZW4tMjAxNw"
)
MIN_NAMES = 5_000  # each source has far more; fewer means a broken download


def parse_ofac(*, sdn_csv: str, alt_csv: str) -> set[str]:
    """Primary names and aliases. Ships and aircraft are not counterparties."""
    names, skipped = set(), set()
    for row in csv.reader(io.StringIO(sdn_csv)):
        if len(row) < 3:
            continue  # trailing end-of-file marker
        if row[2].strip() in {"vessel", "aircraft"}:
            skipped.add(row[0])
        else:
            names.add(row[1].strip())
    for row in csv.reader(io.StringIO(alt_csv)):
        if len(row) >= 4 and row[0] not in skipped:
            names.add(row[3].strip())
    return names - {"", "-0-"}


def parse_eu(text: str) -> tuple[set[str], str]:
    """All names and aliases, and the date the EU generated the file."""
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";"))
    names = {(row["NameAlias_WholeName"] or "").strip() for row in rows} - {""}
    return names, rows[0]["fileGenerationDate"] if rows else ""


def main() -> None:
    with httpx.Client(timeout=120, follow_redirects=True) as client:
        def get(url: str) -> httpx.Response:
            response = client.get(url)
            response.raise_for_status()
            response.encoding = "utf-8-sig"
            return response

        sdn = get(f"{OFAC}/SDN.CSV")
        ofac_names = parse_ofac(sdn_csv=sdn.text, alt_csv=get(f"{OFAC}/ALT.CSV").text)
        eu_names, eu_published = parse_eu(get(EU_URL).text)

    names = {"OFAC": ofac_names, "EU": eu_names}
    sources = {
        "OFAC": {"url": f"{OFAC}/SDN.CSV", "published": sdn.headers.get("last-modified", "")},
        "EU": {"url": EU_URL, "published": eu_published},
    }
    for source, entries in names.items():
        if len(entries) < MIN_NAMES:
            raise SystemExit(f"{source}: only {len(entries)} names, keeping the old list")
        sources[source]["names"] = len(entries)
        print(f"{source}: {len(entries)} names, published {sources[source]['published']}")

    path = settings.sanctions_file
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps({
        "downloaded_at": datetime.now(UTC).isoformat(),
        "sources": sources,
        "names": {source: sorted(entries) for source, entries in names.items()},
    }, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)  # atomic: the app never sees a half-written list
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
