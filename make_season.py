#!/usr/bin/env python3
"""Build podcast_season.json: 26 episodes mapped onto the 41-week PlanRutherford
calendar in series.json.

The written blog series runs 41 weeks, one plan page per week. The podcast runs
26 and has to work as audio, so thin pages are merged and the order is resequenced
to open on the strongest hook rather than on the plan's own front matter.

Nothing here is invented: titles, pages and angles come from series.json. This
file supplies only the merge map, the audio framing, and which live query drives
each episode's cold open.

    python3 make_season.py --series /path/to/series.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# ep -> (weeks from series.json, audio title, hook, live query key)
#
# "weeks" are week numbers in series.json, not page numbers. Resolving them from
# the series file rather than retyping page numbers means the two series can
# never drift apart.
SEASON: list[tuple[int, list[int], str, str, str]] = [
    (1,  [26, 5],  "The county already graded your dirt",
     "Page 34 is a county-published map that scores every acre it governs for "
     "marketability and developability. It has been public the whole time.",
     "weekly"),
    (2,  [1, 2],   "Advisory, not binding — and that is the opening",
     "A plan with no legal teeth still decides what gets approved, because it "
     "decides what the staff recommends. Advisory is not the same as powerless.",
     "hearings"),
    (3,  [3, 4],   "Why the growth landed here and not somewhere else",
     "Flat land, a water supply, and an interstate. Three conditions, and they "
     "explain forty years of this market better than any forecast.",
     "sales_volume"),
    (4,  [21, 22], "Character areas replaced land use",
     "The single biggest change in the plan, and most people reading a listing "
     "have never heard the term. Land use told you what was there. Character "
     "areas tell you what the county will allow next.",
     "rezoning"),
    (5,  [23],     "Rural Preserve: one unit per five to fifteen acres",
     "The most restrictive designation in the county, and the one most often "
     "mistaken for cheap land with upside.",
     "weekly"),
    (6,  [24],     "Rural Living: what the county will actually approve",
     "The middle designation, where most of the disappointment happens, because "
     "what is permitted and what is approved are different documents.",
     "weekly"),
    (7,  [25],     "County Suburban: three to five units per acre",
     "Where the density is, where the sewer argument starts, and where the "
     "residual land math finally works.",
     "weekly"),
    (8,  [14],     "Sewer, STEP systems, and the real buildability line",
     "Zoning tells you what you may build. Sewer capacity tells you what you "
     "can. They are not the same line and only one of them is on the listing.",
     "permits"),
    (9,  [11],     "Sinkholes, karst and flood: the gates nobody prices",
     "Rutherford County sits on limestone. The geologic map is free and it has "
     "killed more deals here than interest rates.",
     "weekly"),
    (10, [13],     "Fifty-five centerline miles and the road hierarchy",
     "The county classifies every road it maintains, and the classification "
     "tells you what it is allowed to become.",
     "weekly"),
    (11, [27],     "Transportation priorities and the 2045 forecast",
     "The difference between a planned road and a funded road is the entire "
     "thesis of this show.",
     "mtp"),
    (12, [28],     "Fix-it-First: why maintenance beats expansion",
     "The county said out loud that it will repair before it expands. That "
     "sentence reprices a lot of speculative frontage.",
     "weekly"),
    (13, [6],      "Existing land use: reading the map before the listing",
     "What is actually on the ground right now, county-wide, in one layer. "
     "Start here and half the listings explain themselves.",
     "weekly"),
    (14, [12],     "Schools and services as a value driver",
     "School capacity is a planning constraint before it is a marketing bullet, "
     "and capacity is published.",
     "weekly"),
    (15, [7, 8],   "Who is actually here, and the housing math",
     "Household size, permit counts and population. Three numbers that together "
     "say whether the shortage is real or a story.",
     "permits"),
    (16, [9, 10],  "208,000 jobs and the shift from cotton to logistics",
     "A 2.6% unemployment rate and a warehouse economy. What that does to "
     "industrial rents and to the housing that has to serve them.",
     "weekly"),
    (17, [15, 16], "The forecast, and the futures the county modeled",
     "GNRC's projection and the county's own scenario work. What a holding "
     "period has to survive.",
     "weekly"),
    (18, [17, 20], "What the residents asked for, and the four goals",
     "Three community priorities in the county's own words, and the four goals "
     "that came out of them. Read them; they are the staff's scoring rubric.",
     "hearings"),
    (19, [29],     "Goal 1 — managing growth near what already exists",
     "Compatible development adjacent to existing infrastructure. The plainest "
     "statement of where approval will be easy.",
     "rezoning"),
    (20, [30, 31], "Goal 2 — preserving character, and the action table",
     "Conservation, the rural edge, and a table of actions with horizons "
     "attached. Horizons are dates, and dates are tradeable.",
     "weekly"),
    (21, [32, 33], "Goal 3 — housing mix and the affordability language",
     "The county wrote down that it wants a different mix than it has. That is "
     "an invitation, and it names the product types.",
     "permits"),
    (22, [34, 35], "Goal 4 — aligning infrastructure with development",
     "Utility expansion actions, in order. This is the schedule the whole "
     "buy-ahead thesis runs on.",
     "mtp"),
    (23, [37],     "Capital Improvement Budgets: the most honest document",
     "The plan says what the county wants. The CIB says what it is paying for. "
     "When they disagree, believe the CIB.",
     "mtp"),
    (24, [38],     "Intergovernmental coordination, or why deals stall",
     "Inside an urban growth boundary two governments have a say. Finding out "
     "which one at closing is expensive.",
     "hearings"),
    (25, [36, 39], "What comes next, and how to get in the room",
     "The functional plans still being written, and the amendment process. The "
     "cheapest leverage in this market is a comment letter.",
     "hearings"),
    (26, [40, 41, 18, 19], "Who decides, and what we would do now",
     "The Planning Commission, the statute behind it, and how the plan was "
     "built. Season close: three positions, stated plainly.",
     "weekly"),
]

# What the cold open pulls. podcast_build.py fills these from podcast/brief.json.
LIVE_QUERIES = {
    "weekly":       "Recorded sales, permits issued, hearings docketed this week "
                    "plus the week's highest-scoring item.",
    "permits":      "Weekly numbers plus Davidson construction cost by permit "
                    "type, trailing 30 days.",
    "hearings":     "Weekly numbers plus the next BZA and Planning Commission "
                    "dockets with case types.",
    "rezoning":     "Weekly numbers plus zoning polygons changed against the "
                    "2017 baseline.",
    "sales_volume": "Weekly numbers plus sale-to-assessed ratio distribution, "
                    "trailing 60 days.",
    "mtp":          "Weekly numbers plus committed vs. recommended 2040 MTP "
                    "project counts and any status change.",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--series", required=True, help="path to series.json")
    ap.add_argument("--out", default=str(ROOT / "podcast_season.json"))
    args = ap.parse_args()

    series = {e["week"]: e for e in json.loads(Path(args.series).read_text())}

    covered: set[int] = set()
    episodes = []
    for ep, weeks, title, hook, live in SEASON:
        missing = [w for w in weeks if w not in series]
        if missing:
            raise SystemExit(f"ep {ep}: weeks not in series.json: {missing}")
        covered |= set(weeks)
        src = [series[w] for w in weeks]
        episodes.append({
            "ep": ep,
            "slug": f"ep-{ep:02d}",
            "title": title,
            "hook": hook,
            "plan_pages": [s["page"] for s in src],
            "blog_weeks": weeks,
            "sections": [{"page": s["page"], "title": s["title"], "angle": s["angle"]}
                         for s in src],
            "visuals": [s["visual"] for s in src if s.get("visual")],
            "live_query": live,
            "live_query_desc": LIVE_QUERIES[live],
            "status": "unwritten",
        })

    uncovered = sorted(set(series) - covered)
    if uncovered:
        raise SystemExit(f"these blog weeks made it into no episode: {uncovered}")

    out = {
        "show": "The Clearing Price",
        "subtitle": "Rutherford County's own plan, this week's own numbers, "
                    "and three people who disagree about both.",
        "episodes": episodes,
    }
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    print(f"  {len(episodes)} episodes, all {len(series)} blog weeks covered")
    needs_map = [e["ep"] for e in episodes if e["visuals"]]
    print(f"  episodes carrying a plan map: {needs_map}")
    print(f"  wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
