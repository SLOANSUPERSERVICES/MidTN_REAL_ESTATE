#!/usr/bin/env python3
"""
Build blog post pages from markdown.

Why separate files rather than another tab: Google indexes URLs, not tabs.
Content hidden behind a JS tab switch shares one URL with everything else on
the page, so it cannot rank on its own, cannot be linked to, and cannot be
shared with its own preview card. Every post gets a real URL.

Usage:
    python build_blog.py                    # rebuild all posts + index + sitemap
    python build_blog.py posts/my-post.md   # rebuild one

Post format — YAML-ish front matter, then markdown:

    ---
    title: The permit that doesn't convey
    description: One sentence for search results and social cards. 150-160 chars.
    date: 2026-08-13
    desk: Development & Code
    tags: short-term rental, zoning, Nashville, Davidson County
    ---
    # Heading
    Body...
"""

from __future__ import annotations

import html as _html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
POSTS = ROOT / "posts"
OUT = ROOT / "blog"

# ── set this once ────────────────────────────────────────────────
# Must be the live origin, no trailing slash. Canonical URLs, Open Graph
# images and the sitemap all derive from it, and a wrong value here silently
# points every card and canonical tag at a 404.
SITE = "https://sloansuperservices.github.io/MidTN_REAL_ESTATE"

AGENT = {
    "name": "Cameron Sloan",
    "license": "355570",
    "firm": "EXIT Realty Bob Lamb & Associates",
    "street": "2630 Memorial Blvd",
    "city": "Murfreesboro",
    "region": "TN",
    "zip": "37129",
    # UNRESOLVED — the EXIT card says 615-293-3438, the Market Leader site says
    # 615-900-4559, and both ring. Search engines cross-check name/address/phone
    # across listings; a mismatch measurably depresses local ranking. Settle it
    # and make every property, profile and directory match exactly.
    "phone": "+1-615-293-3438",
    "email": "cameron_sloan@outlook.com",
}

AREAS = ["Murfreesboro", "Nashville", "Rutherford County",
         "Davidson County", "Williamson County", "Wilson County"]


# ── minimal markdown ─────────────────────────────────────────────

def md_inline(t: str) -> str:
    t = _html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*]+?)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    t = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', t)
    return t


