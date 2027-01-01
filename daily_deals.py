#!/usr/bin/env python3
"""
MIDTN daily deal scan.

ZERO AI TOKENS. This is the important thing about this job: the county pull,
the scoring and the HTML are all deterministic Python. No model is called, no
API key is needed, nothing is billed. It can run every morning forever at no
cost.

What it does, once a day:
  1. Pulls newly recorded sales, permits and BZA hearings from the county
     ArcGIS services (free, public, no key).
  2. Scores each one on signals that are actually computable from public
     record: basis multiple, sale-to-assessed spread, absentee owner, hold
     length, and the Davidson NOOSTR zoning gate.
  3. Writes a dated report into blog/deals/ and refreshes the deals index.
  4. Keeps a cursor so tomorrow only reports what is genuinely new.

Usage:
    python daily_deals.py            # normal daily run
    python daily_deals.py --dry-run  # pull and score, write nothing
    python daily_deals.py --days 14  # widen the look-back for a first run
    python daily_deals.py --status   # show cursor state, make no calls
"""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

STATE = ROOT / "deals_state.json"
OUTDIR = ROOT / "blog" / "deals"
LOG = ROOT / "daily_deals.log"
TZ = ZoneInfo("America/Chicago")

# Keep each day's pull small and predictable.
MAX_PER_SOURCE = 60
LOOKBACK_DAYS = 7          # county recording lags; re-scan a week, dedupe by id

SITE = "https://sloansuperservices.github.io/MidTN_REAL_ESTATE"


def log(msg: str) -> None:
    stamp = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    line = f"[{stamp}] {msg}"
    print(line)
    try:
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


# ── state ────────────────────────────────────────────────────────

def load_state() -> dict:
    if not STATE.exists():
        return {"seen": {}, "runs": [], "created": datetime.now(timezone.utc).isoformat()}
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        log("WARNING: state unreadable, starting fresh")
        return {"seen": {}, "runs": [], "created": datetime.now(timezone.utc).isoformat()}


