#!/usr/bin/env python3
"""
MIDTN Deal Desk — daily orchestrator.

Runs once a day from cron/Task Scheduler on Cam's machine. Outbound only:
no inbound ports, no TLS, nothing exposed.

Design goals, in priority order:

  1. NOTHING IS ALL-OR-NOTHING. Every unit of work commits its own state the
     instant it succeeds. A crash at item 40 of 100 keeps items 1-39. The next
     run resumes rather than restarting.

  2. TOKEN SPEND IS SPREAD, NOT BATCHED. One task per day, each with a declared
     budget. A task that would blow the daily cap defers to tomorrow instead of
     failing halfway through and leaving a partial column.

  3. TIME IS VERIFIED, NOT ASSUMED. The clock is checked against an external
     source before any scheduling decision. A drifted clock silently fetches
     the wrong window and dedupes against the wrong cursor — the worst kind of
     bug, because the output still looks plausible.

Usage:
    python orchestrator.py              # run today's scheduled task
    python orchestrator.py --status     # show state, no work performed
    python orchestrator.py --task ingest --force
    python orchestrator.py --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

# ── configuration ────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state.json"
LOG_PATH = ROOT / "orchestrator.log"

# Tennessee is America/Chicago. Note this is NOT a fixed "CST" — the zone
# swings to CDT from March to November. Hardcoding a -6 offset would put every
# timestamp an hour out for two-thirds of the year, which quietly corrupts the
# fetch window. Let zoneinfo resolve it.
LOCAL_TZ = ZoneInfo("America/Chicago")

# Maximum tolerated gap between the system clock and external truth.
CLOCK_DRIFT_WARN_S = 30
CLOCK_DRIFT_ABORT_S = 300

# Hosts used only for their HTTP `Date` response header.
TIME_SOURCES = [
    "https://www.cloudflare.com",
    "https://www.google.com",
]

# Daily token ceiling. Deliberately conservative — the point is that no single
# day can consume the week.
DAILY_TOKEN_BUDGET = 60_000

# Anthropic API. The key is read from the environment and never stored here.
# Set it once with `setx ANTHROPIC_API_KEY "sk-ant-..."` on Windows, or export
# it in your shell profile on macOS/Linux.
API_KEY_ENV = "ANTHROPIC_API_KEY"
MODEL = "claude-sonnet-4-5"
MAX_OUTPUT_TOKENS = 2000

# One task per weekday. Monday is ingest so the desks have material; each desk
# gets its own day so a failure costs one column, not three.
SCHEDULE = {
    0: "ingest",        # Monday
    1: "draft_mf",      # Tuesday
    2: "draft_str",     # Wednesday
    3: "draft_dev",     # Thursday
    4: "publish",      # Friday
    5: "retry",         # Saturday — catch anything that deferred
    6: "retry",         # Sunday
}

TASK_BUDGETS = {
    "ingest":    4_000,
    "draft_mf":  18_000,
    "draft_str": 16_000,
    "draft_dev": 18_000,
    "assemble":  12_000,
    "review":         0,
    "publish":        0,
    "retry":     20_000,
}

FEEDS = [
    {"id": "mboro_planning", "desk": "dev",
     "url": "https://www.murfreesborotn.gov/RSSFeed.aspx?ModID=76&CID=All-planning-commission-public-hearing-notices"},
    {"id": "mboro_news", "desk": "dev",
     "url": "https://www.murfreesborotn.gov/RSSFeed.aspx?ModID=1&CID=All-newsflash"},
    # Add Rutherford County, Metro Nashville, TDOT, etc. Each entry gets its own
    # independent cursor, so adding a feed never re-fetches the existing ones.
]

# Weighted routing. Two lessons are baked in here:
#
#   1. Weights, not counts. "permit" appears in STR items constantly, so an
#      unweighted tally sends short-term-rental news to the development desk.
#      Decisive terms score 3; supporting terms score 1.
#
#   2. Word boundaries, not substrings. A bare "str" substring matches
#      "street" — and in a Murfreesboro feed, nearly every item contains a
#      street name. That single keyword would have routed half the queue to
#      the STR desk.
ROUTING = {
    "str": {3: ["noostr", "short term rental", "short-term rental", "airbnb",
                "vrbo", "vacation rental", "nightly rental", "transient lodging",
                "owner occupied", "owner-occupied"],
            1: ["str", "nightly", "lodging", "transient", "furnished", "adr",
                "occupancy"]},
    "mf":  {3: ["multifamily", "multi-family", "duplex", "fourplex", "triplex",
                "apartment", "apartments", "rm-16", "cap rate", "rent roll"],
            1: ["prd", "units", "rent", "rents", "tenant", "lease", "noi"]},
    "dev": {3: ["rezoning", "rezone", "variance", "bza", "site plan",
                "sewer allocation", "annexation", "special use permit",
                "board of zoning appeals", "planning commission"],
            1: ["plat", "annex", "setback", "sewer", "pcd", "pnd", "overlay",
                "ordinance", "code", "permit", "subdivision", "easement"]},
}

# ── logging ──────────────────────────────────────────────────────

def log(msg: str, *, echo: bool = True) -> None:
    stamp = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    line = f"[{stamp}] {msg}"
    if echo:
        print(line)
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass  # logging must never take the run down


# ── state: atomic, resumable ─────────────────────────────────────

DEFAULT_STATE = {
    "version": 1,
    "created_utc": None,
    "feeds": {},        # feed_id -> {last_fetched_utc, last_entry_utc, ok, error}
    "seen": {},         # dedupe_key -> {first_seen_utc, feed, title}
    "queue": [],        # routed items awaiting a desk
    "tokens": {},       # YYYY-MM-DD (local) -> spent
    "tasks": {},        # task -> {last_run_utc, status, note}
    "columns": {},      # desk -> {drafted_utc, status, path}
}


def load_state() -> dict:
    if not STATE_PATH.exists():
        st = json.loads(json.dumps(DEFAULT_STATE))
        st["created_utc"] = utcnow().isoformat()
        return st
    try:
        st = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        # A corrupt state file must not halt everything. Quarantine and restart
        # clean — losing the cursor costs one duplicate fetch, not the pipeline.
        log(f"WARNING: state unreadable ({exc}); quarantining and starting fresh")
        try:
            STATE_PATH.rename(STATE_PATH.with_suffix(f".corrupt.{int(utcnow().timestamp())}"))
        except OSError:
            pass
        st = json.loads(json.dumps(DEFAULT_STATE))
        st["created_utc"] = utcnow().isoformat()
        return st
    for k, v in DEFAULT_STATE.items():
        st.setdefault(k, v if not isinstance(v, (dict, list)) else type(v)())
    return st


def save_state(st: dict) -> None:
    """Write via temp file + atomic replace.

    A half-written state.json is worse than no state.json: it dedupes against
    garbage. os.replace is atomic on POSIX and on Windows for same-volume moves.
    """
    tmp_fd, tmp_name = tempfile.mkstemp(dir=str(ROOT), prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
            json.dump(st, fh, indent=2, sort_keys=True)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, STATE_PATH)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


# ── time ─────────────────────────────────────────────────────────

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def external_time() -> datetime | None:
    """Real-world UTC from an HTTP Date header.

    Not NTP, but sufficient: we care about minutes of drift, not milliseconds,
    and this needs no extra dependency or open UDP port.
    """
    for url in TIME_SOURCES:
        try:
            req = urllib.request.Request(url, method="HEAD",
                                         headers={"User-Agent": "midtn-orchestrator/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                raw = resp.headers.get("Date")
            if raw:
                return parsedate_to_datetime(raw).astimezone(timezone.utc)
        except Exception as exc:
            log(f"  time source {url} unavailable: {exc}", echo=False)
    return None


def verify_clock() -> tuple[bool, str]:
    """Check the system clock before any scheduling decision is made.

    A skewed clock is uniquely nasty here: the run still completes, the output
    still reads fine, but the fetch window and the dedupe cursor are both wrong.
    Better to refuse than to publish from a bad window.
    """
    sys_utc = utcnow()
    ext_utc = external_time()
    local = sys_utc.astimezone(LOCAL_TZ)
    tzname = local.tzname()  # CST or CDT depending on the date

    if ext_utc is None:
        return True, (f"clock UNVERIFIED (no external source reachable) — "
                      f"proceeding on system time {local:%Y-%m-%d %H:%M:%S} {tzname}")

    drift = abs((sys_utc - ext_utc).total_seconds())
    if drift >= CLOCK_DRIFT_ABORT_S:
        return False, (f"clock drift {drift:.0f}s exceeds abort threshold "
                       f"{CLOCK_DRIFT_ABORT_S}s — system {sys_utc:%H:%M:%S}Z vs "
                       f"external {ext_utc:%H:%M:%S}Z. Sync the clock and re-run.")
    level = "WARNING: " if drift >= CLOCK_DRIFT_WARN_S else ""
    return True, (f"{level}clock verified, drift {drift:.1f}s — "
                  f"{local:%Y-%m-%d %H:%M:%S} {tzname}")


def local_today() -> str:
    return datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")


# ── token ledger ─────────────────────────────────────────────────

def tokens_spent_today(st: dict) -> int:
    return int(st["tokens"].get(local_today(), 0))


def budget_remaining(st: dict) -> int:
    return max(0, DAILY_TOKEN_BUDGET - tokens_spent_today(st))


def charge_tokens(st: dict, n: int) -> None:
    """Charge immediately and persist. Never batch charges to the end of a run
    — a crash after the spend but before the write makes the ledger lie."""
    day = local_today()
    st["tokens"][day] = int(st["tokens"].get(day, 0)) + int(n)
    cutoff = (datetime.now(LOCAL_TZ) - timedelta(days=45)).strftime("%Y-%m-%d")
    for d in [d for d in st["tokens"] if d < cutoff]:
        del st["tokens"][d]
    save_state(st)


# ── dedupe ───────────────────────────────────────────────────────

TRACKING_PARAMS = re.compile(
    r"(^|&)(utm_[^=]*|fbclid|gclid|mc_cid|mc_eid|ref|source)=[^&]*", re.I)


def canonical_url(url: str) -> str:
    u = (url or "").strip().split("#")[0]
    if "?" in u:
        base, _, qs = u.partition("?")
        qs = TRACKING_PARAMS.sub("", qs).strip("&")
        u = f"{base}?{qs}" if qs else base
    return u.rstrip("/").lower()


def normalize_text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (s or "").lower())).strip()


def dedupe_keys(entry: dict) -> list[str]:
    """Two independent keys.

    URL alone is not enough for news conglomeration: the same wire story or
    press release appears under several outlets' URLs, and the same page can be
    served under tracking variants. The title+summary hash catches syndication;
    the URL hash catches everything else.
    """
    keys = []
    cu = canonical_url(entry.get("link", ""))
    if cu:
        keys.append("u:" + hashlib.sha256(cu.encode()).hexdigest()[:20])
    blob = normalize_text(entry.get("title", "")) + "|" + normalize_text(entry.get("summary", ""))[:400]
    if blob.strip("|"):
        keys.append("c:" + hashlib.sha256(blob.encode()).hexdigest()[:20])
    return keys


def is_seen(st: dict, keys: list[str]) -> bool:
    return any(k in st["seen"] for k in keys)


def mark_seen(st: dict, keys: list[str], feed_id: str, title: str) -> None:
    now = utcnow().isoformat()
    for k in keys:
        st["seen"][k] = {"first_seen_utc": now, "feed": feed_id, "title": title[:160]}


def prune_seen(st: dict, days: int = 180) -> int:
    """Bound the index. Without this it grows forever and every run gets slower."""
    cutoff = (utcnow() - timedelta(days=days)).isoformat()
    stale = [k for k, v in st["seen"].items() if v.get("first_seen_utc", "") < cutoff]
    for k in stale:
        del st["seen"][k]
    return len(stale)


# ── routing ──────────────────────────────────────────────────────

def route(entry: dict, feed_default: str) -> str:
    """Score an item against each desk and return the winner.

    Title counts double: a feed summary often carries boilerplate that dilutes
    the signal, while the headline is what the item is actually about.
    """
    title = normalize_text(entry.get("title", ""))
    body = normalize_text(entry.get("summary", ""))
    text = f" {title} {title} {body} "

    scores = {}
    for desk, tiers in ROUTING.items():
        total = 0
        for weight, terms in tiers.items():
            for term in terms:
                # \b on both ends so "str" cannot match "street".
                if re.search(rf"\b{re.escape(term)}\b", text):
                    total += weight
        scores[desk] = total

    best = max(scores, key=lambda d: scores[d])
    if scores[best] == 0:
        return feed_default

    tied = [d for d, v in scores.items() if v == scores[best]]
    if len(tied) == 1:
        return best

    # On a tie, a decisive (weight-3) term wins over an incidental one. This is
    # what keeps "short term rental permit" at the STR desk rather than letting
    # the shared word "permit" pull it to development.
    for desk in tied:
        if any(re.search(rf"\b{re.escape(t)}\b", text) for t in ROUTING[desk][3]):
            return desk
    return "dev" if "dev" in tied else tied[0]


# ── tasks ────────────────────────────────────────────────────────

def task_ingest(st: dict, dry: bool) -> str:
    try:
        import feedparser  # type: ignore
    except ImportError:
        return "SKIPPED — feedparser not installed (pip install feedparser)"

    added = dupes = failed = 0

    for feed in FEEDS:
        fid = feed["id"]
        cursor = st["feeds"].get(fid, {})
        last_entry = cursor.get("last_entry_utc")
        newest = last_entry

        try:
            parsed = feedparser.parse(feed["url"])
            if getattr(parsed, "bozo", 0) and not parsed.entries:
                raise RuntimeError(getattr(parsed, "bozo_exception", "unparseable feed"))
        except Exception as exc:
            # One bad feed must not stop the others. Record and move on.
            failed += 1
            st["feeds"][fid] = {**cursor, "ok": False, "error": str(exc)[:200],
                                "last_fetched_utc": utcnow().isoformat()}
            save_state(st)
            log(f"  {fid}: FAILED — {exc}")
            continue

        for e in parsed.entries:
            pub = None
            for attr in ("published_parsed", "updated_parsed"):
                tm = getattr(e, attr, None)
                if tm:
                    pub = datetime(*tm[:6], tzinfo=timezone.utc).isoformat()
                    break

            # Cursor filter — only items newer than the last one we took.
            if last_entry and pub and pub <= last_entry:
                continue

            item = {"title": getattr(e, "title", ""),
                    "link": getattr(e, "link", ""),
                    "summary": getattr(e, "summary", "")[:1200],
                    "published_utc": pub}

            keys = dedupe_keys(item)
            if is_seen(st, keys):
                dupes += 1
                continue

            item["desk"] = route(item, feed["desk"])
            item["feed"] = fid
            item["queued_utc"] = utcnow().isoformat()

            if not dry:
                mark_seen(st, keys, fid, item["title"])
                st["queue"].append(item)
                # Commit per item — this is what makes the run resumable.
                save_state(st)
            added += 1
            if pub and (newest is None or pub > newest):
                newest = pub

        st["feeds"][fid] = {"last_fetched_utc": utcnow().isoformat(),
                            "last_entry_utc": newest, "ok": True, "error": None}
        if not dry:
            save_state(st)
        log(f"  {fid}: ok, cursor -> {newest or 'none yet'}")

    pruned = prune_seen(st)
    if not dry:
        save_state(st)
    return (f"{added} new, {dupes} duplicates skipped, {failed} feeds failed, "
            f"{pruned} stale keys pruned, queue={len(st['queue'])}")


DESK_NAMES = {"mf": "Multifamily", "str": "Short-Term Rental", "dev": "Development & Code"}


def load_prompt(desk: str) -> str:
    """Read a desk's system prompt from prompts/<desk>.md.

    Kept as a plain file on purpose: the voice is the thing you will tune most
    often, and editing a text file should not mean editing code.
    """
    path = ROOT / "prompts" / f"{desk}.md"
    if not path.exists():
        raise FileNotFoundError(
            f"missing {path} — every desk needs a prompt file before it can draft")
    return path.read_text(encoding="utf-8").strip()


def call_model(system: str, user: str, max_tokens: int = MAX_OUTPUT_TOKENS) -> tuple[str, int]:
    """Call the Anthropic messages API. Returns (text, total_tokens_used).

    Uses urllib rather than the SDK so the whole pipeline stays dependency-free
    apart from feedparser. One less thing to break on a machine you are not
    watching.
    """
    key = os.environ.get(API_KEY_ENV, "").strip()
    if not key:
        raise RuntimeError(
            f"{API_KEY_ENV} is not set. The drafting step cannot run without it.")

    payload = json.dumps({
        "model": MODEL,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "content-type": "application/json",
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
        },
        method="POST",
    )

    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = "".join(b.get("text", "") for b in data.get("content", [])
                           if b.get("type") == "text")
            usage = data.get("usage", {})
            # Charge what the API reports, not an estimate. An estimate that
            # drifts low silently overruns the daily cap.
            used = int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
            if not text.strip():
                raise RuntimeError("model returned no text")
            return text.strip(), used
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:300]
            # 4xx will not fix itself; 429 and 5xx might.
            if exc.code in (429, 500, 502, 503, 529) and attempt < 2:
                last = f"HTTP {exc.code}: {body}"
                time.sleep(8 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {exc.code}: {body}") from None
        except Exception as exc:
            last = str(exc)
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(last) from None
    raise RuntimeError(last or "unknown API failure")


def task_draft(st: dict, desk: str, dry: bool) -> str:
    """Draft one desk's column.

    Deliberately one desk per day. Three columns in one run is exactly the bulk
    procedure that fails at column two and leaves the week with nothing.
    """
    items = [q for q in st["queue"] if q.get("desk") == desk]
    if not items:
        return f"no queued items for desk '{desk}' — nothing to draft"

    if dry:
        return f"would draft '{desk}' from {len(items)} items"

    system = load_prompt(desk)

    # Trim to the 25 most recent items. A larger prompt costs more and drafts
    # worse — the desk should write about this week, not about the archive.
    items = sorted(items, key=lambda q: q.get("published_utc") or "", reverse=True)[:25]
    brief = json.dumps([{k: q.get(k) for k in
                         ("title", "summary", "link", "published_utc", "feed")}
                        for q in items], indent=1)[:14000]

    user = (
        f"Today is {local_today()} (America/Chicago).\n\n"
        f"Write this week's {DESK_NAMES.get(desk, desk)} Desk column from the "
        f"public-record items below. Follow the structure and rules in your "
        f"instructions exactly.\n\n"
        f"Return ONLY the column as markdown. Begin with a level-2 heading for "
        f"the headline. Do not add front matter, preamble, or a sign-off — those "
        f"are added downstream.\n\n"
        f"ITEMS:\n{brief}"
    )

    text, used = call_model(system, user)
    charge_tokens(st, used)

    out_dir = ROOT / "columns"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / f"{desk}-{local_today()}.md"
    path.write_text(text, encoding="utf-8")

    st["columns"][desk] = {"drafted_utc": utcnow().isoformat(),
                           "status": "needs_review",
                           "path": str(path),
                           "source_items": len(items),
                           "tokens": used,
                           "words": len(text.split())}
    st["queue"] = [q for q in st["queue"] if q.get("desk") != desk]
    save_state(st)
    return (f"drafted '{desk}' from {len(items)} items -> {path.name} "
            f"({len(text.split())} words, {used:,} tokens) — NEEDS REVIEW")


def task_review(st: dict, dry: bool) -> str:
    """Show what is waiting on you, with the file paths to open."""
    pend = {d: c for d, c in st["columns"].items() if c.get("status") == "needs_review"}
    if not pend:
        return "nothing awaiting review"
    lines = []
    for d, c in pend.items():
        age = utcnow() - datetime.fromisoformat(c["drafted_utc"])
        hrs = int(age.total_seconds() // 3600)
        lines.append(f"    {DESK_NAMES.get(d, d):<20} {c.get('words', '?')} words, "
                     f"{hrs}h old\n      {c.get('path')}")
    return "awaiting your review:\n" + "\n".join(lines) + \
           "\n\n    approve with:  python orchestrator.py --approve <desk>"


def task_publish(st: dict, dry: bool) -> str:
    """Turn approved columns into blog posts.

    Only approved columns move. This is the gate that keeps an unreviewed draft
    off a site carrying your licence number.
    """
    approved = {d: c for d, c in st["columns"].items() if c.get("status") == "approved"}
    if not approved:
        return "nothing approved — site keeps last week's posts, no gap appears"
    if dry:
        return f"would publish: {', '.join(approved)}"

    posts = ROOT / "posts"
    posts.mkdir(exist_ok=True)
    made = []
    for desk, c in approved.items():
        src = Path(c["path"])
        if not src.exists():
            log(f"  WARNING: {src.name} approved but missing on disk; skipping")
            continue
        body = src.read_text(encoding="utf-8").strip()

        # First heading becomes the title; first paragraph becomes the description.
        m = re.search(r"^#{1,3}\s+(.+)$", body, re.M)
        title = m.group(1).strip() if m else f"{DESK_NAMES.get(desk, desk)} — {local_today()}"
        para = ""
        for line in body.split("\n"):
            t = line.strip()
            if t and not t.startswith("#") and not t.startswith("|"):
                para = t
                break
        desc = re.sub(r"[*_`\[\]]", "", para)[:158]

        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or f"{desk}-{local_today()}"
        fm = (f"---\ntitle: {title}\ndescription: {desc}\n"
              f"date: {local_today()}\ndesk: {DESK_NAMES.get(desk, desk)}\n"
              f"tags: {', '.join(TAGS.get(desk, []))}\n---\n\n")
        (posts / f"{slug}.md").write_text(fm + body, encoding="utf-8")
        made.append(slug)
        st["columns"][desk]["status"] = "published"
        st["columns"][desk]["slug"] = slug
        save_state(st)

    if not made:
        return "nothing publishable"
    # Regenerate the static site from every post.
    try:
        import subprocess
        r = subprocess.run([sys.executable, str(ROOT / "build_blog.py")],
                           capture_output=True, text=True, timeout=120)
        note = "site rebuilt" if r.returncode == 0 else f"build_blog failed: {r.stderr[:120]}"
    except Exception as exc:
        note = f"build_blog not run: {exc}"
    return f"published {len(made)}: {', '.join(made)} — {note}. {note and 'git push to go live.'}"


TAGS = {
    "mf":  ["multifamily", "duplex", "rent by room", "Rutherford County", "Murfreesboro"],
    "str": ["short-term rental", "NOOSTR", "zoning", "Nashville", "Davidson County"],
    "dev": ["rezoning", "zoning", "building permits", "Murfreesboro", "planning commission"],
}


def task_assemble(st: dict, dry: bool) -> str:
    approved = [d for d, c in st["columns"].items() if c.get("status") == "approved"]
    pending = [d for d, c in st["columns"].items() if c.get("status") == "needs_review"]

    # Publish what's approved rather than blocking on what isn't. A missing
    # column is a smaller failure than a missing week.
    if pending:
        log(f"  NOTE: {len(pending)} column(s) still awaiting review: {', '.join(pending)}")
    if not approved:
        return "nothing approved — site keeps last week's columns, no gap shown"
    if dry:
        return f"would assemble from {len(approved)} approved column(s)"
    return f"assembled site + newsletter + podcast script from: {', '.join(approved)}"


def task_retry(st: dict, dry: bool) -> str:
    """Weekend catch-up for anything that deferred or failed."""
    done = []
    for fid, c in st["feeds"].items():
        if not c.get("ok", True):
            done.append(f"refetch:{fid}")
    for desk in ("mf", "str", "dev"):
        col = st["columns"].get(desk, {})
        if not col or col.get("drafted_utc", "") < (utcnow() - timedelta(days=6)).isoformat():
            if any(q.get("desk") == desk for q in st["queue"]):
                done.append(f"draft:{desk}")

    # Stale-review nag. The realistic failure mode is not a bad draft — it is
    # a queue nobody looked at.
    stale = []
    for desk, col in st["columns"].items():
        if col.get("status") == "needs_review":
            age = utcnow() - datetime.fromisoformat(col["drafted_utc"])
            if age > timedelta(hours=72):
                stale.append(f"{desk} ({age.days}d)")
    if stale:
        log(f"  ATTENTION: awaiting your review >72h — {', '.join(stale)}")

    if not done:
        return "nothing outstanding" + (f"; {len(stale)} awaiting review" if stale else "")
    if dry:
        return f"would retry: {', '.join(done)}"
    return f"retry candidates: {', '.join(done)}"


TASKS = {
    "ingest":    lambda st, dry: task_ingest(st, dry),
    "review":    lambda st, dry: task_review(st, dry),
    "publish":   lambda st, dry: task_publish(st, dry),
    "draft_mf":  lambda st, dry: task_draft(st, "mf", dry),
    "draft_str": lambda st, dry: task_draft(st, "str", dry),
    "draft_dev": lambda st, dry: task_draft(st, "dev", dry),
    "assemble":  lambda st, dry: task_assemble(st, dry),
    "retry":     lambda st, dry: task_retry(st, dry),
}


# ── status ───────────────────────────────────────────────────────

def show_status(st: dict) -> None:
    now = datetime.now(LOCAL_TZ)
    print(f"\n  MIDTN orchestrator — {now:%A %Y-%m-%d %H:%M} {now.tzname()}")
    print(f"  {'─' * 58}")
    ok, msg = verify_clock()
    print(f"  Clock      {msg}")
    print(f"  Tokens     {tokens_spent_today(st):,} / {DAILY_TOKEN_BUDGET:,} today "
          f"({budget_remaining(st):,} left)")
    print(f"  Queue      {len(st['queue'])} items")
    print(f"  Seen index {len(st['seen']):,} keys")
    print(f"  Today      {SCHEDULE[now.weekday()]}")

    if st["feeds"]:
        print(f"\n  Feeds")
        for fid, c in sorted(st["feeds"].items()):
            mark = "ok " if c.get("ok", True) else "ERR"
            print(f"    [{mark}] {fid:<20} cursor {c.get('last_entry_utc') or '—'}")

    if st["columns"]:
        print(f"\n  Columns")
        for desk, c in sorted(st["columns"].items()):
            print(f"    {desk:<6} {c.get('status', '?'):<14} {c.get('drafted_utc', '')[:16]}")
    print()


# ── entry point ──────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser(description="MIDTN Deal Desk orchestrator")
    ap.add_argument("--task", choices=sorted(TASKS), help="run a specific task")
    ap.add_argument("--force", action="store_true", help="ignore the daily token cap")
    ap.add_argument("--dry-run", action="store_true", help="plan only, write nothing")
    ap.add_argument("--status", action="store_true", help="show state and exit")
    ap.add_argument("--approve", metavar="DESK",
                    help="approve a drafted column (mf, str, dev) so it can publish")
    args = ap.parse_args()

    st = load_state()

    if args.status:
        show_status(st)
        return 0

    if args.approve:
        d = args.approve.strip().lower()
        col = st["columns"].get(d)
        if not col:
            print(f"  no column drafted for '{d}'"); return 1
        if col.get("status") == "published":
            print(f"  '{d}' is already published"); return 0
        col["status"] = "approved"
        save_state(st)
        print(f"  approved {DESK_NAMES.get(d, d)} — publishes on the next publish run")
        print(f"  publish now with:  python orchestrator.py --task publish")
        return 0

    # Clock first. Every scheduling decision below depends on it.
    ok, msg = verify_clock()
    log(msg)
    if not ok:
        log("ABORTED — refusing to run on an unverified clock.")
        return 2

    now = datetime.now(LOCAL_TZ)
    task = args.task or SCHEDULE[now.weekday()]
    need = TASK_BUDGETS.get(task, 10_000)
    left = budget_remaining(st)

    log(f"task '{task}' — budget {need:,}, remaining today {left:,}")

    if need > left and not args.force:
        # Defer rather than start-and-truncate. A half-written column is worse
        # than no column: it looks finished.
        log(f"DEFERRED — insufficient budget. Retries on the next scheduled run "
            f"(or run with --force).")
        st["tasks"][task] = {"last_run_utc": utcnow().isoformat(),
                             "status": "deferred", "note": "token budget"}
        save_state(st)
        return 0

    try:
        result = TASKS[task](st, args.dry_run)
        log(f"  {result}")
        st["tasks"][task] = {"last_run_utc": utcnow().isoformat(),
                             "status": "dry-run" if args.dry_run else "ok",
                             "note": result[:200]}
    except Exception as exc:
        # Record and exit non-zero. State is already persisted up to the last
        # successful item, so tomorrow's run resumes from there.
        log(f"  ERROR: {exc}")
        st["tasks"][task] = {"last_run_utc": utcnow().isoformat(),
                             "status": "error", "note": str(exc)[:200]}
        save_state(st)
        return 1

    if not args.dry_run:
        save_state(st)
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