def md_to_html(md: str) -> tuple[str, list[tuple[int, str, str]]]:
    """Return (html, headings). Headings feed the table of contents."""
    out, heads, i = [], [], 0
    lines = md.split("\n")
    while i < len(lines):
        ln = lines[i]

        if not ln.strip():
            i += 1
            continue

        if ln.strip() == "---":
            out.append('<hr>')
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)", ln)
        if m:
            lvl = len(m.group(1))
            txt = m.group(2).strip()
            slug = re.sub(r"[^a-z0-9]+", "-", txt.lower()).strip("-")[:60]
            if lvl >= 2:
                heads.append((lvl, slug, txt))
            out.append(f'<h{lvl} id="{slug}">{md_inline(txt)}</h{lvl}>')
            i += 1
            continue

        # table
        if ln.lstrip().startswith("|") and i + 1 < len(lines) and \
           re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
            def cells(r):
                return [c.strip() for c in r.strip().strip("|").split("|")]
            hdr = cells(ln)
            aligns = ["right" if c.strip().endswith(":") and not c.strip().startswith(":")
                      else "left" for c in cells(lines[i + 1])]
            i += 2
            body = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                body.append(cells(lines[i]))
                i += 1
            t = ['<div class="tw"><table>', "<thead><tr>"]
            for j, h in enumerate(hdr):
                t.append(f'<th style="text-align:{aligns[j] if j < len(aligns) else "left"}">{md_inline(h)}</th>')
            t.append("</tr></thead><tbody>")
            for r in body:
                t.append("<tr>")
                for j, c in enumerate(r):
                    t.append(f'<td style="text-align:{aligns[j] if j < len(aligns) else "left"}">{md_inline(c)}</td>')
                t.append("</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue

        # list
        if re.match(r"^\s*[-*]\s+", ln):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(md_inline(re.sub(r"^\s*[-*]\s+", "", lines[i])))
                i += 1
            out.append("<ul>" + "".join(f"<li>{x}</li>" for x in items) + "</ul>")
            continue

        # blockquote
        if ln.lstrip().startswith(">"):
            buf = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{md_inline(' '.join(buf))}</blockquote>")
            continue

        # paragraph
        buf = []
        while i < len(lines) and lines[i].strip() and \
              not re.match(r"^(#{1,4}\s|\s*[-*]\s|\s*\||\s*>)", lines[i]) and \
              lines[i].strip() != "---":
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append(f"<p>{md_inline(' '.join(buf))}</p>")

    return "\n".join(out), heads


def parse(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    meta = {}
    if raw.startswith("---"):
        _, fm, body = raw.split("---", 2)
        for line in fm.strip().split("\n"):
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = v.strip()
    else:
        body = raw
    meta.setdefault("title", path.stem.replace("-", " ").title())
    meta.setdefault("description", "")
    meta.setdefault("date", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    meta.setdefault("desk", "")
    meta["tags"] = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    meta["slug"] = path.stem
    meta["body"] = body.strip()
    return meta


# ── page template ────────────────────────────────────────────────

CSS = """
:root{--vellum:#E9E7DE;--vellum-deep:#DEDBCF;--ledger:#22392F;--ledger-lift:#2C4A3D;
--ink:#1A1D18;--ink-soft:#5A5F55;--rule:#B9B6A7;--oxide:#A03428;--sheet:#F5F4EF;--maxw:720px}
*{box-sizing:border-box}
body{margin:0;background:var(--vellum);color:var(--ink);
font:17px/1.72 Newsreader,ui-serif,Georgia,serif;-webkit-font-smoothing:antialiased}
.top{background:var(--ledger);color:#fff}
.top .in{max-width:var(--maxw);margin:0 auto;padding:1rem clamp(1.1rem,4vw,1.6rem);
display:flex;gap:1rem;align-items:center;justify-content:space-between}
.top a{color:#fff;text-decoration:none;font:700 .78rem/1 Archivo,ui-sans-serif,system-ui;
letter-spacing:.09em;text-transform:uppercase}
.top nav a{color:rgba(255,255,255,.66);margin-left:1.1rem;font-weight:600}
.top nav a:hover{color:#fff}
main{max-width:var(--maxw);margin:0 auto;padding:clamp(1.8rem,5vw,3.2rem) clamp(1.1rem,4vw,1.6rem) 4rem}
.kicker{font:700 .7rem/1 Archivo,ui-sans-serif,system-ui;letter-spacing:.11em;
text-transform:uppercase;color:var(--oxide);margin:0 0 .5rem}
h1{font:600 clamp(1.9rem,5vw,2.7rem)/1.18 Newsreader,ui-serif,Georgia,serif;
margin:0 0 .7rem;letter-spacing:-.01em}
.dek{font-size:1.12rem;line-height:1.6;color:var(--ink-soft);margin:0 0 1.3rem}
.byline{font:600 .74rem/1.5 Archivo,ui-sans-serif,system-ui;letter-spacing:.05em;
color:var(--ink-soft);padding:.9rem 0;border-top:1px solid var(--rule);
border-bottom:1px solid var(--rule);margin:0 0 2rem}
.toc{background:var(--sheet);border:1px solid var(--rule);border-radius:3px;
padding:1.05rem 1.25rem;margin:0 0 2.2rem}
.toc p{font:700 .66rem/1 Archivo,ui-sans-serif,system-ui;letter-spacing:.1em;
text-transform:uppercase;color:var(--ink-soft);margin:0 0 .6rem}
.toc ol{margin:0;padding-left:1.1rem;font-size:.94rem}
.toc li{margin:.28rem 0}
.toc a{color:var(--ledger);text-decoration:none}
.toc a:hover{text-decoration:underline}
article h2{font:600 1.5rem/1.3 Newsreader,ui-serif,Georgia,serif;margin:2.6rem 0 .9rem;
padding-top:.3rem;letter-spacing:-.005em}
article h3{font:600 1.18rem/1.35 Newsreader,ui-serif,Georgia,serif;margin:2rem 0 .7rem}
article p{margin:0 0 1.25rem}
article strong{font-weight:700}
article a{color:var(--oxide);text-underline-offset:2px}
article ul{margin:0 0 1.3rem;padding-left:1.2rem}
article li{margin:.35rem 0}
article hr{border:0;border-top:1px solid var(--rule);margin:2.4rem 0}
blockquote{margin:1.6rem 0;padding:.2rem 0 .2rem 1.15rem;border-left:3px solid var(--oxide);
font-size:1.06rem;color:var(--ink)}
code{font:500 .88em/1 "JetBrains Mono",ui-monospace,Menlo,monospace;
background:rgba(34,57,47,.08);padding:.15em .35em;border-radius:2px}
.tw{overflow-x:auto;margin:1.5rem 0}
table{width:100%;border-collapse:collapse;font:400 .92rem/1.5 Archivo,ui-sans-serif,system-ui}
th{font:700 .66rem/1.3 Archivo,ui-sans-serif,system-ui;letter-spacing:.07em;
text-transform:uppercase;color:var(--ink-soft);padding:0 .7rem .55rem 0;
border-bottom:1.5px solid var(--rule);white-space:nowrap}
td{padding:.55rem .7rem .55rem 0;border-bottom:1px solid var(--vellum-deep);
font-variant-numeric:tabular-nums}
.tags{display:flex;flex-wrap:wrap;gap:.4rem;margin:2.4rem 0 0}
.tags span{font:600 .7rem/1 Archivo,ui-sans-serif,system-ui;letter-spacing:.04em;
padding:.38rem .6rem;border-radius:2px;background:rgba(34,57,47,.09);color:var(--ledger)}
.cta{background:var(--ledger);color:#fff;border-radius:3px;padding:1.5rem 1.6rem;margin:3rem 0 0}
.cta h3{font:600 1.2rem/1.3 Newsreader,ui-serif,Georgia,serif;margin:0 0 .5rem;color:#fff}
.cta p{font-size:.95rem;line-height:1.65;color:rgba(255,255,255,.8);margin:0 0 1.1rem}
.cta a{display:inline-block;background:#fff;color:var(--ledger);text-decoration:none;
font:700 .78rem/1 Archivo,ui-sans-serif,system-ui;letter-spacing:.07em;
text-transform:uppercase;padding:.75rem 1.1rem;border-radius:2px}
.cta a:hover{background:var(--vellum)}
footer{border-top:1px solid var(--rule);margin-top:3rem;padding-top:1.5rem;
font:400 .82rem/1.65 Archivo,ui-sans-serif,system-ui;color:var(--ink-soft)}
footer b{display:block;color:var(--ink);font-weight:700;margin-bottom:.2rem}
footer em{display:block;margin:.9rem 0 0;font-style:normal;font-size:.78rem}
"""


def page(meta: dict, body_html: str, heads: list) -> str:
    url = f"{SITE}/blog/{meta['slug']}.html"
    date = meta["date"]
    desc = meta["description"][:300]
    title_full = f"{meta['title']} | Middle Tennessee Deal Desk"

    toc = ""
    h2s = [(s, t) for lvl, s, t in heads if lvl == 2]
    if len(h2s) >= 3:
        toc = ('<nav class="toc" aria-label="Contents"><p>In this piece</p><ol>'
               + "".join(f'<li><a href="#{s}">{_html.escape(t)}</a></li>' for s, t in h2s)
               + "</ol></nav>")

    # Article + author + publisher, so the byline and org can be understood as
    # entities rather than as loose text.
    ld_article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": meta["title"][:110],
        "description": desc,
        "datePublished": date,
        "dateModified": date,
        "inLanguage": "en-US",
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "url": url,
        "keywords": ", ".join(meta["tags"]),
        "articleSection": meta.get("desk") or "Market analysis",
        "author": {
            "@type": "Person",
            "name": AGENT["name"],
            "jobTitle": "Real Estate Agent",
            "identifier": f"TN License #{AGENT['license']}",
            "worksFor": {"@type": "RealEstateAgent", "name": AGENT["firm"]},
        },
        "publisher": {
            "@type": "RealEstateAgent",
            "name": AGENT["firm"],
            "address": {
                "@type": "PostalAddress",
                "streetAddress": AGENT["street"],
                "addressLocality": AGENT["city"],
                "addressRegion": AGENT["region"],
                "postalCode": AGENT["zip"],
                "addressCountry": "US",
            },
            "telephone": AGENT["phone"],
        },
        "isAccessibleForFree": True,
    }
    ld_crumbs = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Blog", "item": SITE + "/blog/"},
            {"@type": "ListItem", "position": 3, "name": meta["title"], "item": url},
        ],
    }

    tags = ("".join(f"<span>{_html.escape(t)}</span>" for t in meta["tags"]))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_html.escape(title_full)}</title>
