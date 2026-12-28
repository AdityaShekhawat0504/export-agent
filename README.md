# Export Agent: AI-assisted export compliance

[![CI](https://github.com/AdityaShekhawat0504/export-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/AdityaShekhawat0504/export-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Before goods are exported, someone has to find the HS customs code, check the customer against
sanctions lists, and check the destination and the goods for restrictions. This service automates
the repetitive part and sends the rest to a person.

**AI suggests. Fixed rules decide. A human confirms each new product once. Repeat orders with no
warnings are then approved automatically.**

> A learning project, not legal advice and not ready for real shipments. See
> [Limitations](#limitations).

## Decision flow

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

If something is missing, the shipment goes to review, never to approval: no API key, an AI error, a
sanctions list that is missing or older than 7 days, or a name that cannot be screened.

## Who decides what

| Task | Done by | Why |
|---|---|---|
| Suggest HS codes, ask for missing details | AI | Good at reading messy descriptions; a human checks every suggestion |
| Raise a concern (military, dual-use, dangerous goods...) | AI and rules | The AI can add a warning, never remove one |
| Check that an HS code exists | Code | A lookup in the HS 2022 table |
| Embargoes and sanctions screening | Rules | Must be repeatable and explainable |
| Confirm the HS code and export-control status | **Human**, once per product | Too important to leave to a model |
| High-risk destinations, dangerous or controlled goods | **Human**, every shipment | Depends on licence, customer, end use and exact place |
| Release a blocked shipment | **Nobody** in this tool | Needs a licence or a compliance officer |

A human correction is stored and reused: if the reviewer picks another code than the AI, the next
shipment with the same description gets the human's code. The model itself does not learn.

How hard is HS classification? In the 2025 paper
[ATLAS: Benchmarking and Adapting LLMs for Global Trade via Harmonized Tariff Code Classification](https://arxiv.org/abs/2509.18400)
(Yuvraj and Devarakonda, arXiv:2509.18400), the best model, a LLaMA-3.3-70B fine-tuned for the task,
got 57.5% of 6-digit codes right on US customs rulings.

## Quickstart

Needs Docker and Python 3.12+.

```bash
git clone https://github.com/AdityaShekhawat0504/export-agent.git && cd export-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt
cp backend/.env.example backend/.env   # optional: add OPENAI_API_KEY

docker compose up -d db
make update-sanctions                  # official EU and US lists, about 10 seconds
make run
```

Open <http://localhost:8000> for the review page or <http://localhost:8000/docs> for the API. To run
the app in Docker instead of `make run`, use `docker compose up --build`.

Try these:

| Shipment | Result |
|---|---|
| Office swivel chair → `DE`, ACME GmbH | Review; approve it, and the same product is approved automatically next time |
| Hydraulic pump → `IR` | Blocked; nothing is sent to the AI |
| Electric motor → `DE`, Рособоронэкспорт | Blocked: on the EU list, in Cyrillic |
| Lithium-ion battery pack → `US` | Review: dangerous goods for transport |

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/shipments` | Check a shipment: `description`, `destination_country`, `counterparty_name`, optional `end_use` |
| `GET` | `/shipments?status=review` | List shipments (`limit`, `offset`) |
| `POST` | `/shipments/{id}/review` | Approve or reject, with name, note, HS code and the findings checked |
| `GET` | `/products` | Confirmed products |
| `DELETE` | `/products/{id}` | Withdraw a confirmation; the product is reviewed again |
| `GET` | `/health` | AI model, and date and sources of the sanctions list |

**Changed from version 1:** `POST /feedback` is gone. A human now confirms or corrects the code in
`POST /shipments/{id}/review`.

## Sanctions lists

The US SDN list (OFAC) and the EU consolidated financial sanctions list, about 68,700 different names
after merging on 28 December 2026. They are downloaded from the official sites and not stored in this
repository. Links, publishers, terms and dates: [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## Tests

`make test` runs Ruff and 66 tests, without network, database server or API key. They cover each
promise above, for example that no AI answer can approve a new product, that a blocked shipment
cannot be reviewed, that an AI failure or an old sanctions list leads to review, and that a human
correction is reused.

## AI model

The default is `gpt-6-luna`; set `OPENAI_MODEL` to change it. OpenAI receives the product description
only, never the customer or the end use. Repeat orders and blocked shipments cost nothing.

**Small sanity check, not a benchmark** (`make eval`, two runs per model on 28 December 2026):

| Model | 6-digit code correct | Risky goods flagged | Price per 1M tokens (in / out) | Cost per new product |
|---|---|---|---|---|
| `gpt-6-luna` | 22/22, 22/22 | 8/8, 8/8 | $0.10 / $0.50 | about $0.0002 |
| `gpt-6.2-sol` | 22/22, 22/22 | 8/8, 8/8 | $2 / $10 | about $0.002 |
| `gpt-4o-mini` (deprecated by OpenAI) | 12/22, 9/22 | 4/8, 4/8 | $0.15 / $0.60 | about $0.0001 |

Its limits: 22 everyday products and 8 risky ones, chosen to be clear-cut; labels not checked by a
customs expert; results change between runs. It helped to choose a model. It says nothing about
accuracy on a real product catalogue, which is why a human confirms every new product.

## Limitations

- **No login.** The reviewer's name is typed in, not verified. Run it on your own machine only.
- **The policy is a cautious starting point, not legal advice.** `policy.json` has a shortlist of
  countries, HS prefixes and English keywords. It does not contain the EU dual-use list (Annex I) or
  national lists, and nobody qualified has reviewed it.
- **Rules only see what is typed in.** A false country or customer name is not detected, and a blocked
  shipment can be entered again with other details.
- **Name matching is not perfect.** Common names cause near matches, and very different spellings can
  be missed. UN, UK and OFAC's non-SDN lists and ownership checks are not included.
- **Memory matches the text exactly**, apart from case and spacing. A vague description such as
  "electric motor" should not be confirmed for reuse.
- **Very small AI check**, see above.
- **Old data is not migrated.** Version 1's tables stay in the database, but this version does not
  show them. There are no migrations; tables are created at startup.

## More

Design decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · License: MIT, see
[LICENSE](LICENSE) · Author: Aditya Singh Shekhawat
