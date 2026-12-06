#!/usr/bin/env python3
"""Pull the Freddie Mac Primary Mortgage Market Survey and write rates.json.

    python3 fetch_rates.py              # writes rates.json next to this file
    python3 fetch_rates.py --print      # show what it would write, write nothing

Why this runs server-side rather than in the page: Freddie Mac's CSV does not
send an access-control-allow-origin header, so a browser cannot read it. The
daily workflow fetches it here and commits the result, and the page reads
rates.json from its own origin. Same reason the deal scan runs in Actions.

PMMS is a weekly survey published Thursdays. The figure is an average of
lender quotes for a borrower with strong credit putting 20% down — it is not
a quote, and the page says so. Costs nothing and needs no key.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "rates.json"
SRC = "https://www.freddiemac.com/pmms/docs/PMMS_history.csv"

# PMMS has been running since 1971; anything outside this band means the feed
# changed shape and we should not publish it.
SANE = (0.5, 25.0)


def fetch(url: str, timeout: int = 45) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "midtn-rates/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def parse(text: str) -> list[tuple[str, float, float | None]]:
    """-> [(iso date, 30yr, 15yr or None)] oldest first."""
    rows: list[tuple[str, float, float | None]] = []
    for rec in csv.reader(io.StringIO(text)):
        if len(rec) < 2 or not rec[0] or "/" not in rec[0]:
            continue
        try:
            d = datetime.strptime(rec[0].strip(), "%m/%d/%Y").date()
            r30 = float(rec[1])
        except (ValueError, IndexError):
            continue
        if not (SANE[0] <= r30 <= SANE[1]):
            continue
        r15 = None
        for i in (3, 2):
            if len(rec) > i and rec[i].strip():
                try:
                    v = float(rec[i])
                    if SANE[0] <= v <= SANE[1]:
                        r15 = v
                        break
                except ValueError:
                    pass
        rows.append((d.isoformat(), r30, r15))
    rows.sort()
    return rows


def back(rows, n: int):
    """The rate n surveys ago, or None if the history is too short."""
    return rows[-1 - n][1] if len(rows) > n else None


def build(rows) -> dict:
    if not rows:
        raise SystemExit("  no usable rows in the PMMS history")
    date, r30, r15 = rows[-1]
    prev, q, yr = back(rows, 1), back(rows, 13), back(rows, 52)
    hi52 = max(r for _, r, _ in rows[-52:])
    lo52 = min(r for _, r, _ in rows[-52:])

    def delta(a, b):
        return None if (a is None or b is None) else round(a - b, 2)

    return {
        "source": "Freddie Mac Primary Mortgage Market Survey",
        "source_url": "https://www.freddiemac.com/pmms",
        "survey_date": date,
        "fetched": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rate30": r30,
        "rate15": r15,
        "change_week": delta(r30, prev),
        "change_quarter": delta(r30, q),
        "change_year": delta(r30, yr),
        "high52": hi52,
        "low52": lo52,
        # Where this week's rate sits in the last year's range, 0 = the low.
        "pct52": (round((r30 - lo52) / (hi52 - lo52) * 100) if hi52 > lo52 else None),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", dest="dry", action="store_true",
                    help="show the result without writing")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    try:
        rows = parse(fetch(SRC))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
        # A missed week is not worth failing the daily job over — the page
        # keeps showing the last good figure with its own survey date on it.
        print(f"  rates: could not reach Freddie Mac ({e}); leaving rates.json alone",
              file=sys.stderr)
        return 0

    data = build(rows)
    print(f"  rates: {data['rate30']}% 30-yr, {data['rate15']}% 15-yr "
          f"(survey {data['survey_date']}, {len(rows)} weeks of history)")
    wk = data["change_week"]
    if wk is not None:
        print(f"         {wk:+.2f} on the week · 52-week range "
              f"{data['low52']}–{data['high52']}")

    if args.dry:
        print(json.dumps(data, indent=1))
        return 0

    dest = Path(args.out)
    fd, tmp = tempfile.mkstemp(dir=dest.parent, suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    os.replace(tmp, dest)
    print(f"  wrote {dest.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
