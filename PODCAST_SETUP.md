# Getting the podcast live

About an hour of setup, once. After that an episode is two commands and an
upload.

Running cost at 26 episodes a year: **zero.** Both the voices and the hosting
sit inside permanent free tiers at this volume. The numbers are at the bottom
so you can check me.

---

## What you are building

```
pod/scripts/ep-01.md          you edit this (or I write it)
        │
        ├─ daily_deals.py --brief     fills the live numbers in the cold open
        │
        └─ podcast_build.py --ep 1    voices → stitched MP3 → page → RSS
                   │
                   ├─ pod/audio/ep-01.mp3   →  upload to Cloudflare R2
                   ├─ pod/ep-01.html        →  commit (transcript page)
                   └─ podcast.xml           →  commit (the feed)
```

Apple, Spotify, YouTube Music and everything else read `podcast.xml`. You
submit that URL once, at the start, and never again. **You own the feed** — if
you ever change hosts, listeners do not have to do anything.

---

## Step 1 — Cloudflare R2 (the audio)

1. Sign up at **dash.cloudflare.com**. Free account, no card for R2's free tier
   — though R2 will ask you to add one to activate the service even while you
   stay inside the free allowance.
2. **R2 Object Storage** → **Create bucket**. Name it `midtn-podcast`.
   Location: Automatic.
3. Open the bucket → **Settings** → **Public access** → **Connect a domain** if
   you have one, or enable the **r2.dev subdomain** to get a public URL
   immediately.
4. Copy the public base URL. It looks like
   `https://pub-xxxxxxxx.r2.dev` or, with a domain, `https://media.yourdomain.com`.
5. Put it in the environment so the feed points at the right place:

       setx PODCAST_MEDIA_BASE "https://pub-xxxxxxxx.r2.dev"

   Open a new Command Prompt afterwards — `setx` only affects new sessions.
   If you skip this the feed defaults to `https://media.midtnrei.com`, which
   does not exist yet.

**Why not just put the MP3s in the GitHub repo.** You can — Pages will serve
them and the 100 GB/month bandwidth is plenty. But every MP3 becomes a
permanent object in git history, so a year of episodes adds about 230 MB to
every clone forever, and you can never remove it without rewriting history. R2
keeps the audio out of the repo and costs nothing.

---

## Step 2 — Google Cloud Text-to-Speech (the voices)

1. **console.cloud.google.com** → create a project, call it `midtn-podcast`.
2. **APIs & Services** → **Enable APIs** → search **Cloud Text-to-Speech API**
   → Enable.
3. **APIs & Services** → **Credentials** → **Create credentials** → **API key**.
   Copy it.
4. Click **Restrict key** and under API restrictions select **Cloud
   Text-to-Speech API** only. Takes ten seconds and means a leaked key cannot
   be used for anything else.
5. Store it:

       setx GOOGLE_TTS_KEY "AIza...your-key"

   New Command Prompt, then check it took:

       echo %GOOGLE_TTS_KEY%

Billing has to be enabled on the project even to use the free tier. Set a
budget alert at $5 while you are in there — you will never hit it, and an
unattended system deserves a ceiling.

---

## Step 3 — ffmpeg

The stitching needs it.

    winget install Gyan.FFmpeg

New Command Prompt, then `ffmpeg -version`. If that prints, you are done.

---

## Step 4 — Build an episode

Two commands.

    python daily_deals.py --brief pod/brief.json
    python podcast_build.py --ep 1 --dry-run

The dry run costs nothing. It validates the script, counts the characters,
estimates the runtime and shows how the speaking time splits between the three
characters. Read that output before you spend anything:

```
  lines      : 99
  words      : 2,881   characters: 16,368
  est. length: 17.5 min at 165 wpm
    DANA    1033 words  35.9%
    VERNE    955 words  33.1%
    MARTY    893 words  31.0%
```

If it refuses with *unresolved live tokens*, the brief did not get written —
run the first command again and check the county services are up.

Then build for real:

    python podcast_build.py --ep 1

Six to ten minutes for a full episode the first time. It prints where
everything landed.

**Listen to it before you publish.** The whole pipeline is deterministic but
the script is not a transcript of a conversation that happened — it is a
conversation that gets spoken for the first time when you build it. Things that
read fine land wrong.

---

## Step 5 — Publish

1. Upload `pod/audio/ep-01.mp3` to the R2 bucket. Drag and drop in the
   dashboard is fine. Keep the filename exactly as built — the feed points at
   it by name.
