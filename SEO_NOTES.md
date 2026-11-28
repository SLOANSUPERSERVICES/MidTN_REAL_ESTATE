# SEO — what's wired, and the one thing you must change

## Change this before publishing

`build_blog.py`, line ~40:

    SITE = "https://sloansuperservices.github.io/MidTN_REAL_ESTATE"

Every canonical tag, social card URL and sitemap entry derives from it. Wrong
value = every card and canonical points at a 404. Set it, then re-run
`python build_blog.py` to regenerate.

The same URL is hardcoded in `index.html`'s canonical and JSON-LD — search for
`sloansuperservices.github.io` and replace all.

## Why blog posts are separate files

Google indexes URLs, not tabs. Content behind a JS tab switch shares one URL
with everything else, so it cannot rank on its own, cannot be linked to, and
cannot carry its own preview card. Each post gets a real address; the Blog tab
on the homepage just links to them.

This is the single highest-leverage structural decision here. Ten articles at
ten URLs is ten chances to rank. Ten articles behind one tab is one.

## Publishing a post

1. Write markdown into `posts/`, with front matter:

       ---
       title: ...
       description: 150-160 characters
       date: 2026-08-20
       desk: Development & Code
       tags: zoning, Nashville, permits
       ---

2. `python build_blog.py`
3. Commit and push.

The builder warns if a description falls outside 80-165 characters — outside
that range Google truncates or ignores it.

## What's in place

**Homepage:** canonical, Open Graph, Twitter card, geo meta,
`RealEstateAgent` and `WebSite` JSON-LD. The agent schema carries your license,
address, service areas and topic expertise, which is what lets search engines
treat you as an entity rather than a page of text.

**Each post:** canonical, OG article tags, `Article` JSON-LD with author and
publisher, `BreadcrumbList`, semantic headings, auto table of contents at three
or more sections.

**Site:** `sitemap.xml` and `robots.txt`, regenerated on every build.
`admin.html` is disallowed in robots and marked `noindex`.

## Fix the phone number — this is now an SEO problem

The schema carries **615-293-3438** from your EXIT card. Your Market Leader
site publishes 615-900-4559. Both ring.

Search engines cross-check name, address and phone across every listing they
can find. A mismatch measurably depresses local ranking, because the engine
cannot tell which record is authoritative. Pick one, then make it identical
across the site schema, your EXIT profile, Market Leader, Google Business
Profile and every directory.

Same argument for the Outlook address. `cameron_sloan@outlook.com` in the
schema of a professional site is a weak trust signal.

## What actually drives traffic here

The tools and the data are the draw, not the sales copy. Three assets can rank:

1. **The rezoning map.** Nobody else publishes a Murfreesboro rezoning
   likelihood surface. That is a linkable asset — local news and investor
   forums link to tools, not to agent bios.
2. **The NOOSTR gate.** "Can I Airbnb this in Nashville" is a high-intent
   query and the honest answer is a zoning lookup. You have the parcel data.
3. **The weekly desks.** Long-tail queries — "Murfreesboro sewer allocation
   variance", "PRD rezoning Murfreesboro", "does Nashville STR permit
   transfer". Low volume, almost zero competition, and the people searching
   them are buying.

Do not chase "Murfreesboro homes for sale". Zillow owns it, and the traffic
would be wrong anyway.

## Next, in order

1. Google Search Console — verify the domain, submit `sitemap.xml`.
2. Google Business Profile with the settled phone number.
3. An OG image. Social cards currently have no picture, which costs click-through.
   1200×630, and add `<meta property="og:image">` to the templates.
4. Internal links — each post should link to the map and to two other posts.
5. Custom domain. `sloansuperservices.github.io/MidTN_REAL_ESTATE` is not a link that earns trust.
