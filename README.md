# Export Agent: AI-assisted export compliance

[![CI](https://github.com/AdityaShekhawat0504/export-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaShekhawat0504/export-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Before goods can be exported, someone has to find the HS customs code, check the customer
against sanctions lists, and check the destination and the goods for restrictions. This
service automates the repetitive part and sends the rest to a person.

**AI suggests. Fixed rules decide. A human confirms each product once. Repeat orders are then
automatic.**

> A learning project, not legal advice. The policy file is illustrative and must be owned by a
> compliance officer before any real use.

## What the AI may and may not do

| Task | Done by | Why |
|---|---|---|
| Suggest HS codes, ask for missing details | AI | Good at reading messy descriptions; a wrong guess costs a reviewer seconds |
| Raise a concern (military, dual-use, dangerous goods...) | AI **and** rules | An extra warning is cheap; the AI can add one, never remove one |
| Check that an HS code exists | Code | A lookup in the HS 2022 table |
| Embargoes and sanctions screening | Rules | Must be repeatable and explainable |
| Confirm the HS code and export-control status | **Human** | Legal responsibility; published LLM benchmarks are far from reliable |
| High-risk destinations, dangerous or controlled goods | **Human, every shipment** | Depends on licence, customer, end use and exact place |
| Release a blocked shipment | **Nobody, in this tool** | Needs a licence or the compliance officer |

Why not trust the model? On the [ATLAS benchmark](https://arxiv.org/abs/2509.18400), built from
US customs rulings, the best model got 57.5% of 6-digit codes right.

## How it works

```mermaid
flowchart LR
    A[Shipment] --> R{Rules: destination,<br/>party, goods}
    R -- "embargo or<br/>sanctioned party" --> X[Blocked]
    R -- otherwise --> K{Product already<br/>confirmed?}
    K -- "yes, no findings" --> OK[Approved]
    K -- "yes, findings" --> V[Human review]
    K -- no --> AI[AI suggests code<br/>and concerns] --> V
    V -- reject --> N[Rejected]
    V -- approve --> R2{All rules again, with<br/>the confirmed code}
    R2 -- pass --> OK2[Approved,<br/>product remembered]
    R2 -- "block or<br/>unchecked finding" --> V
```

Everything fails towards review: no AI key, an AI error, a missing or outdated sanctions list, or
a name that cannot be screened. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Quickstart

Needs Docker and Python 3.12+.

```bash
git clone https://github.com/AdityaShekhawat0504/export-agent.git && cd export-agent/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env                 # add OPENAI_API_KEY (optional)

docker compose up -d db
python -m app.sync_sanctions         # official EU + OFAC lists, about 10 seconds
uvicorn app.main:app --reload
```

Open <http://localhost:8000> for the review page or <http://localhost:8000/docs> for the API.
To run the app in Docker too, use `docker compose up --build` after the sync step.

Try these:

| Shipment | Result |
|---|---|
| Office swivel chair → `DE`, ACME GmbH | Review once; approve it, and the same product is approved automatically next time |
| Hydraulic pump → `IR` | Blocked, nothing sent to the AI |
| Electric motor → `DE`, Рособоронэкспорт | Blocked: on the EU list, in Cyrillic |
| Lithium-ion battery → `US` | Review: dangerous goods for transport |
| Rotor assembly for gas separation → `RU` | Review: high-risk destination, plus the AI's nuclear concern |

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/shipments` | Check a shipment: `description`, `destination_country`, `counterparty_name`, optional `end_use` |
| `GET` | `/shipments?status=review` | List shipments (`limit`, `offset`) |
| `POST` | `/shipments/{id}/review` | Approve or reject, with name, note, HS code and the findings checked |
| `GET` | `/products` | Confirmed products |
| `DELETE` | `/products/{id}` | Withdraw a confirmation; the product is reviewed again |
| `GET` | `/health` | Status, AI model, age of the sanctions list |

## Tests and AI evaluation

```bash
pip install -r requirements-dev.txt && ruff check . && pytest -q   # no network, DB or key needed
python -m evals.run gpt-6-luna gpt-4o-mini                          # uses your OpenAI key
```

Result of one eval run on 28 December 2026:

| Model | 6-digit code correct | Risky goods flagged | False alarms |
|---|---|---|---|
| `gpt-6-luna` (default) | 22/22 | 8/8 | 0/21 |
| `gpt-6.2-sol` | 22/22 | 8/8 | 0/21 |
| `gpt-4o-mini` | 12/22 | 4/8 | 0/21 |

This set is small, hand-labelled and made of easy everyday goods. It is good for comparing models,
**not** proof that the AI is right on real catalogues.

## Limitations

- **No login.** The reviewer's name is typed in, not verified. Run it locally only.
- **Policy is a starting point.** `policy.json` has a shortlist of HS prefixes and English keywords.
  It does not contain the dual-use Annex I or national lists.
- **Memory matches the text exactly**, apart from case and spacing. Use precise descriptions with a
  model number; "electric motor" is too vague to confirm once and reuse.
- **Common names cause near matches** ("Mohamed Ali"), and transliterations that differ a lot can be
  missed. UN and UK lists and ownership checks (the 50% rule) are not included.
- **No migrations.** Tables are created at startup.

## Data sources

[OFAC Sanctions List Service](https://ofac.treasury.gov/ofac-sanctions-lists) ·
[EU consolidated list](https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions) ·
[HS 2022 codes](https://github.com/datasets/harmonized-system) (PDDL) ·
[Arms embargo countries, IHK Ulm](https://www.ihk.de/ulm/hauptnavigation/mitgliedsunternehmen/beraten-informieren/auslandsgeschaeft/export-und-importberatung/exportkontrolle/embargolaender-6689762)

## License

MIT, see [LICENSE](LICENSE). Author: Aditya Singh Shekhawat
