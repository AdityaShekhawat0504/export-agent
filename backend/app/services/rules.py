"""Deterministic compliance rules. No AI, no database: same input, same findings.

Policy values live in app/data/policy.json so they can be changed without touching code.
"""
import json
import re
from functools import lru_cache

from app.schemas.schemas import Finding
from app.services.nomenclature import DATA_DIR
from app.services.screening import SanctionsList, normalise, screen

POLICY = json.loads((DATA_DIR / "policy.json").read_text(encoding="utf-8"))


def _finding(*, code: str, severity: str, message: str, action: str) -> Finding:
    return Finding(code=code, severity=severity, message=message, action=action)


def check_destination(country: str) -> list[Finding]:
    destinations = POLICY["destinations"]
    if country in destinations["blocked"]:
        return [_finding(
            code="DESTINATION_BLOCKED",
            severity="block",
            message=f"{country} is an embargoed destination in this policy.",
            action="Do not ship. Any exception needs a licence and is handled outside this tool.",
        )]
    if reason := destinations["review"].get(country):
        return [_finding(
            code="DESTINATION_HIGH_RISK",
            severity="review",
            message=f"{country}: {reason}",
            action="Check the current sanctions regime for these goods, the exact delivery address "
            "and the risk of re-export.",
        )]
    return []


def check_party(name: str, sanctions: SanctionsList | None) -> list[Finding]:
    if sanctions is None or sanctions.is_stale:
        state = "has not been downloaded" if sanctions is None else "is out of date"
        findings = [_finding(
            code="SANCTIONS_LIST_UNAVAILABLE",
            severity="review",
            message=f"The sanctions list {state}.",
            action="Run `python -m app.sync_sanctions`, or screen the party manually.",
        )]
        if sanctions is None:
            return findings
    else:
        findings = []

    if not normalise(name):
        return [*findings, _finding(
            code="PARTY_NOT_SCREENABLE",
            severity="review",
            message="The counterparty name has no usable words.",
            action="Get the full legal name and screen it manually.",
        )]

    match = screen(name, sanctions)
    if match and match.exact:
        findings.append(_finding(
            code="PARTY_SANCTIONED",
            severity="block",
            message=f"Counterparty matches {match.listed}.",
            action="Do not ship. Escalate to the compliance officer.",
        ))
    elif match:
        findings.append(_finding(
            code="PARTY_POSSIBLE_MATCH",
            severity="review",
            message=f"Counterparty resembles {match.listed}.",
            action="Compare address, registration number and owners to rule out the listed party.",
        ))
    return findings


@lru_cache(maxsize=None)
def _keyword_pattern(keywords: tuple[str, ...]) -> re.Pattern:
    # "weapon*" matches weapon, weapons, weaponry; "ivory" only the exact word.
    # "night vision" also matches "night-vision".
    parts = [
        r"[\s-]+".join(map(re.escape, re.split(r"[\s-]+", k.rstrip("*"))))
        + (r"\w*" if k.endswith("*") else "")
        for k in keywords
    ]
    return re.compile(rf"\b(?:{'|'.join(parts)})\b", re.IGNORECASE)


def check_goods(
    *,
    description: str,
    end_use: str | None,
    country: str,
    hs_code: str | None = None,
    export_controlled: bool = False,
) -> list[Finding]:
    """`hs_code` is a human-confirmed code; AI suggestions are never passed in here."""
    findings = []
    text = f"{description}\n{end_use or ''}"

    for rule in POLICY["goods"]:
        reasons = []
        if hs_code and hs_code.startswith(tuple(rule["hs_prefixes"])):
            reasons.append(f"HS code {hs_code}")
        if hit := _keyword_pattern(tuple(rule["keywords"])).search(text):
            reasons.append(f"the text mentions “{hit.group(0)}”")
        if not reasons:
            continue

        findings.append(_finding(
            code=rule["code"],
            severity="review",
            message=f"{rule['title']}: {' and '.join(reasons)}.",
            action=rule["action"],
        ))
        if (
            rule["code"] == "MILITARY_GOODS"
            and country in POLICY["destinations"]["arms_embargo"]
        ):
            # A confirmed military code is certain enough to block; a keyword is not.
            by_code = bool(hs_code and hs_code.startswith(tuple(rule["hs_prefixes"])))
            findings.append(_finding(
                code="ARMS_EMBARGO",
                severity="block" if by_code else "review",
                message=f"{country} is under an arms embargo.",
                action="Do not ship military goods. Unlisted goods for a military end use need a "
                "licence (Article 4 of Regulation 2021/821).",
            ))

    if export_controlled:
        findings.append(_finding(
            code="PRODUCT_CONTROLLED",
            severity="review",
            message="A reviewer marked this product as export-controlled.",
            action="Confirm that a valid licence covers this destination, customer and quantity.",
        ))
    return findings


def status_for(findings: list[Finding]) -> str:
    severities = {f.severity for f in findings}
    if "block" in severities:
        return "blocked"
    return "review" if severities else "approved"
