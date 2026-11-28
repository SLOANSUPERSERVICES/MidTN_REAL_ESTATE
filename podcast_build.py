#!/usr/bin/env python3
"""Turn a speaker-tagged script into a finished podcast episode.

    python3 podcast_build.py --ep 1 --dry-run     # free: validates, counts, estimates
    python3 podcast_build.py --ep 1               # synthesizes, stitches, publishes
    python3 podcast_build.py --feed               # regenerate podcast.xml only

Pipeline, per episode:

  pod/scripts/ep-NN.md
    -> substitute {{LIVE:key}} tokens from podcast/brief.json
    -> one TTS request per line (cached by hash of text+voice+rate)
    -> stitch with ffmpeg, silence between lines and segments
    -> loudness-normalize to -16 LUFS, encode 64k mono MP3
    -> write pod/audio/ep-NN.mp3, pod/ep-NN.html (page + transcript)
    -> regenerate podcast.xml

No model call anywhere in here. Costs are TTS characters only, and at this
volume Google's free tier covers the whole season — see PODCAST_SETUP.md.

The per-line cache is the important part: fix a typo in one line and the
rebuild re-synthesizes that line alone. Rebuilding a 20-minute episode from
scratch is about 16,000 characters; rebuilding one line is about 90.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from xml.sax.saxutils import escape as xesc

ROOT = Path(__file__).resolve().parent
POD = ROOT / "pod"
SCRIPTS = POD / "scripts"
AUDIO = POD / "audio"
CACHE = POD / ".tts-cache"
BRIEF = POD / "brief.json"
SEASON = ROOT / "podcast_season.json"
FEED = ROOT / "podcast.xml"

SITE = "https://sloansuperservices.github.io/MidTN_REAL_ESTATE"
# Where the MP3s are served from. Cloudflare R2 public bucket or custom domain.
# Overridable so the feed can be rebuilt after a host change without editing code.
MEDIA_BASE = os.environ.get("PODCAST_MEDIA_BASE", "https://media.midtnrei.com")

SHOW = {
    "title": "The Clearing Price",
    "subtitle": "Rutherford County's own plan, this week's own numbers, and "
                "three people who disagree about both.",
    "description": (
        "Every week: one section of Rutherford County's comprehensive plan read "
        "closely, the county's own recorded sales, permits and hearings from "
        "that week, and three very different opinions about what to do about "
        "it. Marty wants to buy it today. Dana wants to know who pays the rent. "
        "Verne wants you to pull the plat first. Hosted by Cameron Sloan, a "
        "licensed Tennessee real estate agent in Murfreesboro. Public records "
        "only; nothing here is investment advice."
    ),
    "author": "Cameron Sloan",
    "email": "cameron_sloan@outlook.com",
    "category": "Business",
    "subcategory": "Investing",
    "image": f"{SITE}/pod/cover.jpg",
    "language": "en-us",
    "copyright": f"(c) {datetime.now().year} Cameron Sloan",
}

# Voice casting. See PODCAST_BIBLE.md.
#
# Chirp 3: HD voices do not accept a pitch parameter and do not accept SSML.
# That is why pauses are cut in with ffmpeg rather than written as <break>.
# Pitch below is kept for the WaveNet fallback and dropped automatically for
# Chirp 3 voices.
VOICES = {
    "MARTY": {"name": "en-US-Chirp3-HD-Fenrir", "rate": 1.12, "pitch": 1.0,
              "fallback": "en-US-Wavenet-B",
              "who": 'Marty Kilgore, "the Floor"'},
    "DANA":  {"name": "en-US-Chirp3-HD-Aoede",  "rate": 0.97, "pitch": -1.0,
              "fallback": "en-US-Wavenet-C",
              "who": 'Dana Whitfield, "the Operator"'},
    "VERNE": {"name": "en-US-Chirp3-HD-Charon", "rate": 0.93, "pitch": -2.0,
              "fallback": "en-US-Wavenet-D",
              "who": 'Vernon "Verne" Aldridge, "the File"'},
    "CAM":   {"name": "en-US-Chirp3-HD-Puck",   "rate": 1.0,  "pitch": 0.0,
              "fallback": "en-US-Wavenet-A",
              "who": "Cameron Sloan"},
}

GAP_LINE = 0.14      # seconds between consecutive lines
GAP_SPEAKER = 0.26   # seconds when the speaker changes
GAP_SEGMENT = 0.55   # seconds at a ## segment break
WPM = 165            # for dry-run duration estimates

TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"


def log(m: str) -> None:
    print(f"  {m}", flush=True)


def die(m: str) -> None:
    print(f"\n  ERROR: {m}\n", file=sys.stderr)
    raise SystemExit(1)


# ---------------------------------------------------------------- script parse

LINE_RE = re.compile(r"^([A-Z][A-Z0-9_]{1,15}):\s*(.+)$")
TOKEN_RE = re.compile(r"\{\{LIVE:([a-z0-9_.]+)\}\}")


def load_brief() -> dict:
    """Live numbers for the cold open, written by `daily_deals.py --brief`."""
    if not BRIEF.exists():
        return {}
    try:
        return json.loads(BRIEF.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        die(f"{BRIEF} is not valid JSON: {exc}")
    return {}


def resolve(dotted: str, brief: dict):
    cur = brief
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def parse_script(path: Path, brief: dict) -> tuple[list[dict], list[str]]:
    """-> ([{speaker, text, segment, gap_before}], [unresolved tokens])

    Format is deliberately plain so Cam can edit it in Notepad:

        ## Cold open
        MARTY: Eleven sales recorded this week.
        DANA: Out of how many listed?

        # a line starting with a hash that is not ## is a comment
    """
    lines: list[dict] = []
    unresolved: list[str] = []
    segment = "open"
    pending_segment_gap = False
    prev_speaker = None

    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = raw.strip()
        if not s:
            continue
        if s.startswith("## "):
            segment = s[3:].strip()
            pending_segment_gap = True
            continue
        if s.startswith("#"):
            continue

        m = LINE_RE.match(s)
        if not m:
            die(f"{path.name}:{n} is neither a comment, a ## segment, nor "
                f"SPEAKER: text —\n    {s[:90]}")
        speaker, text = m.group(1), m.group(2).strip()
        if speaker not in VOICES:
            die(f"{path.name}:{n} unknown speaker {speaker!r}. "
                f"Known: {', '.join(VOICES)}")

        def sub(mo: re.Match) -> str:
            key = mo.group(1)
            val = resolve(key, brief)
            if val is None:
                unresolved.append(f"{path.name}:{n} {{{{LIVE:{key}}}}}")
                return f"[{key}]"
            return f"{val:,}" if isinstance(val, int) else str(val)

        text = TOKEN_RE.sub(sub, text)

        if pending_segment_gap and lines:
            gap = GAP_SEGMENT
        elif prev_speaker is not None and speaker != prev_speaker:
            gap = GAP_SPEAKER
        else:
            gap = GAP_LINE
        pending_segment_gap = False
        prev_speaker = speaker

        lines.append({"speaker": speaker, "text": text,
                      "segment": segment, "gap": 0.0 if not lines else gap})

    if not lines:
        die(f"{path.name} has no spoken lines")
    return lines, unresolved


# ------------------------------------------------------------------------- tts

def voice_cfg(speaker: str, use_fallback: bool) -> tuple[str, float, float | None]:
    v = VOICES[speaker]
    name = v["fallback"] if use_fallback else v["name"]
    # Chirp 3 HD rejects pitch; WaveNet accepts it.
    pitch = None if "Chirp3" in name else v["pitch"]
    return name, v["rate"], pitch


def cache_key(text: str, name: str, rate: float, pitch: float | None) -> str:
    h = hashlib.sha256(f"{name}|{rate}|{pitch}|{text}".encode()).hexdigest()
    return h[:40]


def synthesize(text: str, name: str, rate: float, pitch: float | None,
               key: str) -> bytes:
    body = {
        "input": {"text": text},
        "voice": {"languageCode": "en-US", "name": name},
        "audioConfig": {"audioEncoding": "MP3", "speakingRate": rate},
    }
    if pitch is not None:
        body["audioConfig"]["pitch"] = pitch

    req = urllib.request.Request(
        f"{TTS_URL}?key={key}",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            payload = json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:400]
        if exc.code == 400 and "pitch" in detail:
            die("the voice rejected the pitch parameter. Chirp 3 HD voices do "
                "not support pitch — this should not happen; report it.")
        if exc.code in (401, 403):
            die(f"TTS refused the key ({exc.code}). Check GOOGLE_TTS_KEY and "
                f"that Cloud Text-to-Speech API is enabled.\n    {detail}")
        if exc.code == 429:
            die("TTS quota exceeded for this minute. Wait and rerun — the "
                "cache keeps everything already synthesized.")
        die(f"TTS HTTP {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        die(f"could not reach TTS: {exc.reason}")

    audio = payload.get("audioContent")
    if not audio:
        die(f"TTS returned no audio: {str(payload)[:300]}")
    return base64.b64decode(audio)


def line_audio(line: dict, use_fallback: bool, key: str,
               stats: dict) -> Path:
    name, rate, pitch = voice_cfg(line["speaker"], use_fallback)
    ck = cache_key(line["text"], name, rate, pitch)
    dest = CACHE / f"{ck}.mp3"
    if dest.exists() and dest.stat().st_size > 256:
        stats["cached"] += 1
        return dest
    data = synthesize(line["text"], name, rate, pitch, key)
    CACHE.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=CACHE, suffix=".mp3")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dest)
    stats["synthesized"] += 1
    stats["chars"] += len(line["text"])
    return dest


# ------------------------------------------------------------------- stitching

def need(cmd: str) -> None:
    if not shutil.which(cmd):
        die(f"{cmd} is not installed. Windows: winget install Gyan.FFmpeg")


def silence(seconds: float, work: Path) -> Path:
    out = work / f"sil-{int(seconds * 1000)}.mp3"
    if out.exists():
        return out
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", "anullsrc=r=24000:cl=mono", "-t", f"{seconds}",
         "-c:a", "libmp3lame", "-b:a", "64k", str(out)],
        check=True)
    return out


def duration(path: Path) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, check=True)
    return float(r.stdout.strip())


def stitch(pieces: list[Path], out: Path, work: Path) -> None:
    """Concat, then normalize loudness to the -16 LUFS podcast target."""
    listing = work / "concat.txt"
    listing.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in pieces),
        encoding="utf-8")

    joined = work / "joined.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", str(listing), "-c", "copy", str(joined)],
        check=True)

    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(joined),
         "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
         "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "64k",
         "-metadata", f"title={out.stem}",
         "-metadata", f"artist={SHOW['author']}",
         "-metadata", f"album={SHOW['title']}",
         str(out)],
        check=True)


def hhmmss(sec: float) -> str:
    s = int(round(sec))
    return f"{s // 3600:d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


# ------------------------------------------------------------------ publishing

def season() -> dict:
    if not SEASON.exists():
        die(f"{SEASON.name} missing — run make_season.py first")
    return json.loads(SEASON.read_text(encoding="utf-8"))


def episode_meta(ep: int) -> dict:
    for e in season()["episodes"]:
        if e["ep"] == ep:
            return e
    die(f"episode {ep} is not in {SEASON.name} (season is 1-26)")
    return {}


def write_page(meta: dict, lines: list[dict], dur: float, mp3: Path) -> Path:
    """Episode page: player, what it covers, and the full transcript.

    The transcript is the point. Twenty-six pages of speaker-attributed Middle
    Tennessee land-use text is the only thing on this site a search engine can
    read in volume.
    """
    rows = []
    seg = None
    for ln in lines:
        if ln["segment"] != seg:
            seg = ln["segment"]
            rows.append(f'<h3 class="seg">{xesc(seg)}</h3>')
        who = VOICES[ln["speaker"]]["who"].split(",")[0]
        rows.append(
            f'<p class="tl"><span class="who {ln["speaker"].lower()}">'
            f'{xesc(who)}</span>{xesc(ln["text"])}</p>')

    covers = "".join(
        f'<li><b>Page {s["page"]}</b> &mdash; {xesc(s["title"])}'
        f'<span>{xesc(s["angle"])}</span></li>'
        for s in meta["sections"])

    media = f"{MEDIA_BASE}/{mp3.name}"
    page = POD / f"{meta['slug']}.html"
    page.write_text(f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ep {meta['ep']}: {xesc(meta['title'])} &middot; The Clearing Price</title>
<meta name="description" content="{xesc(meta['hook'][:155])}">
<link rel="canonical" href="{SITE}/pod/{meta['slug']}.html">
<meta property="og:type" content="article">
<meta property="og:title" content="Ep {meta['ep']}: {xesc(meta['title'])}">
<meta property="og:description" content="{xesc(meta['hook'][:200])}">
<meta property="og:audio" content="{media}">
<script type="application/ld+json">
{json.dumps({
  "@context": "https://schema.org",
  "@type": "PodcastEpisode",
  "episodeNumber": meta["ep"],
  "name": meta["title"],
  "description": meta["hook"],
  "timeRequired": f"PT{int(round(dur / 60))}M",
  "partOfSeries": {"@type": "PodcastSeries", "name": SHOW["title"],
                   "url": f"{SITE}/#pod"},
  "associatedMedia": {"@type": "MediaObject", "contentUrl": media},
  "author": {"@type": "Person", "name": SHOW["author"]},
}, indent=1)}
</script>
<style>
:root{{--vel:#f4efe3;--ink:#1d2320;--led:#2f4f3a;--ox:#9a5430;--rule:#d9d0bd}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--vel);color:var(--ink);
 font:17px/1.65 Newsreader,Georgia,serif}}
.wrap{{max-width:46rem;margin:0 auto;padding:0 16px}}
header{{border-bottom:2px solid var(--ink);padding:2.2rem 0 1.4rem;margin-bottom:2rem}}
.kicker{{font:600 13px/1 Archivo,system-ui,sans-serif;color:var(--ox);
 margin:0 0 .7rem}}
h1{{font:600 2.05rem/1.18 Archivo,system-ui,sans-serif;margin:0 0 .6rem;
 letter-spacing:-.02em}}
.hook{{margin:0;color:#4a5450;font-size:1.06rem}}
audio{{width:100%;margin:1.6rem 0 .5rem}}
.meta{{font:13px/1.5 Archivo,system-ui,sans-serif;color:#6a736e;
 display:flex;gap:1.2rem;flex-wrap:wrap}}
h2{{font:600 1.18rem/1.3 Archivo,system-ui,sans-serif;margin:2.6rem 0 .9rem;
 padding-bottom:.4rem;border-bottom:1px solid var(--rule)}}
.covers{{list-style:none;padding:0;margin:0}}
.covers li{{padding:.75rem 0;border-bottom:1px solid var(--rule)}}
.covers b{{font:600 .95rem/1.4 Archivo,system-ui,sans-serif}}
.covers span{{display:block;color:#4a5450;font-size:.97rem;margin-top:.2rem}}
.seg{{font:600 .8rem/1 Archivo,system-ui,sans-serif;text-transform:none;
 color:var(--ox);margin:2rem 0 .8rem;padding-top:1rem;
 border-top:1px solid var(--rule)}}
.tl{{margin:0 0 .85rem}}
.who{{display:block;font:600 .78rem/1 Archivo,system-ui,sans-serif;
 color:#6a736e;margin-bottom:.2rem}}
.who.marty{{color:var(--ox)}}
.who.dana{{color:var(--led)}}
.who.verne{{color:#4a5e8a}}
footer{{margin:3.5rem 0 2rem;padding-top:1.3rem;border-top:2px solid var(--ink);
 font:13px/1.6 Archivo,system-ui,sans-serif;color:#6a736e}}
a{{color:var(--led)}}
@media(prefers-color-scheme:dark){{
:root:not([data-theme=light]){{--vel:#151917;--ink:#e8e3d6;--rule:#2f3833;
 --led:#8fb89c;--ox:#d08a5e}}
:root:not([data-theme=light]) .hook,
:root:not([data-theme=light]) .covers span{{color:#a8b0ab}}
}}
</style>
</head>
<body>
<div class="wrap">
<header>
 <p class="kicker">The Clearing Price &middot; Episode {meta['ep']} of 26</p>
 <h1>{xesc(meta['title'])}</h1>
 <p class="hook">{xesc(meta['hook'])}</p>
 <audio controls preload="none" src="{media}"></audio>
 <p class="meta"><span>{hhmmss(dur)}</span>
  <span>PlanRutherford p.&nbsp;{', '.join(str(p) for p in meta['plan_pages'])}</span>
  <span><a href="{SITE}/#pod">All episodes</a></span>
  <span><a href="{SITE}/podcast.xml">RSS</a></span></p>
</header>

<h2>What this episode covers</h2>
<ul class="covers">{covers}</ul>

<h2>Transcript</h2>
{''.join(rows)}

<footer>
<p>Marty Kilgore, Dana Whitfield and Vernon Aldridge are fictional characters.
Figures are compiled from Rutherford and Davidson County public records and the
PlanRutherford comprehensive plan, believed reliable but not guaranteed.
Nothing in this episode is investment, tax or legal advice, and none of it is a
valuation of any specific property.</p>
<p><b>Cameron Sloan</b> &middot; TN Real Estate License #355570 &middot;
615-900-5609<br>
EXIT Realty Bob Lamb &amp; Associates &mdash; Independent Member Broker,
2630 Memorial Blvd, Murfreesboro, TN 37129<br>
Equal Housing Opportunity.</p>
</footer>
</div>
</body>
</html>
""", encoding="utf-8")
    return page


