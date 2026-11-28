# Middle Tennessee Deal Desk

**→ [sloansuperservices.github.io/MidTN_REAL_ESTATE](https://sloansuperservices.github.io/MidTN_REAL_ESTATE/)**

Deal analysis tools and daily public-record intelligence for investment property
in Rutherford and Davidson counties, Tennessee.

Built and maintained by **Cameron Sloan**, TN Real Estate License #355570,
EXIT Realty Bob Lamb & Associates.

---

## What this is for

Most real estate tools show you listings. By the time a property is listed and
syndicated, every investor in the market is looking at the same thing.

This works the other direction — from **public records**, which are free,
current, and almost nobody aggregates them. Deed transfers, assessor data,
building permits and zoning hearings are all published by Rutherford and
Davidson counties. They are just scattered across a dozen portals in a dozen
formats, which is why most people don't use them.

### What an investor gets from it

**A daily scan of what actually changed.** Every morning the site publishes
newly recorded sales, permits above $150,000, and upcoming zoning hearings,
each scored on signals computable from public record. No signup, no email.

**Basis multiple on any property.** Ask price divided by what the seller
actually paid, from the deed record. A seller sitting on 3× appreciation from a
2011 purchase behaves nothing like one who bought at the 2022 peak — under 1.3×
usually means little room to discount, over 2.5× means real room. It is free to
compute and almost nobody does it systematically.

**The short-term rental zoning gate, before the pro forma.** Only **8.3% of
Davidson County** — 23,813 of 286,873 parcels — sits in a district where a new
non-owner-occupied STR permit can be issued. A Nashville STR permit is not
transferable; any ownership change cancels it, including moving the property
into your own LLC. So the question is never whether a property *has* a permit.
It is whether a new one can issue at that address. Everything else is downstream
of that answer.

**A rezoning likelihood surface for Murfreesboro.** Built from 4,346 current
city zoning polygons compared against the November 2017 snapshot — where
commercial zoning already is, and where it has actually been extending.

**Underwriting calculators** for short-term rental, rent-by-room, and commercial
master-lease spread. The master-lease calculator in particular is not something
you will find on an agent's website.

**Monthly market reports** from recorded sales rather than portal estimates —
median price per square foot, sale-to-assessed ratios by submarket, and where
construction dollars are going.

---

## What's published here

| | |
|---|---|
| [Daily deal scans](https://sloansuperservices.github.io/MidTN_REAL_ESTATE/blog/deals/) | New sales, permits and hearings, scored, every morning |
| [Monthly market report](https://sloansuperservices.github.io/MidTN_REAL_ESTATE/blog/monthly/2026-11.html) | November 2026 — Rutherford sale-to-assessed broke below 1.0 |
| [Analysis](https://sloansuperservices.github.io/MidTN_REAL_ESTATE/blog/) | Zoning, permits, and what the filings actually say |
| [Rezoning map and calculators](https://sloansuperservices.github.io/MidTN_REAL_ESTATE/) | On the main site |

---

## Data sources

All public, all free, no API key required.

| Source | Records | What it gives |
|---|---:|---|
| Davidson County parcels | 286,873 | Sale price and date, zoning, assessment, owner mailing address |
| Davidson building permits | 28,567+ | Permit velocity by corridor, weighted by construction cost |
| Davidson BZA cases | 81 | Scheduled hearings — forward-looking |
| Rutherford County parcels | 122,874 | Grantor/grantee, appraisal area, sale history |
| Murfreesboro zoning | 4,346 | Current district polygons, plus 43 dated historical snapshots |
| Tennessee statewide parcels | 2,140,056 | All 95 counties — coverage, thin schema |
| TDOT traffic counts | — | AADT by station, series back to 1986 |

### Field traps, documented so you don't lose a day to them

**Nashville left Socrata for ArcGIS Hub.** Any code or tutorial referencing
`data.nashville.gov/api/views.json` or a Socrata dataset id is dead.

**Rutherford's `STREETADDRESS` and `ZONING` fields are 0% populated.** They
exist in the schema and return empty strings, so a query against them looks
like it works and quietly returns nothing. Use `FormattedLocation`, and join to
the separate zoning service.

**Schema drift in the zoning history.** Current layers name the district field
`SubZoning`; historical layers name it `CODE`. Request the wrong one and you get
zero features rather than an error.

**A data model change around November 2017.** Zoning layers before that date
hold generalised districts averaging ~70 acres; later layers hold parcel-level
polygons averaging ~1.5. Comparing across that boundary shows roughly 3,000
rezonings in three months that never happened.

**Multi-parcel sales are recorded against each parcel.** A $3.55M two-parcel
purchase read against one 1.23-acre parcel looks like $2.89M/acre. It was
actually $1.11M/acre across 3.19 acres. Always check whether another parcel
carries the same price and date.

**Rutherford publishes on a lag** that has run 21–32 days. A "sales in the last
7 days" filter reliably returns nothing and makes a working job look broken.

---

## How the automation works

`daily_deals.py` runs every morning at 6:15am Central via GitHub Actions. It
pulls the county services, scores what is new against an id cursor, renders a
report, and commits it to this repo — which publishes it to the site.

**It calls no AI model.** The pull, the scoring and the HTML are all standard
library Python. No API key, nothing billed, no dependency to install. It cannot
run up a cost.

Non-arms-length transfers are filtered out: anything priced below 55% or above
190% of assessed value is a family deed, a nominal transfer, or a multi-parcel
transaction, not a market sale. Quiet days write nothing and the previous report
stays up, so the site never shows a gap.

```
python daily_deals.py            # normal run
python daily_deals.py --dry-run  # pull and score, write nothing
python daily_deals.py --status   # cursor state, no network calls
```

---

## Working with an investor

If you are buying investment property in Middle Tennessee and want this applied
to a specific deal — a comp analysis, a basis-multiple pull, an STR zoning check
before you write an offer — the buy-box form on the site is the fastest way to
start. Send your price band, asset types, counties and target return, and new
records get screened against it.

**Cameron Sloan** · TN Real Estate License #355570
EXIT Realty Bob Lamb & Associates — Independent Member Broker
2630 Memorial Blvd, Murfreesboro, TN 37129

---

*Equal Housing Opportunity. All figures are compiled from public records and are
believed reliable but not guaranteed. Scores are a screening aid, not a
valuation or an appraisal, and were not prepared by a licensed appraiser.
Nothing here is investment, tax or legal advice. Verify independently before
acting on any of it.*