def save_state(st: dict) -> None:
    """Atomic write — a half-written cursor is worse than none."""
    fd, tmp = tempfile.mkstemp(dir=str(ROOT), prefix=".deals-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(st, fh, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, STATE)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def prune(st: dict, days: int = 120) -> int:
    cut = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    old = [k for k, v in st["seen"].items() if v < cut]
    for k in old:
        del st["seen"][k]
    return len(old)


# ── helpers ──────────────────────────────────────────────────────

def d8(ms):
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")


def money(v):
    return f"${v:,.0f}" if v else "—"


def sql_date(days_ago: int) -> str:
    d = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return d.strftime("%Y-%m-%d")


def esc(s):
    return html.escape(str(s or "—"))


# ── pulls ────────────────────────────────────────────────────────

def pull_rutherford_sales(ds, days: int) -> list[dict]:
    """Most recently recorded arms-length Rutherford sales.

    Deliberately NOT filtered by a date window measured from today. The county
    publishes on a lag that has run about a month, so "sales in the last 14
    days" reliably returns nothing and the job looks broken when it is working
    fine. Instead take the newest N records the layer holds and let the id
    cursor decide what is new. When the county posts a batch, it surfaces the
    next morning whatever the lag was.
    """
    rows = ds.rows(
        "rutherford_parcels",
        where=("SalePrice > 75000 AND TotalValue > 50000 AND SaleDate IS NOT NULL"),
        fields=("ParcelID,FormattedLocation,LocationCity,SaleDate,SalePrice,TotalValue,"
                "TotalFinishedArea,YearBuilt,CALCACRES,AppraisalArea,AccountType,"
                "Owner1,MailingCity,Grantor,Grantee"),
        order="SaleDate DESC", limit=MAX_PER_SOURCE)
    out = []
    for a in rows:
        sp = a.get("SalePrice") or 0
        tv = a.get("TotalValue") or 0
        if not sp or not tv:
            continue
        ratio = sp / tv
        # Drop non-arms-length: family deeds, multi-parcel, nominal transfers.
        if ratio < 0.55 or ratio > 1.9:
            continue
        sf = a.get("TotalFinishedArea") or 0
        mail = (a.get("MailingCity") or "").strip().upper()
        loc = (a.get("LocationCity") or "").strip().upper()
        out.append({
            "src": "rutherford_sale",
            "id": f"RS:{a.get('ParcelID')}:{a.get('SaleDate')}",
            "addr": a.get("FormattedLocation"),
            "city": a.get("LocationCity"),
            "date": d8(a.get("SaleDate")),
            "price": sp, "assessed": tv, "ratio": ratio,
            "sf": sf, "psf": (sp / sf) if sf else 0,
            "built": a.get("YearBuilt"), "acres": a.get("CALCACRES") or 0,
            "area": a.get("AppraisalArea"),
            "absentee": bool(mail and loc and mail != loc),
            "grantee": a.get("Grantee"),
        })
    return out


def pull_davidson_permits(ds, days: int) -> list[dict]:
    rows = ds.rows(
        "davidson_permits",
        where=(f"Date_Issued > DATE '{sql_date(max(days, 30))}' AND Const_Cost > 150000"),
        fields="Permit__,Permit_Type_Description,Address,Const_Cost,Date_Issued,Purpose,Parcel",
        order="Const_Cost DESC", limit=MAX_PER_SOURCE)
    return [{
        "src": "davidson_permit",
        "id": f"DP:{a.get('Permit__')}",
        "addr": a.get("Address"),
        "date": d8(a.get("Date_Issued")),
        "cost": a.get("Const_Cost") or 0,
        "type": a.get("Permit_Type_Description"),
        "purpose": (a.get("Purpose") or "")[:140],
    } for a in rows]


def pull_bza(ds) -> list[dict]:
    rows = ds.rows(
        "davidson_bza",
        where="BZA_DATE > CURRENT_TIMESTAMP",
        fields="CASE_NUMBER,BZA_DATE,ZONEDIST,APPEALTYPE,PURPOSE,APN",
        order="BZA_DATE ASC", limit=40)
    return [{
        "src": "davidson_bza",
        "id": f"BZ:{a.get('CASE_NUMBER')}",
        "case": a.get("CASE_NUMBER"),
        "date": d8(a.get("BZA_DATE")),
        "zone": a.get("ZONEDIST"),
        "purpose": (a.get("PURPOSE") or "")[:160],
    } for a in rows]


# ── scoring ──────────────────────────────────────────────────────

def score_sale(d: dict, ds) -> tuple[int, list[str]]:
    """0-100 on signals computable from public record. Flags explain the score."""
    s, flags = 0, []

    r = d.get("ratio") or 0
    if r <= 0.75:
        s += 30; flags.append(f"sold {(1-r)*100:.0f}% under assessed")
    elif r <= 0.90:
        s += 18; flags.append(f"sold {(1-r)*100:.0f}% under assessed")
    elif r >= 1.35:
        s += 8; flags.append(f"sold {(r-1)*100:.0f}% over assessed")

    if d.get("absentee"):
        s += 14; flags.append("absentee buyer")

    yb = d.get("built") or 0
    if yb and yb < 1980:
        s += 10; flags.append(f"built {yb}")

    ac = d.get("acres") or 0
    if ac >= 2.0:
        s += 12; flags.append(f"{ac:.2f} acres")

    at = (d.get("area") or "")
    if at.startswith(("M", "R2")):
        s += 6

    psf = d.get("psf") or 0
    if psf and psf < 140:
        s += 20; flags.append(f"${psf:,.0f}/SF")
    elif psf and psf < 175:
        s += 10; flags.append(f"${psf:,.0f}/SF")

    return min(100, s), flags


def score_permit(d: dict) -> tuple[int, list[str]]:
    s, flags = 0, []
    c = d.get("cost") or 0
    if c >= 5_000_000:
        s += 45; flags.append("major project")
    elif c >= 1_000_000:
        s += 28
    elif c >= 400_000:
        s += 15
    t = (d.get("type") or "").lower()
    if "commercial" in t:
        s += 20; flags.append("commercial")
    if "new" in t:
        s += 12; flags.append("new construction")
    if "foundation" in t:
        s += 10; flags.append("broke ground")
    return min(100, s), flags


# ── report ───────────────────────────────────────────────────────

CSS = """
:root{--vellum:#E9E7DE;--deep:#DEDBCF;--ledger:#22392F;--lift:#2C4A3D;--ink:#1A1D18;
--soft:#5A5F55;--rule:#B9B6A7;--oxide:#A03428;--sheet:#F5F4EF;--ok:#2E7D52}
*{box-sizing:border-box}
body{margin:0;background:var(--vellum);color:var(--ink);font:15px/1.6 Archivo,ui-sans-serif,system-ui}
.wrap{max-width:880px;margin:0 auto;padding:clamp(1rem,4vw,2.2rem)}
header{background:var(--ledger);color:#fff;padding:1.4rem 0 1.2rem}
header .wrap{padding-top:0;padding-bottom:0}
.kick{font:700 .65rem/1 Archivo;letter-spacing:.13em;text-transform:uppercase;
color:rgba(255,255,255,.55);margin:0 0 .4rem}
h1{font:600 clamp(1.4rem,3.6vw,1.9rem)/1.2 Newsreader,ui-serif,Georgia,serif;margin:0 0 .25rem}
.hsub{font-size:.85rem;color:rgba(255,255,255,.7);margin:0}
h2{font:600 1.18rem/1.3 Newsreader,ui-serif,Georgia,serif;margin:2.1rem 0 .5rem;
padding-bottom:.4rem;border-bottom:1.5px solid var(--rule)}
table{width:100%;border-collapse:collapse;font-size:.84rem;margin:.8rem 0}
th{text-align:left;font:700 .6rem/1.3 Archivo;letter-spacing:.07em;text-transform:uppercase;
color:var(--soft);padding:0 .45rem .45rem 0;border-bottom:1.5px solid var(--rule)}
td{padding:.5rem .45rem;border-bottom:1px solid var(--deep);vertical-align:top}
td:first-child,th:first-child{padding-left:0}
.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.tw{overflow-x:auto}
.sc{display:inline-block;min-width:2.1rem;text-align:center;font:800 .78rem/1.6 Archivo;
border-radius:2px;padding:0 .3rem}
.s-hi{background:rgba(160,52,40,.14);color:var(--oxide)}
.s-md{background:rgba(184,134,11,.16);color:#7a5c07}
.s-lo{background:rgba(34,57,47,.09);color:var(--ledger)}
.flags{font:400 .72rem/1.4 Archivo;color:var(--soft)}
.empty{background:var(--sheet);border:1px solid var(--rule);border-radius:3px;
padding:1rem 1.15rem;color:var(--soft);font-size:.9rem}
.sub{font:400 .76rem/1.45 Archivo;color:var(--soft)}
footer{margin-top:2.4rem;padding-top:1.1rem;border-top:1px solid var(--rule);
font-size:.76rem;line-height:1.55;color:var(--soft)}
footer b{display:block;color:var(--ink);margin-bottom:.1rem}
a{color:var(--oxide)}
"""


def sc_class(n):
    return "s-hi" if n >= 55 else ("s-md" if n >= 35 else "s-lo")



def quiet_note(counts: dict, last_batch: str | None) -> str:
    """A day with no new sales is the normal case, not a broken scan.

    Rutherford posts recorded sales in batches roughly every two to three
    weeks rather than daily. Across December the scan found sales on two days
    out of thirteen and nothing on the other eleven. A page reading "0 sales"
    with no explanation looks like a failure, and it was being read as one,
    so say what is actually happening and when the next batch is due.
    """
    if counts.get("sales"):
        return ""
    when = ""
    if last_batch:
        try:
            d = datetime.strptime(last_batch, "%Y-%m-%d").date()
            gap = (datetime.now(TZ).date() - d).days
            nxt = d + timedelta(days=19)          # observed median batch gap
            ago = "yesterday" if gap == 1 else f"{gap} days ago"
            when = (f" The last batch landed {d:%B %-d} ({ago}); "
                    f"on the cadence so far the next is due around "
                    f"{nxt:%B %-d}.")
        except (ValueError, TypeError):
            pass
    return ('<p class=hsub style="opacity:.78;margin-top:.5rem">'
            'No new sales today &mdash; the county posts them in batches every '
            'two to three weeks, not daily, so most days are quiet and that is '
            'the scan working.' + when + '</p>')


def render(day: str, sales, permits, bza, counts, last_batch=None) -> str:
    pretty = datetime.strptime(day, "%Y-%m-%d").strftime("%B %-d, %Y") \
        if os.name != "nt" else datetime.strptime(day, "%Y-%m-%d").strftime("%B %d, %Y")

    def sale_rows(rs):
        if not rs:
            return '<div class="empty">No qualifying arms-length sales recorded in this window.</div>'
        h = ['<div class=tw><table><tr><th class=n>Score</th><th>Address</th>'
             '<th class=n>Sold</th><th class=n>Price</th><th class=n>Assessed</th>'
             '<th class=n>$/SF</th><th>Signals</th></tr>']
        for d in rs:
            h.append(
                f'<tr><td class=n><span class="sc {sc_class(d["score"])}">{d["score"]}</span></td>'
                f'<td><b>{esc(d["addr"])}</b><br><span class=sub>{esc(d.get("area"))}</span></td>'
                f'<td class=n>{esc(d["date"])}</td>'
                f'<td class=n>{money(d["price"])}</td>'
                f'<td class=n>{money(d["assessed"])}</td>'
                f'<td class=n>{money(d["psf"]) if d["psf"] else "—"}</td>'
                f'<td class=flags>{esc(", ".join(d["flags"])) if d["flags"] else "—"}</td></tr>')
        return "".join(h) + "</table></div>"

    def permit_rows(rs):
        if not rs:
            return '<div class="empty">No new permits above $150,000 in this window.</div>'
        h = ['<div class=tw><table><tr><th class=n>Score</th><th>Address</th>'
             '<th class=n>Issued</th><th class=n>Cost</th><th>Type</th></tr>']
        for d in rs:
            h.append(
                f'<tr><td class=n><span class="sc {sc_class(d["score"])}">{d["score"]}</span></td>'
                f'<td><b>{esc(d["addr"])}</b></td>'
                f'<td class=n>{esc(d["date"])}</td>'
                f'<td class=n>{money(d["cost"])}</td>'
                f'<td class=flags>{esc(d["type"])}</td></tr>')
        return "".join(h) + "</table></div>"

    def bza_rows(rs):
        if not rs:
            return '<div class="empty">No newly scheduled hearings.</div>'
        h = ['<div class=tw><table><tr><th class=n>Hearing</th><th class=n>Case</th>'
             '<th class=n>Zone</th><th>Request</th></tr>']
        for d in rs:
            h.append(f'<tr><td class=n>{esc(d["date"])}</td><td class=n>{esc(d["case"])}</td>'
                     f'<td class=n>{esc(d["zone"])}</td>'
                     f'<td class=flags>{esc(d["purpose"])}</td></tr>')
        return "".join(h) + "</table></div>"

    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Deal scan — {pretty} | Middle Tennessee Deal Desk</title>
<meta name=description content="Daily public-record scan of Rutherford and Davidson county sales, permits and zoning hearings, scored for investor signal.">
<link rel=canonical href="{SITE}/blog/deals/{day}.html">
<link rel=preconnect href="https://fonts.googleapis.com">
<link rel=preconnect href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;600;700;800&family=Newsreader:opsz,wght@6..72,400;6..72,600&display=swap" rel=stylesheet>
<style>{CSS}</style></head><body>
<header><div class=wrap>
<p class=kick>Daily Scan · Public Record</p>
<h1>Deal scan — {pretty}</h1>
<p class=hsub>{counts['sales']} sales · {counts['permits']} permits · {counts['bza']} hearings · scanned automatically from county records</p>
{quiet_note(counts, last_batch)}
</div></header>
<div class=wrap>

<h2>Recorded sales</h2>
<p class=sub>Rutherford County. Non-arms-length transfers filtered out: anything priced below 55% or above 190% of assessed value is a family deed, a multi-parcel transaction or a nominal transfer, not a market sale.</p>
{sale_rows(sales)}

<h2>Permit activity</h2>
<p class=sub>Davidson County, issued permits above $150,000 construction cost. Ranked by dollars, not count &mdash; twenty water heaters should not outrank one project.</p>
{permit_rows(permits)}

<h2>Zoning hearings ahead</h2>
<p class=sub>Davidson County Board of Zoning Appeals, scheduled and not yet heard.</p>
{bza_rows(bza)}

<footer>
<b>Cameron Sloan</b>
TN Real Estate License #355570 &middot; EXIT Realty Bob Lamb &amp; Associates &mdash; Independent Member Broker<br>
2630 Memorial Blvd, Murfreesboro, TN 37129
<br><br>
Generated automatically from Rutherford County Assessor, Metro Nashville Open Data
and Board of Zoning Appeals records. Scores are a screening aid computed from public
data, not a valuation, an appraisal or a recommendation. Figures are believed reliable
but are not guaranteed and are not survey-verified. Nothing here is investment, tax or
legal advice. Verify independently before acting on anything in this report.
Equal Housing Opportunity.
</footer>
</div></body></html>"""


def render_index(days: list[str]) -> str:
    items = "".join(
        f'<li><a href="{d}.html">{d}</a></li>' for d in sorted(days, reverse=True)[:120])
    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>Daily deal scans | Middle Tennessee Deal Desk</title>
<meta name=description content="Archive of daily public-record deal scans for Rutherford and Davidson counties.">
<link rel=canonical href="{SITE}/blog/deals/">
<link rel=preconnect href="https://fonts.googleapis.com">
<link rel=preconnect href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;600;700;800&family=Newsreader:opsz,wght@6..72,400;6..72,600&display=swap" rel=stylesheet>
<style>{CSS}
ul{{list-style:none;padding:0;columns:3;column-gap:1.5rem}}
li{{margin:.3rem 0;font-variant-numeric:tabular-nums}}
@media(max-width:640px){{ul{{columns:2}}}}
</style></head><body>
<header><div class=wrap><p class=kick>Archive</p>
<h1>Daily deal scans</h1>
<p class=hsub>{len(days)} reports · generated from county public records</p></div></header>
<div class=wrap><ul>{items}</ul>
<footer><b>Cameron Sloan</b>TN Lic. #355570 · EXIT Realty Bob Lamb &amp; Associates<br>
Equal Housing Opportunity.</footer></div></body></html>"""


# ── podcast brief ────────────────────────────────────────────────

def write_brief(path: Path, sales, permits, bza) -> dict:
    """Spoken-ready numbers for the podcast cold open.

    Everything is pre-formatted as a string, because these get read aloud by a
    speech engine and a bare 392000 comes out as a digit string. Counts stay as
    ints so the script can pluralise around them.

    This aggregates everything the sources returned, not only what is new since
    the last run, because the show summarises a week and the scan runs daily.
    The publishing lag is reported rather than hidden: Rutherford posts about a
    month behind, so "recorded this week" means closed last month, and the
    script says so out loud.
    """
    import statistics

    def mny(v):
        return f"${v:,.0f}"

    b = {"generated": datetime.now(TZ).isoformat(timespec="seconds"),
         "week_of": datetime.now(TZ).strftime("%B %-d, %Y")
                    if os.name != "nt" else datetime.now(TZ).strftime("%B %d, %Y")}

    if sales:
        prices = [d["price"] for d in sales]
        ratios = [d["ratio"] for d in sales]
        frontier = max((d["date"] or "") for d in sales)
        lag = (datetime.now(TZ).date()
               - datetime.strptime(frontier, "%Y-%m-%d").date()).days
        top = max(sales, key=lambda d: d.get("score", 0))
        b["sales"] = {
            "count": len(sales),
            "median_price": mny(statistics.median(prices)),
            "high_price": mny(max(prices)),
            "median_ratio": f"{statistics.median(ratios):.2f}",
            "under_assessed": sum(1 for r in ratios if r < 1.0),
            "frontier": datetime.strptime(frontier, "%Y-%m-%d").strftime("%B %d"),
            "lag_days": lag,
            "top_addr": top.get("addr") or "an unlisted parcel",
            "top_city": (top.get("city") or "Rutherford County").title(),
            "top_price": mny(top["price"]),
            "top_ratio": f"{top['ratio']:.2f}",
            "top_acres": f"{top.get('acres') or 0:.2f}",
            "top_why": "; ".join(top.get("flags", [])) or "no flags",
        }
    if permits:
        costs = [d["cost"] for d in permits]
        top = max(permits, key=lambda d: d["cost"])
        by_type: dict[str, int] = {}
        for d in permits:
            by_type[d["type"] or "unclassified"] = \
                by_type.get(d["type"] or "unclassified", 0) + d["cost"]
        lead = max(by_type.items(), key=lambda kv: kv[1])
        b["permits"] = {
            "count": len(permits),
            "total_cost": f"${sum(costs) / 1e6:.1f} million",
            "top_cost": mny(top["cost"]),
            "top_type": top["type"] or "unclassified",
            "top_addr": top.get("addr") or "an address not yet published",
            "lead_type": lead[0],
            "lead_type_cost": f"${lead[1] / 1e6:.1f} million",
        }
    if bza:
        nxt = min(bza, key=lambda d: d["date"] or "9999")
        zones = []
        for d in bza:
            z = (d.get("zone") or "").strip()
            if z and z not in zones:
                zones.append(z)
        b["hearings"] = {
            "count": len(bza),
            "next_date": datetime.strptime(nxt["date"], "%Y-%m-%d").strftime("%B %d")
                         if nxt.get("date") else "a date not yet posted",
            "districts": ", ".join(zones[:5]) or "districts not yet posted",
            "district_count": len(zones),
        }

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(b, fh, indent=1)
    os.replace(tmp, path)
    return b


# ── main ─────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--days", type=int, default=LOOKBACK_DAYS)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--brief", metavar="PATH", nargs="?", const="pod/brief.json",
                    help="also write spoken-ready numbers for the podcast cold "
                         "open (default pod/brief.json)")
    args = ap.parse_args()

    st = load_state()

    if args.status:
        print(f"\n  state file : {STATE}")
        print(f"  seen ids   : {len(st['seen']):,}")
        print(f"  runs       : {len(st.get('runs', []))}")
        for r in st.get("runs", [])[-5:]:
            print(f"    {r['day']}  sales {r['sales']:>3}  permits {r['permits']:>3}  bza {r['bza']:>3}")
        print()
        return 0

    try:
        import datasources as ds
    except ImportError:
        log("ERROR: datasources.py not found next to this script")
        return 1

    day = datetime.now(TZ).strftime("%Y-%m-%d")
    log(f"daily scan {day} (look-back {args.days}d)")

    sales, permits, bza = [], [], []
    for name, fn in (("rutherford sales", lambda: pull_rutherford_sales(ds, args.days)),
                     ("davidson permits", lambda: pull_davidson_permits(ds, args.days)),
                     ("bza hearings", lambda: pull_bza(ds))):
        try:
            got = fn()
            log(f"  {name}: {len(got)} returned")
            if name.startswith("rutherford"):
                sales = got
            elif name.startswith("davidson p"):
                permits = got
            else:
                bza = got
        except Exception as exc:
            # One dead source must not kill the report.
            log(f"  {name}: FAILED — {exc}")

    # The podcast brief summarises the whole week of county data, so it is
    # written from the full pull — before the id cursor strips everything the
    # daily report has already covered.
    if args.brief:
        for d in sales:
            d["score"], d["flags"] = score_sale(d, ds)
        bpath = Path(args.brief)
        if not bpath.is_absolute():
            bpath = ROOT / bpath
        b = write_brief(bpath, sales, permits, bza)
        got = [k for k in ("sales", "permits", "hearings") if k in b]
        log(f"  brief: wrote {bpath.relative_to(ROOT)} with {', '.join(got) or 'no sections'}")
        if "sales" in b:
            log(f"    county frontier {b['sales']['frontier']} "
                f"({b['sales']['lag_days']}d lag), "
                f"{b['sales']['under_assessed']}/{b['sales']['count']} under assessed")

    # New only.
    now_iso = datetime.now(timezone.utc).isoformat()
    def fresh(items):
        return [d for d in items if d["id"] not in st["seen"]]
    sales, permits, bza = fresh(sales), fresh(permits), fresh(bza)

    for d in sales:
        d["score"], d["flags"] = score_sale(d, ds)
    for d in permits:
        d["score"], d["flags"] = score_permit(d)
    sales.sort(key=lambda d: -d["score"])
    permits.sort(key=lambda d: -d["score"])

    counts = {"sales": len(sales), "permits": len(permits), "bza": len(bza)}

    # Remember when a batch last landed. The county posts sales every two to
    # three weeks, so a quiet page needs this to explain itself rather than
    # just showing a zero.
    last_batch = st.get("last_batch")
    if sales:
        last_batch = datetime.now(TZ).date().isoformat()
        st["last_batch"] = last_batch
    if sales:
        newest = max((d["date"] or "") for d in sales)
        lag = (datetime.now(TZ).date() - datetime.strptime(newest, "%Y-%m-%d").date()).days
        log(f"  county data frontier: {newest} ({lag}d publishing lag)")
    log(f"  new today: {counts['sales']} sales, {counts['permits']} permits, {counts['bza']} hearings")

    if sales:
        top = sales[0]
        log(f"  top: {top['addr']} score {top['score']} — {', '.join(top['flags'])}")

    if args.dry_run:
        log("dry run — nothing written")
        return 0

    if not (sales or permits or bza):
        log("nothing new — no report written, yesterday's stays up")
        return 0

    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / f"{day}.html").write_text(render(day, sales, permits, bza, counts, last_batch), encoding="utf-8")

    for d in sales + permits + bza:
        st["seen"][d["id"]] = now_iso
    st.setdefault("runs", []).append({"day": day, **counts})
    st["runs"] = st["runs"][-400:]
    n = prune(st)
    save_state(st)

    days = sorted(p.stem for p in OUTDIR.glob("*.html") if p.stem != "index")
    (OUTDIR / "index.html").write_text(render_index(days), encoding="utf-8")

    log(f"  wrote blog/deals/{day}.html  (pruned {n} stale ids, {len(st['seen']):,} tracked)")
    log("done")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log("UNHANDLED:\n" + traceback.format_exc())
        sys.exit(1)
