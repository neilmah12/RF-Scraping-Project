# Rentfaster Market Intelligence + Proforma Engine

Project reference file. Written 2026-07-30. Updated 2026-08-18.

**New session? Read `property-merge-pipeline/docs/HANDOFF.md` first.**

## 0. Branch and handoff map (added 2026-11-12, read this before branching)

Branch sprawl lost work once: by Nov 2026 four parallel branches held different
parts of this project and none contained the others. They were merged on
2026-11-12. Rules from now on:

**Canonical branches (start every session by checking you are on one of these)**

| Repo | Canonical branch | Notes |
|---|---|---|
| `RF-Scraping-Project` (this repo) | `main` | Created 2026-11-24 from the `claude/sleepy-goldberg-qhpc6n` tip (4f68731) plus the survey engine spec, on Neil's approval. Each session works on its own branch and merges back into `main`; do not start a parallel line. `sleepy-goldberg` is retired. GitHub's default branch was `claude/colab-code-file-4xma4o` (stale, Aug 11), which is why new sessions started from old code; Neil to switch the default to `main`. |
| `property-merge-pipeline` (companion) | `claude/dazzling-tesla-pvwugn` | Contains all 11 other branches (verified by ancestor check 2026-11-12). `main` was STALE (2026-07-22) until it was fast-forwarded to `dazzling-tesla` (tip `0074a94`) on 2026-11-12 at Neil's request, so `main` and `dazzling-tesla` now match. Old `main` tip was `37dc2b5` if a rollback is ever needed. |

**Retired lines (kept for history, do not build on them)**
`claude/serene-einstein-xeo6jo` (Nov 4 ingest/compare/detail work),
`claude/monthly-rental-capture-sections-16ogpi` (Aug-Oct captures, console helper,
check_capture), `claude/edmonton-inventory-rental-align-mludm8` (detail schema,
userscript, availability, Step 3 planning), `claude/colab-code-file-4xma4o`, and `claude/sleepy-goldberg-qhpc6n` (retired 2026-11-24, now inside `main`).
All four tips are ancestors of the canonical branch. Local backup tags were
created on 2026-11-12 (`backup/*`) but could not be pushed from the cloud container.

**What lives OUTSIDE git (ask Neil for the latest copy, do not assume it matches the repo)**
- Raw captures: `rf_captures_*.json` bundles, the Aug `CONSOLIDATED_20260811.json`, and
  `rf_detail_*.json` detail files. Gitignored by design.
- The authoritative `data/rf_data` store (`snapshots`, `listings_master`, detail
  tables). Lives on Neil's machine/Colab. A cloud session rebuilds it from raw
  files only (see 2026-11-12 Decision Log row for the exact rebuild).
- The Colab notebook/ingest and the live Tampermonkey userscript (repo copies may be older).
- The Inventory workbook (`inventory_merge_*.xlsx`) and `inventory_merge_v4` runs.
- Published artifacts such as `coverage_map.html`.
- Any hosted map/database (Cloudflare or otherwise): NOT documented anywhere in
  either repo as of 2026-11-12. Neil to describe it (what it is, where it is
  deployed, how edits are saved/versioned) so it can be recorded here.

**Capture bundle formats the ingest accepts:** raw map.json; `{"captures":[...]}`
(console helper / `rf_captures_*.json`); consolidated bundle with
`snapshot_date`/`source_files`/`n_captures`/`captures`. Detail files:
`{"kind":"rentfaster_detail","captures":[...]}` via `rentfaster_detail_ingest.py`.
Snapshot date convention: date the bundle was captured (filename timestamp);
two bundles on the same day (Nov 4) are ingested together as one snapshot.

**Cross-repo:** listing-to-building matching, the durable-key design and the
Edmonton assessment work now live in the companion repo
`property-merge-pipeline` — see its `CLAUDE.md` and
`docs/PLANNING_2026-08-18.md`. Read those before starting anything in Step 3
below; that planning record supersedes Step 3's original design. This document is the persistent context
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

File pattern: `inventory_merge_*.xlsx`. Sheets: Inventory (4,746 rows x 78 cols; the 5,252 figure recorded earlier was stale),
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

**Access policy (rewritten 2026-11-24, Neil; replaces the original blanket "no
automated scraping" rule, which was a deliberately cautious early default).**
Rentfaster runs Cloudflare bot detection on every page. Access is tiered:

| Tier | What | Status |
|---|---|---|
| 1 Passive | Console helper / userscript keep what the browser already loaded while Neil browses. Since v2.0 this includes the listing's hero image; when the page's copy cannot be read back (no CORS header) the userscript requests that ONE image once via Tampermonkey, from `rf-images-prod-bcdn.rentfaster.ca` only (`@connect` scope), deduped forever on its URL | Allowed (image request approved by Neil 2026-11-24) |
| 2 Paced queue | Userscript queue mode in Neil's own logged-in browser: one tab, 30-90s random gaps, daily cap, stops (never bypasses) on any challenge, 403/429 or unexpected page | Allowed (v1.5+, in use since 2026-11-23) |
| 3 In-page fetch | Calling `/api/map.json` from Neil's logged-in tab over a grid of map areas, replacing manual panning; or a faster/larger detail queue | **Not pursued.** The network risk session (`docs/BRIEF_network_risk_session.md`, run 2026-11-24) found no viable automated method (Neil). Revisit only with new evidence |
| 4 Server-side | Any request from a server, cloud container, headless browser or plain HTTP client; parallel requests; anything that solves, hides from or retries through a challenge | Not allowed |

Every request must come from Neil's own browser session. A cloud session (including
Claude Code on the web) must never contact rentfaster.ca itself. The monthly map pull stays manual as described below.

Monthly map pull (tier 1): Neil filters the map (Apartment + Townhouse only;
Triplex, Fourplex, and condo units excluded — Triplex dropped 2026-08-11,
Fourplex dropped 2026-09-10, neither considered core to the multifamily
inventory), opens DevTools Network tab (or uses the console
capture helper below), and saves map.json responses. Pipeline ingests whatever
files he saves. Until tier 3 is approved, every map capture originates from
Neil panning/zooming/drawing on the map himself.

### Listing-detail schema (DOCUMENTED 2026-08-18 — closes open question 5)

Rentfaster detail pages are **server-rendered with schema.org JSON-LD**, not a
JSON API. The payload never crosses fetch/XHR — it arrives inside the HTML:

    <script type="application/ld+json">
      {"@type":"ItemPage","mainEntity":{"@type":["LocalBusiness","ApartmentComplex"], ...}}

`mainEntity` carries:

| Field | Notes |
|---|---|
| `name` | building name, or the street address when the building is unnamed |
| `slogan` | often the building name, sometimes a promo line |
| `parentOrganization` | the property **MANAGER**, not necessarily the owner. Boardwalk and Mainstreet manage what they own; Zen Residential manages a building owned by an individual. Has `telephone`, `url` |
| `address` | `streetAddress`, `addressLocality`, `addressRegion`, **`postalCode`** |
| `geo` | latitude, longitude |
| `amenityFeature[]` | 13–18 structured amenities per listing |
| **`containsPlace[]`** | **one entry per advertised suite type** |
| | `numberOfBedrooms`, `numberOfFullBathrooms`, `numberOfPartialBathrooms` |
| | `potentialAction.price` — **rent for that suite type** |
| | `floorSize.value` — **SQUARE FEET** |
| | `additionalProperty` — Availability Date, Utilities Included |
| `priceRange`, `telephone`, `image`, `petsAllowed`, `description` | |

What this closes:

- **`blended` and `inferred` rent confidence.** map.json gives a range with no
  way to map price to bed count. `containsPlace` states it outright.
- **Square footage**, the largest gap in the proforma inputs (FileMaker suite
  sizes 8–19%, CoStar `Average Unit SF` 28% and dropped). Present on 4 of 5
  suites in the first sample, tied to a bed count and a rent.
- **Utilities Included**, which decides whether a quoted rent is net or gross.
- **Property manager**, corroborating Inventory's Owner Company on 3 of 4.

Caveats, from the first 4 captures:

- `containsPlace` is what is **currently advertised**, not the building's suite
  mix. One listing showed a single 1-bed while its own description mentioned
  bachelor, 1 and 2 bedroom options. It is a rent observation, not a rent roll.
- Rents move between captures. Two of four disagreed with the 2026-08-11 map
  capture taken 7 days earlier ($1,339 → $1,309; $1,099–1,250 → $999). Detail
  captures need their own capture date rather than being folded into the map
  snapshot.
**Field population, measured 2026-08-19 on 21 listings / 103 suite types:**

| Level | Field | Populated |
|---|---|---|
| listing | name, slogan, address, postalCode, geo, priceRange, telephone, petsAllowed, description, image, amenityFeature, containsPlace | **100%** |
| listing | parentOrganization | 90% |
| suite | bedrooms, bathrooms, rent | **100%** |
| suite | **floorSize (square feet)** | **98%** |
| suite | Utilities Included | 75% |
| suite | Availability Date | 100% (8/8 on the survey capture) |

Amenities run 3–30 per listing (median 18). Suites per listing run 1–17.

**Availability is a directional vacancy read, and the two values say
opposite things.** `Availability Date` arrives per suite type as display text:
"Immediate", "Sep 01, 2026", or in map.json the yearless "Sep 01".
`parse_rf_detail.py` keeps the raw string and adds `available_date` (ISO) and
`available_immediate`, then rolls them up per listing into `vacancy_signal`:

| Value | Means | Does NOT mean |
|---|---|---|
| `current` | at least one advertised suite type is available now | any particular amount of vacancy |
| `none_current` | every advertised suite type is future-dated | the building is full |
| `unknown` | nothing parseable | anything |

The asymmetry is the point. "Immediate" proves vacancy exists but the count is
suite TYPES, not units -- one row can be a single empty suite or twelve, so
read `suite_types_immediate` as a floor of one. A listing whose suites are all
future-dated is the more informative case: nothing is available today, which
is a real no-vacancy observation for the suite types being advertised.

Three limits that must travel with it. `containsPlace` is what is currently
advertised, so `none_current` is silent about suite types the building chose
not to list. A building with no listing at all is absent from the file
entirely and must never be read as full. And in map.json availability sits at
LISTING grain, not suite grain, so the all-future-dated inference needs a
detail capture -- the monthly map pull cannot produce it.

The rule lives in `src/availability.py`, duplicated byte-for-byte as
`tools/availability.py` in the companion repo. Neither repo can import from
the other, and a disagreement would mean the same building reading differently
depending on which file you opened. Both carry the same case table and a
self-check (`python3 src/availability.py`). Change one, change both.

Yearless map.json dates resolve against the capture date, but a month-day up
to 60 days past stays in the current year rather than rolling forward. A
listing captured Aug 13 advertising "Aug 01" is a suite empty for two weeks
that has not rented -- the strongest softness signal there is -- and the naive
rule would push it to 2027 and read it as no vacancy.

Unrecognised availability text is reported by the parser rather than left
blank, so a new phrasing surfaces instead of reading as missing data.

**Half the amenity vocabulary is noise.** Pooled over 30 listings, 12 entries
are *area* features rather than building features and are near-universal —
Bus, Playground/Park and Shopping Center are all 30/30, Bike Paths 28/30. They
carry no discriminating signal. Fridge and Oven/Stove at 26/30 are the same
story. **25 of 50 distinct amenities actually vary** and are worth keeping:
Dishwasher 20/30, Elevator 17, Balcony 16, Fitness Area 11, Air Conditioning 9,
Laundry In-Suite 9 versus Shared 10, and the flooring set — Carpeted 7,
Laminate 6, Hardwood 4, Luxury Vinyl Plank 3, Tile 3.

**Facts versus claims.** The prose cannot be trusted as evidence. "Fully
renovated boutique suites" states neither when nor to what degree, and the
worst stock still advertises itself as highly amenitized. Only checkable facts
carry weight: rent, square feet, beds, baths, utilities included, and the
binary amenity entries — flooring type especially, since it is the closest
thing to an observable proxy for suite condition. Treat `description` and
`slogan` as leads to verify, never as attributes.

**Incentives can be baked into the listing photo.** Confirmed 2026-08-25:
Beau Mills advertised "0.5 months free rent" in the listing *image*, with
nothing in the promo box (`promotions: null`) and nothing in the description.
No text or DOM extraction can reach that. The image URLs are captured, so OCR
remains possible later, but for now an image-only incentive is invisible to
the pipeline and only a human sees it. Record those in the survey catalogue
with `incentive_source = listing image`.

Two consequences:

- **Square footage is solved for any building with a listing.** 98% here
  against FileMaker's 8–19% and CoStar's dropped 28%, and it is per suite type
  tied to a bed count and a rent, so **rent per square foot is computable for
  the first time**. On that sample: bachelor $2.74, 1-bed $2.64, 2-bed $2.19,
  3-bed $1.96 — the expected gradient, which is itself a sanity check.
- **The rent-confidence tiers collapse.** Of the 21, map.json had rated 12
  `blended` and 5 `inferred`. Every one now has explicit per-suite rent, so
  all become equivalent to `direct`.

All 21 address-matched an Inventory building. Manager matched Owner Company on
11 of 15 comparable.

