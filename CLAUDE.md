# Rentfaster Market Intelligence + Proforma Engine

Project reference file. Written 2026-07-30. This document is the persistent context
for all future sessions (Claude Code or claude.ai). Read it fully before making
changes. Update the Decision Log and Status sections as work progresses.

---

## 1. Purpose

Neil (Multifamily Associate, Edmonton AB commercial real estate) is building a
multifamily data platform on top of an existing linked inventory. This module adds:

1. **Live market rent tracking** from Rentfaster asking rents, snapshotted monthly
2. **Listing-to-building matching** against a 5,252-building inventory
3. **Signals layer**: below-market rent flags, listing activity, rent cuts, refi windows
4. **Proforma engine**: auto-populate suite-level proformas using subject + comp rents

Target accuracy is ~80%+ with iterative refinement. Perfect data is not expected
(CoStar suite mix gaps, estimated mortgage maturities, geocode noise).

## 2. Wider data architecture (context)

Existing linked system (built prior to this module):
- **FileMaker**: inventory base
- **City of Edmonton assessment data**: matched via legal description; account
  number is the forward key
- **Gettel**: sales history + mortgage registration data
- **Rentfaster**: this module (previously unintegrated)
- **CoStar**: merged into inventory (match confidence scoring already in place)

Key domain principle already established: 5+ unit Edmonton multifamily is assessed
on income approach (PGI x GIM), not physical condition. The "rent gap signal"
(Approach B: assessed value growth lagging market-area PGI/GIM trend) is the primary
acquisition prospecting flag; permits from the Open Data Portal split flagged
buildings into capex-required vs rent-lift pools. Rentfaster rents feed this.

## 3. Inventory workbook (input)

File pattern: `inventory_merge_*.xlsx`. Sheets: Inventory (5,252 rows x 78 cols),
Crosswalk, Sales (1,284 rows x 62 cols, includes geocoded lat/long + mortgage/refi
columns), CMB Reference, plus Review sheets.

Inventory completeness (as of 2026-07-29 file):
- Normalized address: 5,226 / 5,252
- Units: 4,958 | Year built: 5,192
- Any suite mix: 2,146 (~41%) — remainder needs submarket/vintage comp fallback
- Legal description normalized: 2,228
- No lat/long on Inventory (Sales sheet has it; pipeline geocodes Inventory fresh)

Sales sheet already contains: `Mortgage Maturity Date` (ESTIMATE: registration + 5yr),
`Months to Refi`, `Refi Window`, `Refi Risk Tier`, `Est. 5-Yr CMB Rate`.
Refi screening is therefore a JOIN, not a build.

## 4. Rentfaster data source

**No automated scraping.** Rentfaster has bot protection; the workflow is a manual
monthly console capture. Neil filters the map (Apartment + Townhouse only; Triplex and
Fourplex dropped 2026-11-04; condo units excluded as non-market-rent), opens DevTools Network tab,
and saves map.json responses. Pipeline ingests whatever files he saves. Keep it
this way — do not add automated fetching.

### map.json schema (documented 2026-07-30)

Per listing: `id`/`ref_id` (stable listing ID), `userId`, `latitude`, `longitude`,
`city`, `city_id` (2=Edmonton, 43=St. Albert, 33=Sherwood Park, 34=Spruce Grove,
39=Leduc, 31=Fort Sask, 36=Beaumont), `community`, `type`, `intro` (display
address, sometimes empty), `link` (slug contains civic address), `date`
(posted/renewed — NOT a days-on-market origin), `availability`/`a`, `units`
(count of distinct suite types advertised), `beds`/`beds2` (range, values incl
"studio", "1+den" etc.), `price`/`price2` (range, strings, junk values like "1"
occur), `promotions`, `personaVerified`, `f` + `mapRole`.

