# Superstar Tracker — plain-English runbook

This folder is a self-contained robot that rebuilds the superstar dashboard. It lives
ENTIRELY inside `/superstar`. It only READS your price data and never writes outside
this folder, so it cannot break your market-breadth system.

## What each quarterly run does
1. Fetches current superstar holdings (source below).
2. Compares them to the last run (the "change" view).
3. Scores conviction, finds clusters, overlaps, new entrants, promoter alignment, win-rate.
4. Rebuilds the dashboard and publishes it.

## Data source (hybrid, your choice)
- Primary (robust): NSE/BSE shareholding filings — `scripts/src_filings.py` (finished + switched on after the first validated run).
- Backup (richest): Trendlyne — `scripts/src_trendlyne.py` (used first so the robot works on day one).
- Each run writes an "accuracy" line comparing the two, so drift is visible.

## The ONE manual step the first time (anyone can do it)
1. In the repo on github.com, click the **Actions** tab.
2. Pick **superstar-tracker** on the left, click **Run workflow**.
3. Watch it finish (green tick). If the fetch is blocked (red), tell Claude — that is
   the expected "switch to the filings source" moment, and Claude fixes it.
4. One-time: **Settings -> Pages -> Source: GitHub Actions** to turn on the public link.

Once a run is green and correct, Claude switches on the quarterly auto-schedule (one line
in the workflow file) and you never touch it again. A private Claude copy is published
whenever you ask in chat.

## If something looks wrong
- A red run never affects market-breadth. Re-run it, or send Claude the log.
- Your previous good dashboard stays live until a new run succeeds.
