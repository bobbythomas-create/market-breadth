# market-breadth

Indian market-breadth monitor and F&O opportunity engine, built from NSE end-of-day data.

- **Nightly:** `.github/workflows/breadth-daily.yml` (scheduled 19:15 IST; usually lands 22:45 to 23:15 IST) runs ingest, the side-file scripts, summary and render, then commits `data/` and `dashboard.html`.
- **Daily read:** type `/market-breadth` in Claude after 23:30 IST. Claude pulls `data/` and `scripts/render.py` from this repo, adds its note, and republishes the private dashboard page.
- **Dashboard:** 13 tabs in one strip: Today, Opportunities, Trader, Screen, Sectors, Trend, Regime, Charts, Table, Segments, Scanner, Guide, Reference. Every chart has a hover tracker.
- **Docs:** `SKILL.md` (how Claude runs it), `references/metric_definitions.md` (every column, JSON and embedded series), `references/setup.md` (bootstrap).
- **Rule:** any change to `scripts/render.py` must be committed here, because every run pulls it from this repo.

Research tooling, not investment advice.
