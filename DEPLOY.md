# Deploy — MIDTN investor landing page

Two stages. Stage 1 gets you live today at zero cost and zero billing surface.
Stage 2 waits on the Notion connector.

---

## Stage 1 — GitHub Pages (do this now)

GitHub Pages has no billing mechanism. No card, no credits, no overage. Push as
often as you like — that's the whole reason we're not putting the page on
Netlify, where each production deploy costs 15 of your 300 monthly credits.

**Limits, for the record:** 1 GB repo, 100 GB/month soft bandwidth, 10 builds
per hour. You will not approach any of these.

### Steps

1. Create a **public** repo. The name decides your URL:
   - `sloansuperservices.github.io` → served at `https://sloansuperservices.github.io`
   - anything else, e.g. `midtn` → `https://sloansuperservices.github.io/MidTN_REAL_ESTATE`

2. Add `index.html` at the repo root and push.

3. Repo → **Settings → Pages** → Source: **Deploy from a branch** →
   Branch `main`, folder `/ (root)` → Save.

4. Wait ~60 seconds. Live.

No workflow file, no build step, no Actions. A single static HTML file needs none
of it.

### Custom domain (recommended)

`cameronsloan.github.io` is not a link you want on a business card.

1. Buy a domain, e.g. `midtndeals.com`.
2. At your registrar add:
   - `A` records for `@` → `185.199.108.153`, `185.199.109.153`,
     `185.199.110.153`, `185.199.111.153`
   - `CNAME` for `www` → `sloansuperservices.github.io`
3. Settings → Pages → Custom domain → enter it → check **Enforce HTTPS**
   (the cert can take up to an hour to issue).

This also fixes the `cameron_sloan@outlook.com` problem — once you own the
domain, put a real address on it.

---

## Stage 2 — the buy-box function (after Notion write access works)

The page ships with a mailto fallback, so leads are captured from day one
without this. Add it when the Notion base exists.

### Prerequisites

1. Notion → **Settings → Connections → Develop or manage integrations** →
   New internal integration → copy the secret.
2. Open the **Investors** database → `…` menu → **Connections** → add your
   integration. *Skipping this is the single most common cause of a 404 from
   the API — the token is valid but cannot see the database.*
3. Copy the database ID from the URL:
   `notion.so/<workspace>/`**`a1b2c3d4e5f6...`**`?v=...`

### Option A — Netlify (a second, separate site)

Keep this site apart from the landing page so page edits never spend deploy
credits.

1. New site from the repo. Netlify picks up `netlify.toml` and
   `netlify/functions/buybox.js` automatically.
2. Site configuration → **Environment variables**:

   | Key | Value |
   |---|---|
   | `NOTION_TOKEN` | your integration secret |
   | `NOTION_INVESTORS_DB` | the database ID |
   | `ALLOWED_ORIGIN` | `https://midtndeals.com` — exact, no trailing slash |
   | `CRM_PARSE_EMAIL` | *(optional)* Market Leader lead-parse address |
   | `RESEND_API_KEY` | *(optional)* only if `CRM_PARSE_EMAIL` is set |

3. Endpoint: `https://<site>.netlify.app/.netlify/functions/buybox`

### Option B — Cloudflare Workers (better free tier)

100,000 requests/day, no credit model, no pause-on-overage. Use the wrapper at
the bottom of `buybox.js`; the handler body is unchanged. Set the same variables
as Worker secrets.

### Wire it up

In `index.html`, top of the file:

```js
const CONFIG = {
  BUYBOX_ENDPOINT: "https://your-endpoint/.netlify/functions/buybox",
  ...
};
```

Push. The form posts JSON; on failure it still falls back to mailto, so a broken
endpoint never costs you a lead.

---

## Before you point traffic at this

- [ ] Confirm the phone number. The EXIT card says **615-900-5609**; your Market
      Leader site says 615-900-5609. Both are live right now.
- [ ] Replace the Outlook address with one on your own domain.
- [ ] Have your principal broker at Bob Lamb & Associates review the page against
      TREC advertising rules. Firm name, license number and Equal Housing are
      already on it, but the sign-off should be theirs, not mine.
- [ ] Add a privacy policy link — the consent text references data handling and
      there's currently nothing to point at.
- [ ] Decide whether the calculators carry an "estimates only" interstitial. The
      footer disclaimer covers it; your broker may want it more prominent.

## Security notes

- `NOTION_TOKEN` is server-side only. It must never appear in `index.html`.
  Anyone with that token can read and write the whole base.
- `ALLOWED_ORIGIN` is what stops other sites posting into your database. Set it
  to the real domain, not `*`.
- The function refuses any submission without `consent: true`. That check is
  your TCPA record — leave it alone.