<meta name="description" content="{_html.escape(desc)}">
<link rel="canonical" href="{url}">
<meta name="author" content="{AGENT['name']}">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">

<meta property="og:type" content="article">
<meta property="og:site_name" content="Middle Tennessee Deal Desk">
<meta property="og:title" content="{_html.escape(meta['title'])}">
<meta property="og:description" content="{_html.escape(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="en_US">
<meta property="article:published_time" content="{date}">
<meta property="article:author" content="{AGENT['name']}">
<meta property="article:section" content="{_html.escape(meta.get('desk') or 'Market analysis')}">
{chr(10).join(f'<meta property="article:tag" content="{_html.escape(t)}">' for t in meta['tags'])}

<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{_html.escape(meta['title'])}">
<meta name="twitter:description" content="{_html.escape(desc)}">

<meta name="geo.region" content="US-TN">
<meta name="geo.placename" content="Murfreesboro, Tennessee">

<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;600;700;800&family=Newsreader:opsz,wght@6..72,400;6..72,600&family=JetBrains+Mono:wght@500&display=swap" rel="stylesheet">

<script type="application/ld+json">{json.dumps(ld_article, separators=(',', ':'))}</script>
<script type="application/ld+json">{json.dumps(ld_crumbs, separators=(',', ':'))}</script>

