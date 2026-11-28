# MIDTN keyword themes — v1

Search vocabulary for deal sourcing. Every term here is a **scoring input**, not
just a search string. When RealTracs access lands, these become weighted matches
against `PublicRemarks` and `PrivateRemarks`.

Weights are a starting point. Revisit monthly against what actually closed.

---

## Theme 1 — Seller motivation

The highest-signal category. These words cost a seller money to write.

| Weight | Terms |
|---|---|
| **High** | motivated seller, must sell, bring all offers, all offers considered, seller financing available, owner financing, priced to sell, estate sale, probate, relocating, job transfer, divorce, liquidating |
| **Medium** | price improvement, price reduced, reduced for quick sale, seller will consider, make an offer, flexible on terms, quick close preferred, as-is |
| **Low / noise** | won't last, rare opportunity, priced right, great value |

The Low row is agent puffery and appears on everything. Track it only to
*subtract* — a listing heavy on puffery and light on specifics usually means
weak fundamentals.

**Pair with the basis multiple.** "Motivated" plus a 4× basis means the seller
is sitting on enormous gain and can afford to discount. "Motivated" plus a 1.1×
basis means they may be underwater and *can't*, no matter how motivated. Same
word, opposite deal.

---

## Theme 2 — Short-term rental

| Weight | Terms |
|---|---|
| **High** | NOOSTR, non-owner occupied permit, STR permit in place, permit conveys, transferable permit, active Airbnb, currently short term rental, nightly rental |
| **Medium** | STR eligible, zoned for short term, Airbnb potential, vacation rental, furnished turnkey, corporate rental, mid-term rental, 30 day minimum |
| **Negative** | HOA restricts rentals, no short term rentals, rental cap, minimum lease 12 months, owner occupancy required |

### The permit-conveyance trap — read this before scoring any Nashville STR

Nashville Metro Code is explicit: a permit **does not transfer with the sale.**
A permit is not transferable or assignable to another person or address, and any
change in ownership cancels it — including a transfer from a person to an LLC or
back.

So **"permit conveys" in a Davidson County listing is wrong.** It's either agent
error or puffery, and it is not a fact your investor can underwrite. What
actually matters is whether the *property* sits in a zone where a new NOOSTR
permit can be issued to the buyer.

Treat "permit conveys" as a **flag for manual review**, never as a positive
score. A listing making that claim is a listing whose other claims deserve
scrutiny.

### The real gate — NOOSTR zoning

New non-owner-occupied permits are only issued as a use permitted with
conditions in these districts:

> MUN and MUN-A, MUL and MUL-A, MUG and MUG-A, MUI and MUI-A, OG, OR20 through
> OR40-A, ORI and ORI-A, CN and CN-A, CL and CL-A, CS and CS-A, CA, CF, DTC
> North, DTC South, DTC-West, DTC Central, SCN, SCC, SCR

They are **not permitted in standard residential zones.** Also note NOOSTR is
capped at four sleeping rooms, permits expire after 365 days and must be
renewed, and three violations can trigger revocation.

**This is a binary gate in the scoring engine, not a factor.** Parcel zoning is
free from Nashville Open Data. Any Davidson County listing outside that district
list scores STR = 0 regardless of how good the pro forma looks. Getting this
wrong is how an investor buys a property that can never legally operate.

Also: NOO requires a local responsible party within 25 miles. That's a service
you could sell — and given you've run an STR company, one you could actually
deliver.

**Rutherford, Wilson, Williamson, Coffee counties each have their own rules.**
Do not carry Davidson logic across county lines. Each needs its own gate before
you market STR deals there.

---

## Theme 3 — House hack / rent-by-room

Your own entry strategy. Underserved in search because most agents don't think
in these terms.

| Weight | Terms |
|---|---|
| **High** | house hack, rent by room, owner occupy one unit, live in one rent the other, separate entrance, in-law suite, mother in law suite, ADU, accessory dwelling unit, detached garage apartment |
| **Medium** | duplex, triplex, fourplex, two units, basement apartment, separate meter, separately metered, private entrance, converted garage |
| **Structural** | 4+ bedrooms with 2+ baths near MTSU / Belmont / Vanderbilt / Lipscomb |

Rent-by-room economics are driven by **bath-to-bed ratio**, not square footage.
A 5BR/1BA rents by the room badly; 4BR/3BA rents extremely well. Compute
`baths ÷ beds` on every candidate — under 0.5 is a hard pass regardless of price.

MTSU proximity is your single most defensible rent-by-room submarket. You know
it, you've done it, and 2010 Bartway Dr showed up in this search near campus.

---

## Theme 4 — Value-add and repurpose

| Weight | Terms |
|---|---|
| **High** | below market rents, rents under market, upside in rents, value add, needs TLC, deferred maintenance, fixer, rehab, cash only, investor special |
| **Medium** | month to month leases, month-to-month, tenant occupied, vacant, partial vacancy, could be converted, zoned commercial, mixed use potential, rezoning submitted |
| **Commercial** | master lease, NNN, triple net, absolute net, sale leaseback, owner user, flex space, clear height, dock high, drive-in |

"Month to month" is quietly one of the best terms in this list. It signals
rents can be repriced immediately rather than waiting out a lease term — and
most buyers skim past it.

---

## Theme 5 — Negative keywords (auto-suppress)

| Terms |
|---|
| age restricted, 55+, 55 and over, HOA approval required for lease, no rentals permitted, rental cap reached, income restricted, LIHTC, Section 8 project based, deed restricted, land lease, leasehold interest, co-op |

Age-restricted and rental-capped properties waste the most triage time because
they otherwise look perfect on price and unit count.

---

## Geography

| Anchor | Radius | Counties reached |
|---|---|---|
| Nashville | 20 mi | Davidson, edges of Williamson / Wilson / Sumner / Rutherford |
| Murfreesboro | 40 mi | Rutherford, Williamson, Wilson, Cannon, Bedford, Marshall, S. Davidson |
| Tullahoma | 10 mi | Coffee, Franklin, Moore |
| Mount Juliet | 15 mi | Wilson, E. Davidson, S. Sumner |

Nashville-20 and Murfreesboro-40 overlap heavily — dedupe by parcel ID, not
address string. Address formatting varies between sources and will double-count.

**Tullahoma is the odd one out.** Separate economy (Arnold AFB / UTSI), its own
STR rules, and no overlap with the other three. Different comp set entirely — do
not let Nashville comps leak into Coffee County scoring.

---

## Tuning loop

Monthly, once you have closed-deal history:

1. Pull every deal that closed or that an investor pursued.
2. Tag which themes fired on each.
3. Any term with high fire-rate and low pursue-rate → drop the weight.
4. Any term appearing in pursued deals but missing here → add it.

The value isn't this list. It's that the list gets **weighted by your own closed
deals** within a couple of quarters — that's a dataset no competitor has.
