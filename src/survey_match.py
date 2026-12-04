"""
Match a project list (Zonda, or any CSV with project + address) to Rentfaster listings
=====================================================================================
Reads the stored map snapshot (snapshots.csv), the detail captures and the Inventory
extract. Makes NO requests. Writes, into a survey folder:

  matches.csv        accepted matches (exact civic address, or distinctive name inside the SW box)
  match_review.csv   candidates that need a person: near-miss civic number, pin within RADIUS_M
                     of an accepted match, name-only hit with a different address, shared address
  project_status.csv one row per project: how many accepted / review listings, RF manager, Inventory hit
  buildings.csv      survey_engine input: one row per accepted listing (add review rows after confirming)
  detail_queue_survey_<slug>.csv   userscript queue (accepted P1, review P2); listings with a detail
                     capture newer than FRESH_DAYS are left out and listed in queue_skipped.csv

Rules (Neil, 2026-12-04): address proposes, name corroborates, pin only ever goes to review. Pins
need an anchor, because Zonda gives no coordinates and the Inventory has none: the anchor is the
centroid of the project's own accepted listings.

Usage: python3 src/survey_match.py <survey_dir> <snapshots.csv> [--inventory X.csv] [--detail-dir DIR] [--asof YYYY-MM-DD]
"""
import argparse
import csv
import json
import math
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

RADIUS_M = 150
FRESH_DAYS = 7
BASE = "https://www.rentfaster.ca"
SW_BOX = dict(lat_max=53.47, lon_max=-113.43)        # south-west Edmonton, loose
ABBR = {"ROAD": "RD", "STREET": "ST", "AVENUE": "AVE", "BOULEVARD": "BLVD", "DRIVE": "DR", "CRESCENT": "CRES",
        "SOUTHWEST": "SW", "NORTHWEST": "NW", "SOUTHEAST": "SE", "NORTHEAST": "NE", "SOUTH": "S", "NORTH": "N",
        "LINK": "LINK", "TRAIL": "TR", "WAY": "WAY", "COURT": "CRT", "CHAPELLE": "CHAPPELLE", "RED": "RD",
        "BLVD.": "BLVD", "BOULEVAR": "BLVD", "BOULEVARD": "BLVD"}
GENERIC = {"THE", "AT", "OF", "AND", "TOWNHOMES", "TOWNHOME", "TOWNS", "TOWN", "TOWNHOUSES", "VILLAS", "WAY", "ON",
           "EAST", "WEST", "NORTH", "SOUTH", "RESIDENCES", "LIVING", "PLACE", "HEIGHTS", "LANDING", "VILLAGE",
           # place names: a title that says "Chappelle" names a neighbourhood, not a project
           "CHAPPELLE", "CALLAGHAN", "GLENRIDDING", "HERITAGE", "VALLEY", "ALLARD", "DESROCHERS", "CREEKWOOD",
           "RAVINE", "PARKSIDE", "PARK", "SIDE", "DANIELS", "CHALMERS", "MANN", "AVENUE", "EDMONTON"}


def norm_addr(a):
    a = re.sub(r"[.,#]", " ", str(a or "").upper())
    a = re.sub(r"\b(\d+)(ST|ND|RD|TH)\b", r"\1", a)
    toks = [ABBR.get(t, t) for t in a.split()]
    return toks


def civic_street(a):
    t = norm_addr(a)
    n = next((x for x in t if re.fullmatch(r"\d+[A-Z]?", x)), "")
    rest = [x for x in t if x != n and x not in ("SW", "NW", "SE", "NE", "S", "N", "E", "W")]
    return n, " ".join(rest)


def hav(a, b, c, d):
    p = math.pi / 180
    x = math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
    return 12742000 * math.asin(math.sqrt(x))


def name_tokens(name):
    return [t for t in re.findall(r"[A-Z0-9]+", name.upper()) if t not in GENERIC and len(t) > 1]


def name_hit(name, text):
    """All distinctive tokens of the project name appear in the listing title."""
    nt = name_tokens(name)
    if not nt:
        return False
    tt = set(re.findall(r"[A-Z0-9]+", str(text).upper()))
    return all(t in tt for t in nt)