<style>{CSS}</style>
</head>
<body>

<div class="top"><div class="in">
  <a href="{SITE}/">Middle Tennessee Deal Desk</a>
  <nav><a href="{SITE}/blog/">Blog</a><a href="{SITE}/#desk">Run the numbers</a><a href="{SITE}/#buybox">Buy box</a></nav>
</div></div>

<main>
  <p class="kicker">{_html.escape(meta.get('desk') or 'Market analysis')}</p>
  <h1>{_html.escape(meta['title'])}</h1>
  <p class="dek">{_html.escape(desc)}</p>
  <p class="byline">{AGENT['name']} &middot; TN Lic. #{AGENT['license']} &middot;
     <time datetime="{date}">{datetime.strptime(date, '%Y-%m-%d').strftime('%B %-d, %Y')}</time></p>

  {toc}

  <article>
{body_html}
  </article>

  <div class="tags">{tags}</div>

  <div class="cta">
    <h3>Send me your buy box</h3>
    <p>Price band, asset types, counties, target return. I run every new listing and county filing against it and flag what fits &mdash; usually before it is widely marketed.</p>
    <a href="{SITE}/#buybox">Set your criteria</a>
  </div>

  <footer>
    <b>{AGENT['name']}</b>
    TN Real Estate License #{AGENT['license']}<br>
    {AGENT['firm']} &mdash; Independent Member Broker<br>
    {AGENT['street']}, {AGENT['city']}, {AGENT['region']} {AGENT['zip']}
    <em>Equal Housing Opportunity. All figures are compiled from public records and
    believed reliable but not guaranteed. Nothing here is investment, tax or legal
    advice. Verify independently before making any purchase decision.</em>
  </footer>
