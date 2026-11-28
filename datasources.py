#!/usr/bin/env python3
"""
MIDTN Deal Desk — public data source client.

Every endpoint below was probed live and confirmed working. Nothing here is
scraped: these are published ArcGIS REST services intended for public query,
served with open CORS. No key, no account, no rate limit encountered.

IMPORTANT — Nashville is no longer Socrata. data.nashville.gov migrated to
ArcGIS Hub, so any code or tutorial referencing /api/views.json or a Socrata
dataset id is dead. These are the current services.

Verified 2026-08-12:
  Davidson parcels ........ 286,871 rows
  Davidson permits ........  28,567 rows, current to yesterday
  Davidson BZA cases ......      81 rows, includes FUTURE hearing dates
  Rutherford parcels ...... 122,874 rows
  TN statewide parcels .... 2,140,056 rows (all 95 counties)
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = {"User-Agent": "midtn-dealdesk/1.0 (public records aggregation)"}

# ── source registry ──────────────────────────────────────────────

SOURCES = {
    "davidson_parcels": {
        "label": "Davidson County parcels (assessor)",
        "url": "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/Parcels_view/FeatureServer/0",
        "rows": 286_871,
        "key_fields": ["PropAddr", "Owner", "OwnDate", "SalePrice", "TotlAppr",
                       "LandAppr", "ImprAppr", "Zoning", "LUDesc", "Acres",
                       "OwnCity", "PropCity", "Lat", "Lon"],
        "why": ("The single most valuable source in the stack. SalePrice + OwnDate "
                "give the basis multiple. Zoning gives the NOOSTR gate. OwnCity vs "
                "PropCity flags absentee owners. TotlAppr gives assessed-vs-ask."),
    },
    "davidson_permits": {
        "label": "Davidson County building permits issued",
        "url": "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/Building_Permits_Issued_2/FeatureServer/0",
        "rows": 28_567,
        "key_fields": ["Permit__", "Permit_Type_Description", "Address",
                       "Const_Cost", "Date_Issued", "Parcel", "Purpose"],
        "why": ("Permit velocity by corridor. Const_Cost lets you weight by dollars "
                "rather than counts, so one large project does not read the same as "
                "twenty water heaters."),
    },
    "davidson_bza": {
        "label": "Davidson County Board of Zoning Appeals cases",
        "url": "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/Board_of_Zoning_Appeals_Cases_view/FeatureServer/0",
        "rows": 81,
        "key_fields": ["CASE_NUMBER", "BZA_DATE", "ZONEDIST", "APPEALTYPE",
                       "BZAACTION_DESC", "PURPOSE", "APN", "OWN_NAME"],
        "why": ("Forward-looking. BZA_DATE carries scheduled future hearings, so you "
                "can see what is pending before it is decided. Small table, high "
                "signal — read all of it every sync."),
    },
    "davidson_permit_apps": {
        "label": "Davidson County building permit applications",
        "url": "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services/Building_Permit_Applications_Feature_Layer_view/FeatureServer/0",
        "rows": None,
        "key_fields": [],
        "why": "Applications lead issued permits. Earlier signal, lower certainty.",
    },
    "rutherford_parcels": {
        "label": "Rutherford County parcels (assessor)",
        "url": "https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services/Parcel_Data/FeatureServer/1",
        "rows": 122_874,
        # Field names verified by population rate, not by guessing from the
        # schema. Two traps here, both of which silently return empty results:
        #   STREETADDRESS  0% populated -> use FormattedLocation
        #   ZONING         0% populated -> use the separate zoning service
        #   DEEDACRES     10% populated -> use CALCACRES
        "key_fields": ["FormattedLocation", "LocationCity", "LocationZip",
                       "Owner1", "MailingAddress", "SaleDate", "SalePrice",
                       "Grantor", "Grantee", "LegalReference",
                       "TotalValue", "TotalLandValue", "TotalBuildingValue",
                       "TotalAssessedValue", "YearBuilt", "CALCACRES",
                       "AppraisalArea", "AccountType", "ImprovedStatus", "ParcelID"],
        "empty_fields": ["STREETADDRESS", "ZONING"],
        "why": ("Richer than Davidson in one respect: Grantor and Grantee name both "
                "deed parties, and AppraisalArea gives a ready-made submarket label "
                "(e.g. 'M24 - West Murfreesboro'). Carries no usable zoning — join "
                "to rutherford_zoning for that."),
    },
    "rutherford_zoning": {
        "label": "Murfreesboro zoning (current)",
        "url": "https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services/City_Zoning_inc_Historic_Zoning_WFL1/FeatureServer/45",
        "rows": 4_346,
        "key_fields": ["SubZoning", "GenZoning", "ACRES", "ParcelType"],
        "why": ("Current zoning polygons. SubZoning carries the real district codes — "
                "RS-15, RS-10, RM-16, PRD, PCD, CL, RD, CF."),
    },
    "rutherford_zoning_history": {
        "label": "Murfreesboro zoning — 43 dated historical snapshots",
        "url": "https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services/City_Zoning_inc_Historic_Zoning_WFL1/FeatureServer",
        "rows": None,
        "key_fields": ["SubZoning", "GenZoning"],
        "why": ("The most valuable thing found in this whole survey. Layers 0-43 are "
                "dated zoning snapshots from 2003 to 2023; layer 45 is current. Diff "
                "any two and you get every parcel that changed district between those "
                "dates — i.e. real rezoning history. This is what replaces the "
                "synthetic surface behind the heat map."),
        "layers_note": "Layer 45 = current. Layer 43 = 2023-03-23. Layers 0-42 = 2003-2022.",
    },
    "tn_parcels": {
        "label": "Tennessee statewide property boundaries",
        "url": "https://services1.arcgis.com/YuVBSS7Y1of2Qud1/arcgis/rest/services/Tennessee_Property_Boundaries_Public_Use/FeatureServer/0",
        "rows": 2_140_056,
        "key_fields": ["PARCELID", "ADDRESS", "OWNER", "COUNTY_NAME", "DEEDAC"],
        "why": ("Statewide fallback covering all 95 counties — Wilson, Williamson, "
                "Sumner, Coffee. Thinner schema (no sale price), so use it for "
                "coverage, not for scoring."),
    },
}

# The 29 Davidson districts where a new non-owner-occupied STR permit can issue.
# Anything outside this list scores STR = 0. This is a gate, not a factor.
NOOSTR_DISTRICTS = [
    "MUN", "MUN-A", "MUL", "MUL-A", "MUG", "MUG-A", "MUI", "MUI-A", "OG",
    "OR20", "OR20-A", "OR40", "OR40-A", "ORI", "ORI-A",
    "CN", "CN-A", "CL", "CL-A", "CS", "CS-A", "CA", "CF",
    "DTC", "SCN", "SCC", "SCR",
]


# ── client ───────────────────────────────────────────────────────

class ArcGISError(RuntimeError):
    pass


def query(source: str, *, where: str = "1=1", fields: str = "*",
          order: str | None = None, limit: int = 100, offset: int = 0,
          count_only: bool = False, distinct: bool = False,
          geometry: bool = False, timeout: int = 60) -> dict:
    """Query a registered source. Returns the raw ArcGIS response."""
    if source not in SOURCES:
        raise KeyError(f"unknown source '{source}' — known: {', '.join(SOURCES)}")

    params = {
        "f": "json",
        "where": where,
        "outFields": fields,
        "returnGeometry": "true" if geometry else "false",
    }
    if count_only:
        params["returnCountOnly"] = "true"
    else:
        # maxRecordCount is 2000 on these services; asking for more silently
        # truncates rather than erroring, which is a quiet way to lose data.
        params["resultRecordCount"] = min(limit, 2000)
        if offset:
            params["resultOffset"] = offset
        if order:
            params["orderByFields"] = order
        if distinct:
            params["returnDistinctValues"] = "true"

    url = SOURCES[source]["url"] + "/query?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)

    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.load(resp)
            if "error" in data:
                raise ArcGISError(data["error"].get("message", "unknown"))
            return data
        except ArcGISError:
            raise  # a query error will not fix itself on retry
        except Exception as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise ArcGISError(f"{source}: {last}")


def rows(source: str, **kw) -> list[dict]:
    """Query and return just the attribute dicts."""
    return [f["attributes"] for f in query(source, **kw).get("features", [])]


def count(source: str, where: str = "1=1") -> int:
    return int(query(source, where=where, count_only=True).get("count", 0))


def page_all(source: str, *, where: str = "1=1", fields: str = "*",
             page: int = 2000, cap: int = 20_000, on_page=None) -> list[dict]:
    """Page through a result set.

    `cap` exists on purpose. Davidson parcels is 286k rows; pulling it whole is
    rarely what you want and always slow. Raise it deliberately, not by accident.
    """
    out, offset = [], 0
    while len(out) < cap:
        batch = rows(source, where=where, fields=fields,
                     limit=min(page, cap - len(out)), offset=offset)
        if not batch:
            break
        out.extend(batch)
        offset += len(batch)
        if on_page:
            on_page(len(out))
        if len(batch) < page:
            break
    return out


# ── derived metrics ──────────────────────────────────────────────

def epoch_to_date(ms) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def noostr_eligible(zoning: str | None) -> bool:
    """Binary gate. Not a score, not a factor — a gate."""
    return (zoning or "").strip().upper() in NOOSTR_DISTRICTS


def basis_multiple(ask: float | None, paid: float | None) -> float | None:
    """Ask ÷ what the seller actually paid.

    Returns None rather than a number when paid is missing or nominal. A $0 or
    $1 deed is a transfer, not a sale — quitclaim, family, foreclosure — and
    dividing by it produces a spectacular ratio that means nothing.
    """
    if not ask or not paid or paid < 1000:
        return None
    return round(ask / paid, 2)


def absentee(owner_city: str | None, prop_city: str | None) -> bool:
    oc = (owner_city or "").strip().upper()
    pc = (prop_city or "").strip().upper()
    return bool(oc and pc and oc != pc)


def hold_years(own_date_ms) -> float | None:
    if not own_date_ms:
        return None
    then = datetime.fromtimestamp(own_date_ms / 1000, timezone.utc)
    return round((datetime.now(timezone.utc) - then).days / 365.25, 1)


# ── self-test ────────────────────────────────────────────────────

def selftest() -> int:
    print("\n  MIDTN data sources — connectivity check")
    print(f"  {'─' * 62}")
    bad = 0
    for key, meta in SOURCES.items():
        try:
            n = count(key)
            expected = meta.get("rows")
            drift = ""
            if expected and abs(n - expected) / max(expected, 1) > 0.25:
                drift = f"  (was {expected:,} at last verify)"
            print(f"  [ ok ] {meta['label'][:44]:<46}{n:>10,}{drift}")
        except Exception as exc:
            bad += 1
            print(f"  [FAIL] {meta['label'][:44]:<46}{str(exc)[:24]}")
    print()
    return bad


if __name__ == "__main__":
    import sys
    sys.exit(1 if selftest() else 0)