2. Commit and push the repo:

       git add -A
       git commit -m "Ep 1: The county already graded your dirt"
       git push

3. The episode page goes live at
   `https://sloansuperservices.github.io/MidTN_REAL_ESTATE/pod/ep-01.html` and
   the feed updates at `/podcast.xml`.

---

## Step 6 — Submit the feed (once, after episode 1 is live)

Your feed URL:

    https://sloansuperservices.github.io/MidTN_REAL_ESTATE/podcast.xml

Validate it first at **podba.se/validate** or **castfeedvalidator.com**. Fix
anything it flags before submitting, because a rejection costs you a review
cycle.

| Where | How |
|---|---|
| **Apple Podcasts** | podcastsconnect.apple.com → add show → paste feed URL. Review takes a few days. |
| **Spotify** | podcasters.spotify.com → add your podcast → paste feed URL. Usually same day. |
| **YouTube Music** | studio.youtube.com → Podcasts → deliver via RSS. |
| **Overcast, Pocket Casts, Castro** | They pull from Apple's directory automatically once you are listed there. |

Apple requires at least one published episode and cover art between 1400 and
3000 pixels square. `pod/cover.jpg` is 3000 × 3000 and already referenced in
the feed.

---

## Editing a script

`pod/scripts/ep-NN.md`. Plain text, one speaker per line:

    ## The disagreement
    MARTY: That is a number, not an opinion.
    DANA: Out of how many, though.

Speakers are `MARTY`, `DANA`, `VERNE`, `CAM`. `## Something` starts a new
segment and adds a longer pause. A line starting with a single `#` is a comment
and is never spoken. `{{LIVE:sales.count}}` pulls from `pod/brief.json` — run
`podcast_build.py --ep N --dry-run` and it will tell you if a token does not
resolve.

**Fixing a typo is cheap.** Every line is cached by a hash of its text, so
rebuilding after a one-line edit re-synthesizes that one line and reuses the
other ninety-eight. A full rebuild is about 16,000 characters; a one-line fix is
about 90.

---

## The running cost, with the arithmetic

**Voices.** Google's Chirp 3: HD tier gives **1,000,000 characters free per
month**, and the allowance resets monthly. An episode is about 16,400
characters. Weekly, that is roughly 71,000 characters a month — **7% of the
free tier.** Even producing all 26 episodes inside a single month comes to
about 426,000 characters, still under the cap. Past it, Chirp 3: HD is $30 per
million. If you ever want more voice choices, `--wavenet` switches to the
WaveNet voices, which are slightly less natural but carry a **4,000,000
character** free tier and cost $4 per million after.

**Hosting.** R2's free tier is **10 GB of storage and zero egress charges**.
An 18-minute episode at 64 kbps mono is about 8.7 MB, so 26 episodes is roughly
226 MB — about 2% of the storage allowance, and downloads are never billed.
Egress is the line item that makes self-hosting a podcast expensive everywhere
else; R2 does not charge it.

**Total at one episode a week: $0.00.**

---

## When something goes wrong

*"GOOGLE_TTS_KEY is not set"* — `setx` only applies to new windows. Open a new
Command Prompt. If it still fails, set it as a System variable under System
Properties → Environment Variables.

*"TTS refused the key (403)"* — the Text-to-Speech API is not enabled on the
project, or the key restriction is wrong. Step 2, items 2 and 4.

*"TTS quota exceeded for this minute"* — per-minute rate limit, not the monthly
cap. Wait sixty seconds and run the same command again; everything already
synthesized comes back from cache, so you lose nothing.

*"ffmpeg is not installed"* — Step 3, then a new Command Prompt.

*Episode page loads but the player does nothing* — the MP3 is not in R2 yet, or
`PODCAST_MEDIA_BASE` does not match the bucket's public URL. Open the page,
view source, find the `<audio src=`, and paste that URL in a browser. If it
404s, that is your answer. After fixing the variable, run
`python podcast_build.py --feed` to rewrite the feed with the right base.

*A character says a number that is wrong* — that number came from
`pod/brief.json`, which came from the county. Check the brief first. If the
brief is right and the script is wrong, the script has a hardcoded figure where
it should have a `{{LIVE:...}}` token, which is a bug worth telling me about.

---

## What this does not do

It does not write the scripts. Episodes 2 through 26 are mapped out in
`podcast_season.json` with their plan pages, their angle and their live-data
segment, but the dialogue gets written one at a time, against that week's real
numbers. That is the part that cannot be automated without the show getting
worse.