</main>
</body>
</html>
"""


# ── index + sitemap ──────────────────────────────────────────────

def build_index(posts: list[dict]) -> str:
    items = ""
    for p in posts:
        d = datetime.strptime(p["date"], "%Y-%m-%d").strftime("%B %-d, %Y")
        items += f"""
    <article class="pcard">
      <p class="kicker">{_html.escape(p.get('desk') or 'Market analysis')} &middot; {d}</p>
      <h2><a href="{SITE}/blog/{p['slug']}.html">{_html.escape(p['title'])}</a></h2>
      <p class="dek">{_html.escape(p['description'])}</p>
    </article>"""

    ld = {"@context": "https://schema.org", "@type": "Blog",
          "name": "Middle Tennessee Deal Desk",
          "description": "Zoning, permits and deal analysis for Middle Tennessee investment property.",
          "url": f"{SITE}/blog/",
          "blogPost": [{"@type": "BlogPosting", "headline": p["title"],
                        "datePublished": p["date"],
                        "url": f"{SITE}/blog/{p['slug']}.html"} for p in posts]}

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Blog — Middle Tennessee Deal Desk | Zoning, Permits &amp; Deal Analysis</title>
<meta name="description" content="Weekly analysis of zoning changes, permit activity and investment property deals across Murfreesboro, Nashville and Middle Tennessee. Written from public records.">
<link rel="canonical" href="{SITE}/blog/">
<meta name="robots" content="index,follow">
<meta property="og:type" content="website">
<meta property="og:title" content="Middle Tennessee Deal Desk — Blog">
<meta property="og:description" content="Weekly analysis of zoning, permits and deals across Murfreesboro and Nashville.">
<meta property="og:url" content="{SITE}/blog/">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wght@400;600;700;800&family=Newsreader:opsz,wght@6..72,400;6..72,600&display=swap" rel="stylesheet">
<script type="application/ld+json">{json.dumps(ld, separators=(',', ':'))}</script>
<style>{CSS}
.pcard{{padding:1.7rem 0;border-bottom:1px solid var(--rule)}}
.pcard:last-child{{border-bottom:0}}
.pcard h2{{font:600 1.4rem/1.3 Newsreader,ui-serif,Georgia,serif;margin:.15rem 0 .5rem}}
.pcard h2 a{{color:var(--ink);text-decoration:none}}
.pcard h2 a:hover{{color:var(--oxide)}}
.pcard .dek{{font-size:1rem;margin:0}}
.lede{{font-size:1.1rem;color:var(--ink-soft);margin:0 0 2rem;max-width:60ch}}
</style>
</head>
<body>
<div class="top"><div class="in">
  <a href="{SITE}/">Middle Tennessee Deal Desk</a>
  <nav><a href="{SITE}/#desk">Run the numbers</a><a href="{SITE}/#buybox">Buy box</a></nav>
</div></div>
<main>
  <p class="kicker">The desks</p>
  <h1>Zoning, permits, and what the filings actually say</h1>
  <p class="lede">Weekly, from public records. Register of Deeds transfers, assessor data,
  permit filings and planning commission agendas across Rutherford and Davidson counties &mdash;
  with the arithmetic shown.</p>
  {items}
  <footer>
    <b>{AGENT['name']}</b>
    TN Real Estate License #{AGENT['license']}<br>
    {AGENT['firm']} &mdash; Independent Member Broker<br>
    {AGENT['street']}, {AGENT['city']}, {AGENT['region']} {AGENT['zip']}
    <em>Equal Housing Opportunity.</em>
  </footer>
</main>
</body>
</html>
"""


def build_sitemap(posts: list[dict]) -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [(SITE + "/", today, "weekly", "1.0"),
            (SITE + "/blog/", today, "weekly", "0.9")]
    urls += [(f"{SITE}/blog/{p['slug']}.html", p["date"], "monthly", "0.8") for p in posts]
    body = "".join(
        f"\n  <url><loc>{u}</loc><lastmod>{m}</lastmod>"
        f"<changefreq>{c}</changefreq><priority>{p}</priority></url>"
        for u, m, c, p in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}\n</urlset>\n'


def main() -> int:
    POSTS.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    files = [Path(a) for a in sys.argv[1:]] or sorted(POSTS.glob("*.md"))
    if not files:
        print("No posts found in posts/"); return 1

    posts = []
    for f in files:
        m = parse(f)
        body, heads = md_to_html(m["body"])
        (OUT / f"{m['slug']}.html").write_text(page(m, body, heads), encoding="utf-8")
        posts.append(m)
        print(f"  built  blog/{m['slug']}.html   ({len(m['description'])} char description)")
        if not 80 <= len(m["description"]) <= 165:
            print(f"    ! description is {len(m['description'])} chars — aim for 150-160 "
                  f"so search results show it in full without truncation")

    posts.sort(key=lambda p: p["date"], reverse=True)
    (OUT / "index.html").write_text(build_index(posts), encoding="utf-8")
    (ROOT / "sitemap.xml").write_text(build_sitemap(posts), encoding="utf-8")
    (ROOT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nDisallow: /admin.html\n\nSitemap: {SITE}/sitemap.xml\n",
        encoding="utf-8")
    print(f"  built  blog/index.html, sitemap.xml, robots.txt  ({len(posts)} posts)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