def write_feed() -> int:
    """Regenerate podcast.xml from whatever episodes have audio on disk."""
    meta_all = {e["ep"]: e for e in season()["episodes"]}
    pub = POD / "published.json"
    published = json.loads(pub.read_text(encoding="utf-8")) if pub.exists() else {}

    items = []
    for ep_s, rec in sorted(published.items(), key=lambda kv: -int(kv[0])):
        ep = int(ep_s)
        m = meta_all.get(ep)
        if not m:
            continue
        media = f"{MEDIA_BASE}/{rec['file']}"
        items.append(f"""  <item>
   <title>{xesc(f"Ep {ep}: {m['title']}")}</title>
   <link>{SITE}/pod/{m['slug']}.html</link>
   <guid isPermaLink="false">midtn-clearing-price-{ep:03d}</guid>
   <pubDate>{rec['pubdate']}</pubDate>
   <description>{xesc(m['hook'])}</description>
   <itunes:summary>{xesc(m['hook'])}</itunes:summary>
   <itunes:author>{xesc(SHOW['author'])}</itunes:author>
   <itunes:duration>{rec['duration']}</itunes:duration>
   <itunes:episode>{ep}</itunes:episode>
   <itunes:episodeType>full</itunes:episodeType>
   <itunes:explicit>false</itunes:explicit>
   <enclosure url="{media}" length="{rec['bytes']}" type="audio/mpeg"/>
  </item>""")

    FEED.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
     xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:content="http://purl.org/rss/1.0/modules/content/"
     xmlns:atom="http://www.w3.org/2005/Atom">
 <channel>
  <title>{xesc(SHOW['title'])}</title>
  <link>{SITE}/#pod</link>
  <atom:link href="{SITE}/podcast.xml" rel="self" type="application/rss+xml"/>
  <language>{SHOW['language']}</language>
  <copyright>{xesc(SHOW['copyright'])}</copyright>
  <description>{xesc(SHOW['description'])}</description>
  <itunes:subtitle>{xesc(SHOW['subtitle'])}</itunes:subtitle>
  <itunes:summary>{xesc(SHOW['description'])}</itunes:summary>
  <itunes:author>{xesc(SHOW['author'])}</itunes:author>
  <itunes:owner>
   <itunes:name>{xesc(SHOW['author'])}</itunes:name>
   <itunes:email>{xesc(SHOW['email'])}</itunes:email>
  </itunes:owner>
  <itunes:image href="{SHOW['image']}"/>
  <itunes:category text="{SHOW['category']}">
   <itunes:category text="{SHOW['subcategory']}"/>
  </itunes:category>
  <itunes:explicit>false</itunes:explicit>
  <itunes:type>episodic</itunes:type>
  <lastBuildDate>{format_datetime(datetime.now(timezone.utc))}</lastBuildDate>
{chr(10).join(items)}
 </channel>
