#!/usr/bin/env python3
"""
PRIMARY SOURCE (phase 2, robust): NSE/BSE quarterly shareholding-pattern filings.
Each listed company files a "Statement showing shareholding of persons belonging to
the category Public and holding more than 1% of total shares" -> this IS the superstar
data, free, and NOT blocked from cloud IPs.

Plan (to finish + validate on the first supervised runner run):
  1. Universe of symbols = reuse market-breadth symbol list (read-only).
  2. For each symbol, pull the latest shareholding-pattern filing:
       NSE: /api/corporate-shareholdings-pattern  (needs cookie warm-up)
       BSE: bseindia shp endpoints
  3. Extract the >1% named-holder table -> map named holders to our superstar roster
     (name-normalise; keep both Rakesh and Rekha etc.).
  4. Accumulate per-investor holdings -> data/raw/*.txt (same pipe format as Trendlyne).
Until validated, run_pipeline uses SUPERSTAR_SOURCE=trendlyne. Flip to 'filings'
once accuracy_check confirms the match vs the Trendlyne sample.
"""
import sys
print("src_filings is a phase-2 stub. Set SUPERSTAR_SOURCE=trendlyne until validated.")
sys.exit(1)
