from datetime import UTC, datetime, timedelta

import pytest

from app.services import rules
from app.services.nomenclature import COUNTRIES, hs_description
from app.services.screening import load_sanctions, normalise
from app.sync_sanctions import parse_ofac


def goods(description, *, end_use=None, country="DE", **kwargs):
    findings = rules.check_goods(
        description=description, end_use=end_use, country=country, **kwargs
    )
    return {f.code: f.severity for f in findings}


def party(name):
    return {f.code: f.severity for f in rules.check_party(name, load_sanctions())}


def test_policy_uses_real_countries_and_hs_prefixes():
    destinations = rules.POLICY["destinations"]
    for group in ("blocked", "review", "arms_embargo"):
        assert set(destinations[group]) <= COUNTRIES
    with open(rules.DATA_DIR / "hs2022.csv", encoding="utf-8") as f:
        table = f.read().splitlines()
    for rule in rules.POLICY["goods"]:
        for prefix in rule["hs_prefixes"]:
            assert any(line.startswith(prefix) for line in table), prefix


@pytest.mark.parametrize("country,status", [
    ("IR", "blocked"), ("RU", "review"), ("UA", "review"), ("DE", "approved"),
])
def test_destination(country, status):
    assert rules.status_for(rules.check_destination(country)) == status


@pytest.mark.parametrize("name,expected", [
    ("Mahan Air Co.", {"PARTY_SANCTIONED": "block"}),
    ("Mahaan Air", {"PARTY_POSSIBLE_MATCH": "review"}),
    ("Air Mahan", {"PARTY_POSSIBLE_MATCH": "review"}),
    ("Iran Shipping Lines", {"PARTY_POSSIBLE_MATCH": "review"}),
    ("Рособоронэкспорт", {"PARTY_SANCTIONED": "block"}),
    ("AO Рособоронэкспорт", {"PARTY_SANCTIONED": "block"}),  # Latin "AO"
    ("GmbH", {"PARTY_NOT_SCREENABLE": "review"}),
    ("ACME GmbH", {}),
    ("Air France", {}),
])
def test_party_screening(name, expected):
    assert party(name) == expected


def test_normalise_folds_accents_and_legal_forms():
    assert normalise("Müller & Söhne GmbH") == "muller sohne"


def test_missing_sanctions_list_is_not_a_pass():
    findings = rules.check_party("ACME", None)
    assert [f.code for f in findings] == ["SANCTIONS_LIST_UNAVAILABLE"]


def test_stale_list_still_blocks_but_never_clears(write_sanctions):
    write_sanctions(datetime.now(UTC) - timedelta(days=30))
    assert party("ACME") == {"SANCTIONS_LIST_UNAVAILABLE": "review"}
    assert party("Mahan Air")["PARTY_SANCTIONED"] == "block"


@pytest.mark.parametrize("text,code", [
    ("Rifle scopes", "MILITARY_GOODS"),
    ("Gas centrifuge for uranium", "NUCLEAR_RADIOACTIVE"),
    ("Lithium cells", "DANGEROUS_GOODS"),
    ("Thermal imaging camera", "DUAL_USE"),
    ("Night-vision goggles", "DUAL_USE"),
    ("Tear gas canisters", "SURVEILLANCE"),
    ("Carved ivory", "PROTECTED_GOODS"),
])
def test_keywords_send_goods_to_review(text, code):
    assert goods(text)[code] == "review"


def test_keywords_match_whole_words():
    assert goods("Scrapbook in ivorywhite") == {}


def test_end_use_is_checked_too():
    assert goods("Seat heater", end_use="installation in military vehicles", country="RU") == {
        "MILITARY_GOODS": "review", "ARMS_EMBARGO": "review",
    }


def test_confirmed_military_code_to_an_embargoed_country_blocks():
    assert goods("Item 7", country="CN", hs_code="9303.30")["ARMS_EMBARGO"] == "block"
    assert goods("Item 7", country="DE", hs_code="9303.30") == {"MILITARY_GOODS": "review"}


def test_functions_with_swappable_text_arguments_refuse_positional_calls():
    # A swapped end use and country would silently skip the arms-embargo check.
    with pytest.raises(TypeError, match="positional"):
        rules.check_goods("Seat heater", "military vehicles", "RU")
    with pytest.raises(TypeError, match="positional"):
        rules._finding("CODE", "review", "message", "action")
    with pytest.raises(TypeError, match="positional"):
        parse_ofac("sdn", "alt")


def test_hs_table():
    assert "smartphones" in hs_description("8517.13")
    assert hs_description("8517.12") is None  # valid in HS 2017, removed in HS 2022