**Incentives in free text — the structured flag is incomplete.** `promotions`
in map.json is a tag list: it says *that* an incentive exists, never its terms,
and it misses incentives typed into the ad copy rather than the promotions box.
On the 21-listing sample, **2 advertise an incentive in the text that map.json
does not flag** ("Get up to 2 months free", "1 MONTH FREE RENT PLUS FREE
INTERNET & CABLE"), while 7 carry the flag with no matching text. The two
signals are **complementary, not redundant** — use both, trust neither alone.

Terms matter for underwriting: two months free is roughly a 16% effective
discount, $500 off is nearer 3%. `parse_rf_detail.py` writes the **full
description verbatim** plus heuristic `incentive_detected` / `incentive_kinds`
/ `incentive_snippet` columns, so the rules can be improved and re-run later
without recapturing anything.

**Parking lives in the text too, and rates exist nowhere else.** The structured
payload is nearly silent on parking — 1 of 21 listings carried a parking
amenity tag ("Guest Parking") while **14 of 21 described parking in the ad
copy**. Rates appear only there: 3 of 21 quoted one, spanning **$10/mth for an
outdoor stall to $195/mth underground**.

Inventory already holds `Parking Type` (43%) and `Parking Spaces` (49%), so
type extracted from the text is a **cross-check**, not a replacement —
Inventory's is more reliable where present. But Inventory has **no rate field
at any fill rate**, which makes the listing text the only source for it. On a
100-stall building that $10-to-$195 spread is roughly $220k of annual revenue,
so it is materially load-bearing for a proforma rather than a nice-to-have.

`parse_rf_detail.py` writes `parking_types`, `parking_rate_monthly` and
`parking_rate_text`. Two extraction traps found and fixed on this sample, both
worth knowing if the rules are ever revised: matching on the bare word "park"
reads "nearby parks and trails" as surface parking, and taking the smallest
dollar amount in a segment reported a $35 pet fee as the parking rate for a
building charging $195. Amounts are now chosen by proximity to a parking word,
and the raw snippet is always kept so a human can check.

### Listing-detail capture (two versions, added 2026-08-18)

**`tools/rf_detail_capture.user.js`** — Tampermonkey/Violentmonkey userscript,
the one to use for volume. Runs itself on every listing page opened, so
clicking links out of the match review workbook just works. Dedupes on
listing id, shows a badge with the running count, click to download. Needed
because opening a listing is a navigation and page memory dies each time, so
the console version would have to be re-pasted on all ~800 review rows.

**`tools/rf_detail_capture.js`** — console version, discovery mode. Still
useful for a one-off, and for re-running discovery if the page structure
changes. It is what documented the schema above: it scans inline JSON as well
as fetch/XHR, which is why it found the payload at all.

Neither fetches anything. Every page is one Neil opened himself; both only read
a document the browser already parsed.

#### Console version, discovery notes

Companion to the map hook, for browsing individual listing pages. Same rule:
it never fetches anything itself, it only keeps what the browser already
loaded while Neil clicks through listings manually.

Runs in **discovery mode** because the detail schema is still undocumented
(open question 5). Rather than matching a known shape it keeps anything
plausibly listing-related and reports the structure back via `rfdInspect(n)`,
which prints keys and types rather than values. Once a real capture exists the
schema goes in Section 4 and the filter can be narrowed.

Two things it does that the map hook does not, both necessary here:

- **Scans inline JSON in the loaded document**, not just fetch/XHR. If the
  detail page is server-rendered the payload never crosses the network hooks —
  it arrives inside the HTML. Reads the DOM the browser already parsed; issues
  no request.
- **Persists captures to localStorage**, because clicking between listings is a
  navigation and a full page load wipes in-memory state. The map hook lives on
  one page and never had this problem.

`rfdStatus()` / `rfdInspect(n)` / `rfdDownload()` / `rfdClear()`. Verified in a
Node harness: inline and network payloads both captured, re-pasting swaps hooks
without double-wrapping (native fetch called once per request), captures
survive across page loads, listing id parsed from the URL slug.

The best time to run it is during match review — the listings being verified
are the ones worth having detail for, so the data comes as a byproduct of work
already being done.

### Console capture helper (tools/rf_console_capture.js, added 2026-08-11)

Removes the manual "open Network tab, find the map.json request, Save
Response As" step per capture — it does not remove or automate the panning
itself. Paste the script into the DevTools console once per session; it hooks
`fetch`/`XMLHttpRequest` on the page and recognizes a response as a capture by
its shape (`listings` array + `search` object), not by URL, so it works
regardless of which transport the map uses. Every matching response the
browser receives while Neil pans/zooms/draws gets stored in memory with a
timestamp, unless it contains zero listing ids not already captured this
session (a slow pan/zoom fires a new map.json on nearly every small viewport
shift, mostly re-fetching listings already seen — those are silently dropped
and tallied in a skip counter rather than bloating the download and QC output
with pure duplicates; a response with even one new id is still kept in full).
`rfStatus()` shows what's accumulated so far plus the skip count;
`rfDownload()` downloads everything kept from the session as one combined
file (`rf_captures_<timestamp>.json`, shape `{"captures": [payload, ...]}`);
`rfClear()` wipes memory (captures, seen-id set, skip counter) without
needing a page reload. Captures live only in page memory — reloading the tab
loses anything not yet downloaded.

`check_capture.py` understands both shapes: a single raw map.json payload
(the original per-draw file) or a combined `{"captures": [...]}` file, QC'ing
each sub-capture individually and reporting cross-capture overlap same as it
already does across separate files. No dedup happens in the browser — the
existing id-based dedup in `ingest_snapshot` (and the overlap reporting in
`check_capture.py`) already handles it, same as overlapping hand-drawn
sections always have.

### map.json schema (documented 2026-07-30)

Per listing: `id`/`ref_id` (stable listing ID), `userId`, `latitude`, `longitude`,
`city`, `city_id` (2=Edmonton, 43=St. Albert, 33=Sherwood Park, 34=Spruce Grove,
39=Leduc, 31=Fort Sask, 36=Beaumont, 35=Stony Plain), `community`, `type`, `intro` (display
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
- **Real per-response cap is 500 PROPERTY LISTINGS, not the 800 implied by
  `search.max`, and not denominated in the same unit as `total` (see below).**
  Confirmed 2026-08-10 across two independent captures: both returned exactly
  500 listings regardless of `total`/drawn area size, even though `search.max`
  reports `"800"` in the payload. Judge whether a drawn/zoomed area is small
  enough by checking the number of property rows returned against 500 (aim
  comfortably under, e.g. ~450, since 500-vs-500 at the boundary is ambiguous
  — can't tell if you got everything or got truncated right at the edge). Do
  NOT judge it by `total`, which is a suite-type count and runs roughly 2x the
  property count. Multiple zoomed-in quadrant/draw-tool captures per month are
  required to stay under the real cap.
- **`total` counts SUITE TYPES, not property listings. This is the single most
  important thing to know about the payload** (established 2026-08-14; it
  overturns roughly three weeks of wrong conclusions recorded below and above).
  `sum(units)` across the returned listings equals `total` exactly in 169 of
  173 captures in the 2026-08-11 pull -- and the 4 exceptions are precisely the
  captures that hit the 500-property cap, where the array (and so the sum) was
  cut short. Independently confirmed on a location-search capture: 457 property
  rows, `sum(units)` = 628, `total` = 628. The site's own "Results (N)" badge
  uses the same suite-type grain, which is why it reads far higher than the
  number of map pins.
  Practical rules:
    - one row in `listings` = one PROPERTY ad (one map pin), carrying a `units`
      count of how many distinct suite types it advertises
    - `total` = suite types in the current view
    - the 500 cap applies to PROPERTY rows returned, not to suite types
    - to test completeness: `sum(units) == total`. Never compare `len(listings)`
      against `total` -- that is a units mismatch (properties vs suite types)
      and it is what produced every bogus "SHORT" warning in this project.
    - to compare captured data against the site's Results counter, sum `units`
      (i.e. `n_suite_types` in the export), do NOT count rows.
- **`total2` is unreliable and should not be used for completeness.** It equals
  the property-row count on draw-tool captures (NW section: `total` 153 suite
  types, `total2` 80 properties, array 80) but simply repeats the suite-type
  `total` on plain zoom/pan captures (`total` 921, `total2` 921, 426 property
  rows covering exactly 921 suite types). Prior entries here theorized that
  `total` counted the drawn shape's bounding box while `total2` counted the
  polygon, citing a West Central capture whose returned listings stopped 3.8 km
  short of the bbox's west edge. That empty strip was real, but it was not the
  cause of the number gap: `sum(units)` for that same capture is 746, exactly
  matching its `total` of 746. The bbox-vs-polygon hypothesis is withdrawn.
- **The "sub-cap truncation pattern" recorded 2026-08-13 never existed.** Those
  captures (426 of a reported 921, 406 of 904, 374 of 836, all on
  `"e": "zoom_changed"` views) were complete: 426 property rows covering exactly
  921 suite types, 406 covering 904, 374 covering 836. They were flagged only
  because the QC script compared property rows against a suite-type total. The
  speculated mechanism (the map front end thinning results at certain zoom
  levels) is withdrawn -- there is no evidence for it. The only genuine
  truncation mode remains the 500-property hard cap, which affected 4 captures
  in the 2026-08-11 pull, all early wide zoomed-out views.
- **No top-level `cities` field on draw-tool captures.** Present on the earlier
  whole-city payloads (that's where `city_totals.csv` comes from), absent from
  the 2026-08-11 NW draw. Section-by-section captures therefore lose the free
  metro-wide coverage cross-check — take one unfiltered whole-city capture per
  month alongside the sections if that cross-check is wanted.
- Fields present in map.json but not yet used: `title` (listing headline, often
  carries the incentive in plain text e.g. "1 Month Free Rent" — a text-side
  cross-check on the `promotions` codes), `marker` (opaque hash), `thumb2`,
  `has_book_tour`, `request_tour_enabled`, `v`.
  (UPDATE 2026-11-04, kept from the serene-einstein branch: completeness is judged by
  sum(units) >= `total`, implemented in `coverage_report()` in `rentfaster_ingest.py`.)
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
| 1 | Ingest: map.json → snapshots + listings_master | **DONE** — `rentfaster_ingest.py`, 3 monthly snapshots ingested (Aug 11, Sep 10, Oct 2 2026) |
| 2 | Geocode Inventory addresses (one-time, ~5,226) | NEXT — decide geocoder (reuse Colab sales geocoder vs fresh City of Edmonton Open Data geocoder) |
| 3 | Matching engine: listing ↔ building, ~50m threshold, slug-address cross-check, manual review queue, permanent match table | pending |
| 4 | Rent table: per-building per-suite-type asking rents w/ confidence flags + submarket/vintage aggregates for unlisted buildings | pending |
| 5 | Signals: below-market flag (subject vs comp median), listing activity (duration, count, rent cuts), refi join from Sales | pending |
| 6 | Proforma engine (format TBD with Neil; standard PGI→NOI→value expected) | pending |

### Current status (2026-10-02)

- Capture + ingest pipeline is stable and running monthly: `rf_console_capture.js`
  -> `check_capture.py` -> `ingest_snapshot`. Three snapshots in the store
  (2026-08-11, 2026-09-10, 2026-10-02): 1,295 / 1,256 / 1,257 properties,
  1,791 distinct listing ids ever seen, 1,257 active.
- Fourplex is excluded at ingest (purged from the store); filter convention is
  Apartment + Townhouse only.
- `listings_master` carries PROVISIONAL persistence columns (informational
  only, no filtering or weighting until 6+ monthly snapshots exist; see
  decision log 2026-10-02).
- **The store is not in the repo.** `data/` is gitignored by design, so the
  snapshots/master files live wherever the ingest ran. Neil keeps the
  authoritative copy locally/Colab; any fresh environment (including cloud
  sessions) starts empty and needs `snapshots.parquet` copied in before
  ingesting a new month, or history and the month-over-month signals reset.
- Not started: Step 2 geocoding, Step 3 matching (no Inventory workbook in the
  repo or in cloud sessions yet), Steps 4-6.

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
- `EXCLUDED_TYPES` (currently Fourplex) dropped from new payloads and purged
  from existing snapshots on every ingest
- `listings_master` persistence columns (provisional, derived each ingest):
  `n_snapshots`, `snapshots_since_first_seen`, `current_streak`, `gap_flag`,
  `n_rent_cuts`, `lingering_cut`, `persistence_weight`
- [SUPERSEDED by the 2026-11-04 coverage rewrite above, which no longer prints the old floor metric] Known cosmetic issue: the printed `coverage=` figure is the old
  max-single-view floor metric and can read above 100%; ignore it, use
  `check_capture.py` and the site's Results counter instead

### Capture QC (check_capture.py, added 2026-08-11)

Run on every section file as it comes off the browser, before ingesting:
`python src/check_capture.py data/raw/<snapshot_date>/*.json`

Checks per file: listings vs the real 500 cap (flags at/near cap), array length
vs `min(total, total2)`, active `search.type` filter vs the
Apartment+Townhouse-only/no-condo/no-triplex/no-fourplex convention, duplicate
ids, and city/type/bbox composition. Across a section set it also reports cross-section
overlap so double-drawn areas are visible before ingest dedupes them silently.

This exists because `ingest_snapshot`'s coverage number does not work for
section-by-section captures: it takes `max()` of the per-file `total` values and
compares that single number to the union of all files. With sections, each file
has its own total for its own drawn area, so that ratio is meaningless (it reads
as ~100%+ coverage no matter what was missed). Per-file truncation checking plus
a whole-city cross-check is the workable substitute. Fix the aggregate before
relying on it.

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
                                 + provisional persistence columns (Step 1 details)
  ingest_log.csv                per-run coverage QC
  city_totals.csv               metro-wide listing counts per city per snapshot
                                 (from payload's top-level 'cities' field, independent
                                 of quadrant capture coverage)
  detail_listings.parquet(.csv)  one row per detail-page capture (listing_id, captured_at):
                                 address, geo, priceRange, landlord, promo roll-up, plus
                                 asking_lo/asking_hi, n_suites_flagged, n_no_vacancy (2026-11-23)
  detail_suites.parquet(.csv)    one row per advertised suite per capture, with rent_clean,
                                 rent_flag, available_flag, asking_ok, suite_source (2026-11-23)
  detail_promos.parquet(.csv)    one row per promo entry per capture
  detail_floorplans.parquet(.csv) one row per suite per capture from the page's Floor Plans block
                                 (userscript v1.7+): furnished, lease_term, deposit, group header,
                                 raw lines (2026-11-23)
  detail_queue_<date>.csv        the monthly queue (src/build_detail_queue.py), a work list, not data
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
- Rentfaster access follows the tier table in Section 4. Tiers 1-2 allowed, 3 not pursued (no viable method found),
  4 never. Nothing in a cloud session contacts rentfaster.ca.
- Ask before restructuring the data store; downstream steps depend on it.
- Statistics are per area (2026-12-03, Neil): Edmonton alone by default, suburbs (Sherwood Park, St. Albert, Fort Saskatchewan, ...) only when asked, never pooled. Use `city=` in `snapshot_compare.py`; say which area every figure covers.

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
| 2026-08-11 | Restarted the first monthly pull as section-by-section captures, snapshot_date 2026-08-11, staged in `data/raw/2026-08-11/`. Section 1 (NW Edmonton, 80 listings) is well under cap but was drawn with Apartment+Fourplex+Townhouse — Triplex missing again, so it needs a re-draw. Sections are drawn far smaller than they need to be: at 80/500 the NW draw could cover several times the area, so the city needs fewer, larger sections rather than many small ones |
| 2026-08-11 | Section 2 (West Central, 369 listings, headroom 131) captured. Same Triplex filter gap as section 1 — the checkbox is persistently unset across sessions, so both sections need re-drawing once it is fixed. 17 listings overlap section 1 (dedupes on ingest, harmless) |
| 2026-08-11 | Section 3 (West Central South, 312 listings, headroom 188) captured. Overlaps section 2 by 144 listings, all inside a ~1 km latitude band (53.5370..53.5456) covering the Strathcona/Garneau/downtown-south corridor — a reminder that section boundaries should be placed away from dense corridors, not through them. Overlap is safe (guarantees no gap, dedupes on ingest) but spends cap headroom twice. Running union after 3 sections: 600 unique listings. Triplex filter gap on all three |
| 2026-08-11 | Dropped Triplex from the filter convention (Neil: not really multifamily; may loop back). Convention is now Apartment + Townhouse + Fourplex, no condo. `check_capture.py`'s EXPECTED_TYPES updated to match; sections 1-3 (NW, West Central, West Central South), all flagged for a Triplex gap under the old convention, are retroactively clean and need no re-draw |
| 2026-08-11 | Added `src/check_capture.py`: per-section QC (cap headroom, `min(total,total2)` vs array length, filter-drift vs the documented type convention, dupes, cross-section overlap). Written because `ingest_snapshot`'s coverage metric is invalid for section captures — it compares `max()` of per-file `total` values against the union count, which cannot detect a missed section |
| 2026-08-11 | Noted: draw-tool payloads carry no top-level `cities` field, so section-only months lose the `city_totals.csv` metro cross-check. Take one unfiltered whole-city capture per month to preserve it |
| 2026-08-11 | Added `tools/rf_console_capture.js`: a browser console snippet that hooks fetch/XHR to auto-capture every map.json-shaped response while Neil pans the map manually, replacing the manual per-request "Save Response As" step. Does not automate the panning/fetching itself -- every request still originates from a manual map interaction in a real browser session, consistent with the no-automated-fetching rule. Exports one combined `{"captures": [...]}` file per session via `rfDownload()`. `check_capture.py` extended to QC either shape (single payload or combined file), reporting cross-capture overlap the same way it already does across separate files |
| 2026-08-11 | Extended `rf_console_capture.js` to skip storing a response if it contains zero listing ids not already captured this session -- a slow pan/zoom fires a new map.json on nearly every small viewport shift, mostly redundant with what was just captured, so this avoids bloating the downloaded file and `check_capture.py`'s per-capture printout with near-duplicates. Tracked via a running seen-id set and skip counter, both surfaced in `rfStatus()` and reset by `rfClear()`. Verified in a Node harness with mocked fetch/XHR: a fully-redundant response is dropped and counted as skipped, a partially-overlapping one is kept and its new-id count is correct |
| 2026-08-13 | Fixed a real bug in `rf_console_capture.js` found live during Neil's first capture session: the `fetch` hook called `res.clone()` on every fetch the page made (not just map.json), and a synchronous throw from `clone()` on some other response type propagated up through the `.then()` callback, rejecting the promise handed back to the page's own code -- surfaced as a flood of "Uncaught (in promise) undefined" console errors on every pan, unrelated to Rentfaster's own bot protection. Fixed by wrapping the clone/parse call in try/catch so nothing here can ever affect the pass-through response the page depends on. Verified with a Node harness simulating a `clone()` throw: the wrapped fetch now resolves normally instead of rejecting. Capture data itself was never affected -- listing counts and total/total2 stayed sane throughout, this only affected other unrelated requests on the page |
| 2026-08-13 | Fixed a second issue found in the same session: the script's original "already installed" guard meant re-pasting an updated version (e.g. the bugfix above) into the same tab silently did nothing, leaving the old hooks running -- the only way to actually pick up a fix was a full page reload (losing pan position and captured-but-undownloaded data). Reworked to save the true native fetch/XHR once, then have every paste restore-then-rewrap from those originals while preserving existing captures/seen-ids/skip count. Re-pasting this script is now always safe: it swaps in fresh hooks and keeps everything already captured, no reload needed. Verified with a Node harness: re-invoking the script preserves prior capture state, does not double-record a subsequent response, and calls the native fetch exactly once per request (no wrapper stacking) |
| 2026-08-13 | **[PARTLY SUPERSEDED 2026-08-14 -- only 4 of the 7 flagged captures were genuine truncations, and the residual gap is 0 listings, not 67.]** First real `rf_console_capture.js` session ingested: `data/raw/2026-08-11/console_session_1.json`, 60 sub-captures via one `rfDownload()`, 1,290 unique listings. Cities: Edmonton 6,905 rows, plus St. Albert, Sherwood Park, Spruce Grove, Leduc, Fort Saskatchewan, Beaumont, and Stony Plain (city_id 35, not previously seen -- added to `check_capture.py`'s CITY_NAMES and the map.json schema notes). 7 of 60 captures flagged: 4 hit the plain 500 hard cap (early wide zoomed-out views, e.g. 500 of a 1,756 total), 3 are the new sub-cap truncation pattern documented above. Checked whether the 53 clean captures alone cover what the 7 flagged ones saw: 67 of the 1,290 unique listings (~5%) appear ONLY in a flagged/truncated capture, unconfirmed by any clean one -- a real but small residual coverage gap in the areas those 7 captures covered, not a blocking problem given the project's ~80% accuracy target, but worth a supplemental zoomed-in pass over those 7 areas if Neil wants to close it this cycle |
| 2026-08-13 | **[SUPERSEDED 2026-08-14 -- the 47.8% figure is a units mismatch; real coverage is 97.2%. The Results-counter-is-ground-truth lesson still holds, but it counts suite types.]** Corrected the true-total estimate used for coverage math. Initial estimate (1,750-1,840 for Edmonton) came from the `total`/`total2`/`cities` fields inside individual captured payloads, which are all scoped to whatever partial viewport was visible at that pan/zoom moment -- not a real unbounded citywide ceiling, and we'd already found those fields behave inconsistently in a few other ways this session. Neil checked Rentfaster's own "Results (N)" counter on the dedicated Edmonton Rentals location-search page (not map-viewport-bound) with the exact same filter (Apartment+Townhouse+Fourplex, no condo) confirmed active: **2,526**, well above the payload-derived estimate. Revised coverage: 1,207 unique Edmonton listings captured / 2,526 confirmed true total = **47.8%**, not the ~65-69% first reported. Metro-wide (adding Neil's ~200 estimate for outlying towns not covered by the Edmonton-scoped counter): 1,316 / ~2,726 = ~48%. Lesson: the site's own "Results (N)" badge on a location-search results page is the trustworthy ground truth for coverage math going forward, not any per-capture total/total2/cities field, which are all viewport-dependent |
| 2026-08-13 | **[PARTLY SUPERSEDED 2026-08-14 -- the near-total overlap is real, but the '~52% gap' it tries to explain never existed.]** Second `rf_console_capture.js` session (`console_session_2.json`, 47 sub-captures, 1,016 unique listings) added almost nothing: 1,015 of 1,016 were already in session 1, net +1 listing to the whole pull (1,316 -> 1,317 metro-wide). Cause: the in-browser seen-id dedup only tracks one tab session, so a fresh paste/tab for session 2 had no memory of session 1's results and re-recorded the same central-Edmonton listings as if new. Session 2's own geographic spread (898 rows east of -113.490, 266 south of 53.478, 137 west of -113.611) shows session 1's "swept the whole map" pass already reached those zones, so the west/east/south/far-north "still open" list from before session 1 existed is now stale -- the remaining ~52% gap is not a simple unswept quadrant anymore. Working theory: at wide/medium zoom the map shows clustered pins (the "44", "36" etc. count badges), and map.json may only return a partial sample behind a cluster until zoomed in close enough for it to break apart -- meaning a citywide pan at one zoom level can visually cover every neighborhood while still under-fetching what's bundled in denser clusters. Untested; suggested next step is a targeted zoom-in on a few dense cluster areas to see if that adds meaningfully more unique ids |
| 2026-08-13 | **[SUPERSEDED 2026-08-14 -- the gap being theorized about was a measurement artifact.]** Tested the cluster theory above (`console_session_3.json`, zoom level 15, 5 sub-captures, 65 unique listings): result was 0 new listings, all 65 already captured, and every sub-capture at this zoom showed an exact match between array length and total2 (e.g. 40=40, 19=19) -- no truncation at this zoom either. Theory not supported by this test: this specific area (roughly Bonnie Doon/Idylwylde, east-central Edmonton) had already been completely captured by an earlier pass, cluster markers or not. Revised conclusion: the remaining ~52% coverage gap is more likely genuine unswept geography -- neighborhoods no capture has touched at all -- rather than a zoom-level artifact hiding listings in places already panned over. Re-zooming into already-covered areas is unlikely to help further; finding literally-unvisited areas (or a supplementary non-geographic pass, e.g. price bands, purely as a cross-check) is the more promising next step |
| 2026-08-13 | Built `coverage_map.html` (published artifact, not in repo): a 1.3km density grid over all listings captured so far, with cells flagged as candidate gaps when empty but surrounded by nonzero neighbors (vs. plain edge-of-extent emptiness). Top flagged gaps: Ermineskin (23.7 km2, ~10.5km S of downtown), Jasper Park (11.8 km2, SW), Callingwood (10.1 km2, SW), Windermere (8.5 km2, SW), Tamarack (6.8 km2, SE), Overlanders (6.8 km2, ENE), Belmead (3.4 km2, WSW), Sherbrooke (3.4 km2, NW) |
| 2026-08-14 | **[SUPERSEDED later on 2026-08-14 -- the 48.4% figure is a units mismatch; the +5-new result actually indicates near-complete coverage, not a plateau.]** Fourth `rf_console_capture.js` session (`console_session_4.json`, 58 sub-captures, 693 unique listings): Neil deliberately targeted the flagged gap regions above plus other high-density areas. Result: only +5 genuinely new listings. Cross-checked the file's bbox against the gap list -- it covered 6 of 8 flagged regions (Ermineskin, Jasper Park, Callingwood, Windermere, Sherbrooke, Belmead) and came back with almost nothing new, while missing Tamarack and Overlanders (both east of the swept bbox). Conclusion: the flagged "surrounded by data but empty" cells are most likely genuine non-residential land (river valley, university, industrial, single-detached zones) rather than a capture failure -- consistent with Neil's own read of the areas. Combined Edmonton total now 1,213 / 2,505 confirmed true total (live count drifted down slightly from 2,526) = 48.4%, essentially flat. Coverage looks like it's genuinely plateauing in the high-40s% for this method; Tamarack and Overlanders remain the only two flagged regions not yet re-checked |
| 2026-08-14 | **Found and fixed a real bug in `rentfaster_ingest.py`, never previously run this month**: `load_payload()` only understood a single raw map.json payload per file, so all 4 `console_session_*.json` files (the combined `{"captures": [...]}` shape from `rf_console_capture.js`) silently returned 0 listings -- no error. Had `ingest_snapshot` been run before this was caught, it would have kept only the 3 hand-drawn sections and dropped the majority of the month's data with no warning. Fixed to pool listings across all sub-captures in a combined file, taking the largest sub-capture `total` and the last non-empty `cities` list (consistent with the existing per-file merge semantics in `ingest_snapshot`'s outer loop). Verified against real data, then ran the pipeline for the first time this month across all 7 raw files: `raw_rows=12992 unique=1322 site_total=1840 coverage=0.718`. The printed `coverage=0.718` is the OLD invalid max-per-file-total metric (already documented as broken for section/pan captures) and should be ignored -- the real figure is ~48% from the site's own Results counter. `listings_master.csv`/`snapshots.csv`/`city_totals.csv`/`ingest_log.csv` now exist in `data/rf_data/` for real for the first time this month (gitignored, not committed). Spot-checked the output: 0 duplicate listing_ids, 7 null-price rows (all legitimate junk-price parses, e.g. empty raw price field), 129 rows with no community (matches the documented empty-intro quirk), and every lat/long extreme checked out as a real outlying town (Stony Plain, Leduc, Fort Saskatchewan) -- no bad geocodes found. Type breakdown of the full dataset: Apartment 851 (64.4%), Townhouse 444 (33.6%), Fourplex 27 (2.0%) -- Townhouse is a third of all captured data, so narrowing to Apartment-only (considered, not adopted) would be a real data loss, not just cleanup; whether Townhouse/Fourplex listings actually match anything in the 5+ unit Inventory is still an open question, unverifiable without the workbook. `rent_confidence` breakdown: direct 702 (53%), certain 76 (6%), inferred 248 (19%), blended 296 (22%) -- the blended fifth is a real completeness gap independent of geographic coverage, needs detail-page JSON to resolve (open question #5), and is probably the next-most-valuable improvement after this month's pull wraps up |
| 2026-08-14 | **Root cause of the "missing half the data" problem found: there was no missing half.** `total` in map.json counts SUITE TYPES, not property listings -- `sum(units)` equals `total` exactly in 169/173 captures (the 4 exceptions are the genuine 500-property-cap truncations), independently confirmed on a location-search capture (457 property rows, sum(units)=628=total). The site's "Results (N)" badge uses the same suite-type grain. Every coverage figure in this log before today compared property rows (map pins) against a suite-type counter, a units mismatch. Corrected coverage for the 2026-08-11 pull: 1,213 Edmonton property listings covering **2,436 suite types against the site's 2,505 = 97.2%**, not the 47.8%/48.4% previously recorded. The remaining ~2.8% is consistent with listing churn between capture time and reading the counter. Consequences: (a) the bbox-vs-polygon theory for total/total2 is withdrawn -- West Central's `sum(units)`=746 exactly matches its `total`=746, the empty 3.8 km strip was real but not the cause; (b) the "sub-cap truncation pattern" of 2026-08-13 never existed -- those captures (426 of 921, 406 of 904, 374 of 836) were complete, 426 property rows covering exactly 921 suite types; (c) the residual coverage gap from truncated captures is 0 listings, not the 67 previously estimated, since only 4 captures were genuinely truncated and every listing in them appears in a clean capture too; (d) the ~52% "unswept geography" conclusion and the cluster-thinning theory are both moot; (e) `check_capture.py` fixed to compare `sum(units)` against `total` and to apply the 500 cap to property rows -- flagged captures drop from 7 to 4, all genuine |
| 2026-08-18 | **Step 3 redesigned in the companion repo** (`property-merge-pipeline/docs/PLANNING_2026-08-18.md`). The original design here — nearest building within ~50m as primary, address as cross-check — is withdrawn. Measured on 9,323 real Edmonton multifamily parcels: median nearest neighbour is **10.0m** and **79.7% have another parcel inside 50m**, while RentFaster pin error is median **9.3m**. Measurement noise equals candidate separation, so position can confirm a match but can never decide one. Rule is now **address proposes, proximity confirms**, and proximity is not available yet anyway because Inventory carries no coordinates from any source |
| 2026-08-18 | Matching validated against Inventory for the first time: **785 of 1,322 listings match a building on civic address**. Broken out by type — Apartment 71.4%, Townhouse 23.9%, Fourplex 7.7%. The long-standing "55% match rate" is therefore mostly **composition, not failure**, and it closes the open question in Section 4 about whether Townhouse/Fourplex listings match a 5+ unit inventory: mostly they do not. But `type` must NOT be used to scope capture — the label is poster-chosen and wrong in both directions (a "Fourplex" resolved to an 8-unit building, "Townhouse" to a 311-unit complex). Keep the Apartment + Townhouse + Fourplex, no-condo convention as is |
| 2026-08-18 | Multi-address range notation (`14519/14525 92 Street`) costs real matches. Expanding to each endpoint lifts matches **740 → 785 (+6.1%)**. Implemented as `tools/address_variants.py` in the companion repo, deliberately not folded into its audited `normalize.py` |
| 2026-08-18 | `thumb2` is now load-bearing rather than "present but unused" (Section 4): **1,321 of 1,322 listings carry an image URL**, and with no coordinates on the Inventory side the listing photo is the *primary* verification channel for matching. Surfaced as a clickable link in the review workbook — the human clicks, the browser fetches, nothing here issues a request to Rentfaster |
| 2026-08-25 | map.json availability is now parsed on the snapshot too (`property-merge-pipeline/tools/snapshot_rents.py`): all 27 distinct values resolve, 1,019 of 1,290 available now. Grain still differs — map.json is one value per LISTING, detail is per suite type, so only detail captures support the all-future-dated inference |
| 2026-08-25 | Availability parsed into `available_date` + `available_immediate` per suite, rolled up to `vacancy_signal` per listing. Neil's rule: "Immediate" proves vacancy exists but not how much; all-future-dated with no immediate is evidence of no current vacancy. Counts are suite types not units, and only the detail capture has the grain for it -- map.json carries availability per listing |
| 2026-08-25 | A listing address disagreeing with Inventory by a few civic numbers is often the same building, not a missing one. Meadow Mews advertises at 12408 161 Avenue NW; Inventory holds it at 12404 as a 4-structure complex. Same-side (even) differences of 4 or less are candidates, opposite-side (odd) ones are across the street and are not. Review queue lives in the companion repo as `tools/civic_near_miss.py` |
| 2026-08-25 | A building can be in CoStar and still be absent from this project's CoStar pull. Meadow Mews carries CoStar ID 11289926 but appears in none of the three exports, which cover Secondary Type = Apartments only — it is a condo corporation. Inventory has it from FileMaker alone. Absence from the pull is not absence from CoStar |
| 2026-08-18 | Highest-value next action is **a second capture**, not code. Only one snapshot exists (2026-08-11), so `rent_changes()` and `promo_changes()` have never run against real history, and open question 7 (listing_id stability on dormancy/reactivation) stays unanswerable. That question determines whether the permanent-match design is even correct, so it gates the build |
| 2026-08-14 | **map.json price/beds fields are FILTER-DEPENDENT -- they describe only the suites matching the active query, not the whole property.** Found comparing the same listing across two captures: id 757246 returns `price2` 1292 / `beds2` 2 under a 1050-1350 price band, but `price2` 1477 / `beds2` 3 with no price filter; id 578904 returns `price2` null / `beds2` null banded vs 1899 / 3 unbanded. Two consequences. First, this retroactively justifies rejecting price-band capture (2026-08-11 entry): it would have silently recorded truncated rent ranges for every multi-suite property, corrupting exactly the buildings the rent table most needs. Second and still open: the same mechanism may apply to the property-type filter -- a building advertising both an excluded type (Condo Unit) and an included one could be reporting a range clipped to only the included suites. Not yet tested; worth one capture with all types enabled compared against the standard filter on the same area before Step 4 relies on these ranges |
| 2026-08-11 | Explored price-band filtering (`price_min`/`price_max`) as a possible replacement for geographic quadrants -- confirmed it's a real server-side filter, and a location-search (no draw tool) + single band returned 457 unique citywide listings in one shot, no drawing. Not adopted: a 1050-1350 test band returned zero listings whose price/price2 straddled the band edges, suggesting (unconfirmed) the filter may require a listing's *entire* range inside the band. Real listings in the already-captured sections have spreads up to $4,682 (e.g. id 531465: $1,818-$6,500, studio/1-bed to 3-bed) -- if the straddle theory holds, price banding would silently drop exactly the wide-spread multi-suite-type buildings the rent table most needs, with no band width that both contains the spread and stays under the 500 cap. Designed but did not run a targeted test (tight draw box around 3 known wide-spread listings + a 1050-3000 band) to confirm before committing. Decision: keep geographic sectioning -- it is already proven clean and safe; the price-band gap risk isn't worth resolving right now. Revisit if geographic sectioning becomes too slow |
| 2026-08-10 | Started first real monthly pull (in progress, not yet ingested): draw-tool quadrant captures for Edmonton, snapshot_date 2026-08-10. First quadrant (NW Edmonton) captured but flagged for re-draw -- filter was Apartment+Fourplex only, missing Townhouse/Triplex from the documented convention. Paused mid-pull to start a fresh session; next session should confirm filter is Apartment+Townhouse+Triplex+Fourplex (no condo) before continuing, then resume drawing remaining quadrants |
| 2026-09-10 | Dropped Fourplex from the filter convention (Neil: no longer needed). Convention is now Apartment + Townhouse only, no condo, no triplex, no fourplex. `check_capture.py`'s `EXPECTED_TYPES`/`BANNED_TYPES` updated to match. Ingested the 2026-09-10 monthly pull (`console_session_1.json`, 75 sub-captures via `rf_console_capture.js`, snapshot_date 2026-09-10): 6,356 raw rows, 1,256 unique properties, 2,619 suite types vs largest single-view total of 2,570 (101.9% floor-coverage). All 75 captures were filtered Apartment+Townhouse only (retroactively clean against the new convention, no re-draw needed) since Fourplex was already dropped before this session's captures. 2 of 75 captures (the initial wide zoomed-out sweep) hit the 500-property cap and were individually truncated by ~1,270 suite types each, but verified harmless: only 2 listing ids in the entire file appear exclusively in those 2 capped captures and nowhere else -- Neil's subsequent zoomed-in passes already covered what the wide sweep missed, confirmed by the >100% overall coverage figure |
| 2026-10-02 | Ingested the October monthly pull (`console_session_1.json`, 36 sub-captures via `rf_console_capture.js`, snapshot_date 2026-10-02): 4,810 raw rows, 1,257 unique properties, 2,618 suite types vs largest single-view total of 1,206. All 36 captures Apartment+Townhouse only, clean against the filter convention. Cities: Edmonton 4,493 rows, plus St. Albert, Sherwood Park, Spruce Grove, Leduc, Beaumont, Fort Saskatchewan, Stony Plain. 2 of 36 flagged by `check_capture.py`: #28 at the 500 cap (1,084 of 1,206 suite types returned, truncated) and #24 near cap (471 properties). Verified harmless: neither has a single listing id exclusive to it, so no re-capture needed. Supply is flat vs September (1,256 properties, 2,619 suite types). Note the printed `coverage=2.171` is still the old max-single-view floor metric, not a real coverage figure. Data persistence caveat: raw captures and `data/rf_data/` outputs are gitignored by design, so this entry is the only repo record of the month; the actual data lives only in whatever environment ran the ingest. This session ran in a throwaway cloud container with no prior snapshots, so its `snapshots.parquet` holds October only. Month-over-month signals (`rent_changes`, `promo_changes`) need the earlier snapshots from Neil's local/Colab store to be present when ingesting |
| 2026-10-02 | Combined Aug 11 + Sep 10 + Oct 2 into one store (1,791 listings ever seen). Persistence read: 808 listings present in all 3 snapshots (44% of all ids seen); 83% of October's live listings were seen in an earlier snapshot; Aug to Sep retention 74%, Sep to Oct 79%. Churn concentrates in Townhouse (24% present in all 3 vs 60% for Apartment), single-suite-type ads (27% vs 68-77% for 2+ suite types) and small posters (<10 live listings: 36% vs 56%). Only 14% of partially-present ids share an address with a different id, so id reissue looks rare; 44 ids vanished in September and returned in October with the same id (partial answer to open question #7) |
| 2026-10-02 | Fourplex EXCLUDED at ingest (`EXCLUDED_TYPES` in `rentfaster_ingest.py`): dropped from every new payload and purged from any existing `snapshots.parquet` on each ingest, so legacy August rows (27 listings) no longer read as monthly exits. Re-ingesting from raw reproduces this. Supersedes counting Fourplex in the Aug 11 snapshot |
| 2026-10-02 | Added PROVISIONAL persistence columns to `listings_master` (derived, rebuilt every ingest from snapshots, snapshots store unchanged): `snapshots_since_first_seen`, `current_streak` (consecutive snapshots ending at the latest, 0 if inactive), `gap_flag` (absent from a snapshot between first and last sighting), `n_rent_cuts` (price_lo drops of >=1% between consecutive OBSERVED prices, gaps bridged), `lingering_cut` (most recent observed price is a >=1% drop vs prior observed price), `persistence_weight` = min(n_snapshots, 3) x confidence factor (direct 1.0, certain 1.0, inferred 0.7, blended 0.4). INFORMATIONAL ONLY: nothing filters or weights on them. Do not apply weights or automatic filtering until 6+ monthly snapshots exist. Known limits: left-censoring (first_seen only means tracking started; new listings look weak simply for being new), absence can be a capture miss (~97% coverage) not a real exit, snapshot gaps are uneven (30 and 22 days), and a high weight rewards a listing that lingers unrented, so lingering_cut stays a separate softness signal and is never folded into the weight. Check on first Oct build: gap_flag=44 matches the independent same-id-returned count, current_streak>0 equals active for every row, 278 listings flagged lingering_cut, 45 cut twice |
| 2026-10-02 | Pre-matching data review (3 snapshots, 1,257 active listings). Quality is good: lat/long 100%, civic-numbered slug 94%, price_lo 99.6%, community 89%; coordinates are stable per listing (16 of 1,209 multi-snapshot listings ever change, only 7 move >50m), so the ~50m threshold is sound. rent_confidence of active listings: direct 52%, inferred 20%, blended 22%, certain 6%. Direction suffix (NW/NE/SW/SE) present on only 56% of slugs, confirming the normalize-direction rule. Matching ceiling: ~1,164 distinct active addresses vs a 5,252-building Inventory means at most ~22% of Inventory can have a live Rentfaster rent in any month, so the submarket/vintage comp fallback is the main path for most buildings, not an edge case. Townhouse is 36% of active listings but behaves unlike the target asset (38% posted by single-listing posters, 82% one suite type, median $1,879 vs $1,298 Apartment): many are likely individual townhouse units, not 5+ unit buildings, and may match little or nothing in Inventory. 86 listings carry 12-decimal coordinates versus 7 for the rest, source of the difference unknown. 32 addresses have more than one active listing, so Step 3/4 must aggregate listings to a building before computing a building rent |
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
| 2026-11-04 | Detail-page capture documented and ingested. Neil's userscript (CORRECTION 2026-11-12 after branch consolidation: a copy IS in this repo at `tools/rf_detail_capture.user.js`, from the edmonton-inventory-rental-align branch; the live Tampermonkey copy may be newer) exports `rf_detail_*.json` = {kind: rentfaster_detail, captures[{ts, url, listing_id, source: userscript:ld+json, promotions{raw, promos[{type, headline, body, fields}], html}, data: schema.org ItemPage -> mainEntity ApartmentComplex}]}. mainEntity carries `containsPlace[]` (one entry per suite group: beds, baths, sqft, rent in potentialAction.price, availability, utilities included; description "Multiple units matching" = grouped identical units), `priceRange`, geo, address, amenityFeature[], petsAllowed, parentOrganization (landlord name). New `src/rentfaster_detail_ingest.py` writes `detail_listings` / `detail_suites` / `detail_promos` (parquet + CSV) keyed on (listing_id, captured_at), idempotent, repeat visits kept. First file: 82 pages (15 Aug / 9 Sep / 56 Oct / 2 Nov), 246 suite rows (219 with sqft, 135 with utilities), 27 promo entries (20 Rent Special, 7 Promo Available), 72 of 82 in the snapshot store. Promo terms ARE here (19 months_free, 2 cash_off, 4 deposit); valid-from dates are often old (6 of 27 older than a year, 2 expired at capture), so a flag does not mean a current offer. Check vs map.json (`compare_with_map`, nearest snapshot, median 10 days apart): detail min/max rent matches map price_lo/hi within $1 on ~78% (mismatches mostly small price moves in the days between); map bed range disagreed with detail on a few listings (e.g. 578904 map 1-2 vs detail 1-4, 647063 map 2-3 vs detail 3-3), so the map tier is not always right. This is a hand-picked sample, not a market sample |
| 2026-11-12 | Branch consolidation + first full rebuild. Merged serene-einstein, monthly-rental-capture-sections and edmonton-inventory-rental-align into `claude/sleepy-goldberg-qhpc6n` (all decision-log rows from all sides kept; `rentfaster_ingest.py` taken from serene-einstein after diffing the other versions, which had nothing unique beyond trivia). Companion repo audited: `dazzling-tesla` contains every other branch; `main` is stale (see Section 0). Rebuilt the store in a fresh cloud container from raw files only: Aug 11 CONSOLIDATED (1,295 properties after Fourplex purge, 3 incomplete draws, filter drift flagged: Aug had Fourplex), Sep 10 (1,256; 52.2% bbox area uncovered by complete draws, previously judged harmless because 2 capped wide sweeps were re-covered by zoomed passes, but the new area metric flags it, treat Sep coverage as lower confidence), Oct 2 (1,257), Nov 4 (two bundles, 1,307), plus the 89-page detail file (267 suite rows, 30 promo rows). Property counts match the earlier Colab figures exactly. Worked example, 8615 108 Street NW (Garneau, userId 306273): listing 645657 (market-rate, Altairus Residences) appears in all four snapshots as blended 0-3 beds $1,400-$2,850 (Aug, Sep), $1,350-$2,200 (Oct), inferred 1-2 beds $1,350-$1,850 (Nov), 1 rent cut recorded; detail page 2026-10-07 shows suites at $1,350 (1BR 460sf), $1,600 (1BR 610sf), $2,100 (2BR 946sf), heat included, CORRECTION (Neil, 2026-11-12): the building also has 3-bedroom suites that are not currently listed, so the map's $2,850 high end in Aug/Sep was most likely a real 3BR asking rent, not an overstatement. A detail page shows only the suites advertised that day, not the full suite mix, so the Oct/Nov drop in the map high end ($2,850 -> $2,200 -> $1,850) is mostly suites leaving the listings, and the logged 'rent cut' on 645657 is probably composition change, not a cut in one suite. Rule: build suite mix across snapshots and sources (CoStar, Inventory), carry an unlisted suite at its last observed asking rent flagged stale with its date. Listing 705685 (posted 2026-10-28, Nov snapshot only) is 'Premium Room Share Unit' rooms at $700-$900 (detail 2026-11-12), classified `certain` from beds 0 only, which is WRONG for comp use: n_suite_types=3 with a single bed count does not rule out room-share or per-room pricing. Candidate rule: exclude from market comps any listing whose detail description says room share, or whose price_lo is far below the same building's other listing. Listing 716230 (Townhouse, no price, No Vacancy) seen Aug only. Two listings coexisting at one building/poster/pin is real and not an id reissue (open question 7). Not yet done: companion repo `main` fast-forward (needs Neil's approval), documenting the hosted map/database |
| 2026-11-12 | Detail-capture plan (Neil). Scoped exception to the manual-only rule for ONE discovery session only: Claude in Chrome may read Network/Console and visit ~25 pages (map plus 8-12 varied listings), read-only, 20-60s random gaps, stop on any challenge page (see `docs/BRIEF_discovery_session.md`). The standing rule for the monthly run is unchanged until the discovery report is reviewed: the userscript walks a prioritised queue (`src/build_detail_queue.py` -> `detail_queue_<date>.csv`; priorities: Neil's list, new+blended/inferred, blended/inferred with a moved range, stale blended/inferred, new clear-rent) and the extension is NOT used for the monthly run (cost and reliability). Nov 4 queue: 749 pages (P2 32, P3 291, P4 184, P5 242); a 150-page cap keeps only P2 and part of P3. Userscript queue mode not built yet. Also checked map `recent` against all five map files: it equals `date` as a unix timestamp (3,548 of 3,820 same day, 272 one day off), absent in the Aug file, so no new signal. `date` moved forward 2+ days for 384 of 1,386 repeat listings, i.e. renewals, a candidate renewal-count column (not built) |
| 2026-11-12 | Built userscript queue mode (`tools/rf_detail_capture.user.js` v1.5; supersedes 'not built yet' in the detail-plan row above). Opt-in: nothing happens until a `detail_queue_<date>.csv` is loaded via the green panel and Start is pressed with a page count. Walks the queue in the same tab, random 30-90s gaps (5% chance of a 2-4 min rest), daily cap 150, per-session limit, skips listings already held, only navigates to https://www.rentfaster.ca/properties/ URLs, keeps a queue log (downloadable CSV). Stops (never bypasses) on challenge/CAPTCHA/403/429/'verify you are human' pages, after 5 consecutive no-data pages, on storage full, daily cap, or if the user navigates off the queue. Tunable via localStorage `__rfdCfg`. Tested end to end in headless Chromium against a mocked site (captured/no_data/gone/challenge stop, daily-cap stop, held-skip, reload re-arm, wander-off pause); NOT yet run against the live site. The passive behaviour (capture while you browse) is unchanged. Resuming after a challenge stop retries the same listing; wait before resuming |
| 2026-11-20 | Discovery session done (Claude in Chrome, Sonnet 5.5 medium; 12 page loads: map plus 11 listings, read-only, 30-60s gaps, no CAPTCHA/challenge/login/slowdown; phone numbers and landlord names excluded). It could not read response bodies, methods, query strings, cookies or headers, so map.json keys come from our own samples. Endpoints seen: `/api/map.json` (79-82 KB, ~0.5s), `/api/accounts/info.json`, `/api/boundaries/city.json`, `/api/SimilarListings.json`, `/api/moreListingsFromCompany.json`, `/api/views/<id>.json` (body unreadable, possible demand signal), `/api/savedsearch/hasForListing.json`, Cloudflare `/cdn-cgi/challenge-platform` + `/cdn-cgi/rum` beacons on every page (bot detection, no interstitial shown), and heavy third-party analytics. Listing page = one server-rendered HTML doc with the JSON-LD, DOM ready 0.7-1.5s, fully loaded 2.6-5.4s. No price history, days-on-market or last-updated anywhere. Findings: (1) a removed listing does NOT 404: it redirects with HTTP 200 to `/ab/<city>/rentals/#listingNotFound`; (2) a listing can redirect to a sibling listing at the same address (645657 -> 705685); (3) No Vacancy suites sit in the JSON-LD with a real rent (794894: 17 of 20 suites; our 89 stored captures hold 8 such suite rows), so flag and exclude from asking-rent stats; (4) 'Utilities Included: Not included' is omitted from the JSON-LD, so a missing key is not 'unknown'; (5) Floor Plans block has deposit, unit number, furnished flag, lease term, suite label, '(N hidden)' counts that the JSON-LD lacks (not captured yet, needs a DOM parser); (6) incentives baked into the photo are not capturable without OCR; (7) individual townhouses are plain LocalBusiness with no ApartmentComplex (17 of our 89 stored captures, verified), sqft can be decimal, a 2.5-bath unit stores 2 full + 1 partial, the first JSON-LD tag can be empty, the site itself appends ?r=-RSYNC; (8) the 'clear rent' queue label is not safe (520523 looked single-suite, had two); (9) the console 'Uncaught (in promise)' flood was seen with no hook installed, so it is at least partly the site's own, not only our console hook (an earlier entry blamed the hook). Feasibility: monthly pass judged feasible; keep 30-90s, start with 100/day and 40-60 per session for the first two live runs then 150; 749 pages is ~2-3 days at 150; run the queue soon after the map pull (listings go stale fast). Not checked: cookies, rate-limit headers. Neil's answers: patch userscript for gone + redirect (Q1) and keep the sibling capture under the new id with a link to the original (Q6). Recommended, not yet confirmed by Neil: keep No Vacancy suites flagged and excluded from asking-rent stats, and capture deposit/unit number/furnished/lease term in a later step |
| 2026-11-20 | Userscript v1.6 (`tools/rf_detail_capture.user.js`): also @matches results pages (`/*/*/rentals*`) and acts there only while a queue is running (no badge or capture); a queued page that lands on a results page with `#listingNotFound` is logged `gone` and the queue advances; a queued page that lands on a different listing id is logged `redirected` (or `redirected_no_data`), the landed page is kept under its own id with `redirected_from` set to the queued id, and the queue advances; a results-page landing without the marker stops the queue as `unexpected_redirect`. State now tracks `navigatingTo` and `lastGone` so a redirect is told apart from you wandering off, and a reload of the results page re-arms the timer. Queue log CSV gains a `landed_id` column. `rentfaster_detail_ingest.py` accepts a capture carrying `redirected_from` without error (the field is ignored, not yet stored). Tested in headless Chromium against a mock (JS redirects stand in for server redirects): gone, sibling redirect, skipped-held after redirect, normal capture, unexpected-redirect stop, no badge on an idle results page, and all v1.5 behaviours re-run (challenge stop, daily cap, held-skip, reload re-arm, wander-off pause). NOT yet run against the live site; the mock does not reproduce Cloudflare behaviour or real HTTP redirects. Open: Q2 view counter on logged-in pages and Q3 cookies / rate-limit headers (need Neil in DevTools) |
| 2026-11-23 | FIRST LIVE queue-mode run (userscript v1.6, Neil's browser, queue = detail_queue_2026-11-04.csv, 749 pages, first ~25 positions, about 24 minutes). Queue log: 26 rows = 21 captured, 4 skipped_held (397061, 742236, 794894, 797179: already in the browser store from earlier visits), 1 gone (707085, landed on `/ab/edmonton/rentals/#listingNotFound`, so the v1.6 removed-listing handling worked on the live site), 0 redirected, 0 no_data, 0 challenge/block, no slowdown. Gaps between processed pages 34-182s (median ~70s; two gaps over 150s are the random rests). About 1 of 22 loaded queue pages was gone 19 days after the map pull, so a queue should be run soon after the pull. Detail results for the 20 queue captures in the downloaded file (all P2: 12 inferred, 8 blended): every one now has per-suite rent/beds/baths, sqft on 40 of 53 suite rows, utilities on 36; detail price range equals the Nov 4 map range on 11 of 19 listings with a map price, the other 8 moved in the 19 days (790415 map 1300-1495 vs detail 999-1199); suite count disagrees with map `units` on 3 listings (523954, 603507, 462917), so `units` is not a reliable suite count. Availability values seen: Immediate 37, No Vacancy 7, Call for Availability 4, dated 5. `availability.py` parses 'Call for Availability' as unknown ('', ''); a `call` flag is proposed but NOT yet added (the file is duplicated byte-for-byte in the companion repo, so both must change together). Detail store after ingesting the Nov 12 and Nov 23 files: 143 captures, 132 unique listings, 483 suite rows, 50 promo rows. `skipped_held` uses whatever is in the browser store, not capture age, so clear the store (shift-click the badge) after downloading each session or a stale capture will block a refresh. One capture (313667) was taken after the captures file was downloaded and is still in the browser store |
| 2026-11-23 | Added the `call` availability flag in BOTH repos (Neil approved). `Call for Availability` now parses to flag `call` instead of unknown. Rules: it is not a date, not a vacancy claim and not a statement of none; a `call` suite blocks a `none_current` reading for its listing because it may be vacant (the signal falls back to unknown, keeping the earliest future date if any); `current` still wins when another suite is available now. `available_immediate` maps it to `call`. Changes: `src/availability.py` + `src/parse_rf_detail.py` here (branch `claude/sleepy-goldberg-qhpc6n`) and `tools/availability.py` + `tools/snapshot_rents.py` in property-merge-pipeline (branch `claude/dazzling-tesla-pvwugn`, commit 9f8489f; its `main` is now one commit behind, fast-forward when convenient). Both self-checks pass with the same new cases (call alone, call + dated, call + none, call + immediate). The two copies differ only in the two header lines that name each other, which is intended (this entry corrects the earlier 'byte-for-byte' wording). Checked on the real 2026-11-23 detail file: 16 call suite rows across 54 captures; four affected listings read current (698444, another suite is Immediate) or unknown (594330, 728775, 782652); the parser's own report counts 216/216 suites as resolved to a date or flag |
| 2026-11-23 | Fast-forwarded `property-merge-pipeline` `main` from `0074a94` to `9f8489f` (the `call` availability flag) on Neil's approval, so `main` and `claude/dazzling-tesla-pvwugn` match again. Rollback target if ever needed: `0074a94`. Section 0's note that they match is current again |
| 2026-11-23 | Second live queue-mode session (v1.6, same day, about 29 minutes, 18:01 to 18:30 UTC): 19 new queue captures at queue positions 26 to 51 (positions 28, 29, 32, 40, 44, 46, 50 produced no capture; no queue log was provided for this session, so held / gone / other is unconfirmed, and 44 was already captured by hand earlier). Gaps 34-389s (median 81s, three over 150s). No redirected_from captures. All 19 were `inferred` (9) or `blended` (10) on the Nov 4 map. Detail price range equals the Nov 4 map range on only 8 of 19; the suite count differs from the map `units` on 9 of 19, so map `units` is clearly not a suite count. Suite rows 61 (sqft 53, utilities 54); availability Immediate 43, dated 15 (Dec 1, 2026 to Feb 1, 2027), No Vacancy 3; 9 listings carry promos. Detail store after all three files (Nov 12, Nov 23 x2): 216 captures, 151 unique listings, 760 suite rows, 80 promo rows. Cumulative queue captures from the two sessions: 39 (313667 first appears in this second file). Queue progress: positions up to 51 of 749 |
| 2026-11-23 | Queue log (cumulative, both sessions, 51 rows): 39 captured, 6 gone, 5 skipped_held, 1 no_data, 0 redirected/challenge. 46 pages loaded in about 56 minutes, gaps 33-183s (median 70). All 6 `gone` landed on a `#listingNotFound` results page, including one in Spruce Grove (`/ab/spruce-grove/rentals/`), so the results-page match works for other cities. Gone rate 6 of 46 loaded pages (13%); 4 of the 6 were poster 651 (4 of its 7 loaded pages, versus 2 of 39 for all other posters; 651 has 73 listings in the 749-page queue), so run the queue soon after each pull. The one `no_data` was 288622 (7010 149 Ave NW, poster 25428). Investigation: Neil confirmed the page loads normally with suites (2BR $1,559 825 sf, 3BR $1,627 1,040 sf, Immediate, heat and water included, deposit $599). Saved HTML of 288622 and of normal listing 698444 shows BOTH pages carry the same two JSON-LD tags: an EMPTY first tag (normal, on every listing) and a complete ItemPage second tag with mainEntity and 2 suites each; run through the userscript offline in headless Chromium BOTH capture correctly. My first diagnosis (broken JSON-LD on 288622) was therefore wrong. Root cause of the live no_data is UNKNOWN (candidates: a late or transient render at 18:29, or an exception on the live hydrated DOM aborting capture before it saved). Floor Plans markup documented from the saved pages: server-rendered AngularJS; every suite is an element with `data-unitname="2 beds, 1 bath, $1559"` and `data-sublisting`, holding rent, baths, sqft (`825 ft<sup>2</sup>`), Furnished/Unfurnished, Long Term, availability, `Utilities Included:` list, `Deposit:`; the suite-group header (`2 Bedrooms Apartment`, `1 unit`) sits just outside. Userscript v1.7 (`tools/rf_detail_capture.user.js`): (1) keeps the Floor Plans block on every listing as `floorplans` (per-suite raw text lines plus a light parse of beds, baths, rent, sqft, furnished, lease_term, availability, utilities, deposit); when a page has no usable JSON-LD it stores a DOM-only capture (source `userscript:dom`, data null, queue status `captured_dom`); (2) the queue retries a no-capture page once after 4 seconds before calling it no_data; (3) the queue log gains a `note` column and a no_data row records why (ld+json tag counts, floor plan unit count, readyState, errors); (4) errors in the promotions or floor-plan readers no longer abort a capture (kept in `capture_errors`); (5) lint spacing cleaned. Tested in headless Chromium: the two real saved pages (floorplans parse matches the live screenshot), late JSON-LD captured on retry, DOM-only page, no-data page with diagnosis, normal page, plus all v1.5 and v1.6 tests re-run. NOT yet run live. `rentfaster_detail_ingest.py` tolerates DOM-only and floorplans captures without error but IGNORES `floorplans`: a DOM-only capture lands as a listing row with 0 suites, and deposit, furnished and lease term are not stored yet. Proposed, not built: a `detail_floorplans` table (one row per suite per capture) to store them; it is additive but touches the data store layout, so Neil to approve first |
| 2026-11-23 | Third queue log and detail file (Neil kept running the queue on v1.6, 17:34 to 20:56 UTC, 109 log rows, last queue position reached 108 of 749). Outcomes: 85 captured, 13 gone, 9 skipped_held, 1 no_data (288622, earlier), 1 unexpected_redirect. 100 pages loaded; median gap 73s (min 33s); the only long gaps were a 6.5-minute pause and a 76-minute stop. Gone rate 13 of 100 loaded pages; poster 651 6 of 14 (43%) versus 7 of 86 (8%) for all others. The one unexpected_redirect (737475, 18:55:06) was caused by Neil opening Rentfaster in a SECOND TAB, not by the site: the logged URL was an ordinary map results page (`/ab/edmonton/rentals/?l=11,53.5344,-113.4903`), and the same listing logged `gone` with the `#listingNotFound` marker when the queue was restarted at 20:11. Mechanism: queue state lives in localStorage, which all Rentfaster tabs share, and the userscript runs in every tab, so a second tab on a results page read the shared state, treated its own landing as the queued page's redirect, and stopped the queue. (I first guessed the marker had been rewritten away by the page; the evidence did not support that and the speculative fix was removed.) Fix in userscript v1.7.1 (`tools/rf_detail_capture.user.js`): only the tab where Start was pressed owns and acts on a running queue (token in sessionStorage); other tabs show 'running in another tab (Pause here to take over)', still capture passively, and cannot stop or move the queue; to move the queue, Pause then Start in the new tab. The navigation entry URL is also checked for the not-found marker. Tested in headless Chromium: a second tab on a results page and then on a manual listing page no longer disturbs a running queue (the manual listing is still captured), plus every earlier scenario re-run. Not yet run live. Data from the 85 queue-captured listings (44 blended, 41 inferred; 74 Apartment, 11 Townhouse): detail range equals the Nov 4 map range on 39 of 84 (46%); the suite count differs from the map `units` on 24 of 85 (28%); 459 suite rows with sqft 387 (84%) and utilities 363 (79%); availability Immediate 350, No Vacancy 31, Call for Availability 13, dated about 60; 34 of 85 listings carry a promo. Detail store after ingesting all four files: 336 captures, 196 unique listings, 1,217 suite rows, 138 promo rows. Neil's script is still v1.6 (no `note` column, no floor plans) until he replaces it |
| 2026-11-23 | Map vs detail comparison on the 133 queue-captured listings (76 blended, 57 inferred; Nov 4 map against Nov 23 detail, 19 days apart; fourth log 163 rows, 133 captured / 16 gone / 12 held / 1 no_data / 1 unexpected_redirect, queue position 162 of 749, 151 pages loaded, median gap 71s, no challenge or block; detail store 504 captures, 244 unique listings, 1,823 suite rows, 228 promo rows). Rent range: both ends equal on 57 of 132 (43%), low end equal 55%, high end equal 61%; blended and inferred behave alike (43% / 44%). Moves are small and two-sided: median low-end change -$10 (-0.9%), high-end -$40 (-2.5%), midpoint change median $0 and mean -$9, 15 listings moved a low end more than 10% and 15 a high end, direction mixed (low 26 up / 34 down, high 20 up / 31 down). So the map range is unbiased but noisy as a rent estimate. Poster 651 ranges unchanged 29% (n=14) versus 45% others (n=118). Suite count: detail lists MORE entries than the map's `n_suite_types` on 84 of 133 (63%), equal on 38, fewer on 11 (blended +3.9 on average). This is a grain difference, not a map error: the map counts suite TYPES while detail pages for larger buildings list individual units (607948: map 8 suite types, detail 20 unit rows named 'Unit 9720-307'), so refine the earlier 'map `units` is not a suite count' to 'different grain'. Bed range: map beds_lo/hi equal the detail min/max on 116 of 133 (87%), detail wider on 4, narrower on 14. Rule check on all 126 detail listings with 2+ bed counts: the highest rent is the largest bed count AND the lowest rent the smallest bed count on 108 (86%), so the blended 'top price = top beds' inference holds about 6 in 7 and is not safe without detail. Map availability vs detail: map says Immediate on 124 of 133, and detail has an Immediate suite on 115 of those (93%); of the 9 not Immediate on the map, 3 have an Immediate suite. Data-quality flags to handle in the rent table: 2 suite rows with rent $0 (listing 607948, one `Immediate`), which drag a detail low end to $0 and must be treated as missing; and 628725's 3BR at $3,690, exactly 2x its 2BR ($1,845) with a smaller sqft (1,165 vs 1,185), a likely outlier to flag rather than trust. Not yet done: outlier and zero-rent rules in the ingest, the `detail_floorplans` table (awaiting Neil's approval), community and poster breakdowns |
| 2026-11-23 | CORRECTION: the detail store totals and the suite-count finding I reported earlier in the day were inflated by a bug of mine. Userscript downloads are CUMULATIVE (the browser store is not cleared between sessions), so the same capture arrives in several files, and `ingest_detail` did not dedupe within a batch. True counts after the fix, all five files: 257 captures, 244 unique listings, 873 suite rows, 120 promo rows (earlier figures of 336/196/1,217/138 and 504/244/1,823/228 were about 2x too high). The map vs detail SUITE-COUNT result is REVERSED once duplicates are removed: detail suite count equals the map `n_suite_types` on 95 of 133 listings (71%), detail has MORE on 12 (9%), FEWER on 26 (20%), mean difference -0.3 (blended) and -0.1 (inferred). So the map's `units` IS a reasonable suite-type count and the earlier 'detail lists more, a grain difference' explanation is withdrawn (it was the duplicates). Unchanged by the correction: rent range both ends equal 43% (low 55%, high 61%), bed range equal 87%, the rent-monotonic-in-beds rule 86% (108 of 126), map Immediate vs detail Immediate 93%. Restated shares on the queue listings: sqft on 87% of suite rows, utilities 82%, No Vacancy 4%, 5 Call-for-Availability suites, promos on 57 of 133 listings (43%). Zero-rent rows 1 (not 2) and jump rows 1 (not 2) after dedupe. Lesson: any count taken from a cumulative file must dedupe on the capture key first |
| 2026-11-23 | Ingest rules for rent hygiene and the `detail_floorplans` table (Neil: rules first, then the table). `src/rentfaster_detail_ingest.py`: (1) `ingest_detail` now dedupes within a batch (see correction above). (2) Every suite row keeps the raw `rent` and gains `rent_clean` (a rent of $0 or less is MISSING), `rent_flag` ('zero'; 'jump' = at least 1.8x the highest rent of any suite with fewer beds while NOT meaningfully bigger, sqft ratio under 1.3, both sqft known, so no sqft means no verdict; 'ppsf_high' above $6.00 per sqft; 'ppsf_low' under $0.60 per sqft with sqft of 200 or more), `available_flag` (immediate / dated / none / call, from `availability.py`) and `asking_ok` (rent_clean present, no rent_flag, and not No Vacancy). A flag never deletes a row. `asking_ok` is the column for asking-rent statistics and implements the recommended (Neil has not objected) rule that No Vacancy suites stay in the data but leave asking-rent stats; Call for Availability keeps its asking rent. Listing rows gain `asking_lo`, `asking_hi`, `n_suites_flagged`, `n_no_vacancy` beside the raw `price_range_*`. On the real data: 1 zero (607948 Unit 9732-312, $0, Immediate) and 1 jump (628725 3BR $3,690, so its asking range reads $1,435-$1,845 against the raw $1,435-$3,690); 69 of 873 suites are No Vacancy; asking_ok on 802 of 873. Self-check: `python3 src/rentfaster_detail_ingest.py --check` (9 synthetic cases, including a big 3BR that is NOT flagged because it is meaningfully larger). (3) New table `detail_floorplans` (one row per suite per capture): beds, baths, rent, sqft, furnished, lease_term, availability, utilities, deposit (text and number), group header, raw lines; fed by the userscript's v1.7+ `floorplans` key, so it is empty for captures made before v1.7. (4) A capture with NO usable JSON-LD (source `userscript:dom`) now yields suite rows built from its Floor Plans block (`suite_source` = 'floorplans'; JSON-LD suites are 'ld+json'), so such a listing is no longer a listing row with 0 suites. Tested on the two real saved pages run through the userscript in headless Chromium, once normal and once with the JSON-LD removed: floorplans rows match the live screenshot (288622: 2BR $1,559 825 sf and 3BR $1,627 1,040 sf, Unfurnished, Long Term, Heat|Water, deposit $599), and the DOM-only variant produces the same suites and the same asking range as the JSON-LD variant. Not yet done: Floor Plans fields are not joined onto `detail_suites` (join on listing_id, captured_at and rent/beds if needed), and no live capture with the v1.7+ userscript exists yet |
| 2026-11-24 | Access rule rewritten as tiers (Section 4, Neil): passive and paced-queue capture allowed, in-page `map.json` fetch and a faster queue pending a network risk assessment (`docs/BRIEF_network_risk_session.md`, Claude in Chrome in Neil's browser), server-side or challenge-evading access never. Neil chose not to review the ToS text as part of it. Userscript v1.8: every listing keeps the building facts block (`building`: Year Built, # of Units, Pets, parking) and the page's `window.units` (`units_js`, per-suite external_id / sublisting / unit_notes) plus `window.listing` (`listing_js`, discovery, capped 8KB); revisiting a listing whose stored copy lacks `building` replaces it. Cause it fixes: before v1.8 those facts survived only inside the 4,000-char promotions text, so 7 of 168 captures in the Nov 23 file carry any (5 with Year Built). `rentfaster_detail_ingest.py` adds `year_built`, `n_units_building`, `parking_text`, `building_source` (block / promo_raw / blank) and `n_units_js` to `detail_listings`. Tested in headless Chromium against MOCK pages built from 567141's captured text (full block, block without # of Units, no block, old-copy upgrade, no re-capture of a v1.8 copy); the real page's DOM nesting is not known, so the first live run must confirm `building` is populated. `external_id` is null on some suites, so it is not a universal suite key |
| 2026-11-24 | Network risk session run in Neil's browser from the brief: it found no other automated method (Neil's summary; the report itself is not in the repo). Tier 3 marked not pursued; the map pull stays manual and the detail queue stays at v1.5+ pacing |
| 2026-11-24 | **Survey engine Phase 1 built** (`src/survey_engine.py`, spec `.plans/rental-survey-engine-spec.md`). `queue` turns a survey folder's `buildings.csv` into a userscript queue CSV (a link that is not a `/properties/` URL, e.g. `rentfaster.ca/568652`, is listed to open by hand because the queue only follows `/properties/`). `build` turns the folder plus detail captures, map pulls and queue logs into a workbook: Survey (Survey_Map layout: title row 1, headers row 2, data row 3, merged building cells, subject in navy fill, comps banded, yellow = missing SF/rent/status on a comp, pink = Off Market), Flags, Call List, Intel (unweighted average of building averages by bed count, comps only; change log from map ranges, promo flags and detail captures). Rules: net rent = base - (base x free months + cash off) / term, numbers held in helper columns right of Link so the formula never searches text; default term 12 (flagged); net-effective language means no deduction; same-floor-plan units collapse to the lower median (a rent actually listed) with count and range in Notes; No Vacancy -> Waitlist, Call for Availability -> blank yellow status + call question, listing gone after its last capture -> Off Market at last rents; stale after 14 days; room shares excluded. Incentive text: only a sentence naming concrete terms counts (promo boxes carry page chrome like '+ 37 Photos' and 'Contact Landlord'; descriptions carry ad copy), with '50% off first month' = 0.5 months, 'last month of rent free' = 1, 'one year lease' = 12. On the 10 Jasper Place test comps all 7 real offers read correctly. **Formulas must be recalculated before Survey_Map**: openpyxl stores no cached results and Survey_Map reads Net Rent from the value, so an un-recalculated file showed no net rents in its own parser; the engine now recalculates through headless LibreOffice (merges, fills, links survive; verified with Survey_Map's parser: 11 buildings, subject detected, net rents present). First real test: Hopewell (Calgary townhomes), spec in `data/surveys/2026-11_hopewell_mahogany/` |
| 2026-11-24 | **First Hopewell test (Calgary, 6 buildings) and userscript v1.9.** First live v1.8 captures (4 Calgary pages): `units_js` works and carries the developer's FLOOR PLAN NAMES ('The Hinton ( 1 Bedroom \| 1 Bathroom)', 'Cali 1 - 1BR+Den - 1BTH', 'Blend - 2BR - 2BTH'), the same names Neil types into the Suite column; its order differs from the JSON-LD, so the engine matches each suite on beds + rent (+ sqft) and trims the name. Year Built and # of Units were ABSENT from all 4 pages (the block held only Listing ID / Parking / Visitor Parking), so they are page-dependent, not universal; the block also over-ran into 'Explore Similar Rentals' / 'Property Managed By', fixed in v1.9 with stop words and cleaned in the engine for v1.8 data. Incentives: Junction 21's offer lives in the Floor Plans block (now an engine source); the Rohit listings' offers sit in run-on description text ('New Rates + First Month FreeThese offers...', now split); Shawnee's is image-only and was entered by hand from the banner via the new `buildings.csv` incentive columns. Engine vs Neil's November survey: 4 of 5 comps reproduce with floor-plan names; differences are real market moves (Rangeview 1BR $1,375 -> $1,325, 3BR Ferrera $2,425 -> $2,350; Shawnee Longview $2,099 -> $2,199; Seton 1BR no longer listed) plus Neil's curation (he shows 4 of Shawnee's 9 plans). Sirocco came from an Oct 20 capture and is flagged stale. Userscript v1.9: each queue remembers its position, keyed on queue content (length, first and last id) so a queue loaded under v1.8 is parked correctly the first time; 'Go to #' sets a position; loading is refused while a queue runs. Tested in headless Chromium (park/resume, v1.8 migration, Go to # bounds, load-while-running, block stop words, all v1.8 cases) |
| 2026-11-24 | **Userscript v2.0: hero images, for offers that exist only in the listing photo** (Neil approved; Shawnee's "1 Month Free Rent!" banner and the Rohit listings were the cases). Keeps a 720px-wide JPEG (quality 0.72) of each listing's JSON-LD `image` in IndexedDB, read from the page's own copy when the browser allows it, otherwise requested once through `GM_xmlhttpRequest` scoped by `@connect` to the image host only. Deduped on the image URL for good: after a download the picture is dropped and the URL kept, so an unchanged photo is never stored, fetched or downloaded twice. The badge download writes `rf_images_<ts>_<n>.json` (150 images per file, `kind: rentfaster_images`) beside the detail file; the capture JSON does not grow. Off with `__rfdCfg {"images": false}`. `@grant` sandboxes `window`, so page globals are now read via `unsafeWindow`. Size: a deliberately busy 1600x970 test image came out at 57KB (76KB as base64), so a first full 750-page pass is roughly 30-55MB and later months only new or changed photos; to be re-measured on the first real run. Engine: `survey_engine.py images` writes comps' hero images to a folder for reading (by Neil or by Claude in session), and `build --images` says in the image-check flag whether the image is held. An offer read from an image is entered in `buildings.csv` (incentive columns) and flagged as entered by hand. Tested in headless Chromium against a mocked page and image server (tainted-canvas fallback, readable-image path with no extra request, downscale, cross-listing dedupe, export chunk + drop, no repeat export or fetch, opt-out, non-image-host URL never requested) plus every v1.8/v1.9 case. Test-harness note: the first run's Tampermonkey stand-in sent a request toward the real image host; the container's network blocked it, and the stand-in now serves local bytes only |
| 2026-11-24 | **Offer precedence: listing TEXT beats listing IMAGE (Neil's rule).** Neil's observation: when a listing states an offer in text, the text is usually the accurate one, and a banner often outlives the offer it advertises. Mechanism that makes image readings safe: Rentfaster image URLs carry a version hash (`18343073.v.ed9e...jpg`), so a changed banner arrives under a new URL, and every capture's JSON-LD already records which hero image it showed (`hero_of()`, no userscript change needed). Image readings now live in ONE shared log, `data/image_reads.csv` (listing_id, image_url, read_on, offer, months_free, lease_term, cash_off, read_by, notes), keyed by image URL, instead of per-survey `buildings.csv` overrides that would never expire. `resolve_offer()` rules: (1) text offer present -> text used; an image reading that disagrees is flagged for a call; (2) no text offer and a reading of the CURRENT hero image -> applied, labelled '(listing image)', flagged once older than stale_days; (3) hero image changed since the reading -> not applied, flagged to re-read; (4) a text offer existed in an earlier capture and has gone while the banner is unchanged -> not applied (likely a leftover banner), flagged for a call. The change log records every hero image change. `buildings.csv` incentive columns stay as Neil's last word for one survey (phone, secret shop) and beat both. Shawnee's banner reading moved from the Hopewell `buildings.csv` into `image_reads.csv`. `images` command marks each captured image 'already read' or 'NEEDS READING'. All five rules tested on the real Shawnee capture with variants |
| 2026-11-24 | **Nov 24 queue session reviewed (68 pages, first large live v1.8+ sample).** 17:23-18:39 UTC: 68 captured, 1 gone, 0 challenge/no_data, median gap 68s (34-152s); queue position about 231 of 749. All 68 captures carry `building`, `units_js`, `listing_js` and `floorplans`, zero capture errors, and the v1.9 stop words held (no 'Explore Similar Rentals' in parking). **Rentfaster is NOT a year-built source:** the building block showed Year Built on 1 of 68 pages and # of Units on 3 (Pets 3); labels on almost every page are only Listing ID / Parking Information / Visitor Parking. Vintage for surveys and candidate screening must come from the Inventory extract; the v1.8 capture stays (free, and catches the rare page that shows it). `units_js`: 203 suite entries, 196 with notes, `external_id` null on 34 (17%). Notes are mostly generic in Edmonton ('2 Bedroom' x18, '1 Bedroom' x17, 'Bachelor' x8), so the engine now blanks generic bed/bath labels (`GENERIC_PLAN_RE`) and bare numbers, keeps names that add information ('Jr 1 Bedroom', '1 Bedroom + Den', 'The Aspen - 1 Bedroom', 'Heritage - Junior 1 Beds'), and moves sentence-length notes (over 40 chars) to Notes because they carry the only condition evidence ('Bright 1 bedroom unit with vinyl plank flooring', 'New floor, paint and fridge!'). Some suite notes state offers ('Prices start at $1575 + 1 month free', 'INCENTIVES! ...'), so units_js notes are now an incentive source after the promo box and Floor Plans, before slogan and description. The browser store was cleared before the session, so this file is not cumulative (72 captures, 4 older). No image file came with it: v2.0 not yet in use or not yet downloaded |
| 2026-11-24 | **First real v2.0 images (3, installed at the end of the Nov 24 session): 15, 47 and 53 KB at 720px**, in line with the estimate (a 750-page first pass about 25-40MB). All three read by Claude into `data/image_reads.csv`: 373527 "Move in now and don't pay until Jan 1"; 462695 a plain exterior photo (no offer); 745242 Capital View Tower "$250 off first month's rent" if application and deposit are returned within 24 hours. Two engine additions the readings needed: (1) `offer` = 'none' records that an image was read and carries no offer, so it is never flagged for reading again (most hero images will be plain photos); (2) `months_free` = 'free_until:YYYY-MM-DD' for "don't pay until <date>" offers, whose value shrinks daily: valued at the survey's as-of date (1.25 months on Nov 24, 0.39 on Dec 20), expired and not applied after the date, flagged either way |
| 2026-11-24 | **apartments.com discovery session (Claude in Chrome, Neil's browser, Edmonton only; log in `docs/LOG_apartments_com_discovery_2026-11-24.md`).** Technically viable: `POST /api/listing-search` is a map.json equivalent (pins: listingKey, lat/long, min/max rent, ad tier, special flag bit 32; no name, beds, type or poster), readable request params, no rate headers, Akamai Bot Manager present but nothing triggered across ~3 page loads and ~45 map moves. The zoomed-out city view thins pins (31% missing); 4 one-level quadrant views plus the first-load `window.aptsState` (which holds 132 stacked listings the API never returns as pins) give a complete pull: 944 Edmonton listings at 754 locations, about 10 map moves. Overlap with the Nov 4 RentFaster pull at 60 m: 60% of apartments.com locations have a RentFaster listing, 40% of RentFaster listings have an apartments.com pin; about 299 apartments.com-only locations, +27% building coverage. Rents agree where it is the same building (0-30 m: about 39% exact, 58% within 5%; beyond 60 m exact falls to 6%, so 60 m is the cutoff), and Capital View Tower matched to the dollar and square foot on every plan, consistent with a shared syndication feed (RentFaster `?r=-RSYNC`): apartments.com adds BUILDINGS more than independent rents. Listing pages are richer on building facts (Capital View: built 1964, 115 units, 11 storeys, `lastReviewed` date) but carry no rent in JSON-LD (DOM only), and the two sites disagreed on Capital View's incentive and utilities. **Gating question, not technical: apartments.com is owned by CoStar, its terms likely prohibit systematic collection, and Demandbase identifies visits from the office network as Avison Young.** Decision pending Neil: confirm with compliance or the CoStar rep (including whether the existing CoStar subscription already provides multifamily asking rents and concessions) before any routine pull or pipeline is built. Nothing built |
| 2026-11-24 | **First full daily queue session on v2.0 (150 pages, the daily cap).** 17:23-20:51 UTC: 146 captured, 4 gone, 0 challenge/no_data/capture errors, median gap 70s; queue position about 312 of 749. 79 hero images, median 42KB (21-111KB), 3.6MB total: a full 750 pass extrapolates to roughly 18-20MB, below the earlier 25-40MB estimate. Image reading triage: 37 of the 78 unread images belong to listings whose TEXT already states an offer (text wins, so not read); the other 41 were read by Claude from labelled contact sheets (9 per sheet). **10 of 41 (24%) carried an offer that exists nowhere in the listing text**: GWL Residential 1 month free + $500 bonus and 6 months free parking + $500; $500 off first month; a Black Friday one month free with a sign-by date; three Parabelle buildings 'November free + December free' on 12 or 13 month terms (2 months, about 15-17% effective); Equiton 1 month free on 13; Midwest January rent free + $500 bonus; one month free. 31 were plain photos, recorded as 'none'. So hero images are a material incentive source, not an edge case. Added optional `valid_until` to `data/image_reads.csv`: an offer with a stated deadline stops applying after it even if the banner stays up (tested: 454900 applies Nov 24, dropped and flagged Dec 2) |
| 2026-11-25 | **Nov 25 queue session (107 log rows, 15:59-19:12 UTC): 94 captured, 9 gone, 1 skipped_held, 1 no_data, 2 challenge; queue position about 417 of 749.** First challenge stops of the project. 15:59 (296454) was a REAL Cloudflare human-verification check: the RentFaster tab had been left open overnight and the check appeared on the first page of the morning; Neil completed it himself, the queue stopped as designed and the page was captured 14s later. 16:44 fired on a `#listingNotFound` results page (the queued id 679004 was gone); the same URL logged a normal `gone` on restart at 17:50, so it was most likely a second transient check, not a detector bug, but the log row carries no title or signal to prove it. The queue was not in a dedicated window. The no_data on 777245 (JSON-LD and floor plans both present) was the localStorage quota: the cumulative store reached 246 captures, about 5.27M characters, past Chrome's roughly 5.24M-character per-origin limit, so `save()` failed and the queue then stopped on storage full. Until captures move to IndexedDB (proposed, not built): download and shift-click-clear the badge after every session. Images: 96 hero images (5.7MB). 40 belong to listings with a valued text offer (text wins); the other 56 read by Claude into `data/image_reads.csv`: 15 carry an offer, 41 none. Offers include two more Parabelle 'November + December free on 12' banners, Rideau Tower and Millcreek Village 'November free + December and January half rent' (2 months; Rideau on 13), Pinnacle 2 months free, BLIS 1 month, one month free on a 13-month lease, and two Black Friday banners whose fine print says 'advertised rents include promotional savings'. Engine: that phrase now counts as net effective (`NET_EFFECTIVE_RE`), and an image reading carrying it is applied as no deduction and flagged for a call, so the rent is not discounted twice; an image offer with no valued terms ('save up to $1,750', 'ask about our exclusive incentives') is shown, not deducted, and flagged for a call. Deposit offers ('reduced deposits from $499') are recorded but are not rent incentives. **Free parking is not valued (Neil): a parking perk in an offer is recorded in the text only, never deducted from rent.** |
| 2026-11-27 | **Nov 25 evening + Nov 26 queue sessions, and userscript v2.1.** Nov 25 finished at the 150 cap (46 more rows, 39 captured, 7 gone). Nov 26 (15:50-20:37 UTC): 150 pages, 116 captured, 33 gone, 1 redirected, 0 challenge or no_data; queue position about 614 of 749. Neil now clears the store after each download (files no longer cumulative). Every queue capture is in a detail file; every capture has its image (513194's banner was already exported Nov 24, so dedupe held). Learned: (1) **the gone rate climbs with queue age**: 3% on Nov 24, 11% Nov 25, 22% Nov 26 (Nov 4 queue, 22 days old); by priority P3 6%, P4 13%, P5 22% (P5 = new clear-rent listings, which rent fastest). Next month run the queue within about a week of the map pull, or re-prioritise P5 earlier. (2) **First live sibling redirect** (797463 -> 797466): v1.6 handling worked, capture carries `redirected_from`. (3) No challenge on Nov 26 after the two on Nov 25. **v2.1** (`tools/rf_detail_capture.user.js`): captures move from localStorage to IndexedDB (`rfd_captures`), fixing the Nov 25 storage-full stop; legacy localStorage captures migrate on first page load and the old key is removed once written; falls back to localStorage if IndexedDB cannot open; the queue waits for each page's write before navigating (`store_failed` status if a write fails); the badge download reads the whole store, so other tabs' captures are included; a `challenge` row now carries a note (which check fired, title, HTTP status, body length); Start within 12 hours of a challenge asks first (recommended: stop for the day). Tested in headless Chromium: migration and old-copy upgrade, a capture with 7MB already stored, two-tab capture and download, clear, a 4-page queue (captured, gone, captured, challenge with note), Start-after-challenge prompt, localStorage fallback; v1.9 and v2.0 suites re-run on v2.1 and pass. 157 new hero images (39 + 118) not yet read |
| 2026-11-27 | **157 hero images from the Nov 25 evening and Nov 26 sessions read.** 51 belong to listings whose text already states a valued offer (text wins, not read); the other 106 read by Claude into `data/image_reads.csv`: 7 offers, 99 none. Offers: another Parabelle 'November + December free on 12'; Ridgewood Manor 'December and January half rent' (1 month); 1 month free + free internet and cable; a '$3,600+ rent credit' with no terms (valued as $3,600 cash, term defaulted and flagged); $1,000 off if applying within 24 hours (Emerald Properties, a whole-house roommate product for groups of 3, worth checking before using as a comp); a vague 'special welcome gift' (Calgary, The Churchill); '2 months utilities free' (recorded, not valued, same as free parking). Image-only offer rate fell to 7% from 24-27% on Nov 24-25 because the later queue (P4/P5) is mostly small-landlord townhouses and infills with plain photos; banner offers cluster in managed apartment buildings |
| 2026-11-27 | **Free utilities are not valued (Neil), same as free parking.** Any free perk (parking, utilities, internet, cable, storage, heat, water, power) is kept in the incentive text and never deducted from rent. Checking this found a text-parser bug: 'N months free <perk>' was read as N months of free rent. `survey_engine.py` now cuts perk wording (`PERK_RE`) out of the offer sentence before valuing it, while the display text keeps it. 12 synthetic cases pass (e.g. '6 months free parking + $500' -> $500 only; '1 month free rent plus free internet' -> 1 month). On all 635 captured listings, 2 valuations changed, both corrections: 755252 'Up to 3 Months FREE Underground Parking' 3 months -> none; 679549 '1 month free rent + 6 months free parking' 6 months -> 1. Image readings already followed the rule (433944 parking, 612599 utilities) |
| 2026-11-27 | **First full detail pass COMPLETE: all 749 positions of `detail_queue_2026-11-04` logged** (Nov 23-27, 5 days at up to 150/day). Final per listing: 624 captured, 105 gone (14%), 16 already held, 2 no_data, 2 redirected to a sibling. Every queue capture is in a detail file and every capture has its hero image. Nov 27 session (14:46-19:19 UTC): 96 captured, 36 gone (27%, the P5 tail 23 days after the pull), 3 challenge, 1 redirect (795762 -> 805251). Detail store rebuilt from all raw detail files: 762 captures, 733 unique listings, 2,088 suite rows; on each listing's latest capture sqft on 84% of suites, `asking_ok` 93%, availability immediate 1,542 / dated 262 / No Vacancy 135 / call 53. Median asking rent per suite row (asking_ok, indicative, not building-weighted): studio $1,050 (433 sf, $2.54/sf), 1BR $1,313 (628 sf, $2.18), 2BR $1,611 (882 sf, $1.86), 3BR+ $1,950 (1,223 sf, $1.59). **Challenges are rising: 0 on Nov 23, 24 and 26, 2 on Nov 25, 3 on Nov 27**, all completed by Neil, the queue stopping each time as designed. The one v2.1 note (17:50) reads `title "Just a moment"; http=403`, a real Cloudflare check, and it fired on a `#listingNotFound` results page, as did Nov 25 16:44: 2 of 5 challenges came on the redirect after a removed listing. Neil restarted 48 seconds later on that one. Recommendation for next month: run the queue within about a week of the map pull (fewer gone pages), keep the 150 cap or lower it, and stop for the day after a challenge rather than resume. The final detail file repeats the 119 Nov 26 captures (store not cleared before v2.1 migrated it); `ingest_detail` dedupes. 100 new images, 14 belong to listings with a valued text offer, 86 not yet read |
| 2026-11-27 | **Last 86 hero images read (Nov 27 session): 3 offers, 83 none.** 449636 1 month free + free internet and cable; Shannon Green Townhomes (461503) 'November free + December and January half rent' (2 months, no term); Parabelle 484710 'December half rent' on 12 (0.5 months). Others were plain photos or flyers (one student-housing co-op placement banner, 558247, no rent offer). Every hero image from the first full pass is now read or covered by a valued text offer. Image-only offer rate across all readings in `data/image_reads.csv`: 38 of 293 images (13%), concentrated in managed apartment buildings early in the queue |
| 2026-12-02 | **[Statistics below are METRO-WIDE (all 8 municipalities), not Edmonton; see the 2026-12-03 city-scope row for Edmonton-only figures.] December map pull ingested (snapshot 2026-12-02), Edmonton + metro.** Raw file `rf_captures_2026-12-02T21-46-53-291Z.json` now lives in the companion data repo `neilmah12/rf-data` (`raw/edmonton/map/`, manifest row added; code stays here, raw data there, attach both in each cloud session). Store rebuilt in a fresh container from all raw files (Aug 11, Sep 10, Oct 2, Nov 4 x2, Dec 2); Aug-Nov property counts match earlier figures exactly (1,295 / 1,256 / 1,257 / 1,307). Dec QC: 51 draws, 4,686 raw rows, 1,282 properties, 2,702 suite types, 0 incomplete draws, 0.0% uncovered area, all Apartment + Townhouse (828 / 454). Cleanest pull since Aug; Sep stays the low-confidence month. **Nov 4 -> Dec 2:** supply 1,307 -> 1,282 (996 carried, 311 gone, 286 arrived); 591 listings present in all five snapshots. Clean cohort (direct/certain both months, same beds_lo, n=470): 64% unchanged, 30% cut, 6% raised, mean -1.4%, median cut -5.3%, median raise +5.2%, so cuts remain a persistent monthly trend. Median asking (direct/certain): 1BR $1,175 -> $1,147, 2BR $1,544 -> $1,555, 3BR $1,950 -> $1,900; studio $1,323 -> $1,073 is composition (148 -> 152 studios, small mix), not a market read. Promos: any-promo 24.2% -> 27.4%, rent_special 15.1% -> 17.6%; poster 651 holds 0% rent specials in both months, so the rise is real ex-651 (16.2% -> 18.7% rent special, any promo 19.6% -> 22.6%). Largest posters: 651 (79), 405365 (71), 25428 (66). Caveats: asking rents only; no Dec site Results counter was recorded, so the `coverage=` figure in the ingest log is the old floor metric; rebuilt store is NOT saved anywhere (data/rf_data is gitignored, Neil's Colab store stays authoritative and has not been updated with Dec by this session) |
| 2026-12-03 | **City scope rule (Neil): statistics are run per area, Edmonton by default, never pooled with suburbs.** Until now every comparison in this log (Aug to Dec, including the Nov and Dec rows) was run on the whole snapshot file, which holds Edmonton plus St. Albert, Leduc, Sherwood Park, Spruce Grove, Fort Saskatchewan, Beaumont, Stony Plain and a Devon listing, yet was labelled 'Edmonton'. Dec 2: 1,165 of 1,282 properties are Edmonton, 117 are suburbs (St. Albert 28, Leduc 23, Sherwood Park 20, Spruce Grove 20, Fort Sask 12, Beaumont 9, Stony Plain 4, Devon 1). `snapshot_compare.py` now filters on the map.json `city` column: `compare`, `load_snapshot`, `supply_series`, `campaign_posters`, `snapshot_stats` and `trend_chart` all take `city=` (default `'Edmonton'`; a name, a list, or `None` for the whole file). Suburbs on request only, e.g. `city='Sherwood Park'`. The ingest itself still stores everything (raw store unchanged). **Edmonton-only Nov 4 -> Dec 2:** supply 1,187 -> 1,165 (908 carried, 279 gone, 257 arrived); clean cohort n=425, 64% unchanged, 29% cut, 7% raised, mean -1.3%, median cut -5.3%, median raise +5.4%; median asking (direct/certain) studio $1,323 -> $1,095, 1BR $1,164 -> $1,125, 2BR $1,519 -> $1,554, 3BR $1,945 -> $1,895; any promo 24.9% -> 27.9%, rent_special 15.2% -> 17.4% (ex poster 651: 16.3% -> 18.7%). Edmonton supply by snapshot: 1,187 / 1,147 / 1,141 / 1,187 / 1,165. The metro figures differ by 0 to 3 points on rates and up to $35 on the 2BR median, so the conclusions stand but the earlier numbers were not Edmonton's. Calgary store gets the same rule (Calgary proper vs Airdrie, Cochrane, Chestermere, Okotoks, Canmore, Rocky View County). `rent_changes` and `promo_changes` in `rentfaster_ingest.py` are not city-filtered yet |
| 2026-12-03 | **First Calgary map pull ingested into a SEPARATE store** (`data/rf_data_calgary/`, gitignored like `data/rf_data/`; Neil's call, to keep Calgary out of the Edmonton supply, rent and promo series). Raw file `rf_captures_2026-12-02T22-12-44-213Z.json` is in `neilmah12/rf-data` at `raw/calgary/map/` with a manifest row (captured about 25 minutes after the Edmonton Dec file). Ingested with the existing `ingest_snapshot(..., data_dir="data/rf_data_calgary")`; the `metro_city_ids` argument is unused by the ingest, so no code change was needed. QC (`check_capture.py`): 34 draws, 6,090 raw rows, 1,561 unique properties, 3,471 suite types, 0 incomplete draws, 0.0% uncovered area, all Apartment + Townhouse, no filter drift. Cities: Calgary 1,437, Airdrie 70, Cochrane 25, Chestermere 19, Okotoks 4, Canmore 4, Rocky View County 2. Calgary city_ids seen: Calgary 1, Canmore 11, Chestermere 12, Cochrane 14, Okotoks 18, Airdrie 8, Rocky View County 10282; `check_capture.py` CITY_NAMES does not know them yet and prints `city_id=N`. Type mix: Townhouse 821 / Apartment 740 (53% Townhouse vs about 35% in Edmonton). rent_confidence: direct 1,041, blended 274, inferred 156, certain 90. Median asking (direct/certain): studio $1,200, 1BR $1,300, 2BR $1,850, 3BR $2,200. Promos: any 23.3%, rent_special 19.6%. Top posters 651 (58), 25428 (44), 405365 (42), the same three as Edmonton's top posters, so those accounts run in both cities. ONE snapshot only, so no month-over-month signals yet; the next Calgary pull is the first comparison. Caveats: asking rents only; no site Results counter recorded, so the ingest's `coverage=` is the old floor metric; the Calgary store is NOT saved anywhere (rebuild from the raw file) |
| 2026-12-03 | **Dec 3 queue session saved and its hero images read.** Files in `neilmah12/rf-data` (manifest rows added, commit 3b3bfe5): `raw/edmonton/detail/rf_detail_2026-12-03T19-28-47-639Z.json` (150 captures, 16 of them suburb listings from the pre-city-rule queue), `raw/edmonton/images/rf_images_2026-12-03T19-28-48-354Z_1.json` (145 images), `raw/edmonton/queue_log/rf_queue_log_2026-12-03T20-19-18-886Z.csv` (cumulative since Nov 23; Dec 1 to 3 rows: 171, 167 captured, 4 gone, 0 challenge). Dec queue position: P2 to P4 done, 125 of 160 P5 left. Map vs detail one day apart (Dec 2 map, Dec 3 detail) matches at both rent ends on 92% of 148 listings (blended 87%, inferred 93%, direct 97%), against 43% at 19 days in November, so the Nov gap was price movement over time, not map error. Images: 35 belong to listings whose text states a valued offer (text wins, not read), 110 read into `data/image_reads.csv`: 14 offers, 96 none. Offers: two $700 discount and one 'one month free' banners, all 'sign by Jan 1 2027' with 'advertised rents include promotional savings' (net effective, so applied as no deduction and flagged for a call); Cityvibe 2 months free; Blue Quill Garden and two Parabelle 'December free + January half rent' (1.5 months, 12 month term except Blue Quill); Parabelle 'January half rent' (0.5) and 'pay $812.50 for first 3 months' on $1,495 ($2,047.50 cash value); Midwest 'February rent free' apply by Dec 15; Harmani '15 days rent off' (0.5); a December promo 'month free' with a parking draw (parking not valued); a $500 deposit offer and two no-terms banners ('special incentives', 'signing bonus') recorded, not valued. Image-only offer rate this batch 14 of 110 (13%). Store now holds 403 readings. |
| 2026-12-04 | **Dec Edmonton detail queue COMPLETE (Dec 4 session saved, images read).** Files in `neilmah12/rf-data` (commit 2a321d8, manifest rows added): `raw/edmonton/detail/rf_detail_2026-12-04T19-17-03-097Z.json` (275 captures: 125 new Dec 4, plus the 150 from Dec 3 repeated because the store was not cleared; ingest dedupes), `raw/edmonton/images/rf_images_2026-12-04T19-17-03-299Z_1.json` (126 images, 12.5MB, all new), `raw/edmonton/queue_log/rf_queue_log_2026-12-04T19-17-04-712Z.csv` (cumulative, 1,051 rows). Session 15:37-19:17 UTC: 125 rows, 124 captured, 1 gone, median gap 65s, one 70-minute pause, no redirect, challenge or no_data. Dec queue overall (Dec 1 to 4): 296 rows, 291 captured, 5 gone (2%, queue walked within 2 days of being built versus 27% at 23 days in November), all 160 P5 pages done. About 17 Dec 1 to 2 captures (167 logged captured Dec 1 to 3 vs 150 in the Dec 3 file) are in no file seen; Neil to check for an earlier detail file. Of the 125 new captures 114 are Edmonton and 11 suburbs (last of the pre-city-rule suburb pages). Map vs detail (Dec 2 map, Dec 4 detail): 94% match at both rent ends (95% Edmonton only), nearly all `direct` P5 listings. Suites 135 rows, sqft 70% (down from 83%, townhouse-heavy batch), utilities 30%; availability Immediate 107, dated 26, call 2; 17 promo boxes, 13 text offers with valued terms. Images: 14 belong to listings with a valued text offer (not read), 112 read into `data/image_reads.csv`: 3 offers, 109 none. Offers: Cherry Hill Park Estate 'December free + January 1/2 rent' (1.5 months, no term), a Millwoods luxury townhouse '1 month free rent', and a 'Winter special $1,695/month' price banner with terms apply (recorded, not valued). Image-only offer rate 3 of 112 (3%): the P5 tail is mostly small-landlord townhouses with plain photos, same pattern as Nov 27. Store now holds 515 readings. |

## 9. Open questions

1. Step 2 geocoder: reuse existing Colab sales geocoder or build fresh against
   City of Edmonton Open Data? (Fresh recommended for Edmonton civic formats.)
2. Metro addresses outside Edmonton proper in Inventory: handle now or defer?
3. Proforma template: Neil to provide format when step 6 starts.
4. `f` field interpretation: confirm against more payloads.
5. ~~Detail-page JSON schema~~ **ANSWERED 2026-08-18** (schema.org JSON-LD, documented in Section 4) and re-documented 2026-11-04 (see Decision Log and `rentfaster_detail_ingest.py` docstring; parser variant `parse_rf_detail.py`). Still open: field population rates across a larger sample, capturing detail for the listings being underwritten, and a capture routine (currently only pages Neil happens to open).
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
8. (2026-11-24: discovery session DONE, `docs/LOG_apartments_com_discovery_2026-11-24.md`; see Decision Log. Gated on a CoStar / compliance answer before any routine use.) apartments.com (and similar non-map-first sites) explored 2026-08-04 as a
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
    rentfaster_ingest.py     <- exists (step 1, done)
    rentfaster_detail_ingest.py <- exists: listing-detail (rf_detail_*.json) -> detail_listings/suites/promos
    snapshot_compare.py      <- exists: month-over-month compare() + trend_chart(); reads ingest output only
    check_capture.py         <- exists: capture QC, run per capture file before ingest
    geocode_inventory.py     <- step 2 (not yet created)
    match_engine.py          <- step 3 (not yet created here; see companion repo)
    rent_table.py            <- step 4 (not yet created)
    signals.py               <- step 5 (not yet created; rent_changes/promo_changes
                                 currently live in rentfaster_ingest.py)
  tools/
    rf_console_capture.js    <- browser console helper: auto-saves map.json
                                 responses while Neil pans manually (2026-08-11)
  data/
    raw/<snapshot_date>/     <- monthly map.json captures, one folder per snapshot
                                 (gitignored; the original downloads are the source
                                 of truth, everything in rf_data can be rebuilt)
    rf_data/                 <- pipeline outputs (gitignored, logs kept via .gitkeep).
                                 AUTHORITATIVE COPY LIVES ON NEIL'S MACHINE/COLAB, not here
    inventory/               <- inventory xlsx (gitignored, sensitive)
  notebooks/
    rentfaster_ingest.ipynb  <- Colab notebook wrapping step 1 (imports
                                 src/rentfaster_ingest.py, so it picks up EXCLUDED_TYPES
                                 and the persistence columns once the updated module
                                 is uploaded to Colab)
  .gitignore                 <- data files, credentials
```

Note: inventory xlsx contains owner names/contact-adjacent data. Keep the repo
private and gitignore raw data files.
