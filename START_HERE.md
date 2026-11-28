# Start here

Two files to open. Nothing needs installing.

## 1. `index.html` — the site

Double-click it. Five tabs: Run the numbers, Signals, Rezoning map, Desks, Podcast.

**Test the map first.** It is the only part running on real data end to end.
Drag the threshold slider from 0 to 90 and watch cells drop out. Switch the
layer selector. Hover cells — the tooltip shows measured acreage change, not a
made-up score. Green means already zoned commercial.

**Then read one Desks column.** Development & code is the strongest of the
three. If the voice is wrong, that is the thing to tell me — the three prompts
in `EDITORIAL_DESKS.md` are easy to retune and everything downstream inherits
them.

## 2. `admin.html` — the data console

Double-click it. **Nothing fires until you press a button** — no timer, no
polling, no call on load.

Press **Test all connections** first. Seven sources should return row counts.
Then try, in order:

- *NOOSTR eligibility* — shows 8.3% of Davidson County can legally host a
  non-owner-occupied short-term rental
- *Upcoming BZA hearings* — real scheduled Nashville hearings
- *Rezoning history* — diffs the current zoning layer against 2017

If a count comes back wildly different from the expected figure, the card says
so. That is the drift warning working, not a bug.

---

## What is real vs. what is placeholder

| Part | Status |
|---|---|
| Rezoning map surface | **Real.** 4,346 current zoning polygons vs. 3,670 from Nov 2017 |
| Admin console queries | **Real.** Live public ArcGIS services, no key |
| Calculators | **Real.** Your models, your arithmetic |
| Signals feed | Placeholder text — wire via `orchestrator.py` |
| Desk columns | Written from real Murfreesboro process and Metro code, but **verify the Monroe Street application status** (2026-404) before publishing |
| Podcast episodes | Placeholder. Needs you and a microphone |

---

## Before any of this goes public

1. **Phone number.** The page carries 615-293-3438 from your EXIT card. Your
   Market Leader site says 615-900-4559. Both ring today.
2. **Broker review.** Your principal broker signs off against TREC advertising
   rules. Firm name, licence and Equal Housing are on the page; the sign-off is
   still theirs.
3. **Privacy policy.** The consent text references data handling and links to
   nothing.
4. **Domain email.** `cameron_sloan@outlook.com` is on the page and undercuts
   the rest of it.
5. **Verify the Monroe Street application** — 615-893-6114.

---

## Deploy, when you are ready

GitHub Desktop → new **public** repo named `midtn` → copy this folder in →
commit → publish (uncheck "keep private", Pages will not serve a private repo)
→ Settings → Pages → Deploy from branch, `main`, `/ (root)`.

Live at `https://<username>.github.io/midtn` in about a minute.

`admin.html` is marked `noindex` and holds no credentials, so it is safe to
publish alongside — but it is a tool for you, not a page for investors.

---

## Where I would pick up next

1. Wire `orchestrator.py` to `datasources.py` so Signals fills with real
   permit and BZA data instead of placeholder text.
2. Add traffic counts, parcel size and sewer availability to the map model.
   Right now it runs on two measured inputs; those three would sharpen it a lot.
3. Extend the map to Rutherford County parcels beyond the city limits.
4. Call RealTracs about MLS Grid access under Bob Lamb's participant licence.
   That is still the unlock for actual listing data, and nothing I built
   substitutes for it.