Also present per listing: `baths`/`baths2` (range, decimals for half-baths e.g.
"1.5", "2.5" — not currently in the Inventory workbook but kept in the export
since it's free and useful for QA/filtering even if dropped downstream), and
`promotions` (list of incentive codes; `active_and_upcoming_promotions` is a
duplicate field, confirmed identical to `promotions` in every payload sampled
so far — use `promotions` as primary, do not `or`-chain the two since a real
empty list on one must not fall back to the other).

Known promotion codes (sampled 2026-07-30, one payload, 500 listings, 213 had
a promo): `rent_special` (128), `other_promotion` (93), `move_in_gift` (5).
Any future/unseen code still gets counted (has_promo, n_promotions,
promotions_raw) even without its own named column.

Known quirks:
- **`f` is a display/promotion tier, NOT furnished** (tentative interpretation;
  same listing appears under multiple f values → dedupe on `id` mandatory).
  Confirmed 2026-07-30: `mapRole` (silver/highlighted) only ever appears when
  `f==2`; `f==0`/`f==1` always have `mapRole=None`. Consistent with `f` being
  a paid display tier, not a furnished flag.
- **Real per-response cap is 500 listings, not the 800 implied by `search.max`.**
  Confirmed 2026-08-10 across two independent captures: both returned exactly
  500 listings regardless of `total`/drawn area size, even though `search.max`
  reports `"800"` in the payload. Judge whether a drawn/zoomed area is small
  enough by checking its `total` field against 500 (aim comfortably under, e.g.
  ~450, since 500-vs-500 at the boundary is ambiguous — can't tell if you got
  everything or got truncated right at the edge). `total` field gives the true
  count for the current filtered view (e.g. 2,496 citywide, 2,251 for a large
  draw). Multiple zoomed-in quadrant/draw-tool captures per month are required
  to stay under the real cap. Ingest script reports coverage and warns <90%.
- **`total` and `total2` can diverge; when they do, `total2` matches the actual
  `listings` array length, not `total`.** Confirmed 2026-08-10 on a small
  draw-tool capture (`total: 154`, `total2: 89`, `listings` length 89). In
  every earlier capture the two fields were identical, so this wasn't visible
  until a smaller/narrower-filtered draw exposed it. Use `total2` (or
  `min(total, total2)`) as the authoritative "true count for this view" when
  checking coverage, not `total` alone. Not yet reflected in `ingest_snapshot`'s
  coverage calculation, which currently only reads `total` — worth fixing
  before relying on the coverage warning for captures where the two might
  differ. UPDATE 2026-11-04: `total` is a suite-type count (sum of `units`), so
  `total2` is not the authority; completeness is judged by sum(units) >= `total`
  (see Decision Log 2026-11-04). Implemented in `coverage_report()`.
- **Map filter (property type checkboxes) can silently drift between draws
  within the same session** — observed 2026-08-10 across several captures in
  one sitting: some included Condo Unit (against the documented
  Apartment+Townhouse/no-condo convention (Triplex/Fourplex dropped 2026-11-04)), one dropped
  Townhouse and Triplex entirely. This is a structural gap, not a coverage
  problem — a dropped property type is invisible for that whole quadrant, and
  the coverage percentage can't catch it since it's computed against whatever
  total the active (wrong) filter returns. Re-check the filter checkboxes
  before every single draw, not just at the start of a session.
- Some listings have empty `intro` and generic slug (`rentals-edmonton-NNNNN`):
  no address available, lat/long-only matching with lower confidence.

### Suite-type rent inference rule (refined 2026-08-04, supersedes 2026-07-30 version)

map.json gives ranges, not per-suite-type rents. Original rule was units-based;
refined to be driven by whether `beds_lo == beds_hi`, because a high `units`
count with a single bed count (e.g. three differently-sized 2BR floorplans)
is NOT actually ambiguous — the price range genuinely belongs to that one bed
count. Blending is only correct when the bed count itself spans a real range.
Four confidence tiers, most to least certain:
- `direct` — `units == 1`, single suite type, no ambiguity at all
- `certain` — `beds_lo == beds_hi` regardless of `units`; price range = that
  bed count's range (this is the tier that changed — previously these fell
  into `range_only` whenever `units >= 3`)
- `inferred` — `beds_lo != beds_hi` and `units <= 2`; clean two-type split
  (price→beds, price2→beds2)
- `blended` — `beds_lo != beds_hi` and `units >= 3`; genuinely can't resolve
  which price maps to which bed count (renamed from `range_only`)

Validated against a real payload (2026-08-04, 500 listings): reclassified 12
listings from the old `range_only` bucket into `certain` with no contradictions
found (zero cases of `units==1` reporting a differing `beds2`). Final tier
counts on that sample: direct 162, blended 155, inferred 147, certain 36.

Caveat (found validating against the same payload): `beds_hi` is null in some
`units >= 2` listings that DO have a `price2` — a real price spread with no
reported second bed count (33/338 listings with `units >= 2`). Sampled cases
were all consistent with "same bed count, different floorplan sizes" (supports
treating as `certain`, not `blended`), but map.json alone can't fully rule out
a genuinely differing bed count the site just didn't report — unconfirmed
until cross-checked against detail-page JSON.