def load_detail_dates(detail_dir):
    last = {}
    for f in sorted(Path(detail_dir).glob("rf_detail_*.json")):
        for c in json.load(open(f)).get("captures", []):
            lid, ts = str(c.get("listing_id")), str(c.get("ts", ""))[:10]
            if lid and ts > last.get(lid, ""):
                last[lid] = ts
    return last


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("survey_dir")
    ap.add_argument("snapshots")
    ap.add_argument("--inventory")
    ap.add_argument("--detail-dir")
    ap.add_argument("--asof", default=date.today().isoformat())
    ap.add_argument("--slug", default="chappelle")
    a = ap.parse_args(argv)
    D = Path(a.survey_dir)
    asof = datetime.strptime(a.asof, "%Y-%m-%d").date()

    z = pd.read_csv(D / "zonda_projects.csv", dtype=str)
    z = z[z.in_scope == "Y"].reset_index(drop=True)
    s = pd.read_csv(a.snapshots, dtype={"listing_id": str, "user_id": str})
    s = s[(s.city == "Edmonton") & (s.latitude < SW_BOX["lat_max"]) & (s.longitude < SW_BOX["lon_max"])].copy()
    s["civic"], s["street"] = zip(*s.address_slug.map(civic_street)) if len(s) else ([], [])
    last = load_detail_dates(a.detail_dir) if a.detail_dir else {}

    inv = pd.read_csv(a.inventory, dtype=str) if a.inventory else None
    if inv is not None:
        inv["civic"], inv["street"] = zip(*inv["Address (Normalized)"].map(civic_street))

    # address groups shared by several Zonda projects (VUE East and West are both 5250 Chappelle Road)
    z["civic"], z["street"] = zip(*z.address.map(civic_street))
    shared = z.groupby(["civic", "street"]).project.transform("count") > 1

    acc, rev, status = [], [], []
    taken = {}                                    # listing_id -> project
    for i, p in z.iterrows():
        mine = []
        # 1 exact civic + street
        ex = s[(s.civic == p.civic) & (s.street == p.street)]
        for _, r in ex.iterrows():
            mine.append((r, "address", "high"))
        # 2 distinctive name in title, SW box, and not already exact
        for _, r in s[~s.listing_id.isin(ex.listing_id)].iterrows():
            if name_hit(p.project, r.title) and len(name_tokens(p.project)) >= 1 and \
                    (r.street == p.street or r.community in (p.neighbourhood, "Creekwood Chappelle")):
                rev.append(dict(project=p.project, listing_id=r.listing_id, basis="name in title, other address",
                                note=f"{r.address_slug}", r=r))
        # near-miss: same street, same parity, civic within 4 (or digit transposition)
        for _, r in s[(s.street == p.street) & ~s.listing_id.isin(ex.listing_id)].iterrows():
            try:
                d = abs(int(re.sub(r"\D", "", r.civic)) - int(re.sub(r"\D", "", p.civic)))
                same_par = int(re.sub(r"\D", "", r.civic)) % 2 == int(re.sub(r"\D", "", p.civic)) % 2
            except ValueError:
                continue
            trans = sorted(r.civic) == sorted(p.civic) and r.civic != p.civic
            if (same_par and 0 < d <= 4) or trans:
                rev.append(dict(project=p.project, listing_id=r.listing_id,
                                basis="civic transposition" if trans else f"civic near-miss ({d})",
                                note=r.address_slug, r=r))
        for r, basis, conf in mine:
            acc.append(dict(project=p.project, listing_id=r.listing_id, basis=basis, confidence=conf,
                            shared_address="Y" if shared[i] else "", r=r))
            taken.setdefault(r.listing_id, []).append(p.project)
        # 3 pin within RADIUS of the project's own exact matches
        if len(ex):
            la, lo = ex.latitude.mean(), ex.longitude.mean()
            for _, r in s.iterrows():
                if r.listing_id in set(ex.listing_id):
                    continue
                if r.type not in ("Townhouse", "Apartment"):
                    continue
                if hav(la, lo, r.latitude, r.longitude) <= RADIUS_M:
                    rev.append(dict(project=p.project, listing_id=r.listing_id,
                                    basis=f"pin within {RADIUS_M} m of project",
                                    note=f"{r.address_slug} ({hav(la, lo, r.latitude, r.longitude):.0f} m)", r=r))

    # a shared address means one listing serves several projects: keep one row, name both
    A = pd.DataFrame([{k: v for k, v in x.items() if k != "r"} | dict(
        title=x["r"].title, address=x["r"].address_slug, link=x["r"].link, user_id=x["r"].user_id,
        community=x["r"].community, type=x["r"].type, n_suite_types=x["r"].n_suite_types,
        beds=f"{x['r'].beds_lo:g}-{x['r'].beds_hi:g}", price=f"{x['r'].price_lo:g}-{x['r'].price_hi:g}",
        lat=x["r"].latitude, lon=x["r"].longitude, listed=x["r"].listed_date) for x in acc])
    R = pd.DataFrame([{k: v for k, v in x.items() if k != "r"} | dict(
        title=x["r"].title, address=x["r"].address_slug, link=x["r"].link, user_id=x["r"].user_id,
        community=x["r"].community, type=x["r"].type, beds=f"{x['r'].beds_lo:g}-{x['r'].beds_hi:g}",
        price=f"{x['r'].price_lo:g}-{x['r'].price_hi:g}") for x in rev]).drop_duplicates(["project", "listing_id"])
    if len(A):
        R = R[~R.set_index(["project", "listing_id"]).index.isin(A.set_index(["project", "listing_id"]).index)]
    if len(A):   # a listing already accepted for another project is not a candidate for this one
        R = R[~R.listing_id.isin(set(A.listing_id))]
    A.to_csv(D / "matches.csv", index=False)
    R.to_csv(D / "match_review.csv", index=False)

    # Inventory hit per project
    def inv_hit(p):
        if inv is None:
            return "", "", ""
        h = inv[(inv.civic == p.civic) & (inv.street == p.street)]
        if not len(h) and len(name_tokens(p.project)) >= 2:
            h = inv[inv["Property Name"].fillna("").map(lambda n: bool(n) and name_hit(p.project, n))]
        if not len(h):
            return "", "", ""
        h = h.iloc[0]
        return h["Property Name"] if pd.notna(h["Property Name"]) else "", h["Year Built"], h["Number of Units"]

    for _, p in z.iterrows():
        m = A[A.project == p.project] if len(A) else A
        rv = R[R.project == p.project]
        n, y, u = inv_hit(p)
        status.append(dict(project=p.project, address=p.address, neighbourhood=p.neighbourhood,
                           rf_accepted=len(m), rf_review=len(rv), rf_posters=",".join(sorted(set(m.user_id))) if len(m) else "",
                           inventory_name=n, inventory_year=y, inventory_units=u,
                           result="matched" if len(m) else ("review only" if len(rv) else "NOT ON RENTFASTER (call + website)")))
    pd.DataFrame(status).to_csv(D / "project_status.csv", index=False)

    # buildings.csv for survey_engine (one row per accepted listing, first project wins the label)
    cols = ["role", "rentfaster", "building_name", "area", "address", "product", "year_built", "developer", "notes",
            "incentive", "months_free", "lease_term", "cash_off"]
    seen, brow = set(), []
    for _, m in A.iterrows() if len(A) else []:
        if m.listing_id in seen:
            continue
        seen.add(m.listing_id)
        names = " / ".join(sorted(set(A[A.listing_id == m.listing_id].project)))
        p = z[z.project == m.project].iloc[0]
        brow.append({"role": "comp", "rentfaster": BASE + m.link, "building_name": names,
                     "area": p.neighbourhood, "address": m.address, "product": m.type,
                     "year_built": str(p.first_occupancy)[:4], "developer": "", "notes": f"Zonda #{p.zonda_no}; {m.basis}"})
    with open(D / "buildings.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols, lineterminator="\r\n")
        w.writeheader()
        w.writerows(brow)

    # queue: accepted P1, review P2; fresh detail captures skipped
    q, skipped = [], []
    for lid, link, pri in [(x.listing_id, x.link, 1) for _, x in A.iterrows()] + \
                          [(x.listing_id, x.link, 2) for _, x in R.iterrows()]:
        if any(r["listing_id"] == lid for r in q):
            continue
        age = (asof - datetime.strptime(last[lid], "%Y-%m-%d").date()).days if lid in last else None
        row = dict(listing_id=lid, url=BASE + link, priority=pri)
        (skipped if age is not None and age <= FRESH_DAYS else q).append(row | ({"last_capture": last.get(lid, ""), "age_days": age} if age is not None and age <= FRESH_DAYS else {}))
    with open(D / f"detail_queue_survey_{a.slug}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["listing_id", "url", "priority"], extrasaction="ignore", lineterminator="\r\n")
        w.writeheader()
        w.writerows(q)
    pd.DataFrame(skipped).to_csv(D / "queue_skipped.csv", index=False)
    print(f"accepted {len(A)} listings / {A.listing_id.nunique() if len(A) else 0} unique; review {len(R)}; "
          f"queue {len(q)} (P1 {sum(r['priority']==1 for r in q)}, P2 {sum(r['priority']==2 for r in q)}); "
          f"fresh-skipped {len(skipped)}")
    print(pd.DataFrame(status)[["project", "rf_accepted", "rf_review", "inventory_name", "result"]].to_string())


if __name__ == "__main__":
    main()
