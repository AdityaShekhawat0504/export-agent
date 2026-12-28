# Data sources

## Sanctions lists

| | US list | EU list |
|---|---|---|
| Name | Specially Designated Nationals (SDN) list, names and aliases | Consolidated Financial Sanctions File 1.1 |
| Publisher | Office of Foreign Assets Control (OFAC), US Treasury | European Commission, DG FISMA |
| Official page | [Sanctions List Service](https://ofac.treasury.gov/sanctions-list-service) | [data.europa.eu dataset](https://data.europa.eu/data/datasets/consolidated-list-of-persons-groups-and-entities-subject-to-eu-financial-sanctions) |
| Files | [SDN.CSV](https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV), [ALT.CSV](https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ALT.CSV) | [CSV](https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw) (the token is printed on the official page; it is not a secret) |
| Terms | No licence statement found on the OFAC pages checked. Works of the US government are generally not protected by copyright in the US (17 U.S.C. § 105) | Reuse allowed with the source credited: [Commission Decision 2011/833/EU](http://data.europa.eu/eli/dec/2011/833/oj), as stated for this file on data.europa.eu |
| Published | 18 December 2026 | 16 December 2026 |
| Last downloaded for testing | 28 December 2026 | 28 December 2026 |
| Names used | 37,427 (ships and aircraft left out) | 34,212 |

The two lists overlap; after normalising names, about 68,700 different ones remain.

**The lists are not in this repository.** Each user downloads them:

```bash
make update-sanctions     # or, in backend/: python -m app.sync_sanctions
```

The command stores the download time, publication dates, URLs and counts next to the names, and
`GET /health` shows them. Each shipment stores the download time of the list it was checked against.
If a download fails or has fewer than 5,000 names per list, the old file is kept.

**Missing or stale list.** Stale means downloaded more than 7 days ago (`SANCTIONS_MAX_AGE_DAYS`).
In both cases no shipment is approved automatically: it goes to review with the finding
`SANCTIONS_LIST_UNAVAILABLE`. A stale list still blocks the names on it. Test:
`test_missing_or_stale_sanctions_list_stops_automatic_approval`.

**Not included:** OFAC's non-SDN lists, the UN and UK lists, national lists, and companies owned by a
listed party.

## Other data

| Data | Source | Terms |
|---|---|---|
| `backend/app/data/hs2022.csv`, 5,612 codes | [datasets/harmonized-system](https://github.com/datasets/harmonized-system), built from UN Comtrade's HS 2022 list | PDDL (public domain), as stated by that repository |
| Arms embargo countries in `policy.json` | [IHK Ulm](https://www.ihk.de/ulm/hauptnavigation/mitgliedsunternehmen/beraten-informieren/auslandsgeschaeft/export-und-importberatung/exportkontrolle/embargolaender-6689762), page dated 12 February 2026 | Facts only, no text copied |
| Other countries, HS prefixes and keywords in `policy.json` | Chosen for this project as a cautious starting point | Not an official list |