Note (confirmed 2026-07-30): for `units >= 3`, `beds`/`beds2` still gives the
true suite-mix range (e.g. building has both 1-beds and 2-beds on offer), so
suite mix is known even when the per-type rent isn't. What's unrecoverable
from map.json alone is which specific price in the range applies to which
specific bed count when there are 3+ distinct suite types — that needs the
detail-page JSON (not yet captured/documented).

For buildings being actively underwritten, pull the listing detail-page JSON
(full floorplan breakdown) on demand — hybrid approach. Detail schema not yet
documented; capture an example when first needed.

## 5. Build order and status

| Step | Description | Status |
|---|---|---|
| 1 | Ingest: map.json → snapshots + listings_master | **DONE** — `rentfaster_ingest.py`, tested |
| 2 | Geocode Inventory addresses (one-time, ~5,226) | NEXT — decide geocoder (reuse Colab sales geocoder vs fresh City of Edmonton Open Data geocoder) |
| 3 | Matching engine: listing ↔ building, ~50m threshold, slug-address cross-check, manual review queue, permanent match table | pending |
| 4 | Rent table: per-building per-suite-type asking rents w/ confidence flags + submarket/vintage aggregates for unlisted buildings | pending |
| 5 | Signals: below-market flag (subject vs comp median), listing activity (duration, count, rent cuts), refi join from Sales | pending |
| 6 | Proforma engine (format TBD with Neil; standard PGI→NOI→value expected) | pending |

### Step 1 details (rentfaster_ingest.py)

- `ingest_snapshot(files, snapshot_date, data_dir)`: merges multiple payload files,
  dedupes on listing_id, appends to `snapshots` (idempotent per snapshot_date —
  re-runs replace), rebuilds `listings_master` with first_seen/last_seen/active
- `rent_changes(data_dir)`: rent cuts on same listing_id between snapshots
- Storage: parquet with CSV fallback (pyarrow optional); CSV mirror of master
  always written for Excel
- Parsing handled: "studio"→0 beds, "+den" flag, junk prices (<$100 → null),
  address from slug (city + id stripped), promo flags
- Coverage QC (updated 2026-11-04): per-draw completeness = sum(units) >= `total`
  (`total` counts suite types). Incomplete draws warn unless their bbox
  (`search.area`) is fully inside the union of complete draws (`uncovered_area_pct`
  in ingest_log). Also warns on property-type filter drift (`search.type` !=
  Apartment+Townhouse). Suite-type coverage vs the site's Results counter is still
  reported when `site_suite_types` is passed.

### Matching design (step 3, agreed)

- Match is a ONE-TIME event per listing_id, stored permanently
  (rentfaster_id ↔ building_id table). Not re-matched monthly.
- Primary: nearest inventory building within ~50m of listing lat/long
- Secondary: slug-parsed address string vs Inventory `Address (Normalized)`
- Ambiguity (two buildings in threshold, or slug disagrees with nearest pin)
  → manual review queue CSV
- Inventory geocoded fresh (step 2); do NOT inherit Sales sheet coordinates
  (loose Colab geocode, adjacent-property overlap acknowledged)

### Honest metric framing (agreed)

- Vacancy/absorption NOT observable (listing ≠ unit count). Frame as
  "listing activity": duration (first_seen→disappearance), listing count per
  building over time, rent changes. Rent cuts on lingering listings are the
  best softness signal.
- Mortgage maturity = registration + 5yr ESTIMATE, flagged as such.
- All inferred rents carry confidence flags through to the proforma.

### Promotion/incentive tracking (added 2026-07-30)

Neil's domain input: landlords commonly pull an incentive right before
changing rent (either direction) — incentive presence/removal is a leading
signal, not just coincident with a rent change, so it's tracked as its own
function (`promo_changes`) rather than folded into `rent_changes`.

- Every listing row carries `has_promo`, `n_promotions`, `promotions_raw`
  (comma-joined raw codes), plus named booleans for known codes
  (`promo_rent_special`, `promo_other`, `promo_move_in_gift`).
- `promo_changes(data_dir)`: same listing_id, `has_promo` flips between
  consecutive snapshots → flagged `added` or `dropped`.
- Bath range (`baths_lo`/`baths_hi`) is captured in the export even though the
  Inventory workbook has no baths field to join against — kept for QA/filtering
  now, can be dropped or matched later. General principle: capture as much
  per-listing field as map.json gives for free; downstream steps pick and
  choose what to keep.

### Poster identity / portfolio signal (added 2026-08-04)

