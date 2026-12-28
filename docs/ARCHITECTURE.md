# Architecture

One FastAPI service, one PostgreSQL database, one static page. The AI sits behind a single module
and has no path to an approval.

## Modules (`backend/app`)

| Module | Responsibility |
|---|---|
| `api/routes.py` | HTTP only; commits once per request |
| `services/shipments.py` | The workflow: submit, review, remember the confirmed product |
| `services/rules.py` | Deterministic rules that return findings; no AI, no database |
| `services/screening.py` | Name matching against the sanctions lists |
| `services/classifier.py` | The only code that calls OpenAI |
| `services/nomenclature.py` | Valid HS 2022 and country codes |
| `data/policy.json` | Countries, HS prefixes and keywords, editable without code changes |
| `sync_sanctions.py` | Command that downloads the EU and OFAC lists ([sources](DATA_SOURCES.md)) |
| `static/index.html` | Review page, no build step |

## Findings

Every check returns findings: a code, a severity (`block` or `review`), a source (`rule` or `ai`),
a message and the action a person should take. The status follows from them:

- any `block` → **blocked**
- any `review` → **review**
- none → **approved**

All findings are collected, so a reviewer sees everything at once instead of only the first hit.

## Decisions

- **No confidence score.** The first version gave every AI answer a fixed 0.9 and approved it. A
  model's own number is not a measurement either, so an unconfirmed product always goes to a human.
- **Rules run twice.** Approval runs every rule again with the confirmed HS code and the current
  sanctions list. A new finding must be acknowledged; a block cannot be overridden.
- **AI codes never feed the rules.** Only a human-confirmed code is matched against HS prefixes. AI
  concerns are shown as separate findings.
- **Confirmation covers the product, not the shipment.** Destination, party, goods and end use are
  checked every time. Dangerous or controlled products therefore need a review each time.
- **Little data leaves the system.** OpenAI gets the product description only, never the customer or
  the end use, and nothing at all for blocked shipments.
- **Prompt injection has little to gain.** The worst a manipulated description can do is produce a
  bad suggestion for a human to check. It cannot approve or remove a rule finding.
- **Identical name blocks, similar name goes to review.** Only a person can separate a namesake from
  a listed party.
- **Exact-text product memory.** Similarity search could pass a confirmed code to another product.
- **Corrections are remembered, not learned.** The code a human confirms is stored and reused for the
  same description. The AI model itself does not change, and similar products do not benefit.

## Data

`shipments` keeps the audit record: findings, AI output with the model name, sanctions list date,
and who decided what and why. `products` holds confirmed products. Version 1 used the tables
`export_shipments` and `product_memory`; they are neither read nor changed.
