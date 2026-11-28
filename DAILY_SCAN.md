# Daily deal scan

Runs every morning, costs nothing, publishes itself.

## The important thing: zero AI tokens

This job calls no model. The county pull, the scoring and the HTML are all
plain Python. There is no API key, nothing is billed, and it cannot run up a
bill no matter how long it runs.

That is different from `orchestrator.py`, which drafts written columns and does
call the API. Keep them separate in your head: this one is free forever.

## Setup — about 10 minutes, one time

The job runs on **GitHub Actions**, not on your PC. Your computer does not have
to be on, there is no Python to install, and it is free on a public repository.

1. Push this folder to your GitHub repo (the one serving GitHub Pages).
   The workflow file is already in it at `.github/workflows/daily-deals.yml`.

2. On github.com, open the repo → **Settings → Actions → General**.
   Under **Workflow permissions**, select **Read and write permissions** → Save.
   Without this the job runs but cannot commit the report.

3. Open the **Actions** tab → **Daily deal scan** → **Run workflow**.
   This runs it once by hand so you can confirm it works before trusting the
   schedule.

4. Check `blog/deals/` in the repo. You should see a dated report and an
   `index.html`.

That is the whole setup. It then runs at 6:15am Central daily.

## What it does each morning

| Source | What it pulls |
|---|---|
| Rutherford Assessor | Newly recorded arms-length sales |
| Metro Nashville | Permits issued above $150,000 construction cost |
| Davidson BZA | Zoning hearings scheduled and not yet heard |

Each item is scored on signals that are genuinely computable from public
record: sale-to-assessed spread, absentee owner, age, acreage, price per
square foot. Permits are ranked by construction dollars rather than count, so
twenty water heaters do not outrank one project.

Non-arms-length transfers are filtered out. Anything priced below 55% or above
190% of assessed value is a family deed, a nominal transfer or a multi-parcel
transaction recorded against each parcel — not a market sale. That last one is
the trap that made a McDonald's land purchase look like $2.89M/acre when it was
actually $1.11M.

## Two things worth knowing

**Rutherford publishes on a lag.** As of this writing the newest sale in the
county layer was 32 days old. The job does not filter by "last 7 days" for that
reason — a fixed window from today returns nothing and makes the job look
broken when it is working fine. It takes the newest records the layer holds and
uses an id cursor to decide what is new. When the county posts a batch, it
shows up the next morning.

**Quiet days write nothing.** If no new records appear, no report is generated
and yesterday's stays up. The site never shows a gap.

## Running it by hand

    python daily_deals.py              # normal run
    python daily_deals.py --dry-run    # pull and score, write nothing
    python daily_deals.py --status     # cursor state, makes no network calls

## If something goes wrong

Check the **Actions** tab on GitHub — every run is logged there with full
output. `daily_deals.log` also accumulates locally if you run it by hand.

A dead data source does not kill the report. Each pull is wrapped
independently; if the Rutherford service is down, you still get permits and
hearings with a `FAILED` line in the log.

**The schedule drifts by an hour in winter.** GitHub cron is UTC only and does
not follow daylight saving. 6:15am Central becomes 5:15am when the clocks
change. Adjust the cron line if that bothers you.
