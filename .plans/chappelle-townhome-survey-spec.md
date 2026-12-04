# Commons at Chappelle: new-build townhome rental survey (spec)

Written 2026-12-04 from an interview with Neil. Builds on `.plans/rental-survey-engine-spec.md` and `src/survey_engine.py`.
Purpose: show the vendor due diligence on the new-build townhome rental market around Chappelle, using Neil's MF inventory, Rentfaster (RF) data, the detail scraper and the map tools. Also a test of turning those data assets into a repeatable workflow.
Internal file. It goes to marketing for a proposal; no vendor-safe split is needed, so phones, managers and owners may appear in it.

## 1. Inputs

- Zonda PDF "Enterprise Canada Summary Report, Fully Leased | Townhomes" (16 projects, 1,565 units). Used for the project list, address, unit count, first occupancy and neighbourhood. Zonda rents are NOT survey data (see 6).
- RF Dec 2 map snapshot and RF detail store (rebuilt from `neilmah12/rf-data` raw files; attach both repos).
- Inventory extract `rf-data/inventory/inventory_extract_*.csv` (vintage, units, owner company, native keys).
- Subject: The Commons at Chappelle (plans below).

### Subject plans (navy row, top of Survey)

| Plan | Bed | Bath | SF | Garage | Market rent |
|---|---|---|---|---|---|
| The Nook | 1 | 1.0 | 500 | Surface | $1,400 |
| The Open | 2 | 2.5 | 1,032 | Single | $1,900 |
| The Flow | 3 | 2.5 | 1,255 | Double | $2,100 |
| The Gather | 3 | 2.5 | 1,407 | Double | $2,200 |
| The Keep | 4 | 2.5 | 1,407 | Double | $2,250 |

## 2. Project scope (decisions)

- Start from all 16, tag each, drop non-SW. Dropped and kept on a `Dropped` tab for the record: **Edgeway** (Jasper Place, #9), **Guardian Villas** (Granville, #14), **Hampton Heights Townhomes** (The Hamptons, #16). That leaves **13 projects**.
- Kept: Southern Village, Chappelle Villas, 1250 Podersky Wynd, Rowan, VUE at Creekwood East, Chappelle 134, VUE at Creekwood West, Chalmers Way Towns, Mann Avenue at Parkside, Glenridding Ravine, VUE at Jagare Ridge, Callaghan Landing 2, Daniels Way Townhomes.
- Note: Callaghan Landing 2 (2015), Southern Village (2017) are old for "new build"; they stay in and are handled by tier, not exclusion.
- Garage is a recorded column only, no rent adjustment. Gaps go to the call list.
- Stacked / unstacked: **Neil fills the column**. Pre-fill a hint column only, `stacked_hint`, set where the building's suite mix has a large 1-bed share (1-beds in townhome product are usually basement or stacked suites). Hint is never written to the Stacked column.

## 3. Tiering and filtering

- Single composite tier A / B / C per project, shown as columns on the Survey tab with an `Include` Y/N column (default Y) that drives Intel averages, so Neil can drop projects in Excel and the averages recompute.
- Inputs to the tier: year built (Zonda first occupancy, Inventory year if matched), unit count, and distance to Chappelle. Proposed default: A = 2022+ and in Chappelle or Heritage Valley or Glenridding; B = 2020-2022 or other SW; C = pre-2020. Thresholds in `settings.json` so they can be changed without code.
- Also carried as plain columns: neighbourhood, first occupancy, total units, Zonda months on market (so Neil can sort himself).

## 4. Matching Zonda project to Rentfaster listing

Order: exact civic address, then name match, then pin within ~150 m of the Zonda address with RF type Townhouse. Anything matched on pin only goes to a short confirm list with the RF link; it is not auto-accepted (Chappelle townhome pins cluster and share posters). One project can map to several RF listings; all are kept and grouped under the project. Inventory building id is attached where the address matches (native keys, never Building ID alone).
Output: `matches.csv` (project, rf listing id, basis, confidence, link) and `match_review.csv`.
Projects with no RF listing: Call List, with a **website lookup task** (project site / PM site to check by hand), and shown in the survey as a project with no rent rows.

## 5. Detail queue and run order

Cloud sessions never contact rentfaster.ca. Order of work:

1. Build the match, match review list and a userscript queue CSV (`detail_queue_survey_chappelle.csv`) for the matched listings. Queue is only the listings Neil has not captured in the last 7 days; recent captures in the detail store are reused. Output goes in `data/surveys/2026-12_chappelle_townhomes/` (new survey folder via `survey_engine.py queue`).
2. Neil runs the queue in his own browser (tier 2, paced), then uploads the detail files, image files and queue log to `rf-data`.
3. Build the workbook (Survey, Flags, Call List, Intel, Zonda Check) with `survey_engine.py build`. Extend the engine only where needed (see 8).

Rules inherited from the engine: net rent after incentives, free parking and utilities not valued, text offer beats image offer, No Vacancy to Waitlist, Call for Availability to blank yellow status plus a call question, gone listings to Off Market at last rents, stale after 14 days, room shares excluded.

## 6. Zonda Check tab (separate, not mixed into the Survey)

Neil does not want Zonda data in the survey. A separate tab tests how good Zonda is. Per project: Zonda avg net rent vs RF current asking (dollar and percent gap, suite-mix weighted where RF has plan sizes), Zonda avg SF vs RF suite SF, and Zonda current available units vs RF suites live. Summary row: mean and median gap, count of projects with no RF match. Colour the gaps; no Zonda number appears on any other tab. Lease-up date vs RF first_seen was offered and not selected.

## 7. Landlord / PM grouping and Call List

- Group key: RF `parentOrganization` (manager) first, Inventory Owner Company second. Show both columns. Unresolved go in an "Unidentified, check by hand" group.
- Call List is sorted by group so one call covers a portfolio: group, who to call (manager name, RF phone), the projects they run, and per project the specific gaps (missing rent, SF, availability, incentive terms, garage type, stacked/unstacked, utilities, pet policy), each as a question. Non-RF projects appear here with the website lookup task.
- Gap logic is the existing engine's yellow-cell rules plus garage and stacked.

## 8. Engine changes (small, additive)

- New survey folder `data/surveys/2026-12_chappelle_townhomes/` with `buildings.csv` (13 projects plus subject), `manual_suites.csv` (subject plans), `settings.json` (tier thresholds, stale days).
- Survey tab: tier, Include, neighbourhood, first occupancy, units, Stacked (blank), stacked_hint, Garage columns; manager grouping.
- Zonda Check tab; Call List grouped by manager.
- A project can carry several RF listings.

## 9. Open items and risks

- Zonda "Fully Leased" projects may have little or no live RF inventory; the survey may be thin for older projects. Report match rate honestly.
- Townhome listings on RF can be single units posted by small landlords, mis-typed or room shares; engine exclusions apply.
- Dec 2 map store is the match base; a project absent from it is not proof it is off RF.
- Data in the Zonda PDF is a screenshot extraction; transcribe the 16 rows to `zonda_projects.csv` and have Neil spot-check addresses.
