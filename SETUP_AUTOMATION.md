# Setting up the automation

About 45 minutes, once. After that it runs itself and asks you for fifteen
minutes a week.

Written for Windows. macOS and Linux notes at the end.

---

## What you are building

| Day | What happens | Who |
|---|---|---|
| Mon 6:00am | Pulls county records and RSS, routes each item to a desk | automatic |
| Tue 6:00am | Drafts the Multifamily column | automatic |
| Wed 6:00am | Drafts the Short-Term Rental column | automatic |
| Thu 6:00am | Drafts the Development & Code column | automatic |
| Wed–Thu | **You read the drafts and approve them** | **you** |
| Fri 6:00am | Publishes approved columns, rebuilds the site | automatic |
| Sat/Sun | Retries anything that failed, nags about unreviewed drafts | automatic |

Nothing publishes unread. That is deliberate and you should not remove it —
these go out under your licence number.

---

## Step 1 — Install Python

Skip if `python --version` already prints 3.10 or higher.

1. Go to **python.org/downloads**, get the latest Windows installer.
2. Run it. **Tick "Add python.exe to PATH"** on the first screen. This is the
   step everyone misses, and without it nothing below works.
3. Open a new Command Prompt and check:

       python --version

---

## Step 2 — Put the files somewhere permanent

Create `C:\midtn` and copy the whole bundle in. You should have:

    C:\midtn\
      orchestrator.py
      build_blog.py
      datasources.py
      index.html
      admin.html
      prompts\        mf.md, str.md, dev.md
      posts\          your published markdown
      blog\           generated HTML

Do not put it in Downloads. This folder becomes a running system and it needs
to stay where the scheduler expects it.

---

## Step 3 — Install the one dependency

    pip install feedparser

That is the only package needed. Everything else uses the Python standard
library, deliberately — fewer things to break on a machine nobody is watching.

---

## Step 4 — Get an API key

1. Go to **console.anthropic.com**, sign in, open **API Keys**.
2. Create a key. Copy it — it is shown once.
3. Add credit under **Billing**. Set a monthly limit while you are at it; you
   are running unattended and a limit is cheap insurance.

Expected cost at three columns a week: **roughly $2–5 a month.** Each column is
about 15,000–20,000 tokens all in.

---

## Step 5 — Store the key as an environment variable

Never paste the key into a file. In Command Prompt:

    setx ANTHROPIC_API_KEY "sk-ant-your-key-here"

Close that window and open a new one — `setx` only affects new sessions. Verify:

    echo %ANTHROPIC_API_KEY%

If it prints your key, done. If it prints `%ANTHROPIC_API_KEY%`, the variable
did not set.

---

## Step 6 — Point the site at your real URL

Open `build_blog.py`, find near the top:

    SITE = "https://sloansuperservices.github.io/MidTN_REAL_ESTATE"

Change it to whatever your live URL actually is. Every canonical tag, social
card and sitemap entry comes from this. Then do the same in `index.html` —
search for `sloansuperservices.github.io` and replace every occurrence.

---

## Step 7 — Test it by hand before scheduling

Run these in order from `C:\midtn`:

    python orchestrator.py --status

Shows the clock check, token budget, queue depth. Nothing runs.

    python orchestrator.py --task ingest

Pulls feeds and routes items. Should report how many were added and how many
were duplicates.

    python orchestrator.py --task draft_dev

**This one costs money** — it calls the API. Expect 30–60 seconds. It writes
`columns\dev-YYYY-MM-DD.md`.

    python orchestrator.py --task review

Lists what is waiting and where the file is. Open it and read it.

    python orchestrator.py --approve dev
    python orchestrator.py --task publish

Publishes, regenerates the blog, rebuilds the sitemap.

**If all six worked, the pipeline is functioning.** If drafting failed with a
key error, Step 5 did not take.

---

## Step 8 — Schedule it

Open **Task Scheduler** (Start menu, type it).

