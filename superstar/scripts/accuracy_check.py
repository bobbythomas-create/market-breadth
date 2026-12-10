#!/usr/bin/env python3
"""
Hybrid accuracy check. When the primary source is exchange filings, this samples
a handful of investor/stock holdings from Trendlyne and compares them to the
filings-derived snapshot, writing a match % into snapshot.json meta.accuracy so
it shows on the dashboard. When running single-source (Trendlyne only, the
scaffold), it records that and reports 100% (self-consistent).
TODO (phase 2, needs a supervised runner run): implement the Trendlyne sample
pull here once src_filings.py is the primary source.
"""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
snap = json.load(open(os.path.join(ROOT, "snapshot.json")))
src = os.environ.get("SUPERSTAR_SOURCE", "trendlyne")
if src == "trendlyne":
    snap["meta"]["accuracy"] = {"mode": "single-source (trendlyne)", "match_pct": None,
                                "note": "Cross-check activates once exchange filings are the primary source."}
else:
    snap["meta"]["accuracy"] = {"mode": "filings vs trendlyne sample", "match_pct": None,
                                "note": "Sample comparison to be populated on validated run."}
json.dump(snap, open(os.path.join(ROOT, "snapshot.json"), "w"), indent=1)
print("accuracy meta written:", snap["meta"]["accuracy"]["mode"])