</rss>
""", encoding="utf-8")
    return len(items)


# ------------------------------------------------------------------------ main

def build(ep: int, dry: bool, fallback: bool, force: bool) -> int:
    meta = episode_meta(ep)
    script = SCRIPTS / f"{meta['slug']}.md"
    if not script.exists():
        die(f"no script at pod/scripts/{meta['slug']}.md")

    brief = load_brief()
    if not brief:
        log("note: pod/brief.json missing — {{LIVE:...}} tokens will not resolve")
    lines, unresolved = parse_script(script, brief)

    chars = sum(len(l["text"]) for l in lines)
    words = sum(len(l["text"].split()) for l in lines)
    by_speaker: dict[str, int] = {}
    for l in lines:
        by_speaker[l["speaker"]] = by_speaker.get(l["speaker"], 0) + len(l["text"].split())

    print(f"\n  Ep {ep}: {meta['title']}")
    print(f"  script     : {script.name}")
    print(f"  lines      : {len(lines)}")
    print(f"  words      : {words:,}   characters: {chars:,}")
    print(f"  est. length: {words / WPM:.1f} min at {WPM} wpm")
    for sp, w in sorted(by_speaker.items(), key=lambda kv: -kv[1]):
        print(f"    {sp:<6} {w:>5} words  {w / max(words,1) * 100:4.1f}%")

    if unresolved:
        print(f"\n  {len(unresolved)} unresolved live token(s):")
        for u in unresolved[:12]:
            print(f"    {u}")
        if not force:
            die("refusing to build with unresolved live tokens — run "
                "`daily_deals.py --brief pod/brief.json` first, or pass --force "
                "to publish with [placeholders] visible.")

    if dry:
        print(f"\n  dry run — nothing synthesized, nothing written.")
        print(f"  a real build would use at most {chars:,} TTS characters "
              f"({chars / 1_000_000 * 100:.1f}% of the 1M monthly free tier).\n")
        return 0

    key = os.environ.get("GOOGLE_TTS_KEY", "").strip()
    if not key:
        die("GOOGLE_TTS_KEY is not set. See PODCAST_SETUP.md step 3.")
    need("ffmpeg")
    need("ffprobe")

    stats = {"cached": 0, "synthesized": 0, "chars": 0}
    work = Path(tempfile.mkdtemp(prefix=f"pod-{ep:02d}-"))
    try:
        pieces: list[Path] = []
        for i, ln in enumerate(lines, 1):
            if ln["gap"] > 0:
                pieces.append(silence(ln["gap"], work))
            pieces.append(line_audio(ln, fallback, key, stats))
            if i % 25 == 0 or i == len(lines):
                log(f"line {i}/{len(lines)}  "
                    f"(cached {stats['cached']}, new {stats['synthesized']})")

        mp3 = AUDIO / f"{meta['slug']}.mp3"
        stitch(pieces, mp3, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    dur = duration(mp3)
    size = mp3.stat().st_size
    page = write_page(meta, lines, dur, mp3)

    pub = POD / "published.json"
    published = json.loads(pub.read_text(encoding="utf-8")) if pub.exists() else {}
    published[str(ep)] = {
        "file": mp3.name,
        "bytes": size,
        "duration": hhmmss(dur),
        "pubdate": format_datetime(datetime.now(timezone.utc)),
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    fd, tmp = tempfile.mkstemp(dir=POD, suffix=".json")
    with os.fdopen(fd, "w") as fh:
        json.dump(published, fh, indent=1, sort_keys=True)
    os.replace(tmp, pub)

    n = write_feed()

    print(f"\n  audio      : pod/audio/{mp3.name}  "
          f"{hhmmss(dur)}  {size / 1e6:.1f} MB")
    print(f"  page       : pod/{page.name}")
    print(f"  feed       : podcast.xml  ({n} episode{'s' if n != 1 else ''})")
    print(f"  TTS used   : {stats['chars']:,} new characters "
          f"({stats['cached']} lines came from cache)")
    print(f"\n  next: upload pod/audio/{mp3.name} to R2, then commit and push.\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, help="episode number, 1-26")
    ap.add_argument("--dry-run", action="store_true",
                    help="validate and count characters, synthesize nothing")
    ap.add_argument("--feed", action="store_true",
                    help="regenerate podcast.xml only")
    ap.add_argument("--wavenet", action="store_true",
                    help="use WaveNet voices instead of Chirp 3 HD (4M free "
                         "characters instead of 1M, slightly lower quality)")
    ap.add_argument("--force", action="store_true",
                    help="build even with unresolved live tokens")
    ap.add_argument("--cast", action="store_true", help="print the voice casting")
    args = ap.parse_args()

    if args.cast:
        print()
        for sp, v in VOICES.items():
            print(f"  {sp:<6} {v['who']}")
            print(f"         chirp3: {v['name']}  rate {v['rate']}")
            print(f"         wavenet: {v['fallback']}  rate {v['rate']} "
                  f"pitch {v['pitch']}")
        print()
        return 0

    if args.feed:
        n = write_feed()
        print(f"\n  podcast.xml rebuilt — {n} episodes\n")
        return 0

    if not args.ep:
        ap.error("pass --ep N, or --feed, or --cast")
    return build(args.ep, args.dry_run, args.wavenet, args.force)


if __name__ == "__main__":
    raise SystemExit(main())