**Create Task** — not "Create Basic Task", you need the extra settings.

**General tab**
- Name: `MIDTN Deal Desk`
- Select **Run whether user is logged on or not**
- Tick **Run with highest privileges**

**Triggers tab** → New
- Begin: On a schedule → Daily
- Start: tomorrow at **6:00:00 AM**
- Recur every 1 day
- Tick **Enabled**

**Actions tab** → New
- Action: Start a program
- Program/script: `python`
- Add arguments: `orchestrator.py`
- **Start in: `C:\midtn`** ← required. Without it the script runs from
  `C:\Windows\System32` and cannot find its own files.

**Conditions tab**
- Untick **Start the task only if the computer is on AC power** (laptop)
- Tick **Wake the computer to run this task**

**Settings tab**
- Tick **Run task as soon as possible after a scheduled start is missed** —
  this is what covers a machine that was asleep at 6am
- Tick **If the task fails, restart every** → 30 minutes, up to 3 times

Save. Windows asks for your password because of "run whether logged on or not".

**Test it now:** right-click the task → **Run**. Then check `orchestrator.log`
in `C:\midtn`.

---

## Step 9 — Your weekly fifteen minutes

Wednesday or Thursday:

    cd C:\midtn
    python orchestrator.py --task review

Open each draft. Read it properly — you are checking for invented numbers,
wrong district codes, and anything that reads as advice rather than reporting.

Approve what is good:

    python orchestrator.py --approve dev
    python orchestrator.py --approve mf
    python orchestrator.py --approve str

Anything you do not approve simply does not publish. Edit the markdown in
`columns\` directly if it is close but not right, then approve.

Friday morning it publishes itself. Then push:

    cd C:\midtn
    git add -A
    git commit -m "Weekly columns"
    git push

Or use GitHub Desktop — commit, push, done.

---

## macOS / Linux

Same steps, different scheduler. Instead of Task Scheduler:

    crontab -e

Add:

    0 6 * * * cd /Users/you/midtn && /usr/bin/python3 orchestrator.py >> cron.log 2>&1

And set the key in `~/.zshrc` or `~/.bashrc`:

    export ANTHROPIC_API_KEY="sk-ant-..."

---

## When something goes wrong

**Check `orchestrator.log` first.** Every run appends to it with timestamps.

*"ANTHROPIC_API_KEY is not set"* — Step 5 did not take, or Task Scheduler is
running as a different user than the one you ran `setx` for. Fix: set it as a
System variable instead, via System Properties → Environment Variables.

*"clock drift exceeds abort threshold"* — the machine's clock is more than five
minutes off. It refuses to run rather than fetch the wrong window and dedupe
against the wrong cursor. Settings → Time & Language → Sync now.

*"DEFERRED — insufficient budget"* — the daily token cap was hit. It retries on
the next run. Raise `DAILY_TOKEN_BUDGET` in `orchestrator.py` if this happens
often, or run with `--force`.

*"no queued items for desk X"* — ingest found nothing routed to that desk. Add
more feeds in the `FEEDS` list, or accept that some weeks a desk is quiet. Two
good columns beat three where one is padding.

*Task shows 0x1 in Task Scheduler* — almost always a missing **Start in**
directory. Step 8, Actions tab.

**Nothing published for a week and no error?** Check whether drafts are sitting
unapproved:

    python orchestrator.py --status

Columns stuck at `needs_review` are the normal failure mode. The system is
working; it is waiting on you.

---

## Cost and safety

- Roughly **$2–5/month** at three columns a week.
- The daily token cap makes a runaway loop impossible — worst case it defers.
- Every state write is atomic, so a crash mid-run loses at most one item.
- Set a monthly spend limit in the Anthropic console anyway. Unattended systems
  deserve a hard ceiling.

## What this does not do

It does not post to social media, send the newsletter, or record the podcast.
It writes columns, publishes them, and rebuilds the site. Everything else is
still yours.