`userId` is highly concentrated in every payload sampled so far (e.g. 99 distinct
posters across 500 listings, top poster with 70 listings) — these are property
management companies, not individual landlords, and that's leverage for both
matching (Step 3) and landlord-behavior signals (Step 5+).

- `user_listings_in_snapshot`: count of listings the same `user_id` has live in
  the current snapshot, computed per-snapshot so it's directly filterable/sortable
  in Excel without building a pivot table.
- Not yet built: cross-snapshot portfolio tracking, or using shared `user_id` to
  raise match confidence on ambiguous listings near a building the same poster
  is already confidently matched to. Deferred to Step 3.
- `city_totals.csv` also added: the payload's top-level `cities` field gives
  metro-wide listing counts per city, independent of this run's quadrant capture
  coverage — a second, cheap coverage cross-check plus a free city-level supply
  trend once multiple months accumulate.

## 6. Data store layout

```
rf_data/
  snapshots.parquet(.csv)       append-only, one row per listing per snapshot
  listings_master.parquet(.csv) current state + first_seen/last_seen/active
  ingest_log.csv                per-run coverage QC
  city_totals.csv               metro-wide listing counts per city per snapshot
                                 (from payload's top-level 'cities' field, independent
                                 of quadrant capture coverage)
  # future:
  inventory_geocoded.parquet    step 2 output
  match_table.parquet           step 3: rentfaster_id <-> building_id, permanent
  match_review_queue.csv        step 3: ambiguous cases for manual resolution
  rent_table.parquet            step 4
```

## 7. Conventions for future sessions

- Neil's preferences: concise/direct, no em dashes, Python/Colab + Excel workflow.
  Excel-consumable outputs (CSV mirrors) for anything he reviews manually.
- Document every inference rule and estimate flag in this file's Decision Log.
- Preserve alternative approaches rather than deleting them (established pattern:
  Approach A/B in assessment work).
- Manual console capture only for Rentfaster. Never automate fetching.
- Ask before restructuring the data store; downstream steps depend on it.

## 8. Decision log

