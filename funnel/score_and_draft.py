"""Middle Tennessee Commercial & Off-Market Deal Scorer.

Scores candidate deals against Middle TN historical submarket benchmarks
(market_benchmarks.json) across four dimensions (100 points total):
  1. Comp Discount vs. Historical $/Sq Ft (30 pts)
  2. Location & Demand Tier (25 pts)
  3. Use-Case Yield & Upside — Repurpose / STR / Prime Commercial (25 pts)
  4. Poster Credibility (20 pts)
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

BENCHMARKS_PATH = Path(__file__).parent / "market_benchmarks.json"

PRIME_CORRIDORS = (
    "downtown",
    "printers alley",
    "gulch",
    "midtown",
    "12 south",
    "east nashville",
    "wedgewood",
    "berry hill",
    "buchanan",
    "franklin",
    "brentwood",
    "cool springs",
)

GROWTH_CORRIDORS = (
    "murfreesboro",
    "mt. juliet",
    "lebanon",
    "hendersonville",
    "gallatin",
    "spring hill",
    "columbia",
    "madison",
    "donelson",
    "nations",
)


@dataclass
class DealCandidate:
    title: str
    county: str
    submarket: str
    asset_class: str
    use_cases: list[str]
    asking_price: float
    sq_ft: float
    est_cap_rate_pct: float
    credibility: str  # "High - Verified Owner/Broker" | "Medium - Active Local Poster" | "Low - Unverified / Re-wholesaler"
    is_core: bool = True
    zoning: str = ""
    comp_per_sqft_override: float | None = None


def load_benchmarks() -> dict:
    return json.loads(BENCHMARKS_PATH.read_text(encoding="utf-8"))


def score_deal(deal: DealCandidate, benchmarks: dict | None = None) -> dict:
    benchmarks = benchmarks or load_benchmarks()
    asset_info = benchmarks["asset_benchmarks"].get(deal.asset_class, {})

    default_comp = (
        asset_info.get("avg_price_per_sqft_core", 350)
        if deal.is_core
        else asset_info.get("avg_price_per_sqft_suburban", 200)
    )
    comp_psf = deal.comp_per_sqft_override or default_comp
    ask_psf = (deal.asking_price / deal.sq_ft) if deal.sq_ft > 0 else 0.0
    comp_delta_pct = ((ask_psf - comp_psf) / comp_psf * 100.0) if (comp_psf > 0 and ask_psf > 0) else 0.0

    # 1. Comp Discount (0-30 pts)
    if comp_delta_pct <= -25:
        comp_pts = 30
    elif comp_delta_pct <= -15:
        comp_pts = 26
    elif comp_delta_pct <= -8:
        comp_pts = 21
    elif comp_delta_pct <= 0:
        comp_pts = 15
    elif comp_delta_pct <= 10:
        comp_pts = 9
    else:
        comp_pts = 3

    # 2. Location & Demand Tier (0-25 pts)
    loc_text = f"{deal.county} {deal.submarket}".lower()
    if any(k in loc_text for k in PRIME_CORRIDORS):
        loc_pts = 25
    elif any(k in loc_text for k in GROWTH_CORRIDORS):
        loc_pts = 20
    elif "davidson" in loc_text or "williamson" in loc_text:
        loc_pts = 22
    else:
        loc_pts = 14

    # 3. Use-Case Yield & Upside (0-25 pts)
    yield_pts = 10
    if deal.est_cap_rate_pct >= 8.0:
        yield_pts = 25
    elif deal.est_cap_rate_pct >= 7.0:
        yield_pts = 22
    elif deal.est_cap_rate_pct >= 6.0:
        yield_pts = 18
    elif deal.est_cap_rate_pct >= 5.0:
        yield_pts = 14

    use_set = {u.lower() for u in deal.use_cases}
    if any("repurpose" in u or "str" in u or "short-term" in u for u in use_set):
        yield_pts = min(25, yield_pts + 3)

    # 4. Poster Credibility (0-20 pts)
    cred_lower = deal.credibility.lower()
    if cred_lower.startswith("high"):
        cred_pts = 20
    elif cred_lower.startswith("medium"):
        cred_pts = 13
    else:
        cred_pts = 4

    total = comp_pts + loc_pts + yield_pts + cred_pts
    threshold = benchmarks["scoring_rubric"]["newsletter_threshold_score"]

    return {
        "title": deal.title,
        "ask_psf": round(ask_psf, 2),
        "comp_psf": round(comp_psf, 2),
        "comp_delta_pct": round(comp_delta_pct, 1),
        "breakdown": {
            "comp_discount": comp_pts,
            "location": loc_pts,
            "yield_upside": yield_pts,
            "credibility": cred_pts,
        },
        "deal_score": total,
        "include_in_cams_best_deals": total >= threshold and not cred_lower.startswith("low"),
    }


def rank_deals(candidates: Iterable[DealCandidate]) -> list[dict]:
    benchmarks = load_benchmarks()
    scored = [score_deal(c, benchmarks) for c in candidates]
    return sorted(scored, key=lambda r: r["deal_score"], reverse=True)


if __name__ == "__main__":
    samples = [
        DealCandidate(
            title="200 23rd Ave N — Midtown Mixed-Use Retail + Apartments",
            county="Davidson (Nashville)",
            submarket="Midtown",
            asset_class="Mixed-Use",
            use_cases=["Prime Commercial", "Mixed-Use / Value-Add", "Short-Term Rental (STR)"],
            asking_price=2950000,
            sq_ft=6649,
            est_cap_rate_pct=6.5,
            credibility="High - Verified Owner/Broker",
            is_core=True,
            zoning="Verify MUG/MUL/SP for NOO STR",
        ),
        DealCandidate(
            title="2520 Perimeter Place Dr — BNA Corridor Industrial/Flex (1.58 Ac)",
            county="Davidson (Nashville)",
            submarket="Donelson / BNA",
            asset_class="Industrial / Flex",
            use_cases=["Prime Commercial", "Repurpose Investment"],
            asking_price=3300000,
            sq_ft=18000,
            est_cap_rate_pct=6.8,
            credibility="High - Verified Owner/Broker",
            is_core=True,
        ),
        DealCandidate(
            title="7009 Westbelt Dr — West Nashville 21,400 SF Warehouse/Flex",
            county="Davidson (Nashville)",
            submarket="West Nashville / Nations",
            asset_class="Industrial / Flex",
            use_cases=["Repurpose Investment", "Prime Commercial"],
            asking_price=4550000,
            sq_ft=21400,
            est_cap_rate_pct=7.1,
            credibility="High - Verified Owner/Broker",
            is_core=True,
            comp_per_sqft_override=235,
        ),
    ]
    print(json.dumps(rank_deals(samples), indent=2))
