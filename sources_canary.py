#!/usr/bin/env python3
"""Check every public data source the site depends on, and fail loudly.

    python3 sources_canary.py              # check, write canary.json
    python3 sources_canary.py --baseline   # record current counts as the baseline

Why this exists
---------------
Every live figure on the site is a browser-side query against a county ArcGIS
service. If a county renames a layer, reorders layer ids, or moves to a new
org, the query does not error in a way anyone sees. It returns zero rows, the
tab renders empty, and the site quietly tells investors there is nothing
happening in Rutherford County. The page looks fine. That is the dangerous
part.

This was not hypothetical when the file was written: a query against the 2040
MTP layers under the wrong org id came back with no features and no error at
all. On the site that would have shown "0 funded road projects" under a front
page whose entire thesis is buying ahead of funded infrastructure.

So: hit every source, compare against a recorded baseline, and shout when a
count collapses or the schema loses a field the site reads by name.

Exit codes: 0 all good, 1 something is broken. The workflow turns a 1 into a
GitHub issue, so a break arrives as a notification rather than as a visitor
wondering why the map is empty.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT / "canary_baseline.json"
OUT = ROOT / "canary.json"

A5 = "https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services"
S2 = "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services"

# Each entry: the url, a where clause, and the fields the site reads by name.
# A source that loses one of those fields is broken even if its count is fine.
SOURCES = {
    "rutherford_parcels": {
        "url": f"{A5}/Parcel_Data/FeatureServer/1",
        "where": "1=1",
        "fields": ["FormattedLocation", "LocationCity", "SalePrice", "SaleDate",
                   "TotalValue", "TotalFinishedArea", "YearBuilt", "CALCACRES",
                   "AccountType", "BuildingTypeDescription"],
        "used_by": "soft market, deal scan, ADU tab, address lookup",
    },
    "davidson_parcels": {
        "url": f"{S2}/Parcels_view/FeatureServer/0",
        "where": "1=1",
        "fields": ["PropAddr", "PropCity", "Zoning", "LUDesc", "TotlAppr",
                   "Acres", "SalePrice", "OwnDate", "STANPAR"],
        "used_by": "address lookup, NOOSTR gate, ADU tab, proof bar",
    },
    "davidson_permits": {
        "url": f"{S2}/Building_Permits_Issued_2/FeatureServer/0",
        "where": "Date_Issued >= CURRENT_TIMESTAMP - INTERVAL '90' DAY",
        "fields": ["Address", "City", "Permit_Type_Description",
                   "Permit_Subtype_Description", "Const_Cost", "Date_Issued",
                   "Purpose", "Parcel"],
        "used_by": "deal scan, signals, ADU tab, monthly report",
    },
    "davidson_bza": {
        "url": f"{S2}/Board_of_Zoning_Appeals_Cases_view/FeatureServer/0",
        "where": "1=1",
        "fields": ["BZA_DATE", "CASE_NUMBER", "ZONEDIST", "PURPOSE", "APPEALTYPE"],
        "used_by": "signals, deal scan",
        # Hearings legitimately empty out between dockets, so this one is
        # checked for reachability and schema, not for volume.
        "allow_zero": True,
    },
    "mtp_committed": {
        "url": f"{A5}/2040MTP/FeatureServer/3",
        "where": "1=1",
        "fields": ["Project_Nu", "RTE_NME", "PROJECT_DE", "Imp_Term"],
        "used_by": "front-page thesis counter, proof bar, nearby projects",
    },
    "mtp_planned": {
        "url": f"{A5}/2040MTP/FeatureServer/2",
        "where": "1=1",
        # Layer 2 and layer 3 do NOT share a schema. The committed layer keys
        # on Project_Nu; the planned layer has Prior_Num and Imp_Num instead.
        # Anything diffing the two has to join on route plus description.
        "fields": ["Prior_Num", "Imp_Num", "RTE_NME", "PROJECT_DE"],
        "used_by": "front-page thesis counter, nearby projects",
    },
    "rutherford_zoning": {
        "url": f"{A5}/City_Zoning_inc_Historic_Zoning_WFL1/FeatureServer/45",
        "where": "1=1",
        "fields": [],
        "used_by": "rezoning map",
    },
}

# A count may drift. These bounds catch a collapse or a layer swap, not noise.
FLOOR = 0.60      # below 60% of baseline is a break
CEILING = 2.50    # above 250% usually means the layer id now points elsewhere


def get(url: str, params: dict, timeout: int = 60) -> dict:
    full = url + "/query?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "midtn-canary/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def probe(name: str, spec: dict) -> dict:
    """-> {name, ok, count, missing_fields, error}"""
    res = {"name": name, "ok": False, "count": None,
           "missing": [], "error": None, "used_by": spec["used_by"]}
    try:
        c = get(spec["url"], {"where": spec["where"],
                              "returnCountOnly": "true", "f": "json"})
        if "error" in c:
            res["error"] = f"service error: {c['error'].get('message')}"
            return res
        if "count" not in c:
            # The classic silent failure: HTTP 200, valid JSON, no count.
            res["error"] = "no count in response — layer may have moved"
            return res
        res["count"] = c["count"]

        if spec["fields"]:
            s = get(spec["url"], {"where": spec["where"], "outFields": "*",
                                  "returnGeometry": "false",
                                  "resultRecordCount": 1, "f": "json"})
            feats = s.get("features") or []
            if not feats and not spec.get("allow_zero"):
                res["error"] = "count returned rows but no feature came back"
                return res
            if feats:
                have = set(feats[0].get("attributes", {}))
                res["missing"] = [f for f in spec["fields"] if f not in have]
        res["ok"] = not res["missing"]
        if res["missing"]:
            res["error"] = "missing field(s): " + ", ".join(res["missing"])
    except urllib.error.HTTPError as e:
        res["error"] = f"HTTP {e.code}"
    except urllib.error.URLError as e:
        res["error"] = f"unreachable: {e.reason}"
    except (TimeoutError, json.JSONDecodeError) as e:
        res["error"] = f"{type(e).__name__}: {e}"
    return res


def write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", action="store_true",
                    help="record current counts as the expected baseline")
    args = ap.parse_args()

    base = json.loads(BASELINE.read_text()) if BASELINE.exists() else {}
    results, broken = [], []

    for name, spec in SOURCES.items():
        r = probe(name, spec)
        want = base.get(name, {}).get("count")

        if r["ok"] and want and r["count"] is not None:
            lo, hi = want * FLOOR, want * CEILING
            if r["count"] == 0 and not spec.get("allow_zero"):
                r["ok"] = False
                r["error"] = f"returned 0 rows, baseline was {want:,}"
            elif not (lo <= r["count"] <= hi):
                r["ok"] = False
                r["error"] = (f"count {r['count']:,} is outside "
                              f"{lo:,.0f}–{hi:,.0f} (baseline {want:,})")

        results.append(r)
        mark = "ok  " if r["ok"] else "FAIL"
        drift = ""
        if want and r["count"] is not None and want:
            drift = f"  ({r['count']/want-1:+.1%} vs baseline)"
        print(f"  {mark} {name:<22} {str(r['count'] or '—'):>9}{drift}")
        if not r["ok"]:
            print(f"       {r['error']}")
            print(f"       breaks: {r['used_by']}")
            broken.append(r)

    if args.baseline:
        write(BASELINE, {r["name"]: {"count": r["count"]} for r in results
                         if r["count"] is not None})
        print(f"\n  baseline recorded for {sum(1 for r in results if r['count'] is not None)} sources")
        return 0

    write(OUT, {"checked": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "ok": not broken, "sources": results})

    if broken:
        print(f"\n  {len(broken)} source(s) broken — the site is showing empty or wrong data")
        return 1
    print(f"\n  all {len(results)} sources healthy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
