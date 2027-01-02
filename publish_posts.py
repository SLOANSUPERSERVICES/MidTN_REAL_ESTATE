#!/usr/bin/env python3
"""Check every post in posts/, then rebuild the blog without losing the sitemap.

    python3 publish_posts.py            # check, then build
    python3 publish_posts.py --check    # check only

Runs in .github/workflows/publish-posts.yml whenever a file in posts/ changes.

Why this exists and the workflow does not call build_blog.py directly:
  - build_blog.py writes sitemap.xml from posts/ alone. The daily, monthly and
    commercial reports are also listed there, and a plain rebuild drops them.
  - Nothing should publish with a blank still in it. A post that contains a
    [CAM: ...] note, or has no title, description or date, stops the whole run
    and the site stays as it was.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

import build_blog as bb

# [CAM: ...], [first name], {{FIRST_NAME}}. A Markdown link [text](url) is fine.
BLANK = re.compile(r"\[CAM\b[^\]]*\]?|\[(?:first name|unsubscribe link)\]|\{\{.*?\}\}", re.I)
NOTES = re.compile(r"notes for cam", re.I)
URL = re.compile(r"  <url><loc>(.*?)</loc>.*?</url>", re.S)


def problems(path: Path) -> list[str]:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---") or raw.count("---") < 2:
        return ["it does not start with a title block between --- lines"]
    meta, out = bb.parse(path), []
    block = raw.split("---", 2)[1].lower()
    for key in ("title", "description", "date"):
        if not re.search(rf"^{key}:\s*\S", block, re.M):
            out.append(f"the {key} is missing")
    try:
        datetime.strptime(meta["date"], "%Y-%m-%d")
    except ValueError:
        out.append(f"the date should look like 2027-01-05, not {meta['date']}")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", path.stem):
        out.append("the file name should use only small letters, numbers and dashes")
    for m in BLANK.findall(raw):
        out.append(f"a blank was never filled in: {m}")
    if NOTES.search(raw):
        out.append("it still holds private notes")
    if not meta["body"]:
        out.append("it has no text")
    return out


def main() -> int:
    bad = 0
    for p in sorted(bb.POSTS.glob("*.md")):
        for why in problems(p):
            bad += 1
            print(f"::error file={p.relative_to(bb.ROOT)}::{p.name}: {why}")
    if bad:
        print("Nothing was published.")
        return 1
    if "--check" in sys.argv:
        print("All posts are ready.")
        return 0

    site = bb.ROOT / "sitemap.xml"
    before = site.read_text(encoding="utf-8") if site.exists() else ""
    sys.argv = sys.argv[:1]
    if bb.main():
        return 1
    after = site.read_text(encoding="utf-8")
    have = set(URL.findall(after))
    keep = [m.group(0) for m in URL.finditer(before)
            if m.group(1) not in have]
    if keep:
        site.write_text(after.replace("\n</urlset>", "\n" + "\n".join(keep) + "\n</urlset>"),
                        encoding="utf-8")
    print(f"  kept   {len(keep)} report links in sitemap.xml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
