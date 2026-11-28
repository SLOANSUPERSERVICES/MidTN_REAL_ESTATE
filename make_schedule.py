#!/usr/bin/env python3
"""Build content_schedule.json — every planned blog post and podcast episode
with a publish date, read by admin.html.

Two cadences off the same PlanRutherford source:
  blog     41 weekly posts, Wednesdays, one plan page each
  podcast  26 weekly episodes, Fridays, plan pages merged for audio

Dates are computed, not typed, so shifting the start date moves everything.

    python3 make_schedule.py --start 2026-12-02
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent

BLOG_DOW = 2    # Wednesday (Mon=0)
POD_DOW = 4     # Friday


def align(d: date, dow: int) -> date:
    """First date on or after d that falls on the given weekday."""
    return d + timedelta(days=(dow - d.weekday()) % 7)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", help="YYYY-MM-DD; default is next Monday")
    ap.add_argument("--out", default=str(ROOT / "content_schedule.json"))
    args = ap.parse_args()

    start = (date.fromisoformat(args.start) if args.start
             else align(date.today() + timedelta(days=1), 0))

    series = json.loads((ROOT / "series.json").read_text())
    season = json.loads((ROOT / "podcast_season.json").read_text())

    blog_d0 = align(start, BLOG_DOW)
    pod_d0 = align(start, POD_DOW)

    items = []

    for e in sorted(series, key=lambda x: x["week"]):
        when = blog_d0 + timedelta(weeks=e["week"] - 1)
        slug = f"week-{e['week']:02d}"
        items.append({
            "id": f"blog:{slug}",
            "kind": "blog",
            "n": e["week"],
            "date": when.isoformat(),
            "title": e["title"],
            "angle": e["angle"],
            "pages": [e["page"]],
            "needs_map": bool(e.get("visual")),
            "map": e.get("visual"),
            "path": f"blog/plan/{slug}.html",
            "source": f"PlanRutherford p. {e['page']}",
            "written": (ROOT / "blog" / "plan" / f"{slug}.html").exists(),
        })

    for e in season["episodes"]:
        when = pod_d0 + timedelta(weeks=e["ep"] - 1)
        script = ROOT / "pod" / "scripts" / f"{e['slug']}.md"
        items.append({
            "id": f"pod:{e['slug']}",
            "kind": "podcast",
            "n": e["ep"],
            "date": when.isoformat(),
            "title": e["title"],
            "angle": e["hook"],
            "pages": e["plan_pages"],
            "needs_map": bool(e["visuals"]),
            "map": (e["visuals"] or [None])[0],
            "path": f"pod/{e['slug']}.html",
            "script": f"pod/scripts/{e['slug']}.md",
            "audio": f"pod/audio/{e['slug']}.mp3",
            "live_query": e["live_query"],
            "source": "PlanRutherford p. " + ", ".join(str(p) for p in e["plan_pages"]),
            "written": script.exists(),
        })

    items.sort(key=lambda x: (x["date"], x["kind"]))

    out = {
        "generated": date.today().isoformat(),
        "start": start.isoformat(),
        "cadence": {"blog": "Wednesdays, 41 weeks",
                    "podcast": "Fridays, 26 weeks"},
        "items": items,
    }
    Path(args.out).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")

    nb = sum(1 for i in items if i["kind"] == "blog")
    npd = sum(1 for i in items if i["kind"] == "podcast")
    drafted = sum(1 for i in items if i["written"])
    print(f"  {len(items)} items: {nb} blog, {npd} podcast")
    print(f"  first {items[0]['date']}  last {items[-1]['date']}")
    print(f"  drafted: {drafted}")
    print(f"  wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