| Date | Decision |
|---|---|
| 2026-07-30 | Refresh cadence: monthly manual map.json capture |
| 2026-07-30 | Suite-rent inference rule (direct/inferred/range_only) per units field |
| 2026-07-30 | `f` field = display tier (tentative), not furnished |
| 2026-07-30 | Geocode Inventory fresh; don't inherit Sales coords |
| 2026-07-30 | Match once per listing_id, store permanently, review queue for ambiguity |
| 2026-07-30 | Frame vacancy proxies as "listing activity", not vacancy/absorption |
| 2026-07-30 | Refi screen = join from Sales sheet (already built there) |
| 2026-07-30 | Hybrid rent depth: map.json market-wide, detail JSON on demand for underwriting |
| 2026-07-30 | Repo bootstrapped: `src/rentfaster_ingest.py` + `notebooks/rentfaster_ingest.ipynb` for Colab |
| 2026-07-30 | Added baths_lo/baths_hi, promotion fields + codes, `promo_changes()` signal (incentive add/drop is a leading indicator, tracked separately from rent_changes) |
| 2026-07-30 | Confirmed via sample payload: `promotions`/`active_and_upcoming_promotions` always identical; `f==2` is the only tier with a `mapRole`, supporting `f` = display tier |
| 2026-07-30 | Confirmed: units>=3 still gives true suite-mix range via beds/beds2, just not per-type rent mapping (unresolvable without detail-page JSON) |
| 2026-08-04 | Added user_listings_in_snapshot (portfolio-size signal from userId concentration) and city_totals.csv (metro-wide per-city counts from payload's 'cities' field) |
| 2026-08-04 | Decided: comparison/trend visualization stays a separate future tool, not baked into rentfaster_ingest.py -- ingest stays extraction/export only |
| 2026-08-04 | Refined suite-type inference to `direct`/`certain`/`inferred`/`blended`, driven by beds_lo==beds_hi rather than raw units count (see Section 4); `range_only` renamed `blended`. Validated against real payload, 12 listings reclassified from range_only to certain, no contradictions found |
| 2026-08-04 | Reviewed sample Inventory workbook (5,061 rows): confirmed Address (Normalized) is 99.5% complete vs 44% for raw Address (match on normalized field); confirmed City is 83.4% complete but Subdivision fills most gaps for Edmonton rows; found existing CoStar/FileMaker match uses a reusable multi-signal scoring pattern (units_exact/year_built_exact combinations) worth reusing for Step 3 |
| 2026-08-04 | Found directional-suffix mismatch risk for Step 3: ~84% of Inventory normalized addresses carry NW/NE/SW/SE, but only ~65% of Rentfaster listing intros do (same capture) -- exact-string address matching will produce false negatives; matching should strip/normalize direction before comparing, treating it as a confidence booster not a requirement |
| 2026-08-04 | Flagged Owner Company (Inventory) <-> userId (Rentfaster) cross-reference as a high-value future matching signal -- both sources show heavy portfolio concentration (e.g. Boardwalk Equities 68 buildings in Inventory; top Rentfaster userId had 70 concurrent listings). Owner Company names need normalization first (e.g. "Mainstreet Equity Corp" vs "Corp." vs "Inc" — same entity, 3 spellings, 109 buildings) |
| 2026-08-04 | Rent-table structure planned for Step 4 (not yet built): long/tidy fact table, one row per (Building ID, snapshot_date, suite_type), suite_type either a real bed count or "blended"; incentive fields (has_promo/promo_codes/n_listings_with_promo) live in the same table at the same grain, not a separate one, so incentive-before-rent-change timing stays queryable without a join. Two derived views planned on top: current 12-month wide sheet, and an annual average sheet carrying n_months_observed/n_unique_listings/dominant_rent_confidence so aggregates never lose their support/confidence. Averaging must dedupe by unique listing_id first, not by snapshot row, or a listing that sits unrented for months gets overweighted |
| 2026-08-10 | Corrected the documented listing cap: real per-response cap is 500, not the 800 implied by `search.max`. Confirmed across two independent captures (one via draw-tool custom area, total=2,251, returned exactly 500). Judge draw-tool/quadrant sizing against `total` vs 500, not 800 |
| 2026-08-10 | Found `total`/`total2` can diverge (previously always identical); `total2` matches the real `listings` array length when they differ, `total` doesn't. Also observed map filter (property type checkboxes) drifting between draws within one session -- re-check filter before every draw, not just once per session. `ingest_snapshot`'s coverage calc still only reads `total`, not yet updated to prefer `total2` |
| 2026-08-10 | Started first real monthly pull (in progress, not yet ingested): draw-tool quadrant captures for Edmonton, snapshot_date 2026-08-10. First quadrant (NW Edmonton) captured but flagged for re-draw -- filter was Apartment+Fourplex only, missing Townhouse/Triplex from the documented convention. Paused mid-pull to start a fresh session; next session should confirm filter is Apartment+Townhouse+Triplex+Fourplex (no condo) before continuing, then resume drawing remaining quadrants |
| 2026-11-04 | Property-type filter is now Apartment + Townhouse only. Triplex and Fourplex dropped from the capture convention (supersedes the 2026-07-30 filter and the 2026-08-10 "confirm Triplex/Fourplex" note) |
| 2026-11-04 | Nov capture QA (47 + 20 draws, 1,307 unique listings, all Apartment/Townhouse). Three downtown draws reported `total2` 988/1,168/1,183 against 439/500/500 returned. 20 smaller redraws over the same core were all complete (n == `total2`) and added 0 new listings; every listing from the three oversized draws sits inside a complete draw, so no gap. CORRECTION (same day, after reviewing the Colab ingest): `total` counts SUITE TYPES, not properties. Sum of each listing's `units` equals `total` exactly on every complete draw (capture 28: 439 properties, 988 suite types, total 988 = complete; captures 29/30 summed to 1,107/1,104 vs 1,168/1,183 = truncated at the 500-row cap). `total2` is the property-row count on small draws but mirrors the suite-type count on bigger ones, so it is not a reliable completeness test alone. Rule: a draw is complete when sum(units, default 1) >= `total`; an incomplete draw is fine if its `search.area` box is fully inside the union of complete draws (true here, 0% uncovered) |
| 2026-11-04 | Ingested Nov snapshot (2 capture files, 67 draws, 9,525 raw rows -> 1,307 unique listings, 0% uncovered area). Rewrote coverage calc in `rentfaster_ingest.py` per the rule above; ingest dedupes on listing_id itself (keep first), no pre-dedupe needed; ingest_log now idempotent per snapshot_date |
| 2026-11-04 | Oct (2026-10-02) -> Nov (2026-11-04) comparison, from the user's listings_master_3.csv (Aug/Sep/Oct history) + Nov ingest. Supply 1,257 -> 1,307 (956 carried, 301 gone, 351 arrived). Clean cohort (direct/certain both months, same beds_lo, n=400): 64% unchanged, 29% cut, 7% raised, mean -1.3%, median cut -4.9% / raise +5.7%. Cuts by beds: 1BR 19%, 2BR 30%, 3BR 35%. Median asking 1BR $1,193->$1,175, 2BR $1,595->$1,544, 3BR flat $1,950. Rent-special share of listings 20.7% -> 15.1% (88 dropped vs 32 added on carried listings), any-promo share flat 23.4% -> 24.2%, other_promotion flat. CORRECTED same day with full history: the Oct 20.7% was a one-month spike (Aug 14.7%, Sep 15.9%, Oct 20.7%, Nov 15.1%; 62 specials added Sep->Oct, 88 dropped Oct->Nov), so Nov is a reversion to baseline, not structural shedding. Rent cuts are persistent every month (clean cohort: Aug->Sep 126 cut/45 up -1.35%; Sep->Oct 114/39 -0.78%; Oct->Nov 115/29 -1.33%), so cuts are a trend, not new in Nov. Arrived listings ask ~6% less than ones that left (1BR $1,175 vs $1,250; 2BR $1,550 vs $1,650). Soft spots: Heritage Valley, Orchards, Strathcona, West Jasper Place; Downtown/Oliver holding (n=8-18 each, indicative only). Poster 25428 (69 listings) cut 8 of 10, avg -8.2%: single accounts can drive community averages. Caveats: Oct has no coverage QC; asking rents only |
| 2026-11-04 | Evidence on Open Question 7: 73 listing_ids seen Aug/Sep, absent Oct, present again Nov, so IDs persist across dormancy at least sometimes (cannot rule out occasional reissue). Supply reconstruction from first/last_seen overcounts such returners across the gap; `supply_series(..., latest_snapshot=)` appends the newest snapshot exactly instead |
| 2026-11-04 | Added `src/snapshot_compare.py` (separate from ingest per 2026-08-04 decision): `compare()` (clean-cohort rent changes, promo flips, composition, CSVs) and `trend_chart()`. listings_master only keeps each listing's latest row, so rent/promo history before Oct is not recoverable from it; a real multi-month rent/promo series needs the full `snapshots.csv` from the Colab store (not yet in this repo). The Colab ingest also has extra columns (gap_flag, current_streak, n_rent_cuts, lingering_cut, persistence_weight) not in this repo's script; reconcile when it is shared |
| 2026-11-04 | Reconciled repo `src/rentfaster_ingest.py` with the user's Colab version (adds EXCLUDED_TYPES Fourplex, suite-type coverage, persistence columns gap_flag/current_streak/n_rent_cuts/lingering_cut/persistence_weight) plus the new draw-completeness QC, filter-drift warning and idempotent ingest_log. Fourplex purge: Colab decision dated 2026-10-02 (27 Aug rows removed); Triplex is NOT excluded at ingest but not captured, so the ingest warns if one appears. Real history loaded from the user's snapshots.parquet (Aug 11 1,295 / Sep 10 1,256 / Oct 2 1,257 properties) + Nov 4 1,307 (2,777 suite types). NOTE: this CLAUDE.md is missing Sep/Oct decisions the Colab script cites (persistence weighting, 2026-10-02 Fourplex drop); ask Neil for the latest copy |
| 2026-11-04 | Persistent-ID panel (688 listings present in all four snapshots Aug 11 / Sep 10 / Oct 2 / Nov 4, ~53% of each month's supply; clean rent sub-panel n=171 single-suite-type, same beds all four months): mean asking -3.3% Aug->Nov (1BR -0.4%, 2BR -1.8%, 3BR -6.7%); steps -1.3% / -0.06% / -1.2%; 76 net lower, 64 unchanged, 31 higher. Selection caveat: staying listed is itself a signal (these did not rent), so this reads as softness in stale inventory, not the market-wide asking-rent change. Market-wide medians (1BR $1,150->$1,175, 2BR $1,600->$1,544, 3BR $1,980->$1,950) are the better whole-market read |
| 2026-11-04 | `rent_special` is a flag only; map.json never carries the terms. Added title-parsed `special_type` (months_free / cash_off / percent_off / free_perk / deposit / unspecified_promo / none), `months_free`, `months_free_upto`, `promo_dollars`, `promo_components` (`parse_promo_terms`, auto-migrates the store on next ingest). Only 32 of 198 Nov rent_special listings have readable terms in the title (22 months_free, 3 cash_off, 4 free_perk, 2 unspecified, 1 percent_off ...); 166 have none. Title text alone is not proof an offer is live. 100 of the 198 have carried the flag in all four snapshots (standing feature), 53 only in Nov. Face rent in map.json is NOT net of the promo, so a "1 month free" listing's effective rent is ~8% lower than shown. `other_promotion` is mostly an opaque standing flag (bare property-name titles; only 12 of 130 have terms); `move_in_gift` is 5 listings |
| 2026-11-04 | CORRECTION to the "rent specials shedding" read: the Oct rent_special spike (14.7% / 15.9% / 20.7% / 15.1%) was ONE poster's campaign. Poster 651 (largest account, 77-97 listings) had 0 rent specials in Aug, Sep, Nov and 76 of 77 in Oct (56 of the 88 Oct->Nov drops, 52 of the 62 Sep->Oct adds). Excluding it the share is flat: 15.9 / 17.1 / 15.6 / 16.2%. 651 also holds 76 of 130 `other_promotion` flags, which it carries all four months. Only 9 of 88 dropped rent_special listings changed their title, so landlords rarely edit titles when an offer ends. General lesson: check poster concentration before reading any promo or rent move as a market signal |
| 2026-11-04 | Added `campaign_posters()` (posters whose promo-code share swings >= 50 pts between consecutive snapshots with >= 15 listings live) and a poster-adjusted view: `snapshot_stats(..., exclude_posters=)`, `compare()` now returns `promo_share_ex_campaign` and `campaign_posters`, and the trend chart's incentive panel draws rent special excluding campaign posters as a dashed line. Rents are NOT poster-adjusted yet; only promo shares are |
| 2026-11-04 | Detail-page capture documented and ingested. Neil's userscript (not in this repo or any of his other GitHub repos searched; likely lives only in Tampermonkey) exports `rf_detail_*.json` = {kind: rentfaster_detail, captures[{ts, url, listing_id, source: userscript:ld+json, promotions{raw, promos[{type, headline, body, fields}], html}, data: schema.org ItemPage -> mainEntity ApartmentComplex}]}. mainEntity carries `containsPlace[]` (one entry per suite group: beds, baths, sqft, rent in potentialAction.price, availability, utilities included; description "Multiple units matching" = grouped identical units), `priceRange`, geo, address, amenityFeature[], petsAllowed, parentOrganization (landlord name). New `src/rentfaster_detail_ingest.py` writes `detail_listings` / `detail_suites` / `detail_promos` (parquet + CSV) keyed on (listing_id, captured_at), idempotent, repeat visits kept. First file: 82 pages (15 Aug / 9 Sep / 56 Oct / 2 Nov), 246 suite rows (219 with sqft, 135 with utilities), 27 promo entries (20 Rent Special, 7 Promo Available), 72 of 82 in the snapshot store. Promo terms ARE here (19 months_free, 2 cash_off, 4 deposit); valid-from dates are often old (6 of 27 older than a year, 2 expired at capture), so a flag does not mean a current offer. Check vs map.json (`compare_with_map`, nearest snapshot, median 10 days apart): detail min/max rent matches map price_lo/hi within $1 on ~78% (mismatches mostly small price moves in the days between); map bed range disagreed with detail on a few listings (e.g. 578904 map 1-2 vs detail 1-4, 647063 map 2-3 vs detail 3-3), so the map tier is not always right. This is a hand-picked sample, not a market sample |
| 2026-12-02 | Dec capture QA (51 draws, all complete by sum(units) >= total, 1,282 properties / 2,702 suite types, Apartment+Townhouse only, none near the 500 cap). Gap test vs Nov: of 311 Nov listings absent from Dec, 3 sat outside every Dec draw box; Neil checked them by hand: 738905 and 784126 were genuinely delisted, 303664 (10515 70 Ave NW, 53.5064, -113.5018) was still live = ONE real miss (~0.1% of listings). Cause is a hairline seam between two draw boxes (one starts at lon -113.5017, the other ends at lat 53.5061), not a coverage hole. Lesson: the area check only covers truncated draws and cannot see seams; a cheap cross-check is Nov-listings-absent-from-Dec that fall outside all Dec boxes, then verify by hand. Next pull: overlap boxes a little around 53.506, -113.502 |
| 2026-12-02 | Ingested Dec snapshot (1 file, 51 draws, 4,686 rows -> 1,282 properties, 2,702 suite types, 0 incomplete draws). Listing 303664 (the one seam miss) is NOT in the store as a Dec row, not backfilled, so Dec churn reads 311 dropped / 996 carried where truth is ~310 / 997. Nov->Dec: supply 1,307 -> 1,282 (996 carried, 311 gone, 286 arrived), churn 23.8%. Clean cohort n=470: 64% unchanged, 30% cut (141), 6% raised (30), mean -1.4%, the fifth straight month of net cuts. Medians: 1BR $1,175 -> $1,147, 2BR $1,544 -> $1,555, 3BR $1,950 -> $1,900. Incentives UP: any promo 24.2 -> 27.4%, rent special 15.1 -> 17.6%, other 9.9 -> 11.3%; excluding campaign posters (only 651 flagged) 19.6 -> 22.6%, 16.2 -> 18.7%, 4.4 -> 5.5%, the highest of the series. The rise is broad, not one account: 36 rent specials added vs 23 dropped across many posters (top poster only 5 adds). Poster 651 back to 0 rent specials in Dec (79 listings, 79 other_promotion); 24 of Dec's 286 arrivals are 651's, all carrying its standing other_promotion flag, so 'arrivals carry promos' (21.7% vs 16.4% carried) is partly 651. 5-snapshot persistent panel (591 listings in all five, clean sub-panel n=131): mean asking -3.9% Aug->Dec (index 96.1), 1BR -0.1%, 2BR -3.0%, 3BR -7.4%; selection caveat as before. Soft spots Dec: Garneau, Orchards, Strathcona, Downtown; Leduc and Spruce Grove cut more than Edmonton (n small) |

## 9. Open questions

1. Step 2 geocoder: reuse existing Colab sales geocoder or build fresh against
   City of Edmonton Open Data? (Fresh recommended for Edmonton civic formats.)
2. Metro addresses outside Edmonton proper in Inventory: handle now or defer?
3. Proforma template: Neil to provide format when step 6 starts.
4. `f` field interpretation: confirm against more payloads.
5. Detail-page JSON schema: DOCUMENTED 2026-11-04 (see Decision Log and `rentfaster_detail_ingest.py` docstring); still open: capture detail for the listings being underwritten, and decide a capture routine (currently only pages Neil happens to open).
6. Suite mix gaps (~3,100 buildings): manual fill prioritization TBD.
7. Listing ID stability on dormancy/reactivation (partial evidence 2026-11-04: 73 IDs returned after a month's gap, see Decision Log): unknown whether a listing_id
   persists when a unit goes quiet and is re-listed later, or whether Rentfaster
   issues a new id for what's physically the same unit. Can't be tested from a
   single snapshot -- needs 2-3+ months of real captures to observe empirically
   (watch for a listing_id disappearing followed by a new id appearing at the
   same lat/long + address_slug + similar userId). Matters directly for Step 3:
   if ids get reissued, the "match once per listing_id, permanent" design needs
   a secondary key (address_slug + lat/long fingerprint) to survive it, and the
   annual rent rollup's n_unique_listings would overcount without a fix. Keeping
   full raw snapshot history (already the plan) is what makes this answerable
   later without having to re-capture anything.
8. apartments.com (and similar non-map-first sites) explored 2026-08-04 as a
   possible second bulk source: no single map.json-equivalent found via
   Fetch/XHR. Likely lives in paginated search results, inline page JSON
   (__NEXT_DATA__ / __INITIAL_STATE__-style embeds), or a GraphQL endpoint
   instead of one bulk payload -- would need per-page-source inspection, not
   just Network > Fetch/XHR, to confirm. Not yet pursued further; also carries
   a heavier ToS/anti-scraping risk profile than Rentfaster, worth checking
   before investing time even for manual capture.

## 10. Repo structure

```
RF-Scraping-Project/
  CLAUDE.md                  <- this file
  README.md
  src/
    rentfaster_ingest.py     <- exists (step 1)
    rentfaster_detail_ingest.py <- exists: listing-detail (rf_detail_*.json) -> detail_listings/suites/promos
    snapshot_compare.py      <- exists: month-over-month compare() + trend_chart(); reads ingest output only
    geocode_inventory.py     <- step 2
    match_engine.py          <- step 3
    rent_table.py            <- step 4
    signals.py               <- step 5
  data/
    raw/                     <- monthly map.json captures (gitignored)
    rf_data/                 <- pipeline outputs (gitignored, logs kept via .gitkeep)
    inventory/               <- inventory xlsx (gitignored, sensitive)
  notebooks/
    rentfaster_ingest.ipynb  <- Colab notebook wrapping step 1
  .gitignore                 <- data files, credentials
```

Note: inventory xlsx contains owner names/contact-adjacent data. Keep the repo
private and gitignore raw data files.
