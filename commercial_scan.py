#!/usr/bin/env python3
"""Weekly commercial and industrial scan for Rutherford and Davidson.

    python3 commercial_scan.py            # scan, write the page
    python3 commercial_scan.py --dry-run  # pull and print, write nothing

Why this is separate from daily_deals.py
----------------------------------------
The daily scan is a residential instrument. It ranks on sale-to-assessed and
reports medians per house. None of that describes a commercial asset: an
office building and a warehouse on the same ratio tell you nothing, because
the number that matters is dollars per square foot for the building class and
dollars per acre for the land.

Commercial also moves at a different cadence. Rutherford records roughly
eighteen commercial and industrial sales a month, so a daily page would be
empty six days in seven. Weekly is the honest interval.

Two sections:

  Comps      commercial and industrial sales by classification, with $/SF
             and $/acre, which is what an offer is actually built from.

  Corridors  projects in the 2040 Metropolitan Transportation Plan that have
             moved from recommended to committed since the last snapshot.
             The front page argues for buying ahead of funded infrastructure;
             this is the part that tells you when funding actually lands.
             A project is committed when the county has budgeted it, and that
             is a different event from the plan recommending it.

No model call and no API key. Public county services only.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import statistics
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
OUTDIR = ROOT / "blog" / "commercial"
SNAP = ROOT / "mtp_snapshot.json"
TZ = ZoneInfo("America/Chicago")

A5 = "https://services5.arcgis.com/A5C0MR9xfkxVRwat/arcgis/rest/services"
S2 = "https://services2.arcgis.com/HdTo6HJqh92wn4D8/arcgis/rest/services"
RUT = f"{A5}/Parcel_Data/FeatureServer/1"
DAV = f"{S2}/Parcels_view/FeatureServer/0"
MTP_PLANNED = f"{A5}/2040MTP/FeatureServer/2"
MTP_COMMITTED = f"{A5}/2040MTP/FeatureServer/3"

# Same non-arms-length guard the rest of the site uses. It matters more here:
# commercial deeds carry more entity-to-entity transfers at nominal value.
LO, HI = 0.55, 1.90

DAV_COMMERCIAL = [
    "OFFICE BLDG (ONE OR TWO STORIES)", "OFFICE BLDG (3 OR MORE STORIES)",
    "MEDICAL OFFICE (ONE OR TWO STORIES)", "MEDICAL OFFICE (THREE STORIES OR GREATER)",
    "ONE STORY GENERAL RETAIL STORE", "SHOPPING CENTER", "DEPARTMENT STORE",
    "LIGHT MANUFACTURING", "HEAVY MANUFACTURING", "MINI WAREHOUSE",
    "AUTO REPAIR/BODY SHOP", "HOTEL/MOTEL",
]


def log(m: str) -> None:
    print(f"[{datetime.now(TZ):%Y-%m-%d %H:%M:%S %Z}] {m}", flush=True)


def q(url: str, **params) -> list[dict]:
    """Paged query. The services cap a response at 2,000 rows and return the
    cap silently, which skews any median taken from the result."""
    params.setdefault("f", "json")
    params.setdefault("returnGeometry", "false")
    out, offset = [], 0
    while offset < 8000:
        p = dict(params, resultRecordCount=2000, resultOffset=offset)
        full = url + "/query?" + urllib.parse.urlencode(p)
        req = urllib.request.Request(full, headers={"User-Agent": "midtn-commercial/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            log(f"  query failed: {type(e).__name__}: {e}")
            return out
        if "error" in d:
            log(f"  service error: {d['error'].get('message')}")
            return out
        rows = [f["attributes"] for f in d.get("features", [])]
        out += rows
        if len(rows) < 2000:
            break
        offset += 2000
    return out


def ms_to_date(ms):
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, timezone.utc).date()


# ── comps ────────────────────────────────────────────────────────────

def rutherford_commercial(days: int) -> list[dict]:
    rows = q(RUT,
             where=("AccountType IN ('08 - Commercial','09 - Industrial',"
                    "'Comm - Commercial - STR') AND SalePrice > 100000 "
                    "AND TotalValue > 50000 AND SaleDate >= "
                    f"CURRENT_TIMESTAMP - INTERVAL '{days}' DAY"),
             outFields=("FormattedLocation,LocationCity,SalePrice,SaleDate,TotalValue,"
                        "TotalFinishedArea,CALCACRES,YearBuilt,AccountType,"
                        "BuildingTypeDescription"),
             orderByFields="SaleDate DESC")
    out = []
    for a in rows:
        tv, sp = a.get("TotalValue"), a.get("SalePrice")
        if not tv or not sp:
            continue
        r = sp / tv
        if not (LO <= r <= HI):
            continue
        out.append({
            "county": "Rutherford",
            "addr": (a.get("FormattedLocation") or "").title(),
            "city": (a.get("LocationCity") or "").title(),
            "kind": (a.get("AccountType") or "").split(" - ")[-1],
            "building": a.get("BuildingTypeDescription"),
            "price": sp, "assessed": tv, "ratio": r,
            "sf": a.get("TotalFinishedArea") or 0,
            "improved": (a.get("TotalFinishedArea") or 0) > 400,
            "acres": a.get("CALCACRES") or 0,
            "year": a.get("YearBuilt"),
            "date": ms_to_date(a.get("SaleDate")),
        })
    return out


def davidson_commercial(days: int) -> list[dict]:
    inlist = ",".join("'" + v.replace("'", "''") + "'" for v in DAV_COMMERCIAL)
    rows = q(DAV,
             where=(f"LUDesc IN ({inlist}) AND SalePrice > 100000 "
                    f"AND TotlAppr > 50000 AND OwnDate >= "
                    f"CURRENT_TIMESTAMP - INTERVAL '{days}' DAY"),
             outFields=("PropAddr,PropCity,SalePrice,OwnDate,TotlAppr,Acres,"
                        "LUDesc,Zoning,ImprAppr,LandAppr"),
             orderByFields="OwnDate DESC")
    out = []
    for a in rows:
        tv, sp = a.get("TotlAppr"), a.get("SalePrice")
        if not tv or not sp:
            continue
        r = sp / tv
        if not (LO <= r <= HI):
            continue
        out.append({
            "county": "Davidson",
            "addr": (a.get("PropAddr") or "").title(),
            "city": (a.get("PropCity") or "").title(),
            "kind": a.get("LUDesc") or "",
            "building": a.get("Zoning"),
            "price": sp, "assessed": tv, "ratio": r,
            # Davidson carries no building size, so improvement value is what
            # separates a building from dirt. Without this every Davidson row
            # counted as land and a three-storey office produced a
            # $7,460,317/acre "land comp".
            "sf": 0,
            "improved": (a.get("ImprAppr") or 0) > 10000,
            "acres": a.get("Acres") or 0, "year": None,
            "date": ms_to_date(a.get("OwnDate")),
        })
    return out


def by_class(deals: list[dict]) -> list[dict]:
    """Per-class medians. $/SF where a building size exists, $/acre otherwise —
    never both from the same row, because a warehouse on ten acres would
    otherwise show a land price that belongs to the dirt and a building price
    that belongs to the roof, and the two are not comparable."""
    groups: dict[str, list] = {}
    for d in deals:
        groups.setdefault(d["kind"] or "unclassified", []).append(d)
    out = []
    for k, g in sorted(groups.items()):
        if len(g) < 3:
            continue
        # $/SF from rows that have a building. $/acre ONLY from rows that do
        # not — those are land sales. Taking both from the same row gave a
        # three-storey office on a third of an acre a $10,000,000/acre "land
        # price", which is arithmetic, not a comp.
        psf = [d["price"] / d["sf"] for d in g if d["sf"] > 400]
        pac = [d["price"] / d["acres"] for d in g
               if d["acres"] >= 0.25 and not d.get("improved")]
        out.append({
            "kind": k, "n": len(g),
            "median": statistics.median(d["price"] for d in g),
            "ratio": statistics.median(d["ratio"] for d in g),
            "psf": statistics.median(psf) if len(psf) >= 3 else None,
            "pac": statistics.median(pac) if len(pac) >= 3 else None,
        })
    out.sort(key=lambda x: -x["n"])
    return out


# ── corridors ────────────────────────────────────────────────────────

def mtp_key(a: dict) -> str:
    """Layers 2 and 3 do not share a schema — the committed layer keys on
    Project_Nu, the planned layer on Prior_Num and Imp_Num — so the only
    join available across them is route plus description."""
    return (f"{(a.get('RTE_NME') or '').strip().upper()}|"
            f"{(a.get('PROJECT_DE') or '').strip().upper()}")


def mtp_state() -> dict:
    planned = q(MTP_PLANNED, where="1=1", outFields="RTE_NME,PROJECT_DE,LENGTH")
    committed = q(MTP_COMMITTED, where="1=1",
                  outFields="RTE_NME,PROJECT_DE,Project_Nu,LENGTH")
    return {
        "planned": {mtp_key(a): {"route": a.get("RTE_NME"),
                                 "desc": a.get("PROJECT_DE")} for a in planned},
        "committed": {mtp_key(a): {"route": a.get("RTE_NME"),
                                   "desc": a.get("PROJECT_DE"),
                                   "num": a.get("Project_Nu")} for a in committed},
    }


def mtp_changes(now: dict) -> dict:
    """What moved since the last snapshot. First run records and reports
    nothing, because with no prior state every project would look new."""
    if not SNAP.exists():
        return {"first_run": True, "newly_committed": [], "new_planned": [],
                "dropped": []}
    try:
        was = json.loads(SNAP.read_text())
    except json.JSONDecodeError:
        return {"first_run": True, "newly_committed": [], "new_planned": [],
                "dropped": []}

    old_c, old_p = set(was.get("committed", {})), set(was.get("planned", {}))
    new_c, new_p = set(now["committed"]), set(now["planned"])

    return {
        "first_run": False,
        # The one that matters: funding arrived.
        "newly_committed": [now["committed"][k] for k in sorted(new_c - old_c)],
        "new_planned": [now["planned"][k] for k in sorted(new_p - old_p)],
        "dropped": [was["committed"][k] for k in sorted(old_c - new_c)],
    }


# ── render ───────────────────────────────────────────────────────────

def esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def usd(v) -> str:
    return f"${v:,.0f}" if v else "—"


def render(day: str, classes, deals, changes, days: int) -> str:
    pretty = datetime.strptime(day, "%Y-%m-%d").strftime("%B %-d, %Y")

    cls_rows = "".join(
        f"<tr><td><b>{esc(c['kind'].title())}</b></td><td class=n>{c['n']}</td>"
        f"<td class=n>{usd(c['median'])}</td><td class=n>{c['ratio']:.2f}&times;</td>"
        f"<td class=n>{('$%.0f' % c['psf']) if c['psf'] else '—'}</td>"
        f"<td class=n>{('$%s' % format(c['pac'], ',.0f')) if c['pac'] else '—'}</td></tr>"
        for c in classes) or \
        "<tr><td colspan=6>No classification reached three sales this period.</td></tr>"

    deal_rows = "".join(
        f"<tr><td><b>{esc(d['addr'][:40])}</b><span class=sub><br>"
        f"{esc(d['city'])} &middot; {esc(d['county'])} &middot; {esc(d['kind'].title())}"
        f"{' &middot; ' + format(d['sf'], ',.0f') + ' sf' if d['sf'] else ''}"
        f"{' &middot; ' + format(d['acres'], '.2f') + ' ac' if d['acres'] else ''}"
        f"</span></td>"
        f"<td class=n>{d['date']:%b %-d}</td><td class=n>{usd(d['price'])}</td>"
        f"<td class=n>{usd(d['assessed'])}</td><td class=n>{d['ratio']:.2f}&times;</td></tr>"
        for d in deals[:20]) or \
        "<tr><td colspan=5>No qualifying commercial sales recorded this period.</td></tr>"

    if changes["first_run"]:
        corridor = ("<p>First run &mdash; the current state of the plan has been "
                    "recorded as the baseline. From next week this section reports "
                    "what moved.</p>")
    elif changes["newly_committed"]:
        items = "".join(
            f"<li><b>{esc(p['route'])}</b> &mdash; {esc(p['desc'])}"
            f"{' (project #' + esc(p['num']) + ')' if p.get('num') else ''}</li>"
            for p in changes["newly_committed"])
        corridor = (f"<p class=alert><b>{len(changes['newly_committed'])} project(s) "
                    f"moved to committed since the last scan.</b> Committed means the "
                    f"money is budgeted, not that the plan likes the idea. This is the "
                    f"event the buy-ahead thesis is waiting on.</p><ul>{items}</ul>")
    else:
        corridor = ("<p>No project changed status this week. "
                    f"{len(changes.get('dropped', []))} dropped, "
                    f"{len(changes.get('new_planned', []))} newly recommended. "
                    "Status changes are rare &mdash; that is why they are worth "
                    "watching rather than checking by hand.</p>")

    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Commercial scan &mdash; {pretty} | Middle Tennessee Deal Desk</title>
<meta name=description content="Weekly commercial and industrial comps for Rutherford and Davidson counties, with dollars per square foot by building class, plus road projects that moved to funded.">
<link rel=preconnect href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;600;700;800&family=Newsreader:opsz,wght@6..72,400&display=swap" rel=stylesheet>
<style>
:root{{--vellum:#E9E7DE;--ledger:#22392F;--ink:#1A1D18;--soft:#5A5F55;
--rule:#B9B6A7;--oxide:#A03428;--sheet:#F5F4EF}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--vellum);color:var(--ink);
font:15px/1.6 Archivo,ui-sans-serif,system-ui}}
.wrap{{max-width:880px;margin:0 auto;padding:clamp(1rem,4vw,2.2rem)}}
header{{background:var(--ledger);color:#fff;padding:1.4rem 0 1.2rem}}
header .wrap{{padding-top:0;padding-bottom:0}}
.kick{{font:700 .65rem/1 Archivo;letter-spacing:.13em;text-transform:uppercase;
color:rgba(255,255,255,.62);margin:0 0 .5rem}}
h1{{font:800 1.75rem/1.15 Archivo;margin:0 0 .4rem;letter-spacing:-.02em}}
.hsub{{margin:0;color:rgba(255,255,255,.78);font-size:.9rem}}
h2{{font:700 1.15rem/1.25 Archivo;margin:2.4rem 0 .5rem;padding-bottom:.35rem;
border-bottom:2px solid var(--ink)}}
.sub{{color:var(--soft);font-size:.86rem;margin:.2rem 0 .9rem}}
.tw{{overflow-x:auto;border:1px solid var(--rule);background:var(--sheet)}}
table{{border-collapse:collapse;width:100%}}
th{{font:700 .6rem/1.3 Archivo;letter-spacing:.06em;text-transform:uppercase;
color:var(--soft);text-align:left;padding:.6rem .7rem;
border-bottom:2px solid var(--ink);white-space:nowrap}}
td{{padding:.55rem .7rem;border-bottom:1px solid var(--rule);font-size:.88rem}}
.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
th.n{{text-align:right}}
.alert{{background:#fdf3e6;border-left:3px solid var(--oxide);padding:.8rem 1rem;
margin:0 0 .8rem}}
ul{{padding-left:1.1rem}} li{{margin:.3rem 0;font-size:.9rem}}
footer{{margin-top:3rem;padding-top:1.2rem;border-top:2px solid var(--ink);
font-size:.78rem;color:var(--soft)}}
@media(max-width:620px){{table{{font-size:.74rem}}th{{font-size:.52rem;padding:.5rem .35rem}}
td{{padding:.42rem .35rem}}}}
</style></head><body>
<header><div class=wrap>
<p class=kick>Weekly Scan &middot; Commercial &amp; Industrial</p>
<h1>Commercial scan &mdash; {pretty}</h1>
<p class=hsub>{len(deals)} qualifying sales &middot; {len(classes)} classifications &middot; Rutherford &amp; Davidson, trailing {days} days</p>
</div></header>
<div class=wrap>

<h2>What each class is trading at</h2>
<p class=sub>Dollars per square foot where a building size is on record, dollars
per acre where it is not. Never both from the same sale &mdash; a warehouse on
ten acres would show a land price belonging to the dirt and a building price
belonging to the roof, and those are not comparable. Classes with fewer than
three sales are omitted rather than shown as a median of one.</p>
<div class=tw><table>
<thead><tr><th>Class</th><th class=n>n</th><th class=n>Median</th>
<th class=n>&divide;&nbsp;assessed</th><th class=n>$/SF</th><th class=n>$/acre</th></tr></thead>
<tbody>{cls_rows}</tbody></table></div>

<h2>Recorded sales</h2>
<p class=sub>Non-arms-length transfers filtered out below 55% or above 190% of
assessed value. That guard matters more here than on residential: commercial
deeds carry more entity-to-entity transfers at nominal value.</p>
<div class=tw><table>
<thead><tr><th>Property</th><th class=n>Sold</th><th class=n>Price</th>
<th class=n>Assessed</th><th class=n>Ratio</th></tr></thead>
<tbody>{deal_rows}</tbody></table></div>

<h2>Corridors &mdash; what became funded</h2>
<p class=sub>2040 Metropolitan Transportation Plan, recommended versus committed.
The front page argues for buying ahead of funded infrastructure; this is the
part that says when the funding actually arrives.</p>
{corridor}

<footer>
<b>Cameron Sloan</b> &middot; TN Real Estate License #355570 &middot; 615-900-5609<br>
EXIT Realty Bob Lamb &amp; Associates &mdash; Independent Member Broker,
2630 Memorial Blvd, Murfreesboro, TN 37129
<p>Compiled from Rutherford County Assessor of Property, Metro Nashville Open Data
and the Greater Nashville Regional Council 2040 MTP. Closed sales are comparables
from the public record, not properties offered for sale. Figures believed reliable
but not guaranteed. Nothing here is investment, tax or legal advice, and none of it
is a valuation of any specific property. <i>Equal Housing Opportunity.</i></p>
</footer>
</div></body></html>"""


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".html")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser()
    # Commercial volume is roughly eighteen sales a month county-wide, so a
    # 30-day window yields a table of medians-of-three. 90 is the shortest
    # window that supports a median worth printing.
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    day = datetime.now(TZ).date().isoformat()
    log(f"commercial scan {day} (trailing {args.days}d)")

    rut = rutherford_commercial(args.days)
    dav = davidson_commercial(args.days)
    deals = sorted(rut + dav, key=lambda d: d["date"] or "", reverse=True)
    log(f"  rutherford: {len(rut)}   davidson: {len(dav)}   total {len(deals)}")

    classes = by_class(deals)
    for c in classes[:6]:
        log(f"    {c['kind'][:34]:<34} n={c['n']:>3}  {usd(c['median']):>10}"
            f"  {c['ratio']:.2f}x"
            + (f"  ${c['psf']:,.0f}/sf" if c['psf'] else "")
            + (f"  ${c['pac']:,.0f}/ac" if c['pac'] else ""))

    now = mtp_state()
    changes = mtp_changes(now)
    if changes["first_run"]:
        log(f"  MTP baseline recorded: {len(now['planned'])} planned, "
            f"{len(now['committed'])} committed "
            f"(distinct projects; the layers hold more rows than that because "
            f"one project is drawn as several segments)")
    else:
        log(f"  MTP: {len(changes['newly_committed'])} newly committed, "
            f"{len(changes['new_planned'])} newly recommended, "
            f"{len(changes['dropped'])} dropped")
        for p in changes["newly_committed"]:
            log(f"    NOW FUNDED: {p['route']} — {p['desc']}")

    if args.dry_run:
        log("dry run — nothing written")
        return 0

    write(OUTDIR / f"{day}.html", render(day, classes, deals, changes, args.days))
    fd, tmp = tempfile.mkstemp(dir=ROOT, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(now, fh, indent=1)
    os.replace(tmp, SNAP)
    log(f"  wrote blog/commercial/{day}.html")
    return 0


if __name__ == "__main__":
    sys.exit(main())
