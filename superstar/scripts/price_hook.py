#!/usr/bin/env python3
"""
Win-rate input. Reads the market-breadth price store READ-ONLY (../data/prices.parquet)
and writes quarter-end close per label into snapshot.json stocks[ticker].prices.
Runs on the GitHub runner (pyarrow present). Skips silently if the parquet is absent
(e.g. local dry-run), leaving win-rate to show 'insufficient price data' honestly.
"""
import json, os, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARQUET = os.path.join(ROOT, "..", "data", "prices.parquet")   # breadth store, read-only
snap = json.load(open(os.path.join(ROOT, "snapshot.json")))
labels = snap["meta"]["quarters"]
MONTH = {"Mar":3, "Jun":6, "Sep":9, "Dec":12}
def qend(lbl):
    mon, yr = lbl.split(); m = MONTH[mon]; y = int(yr)
    d = {3:31,6:30,9:30,12:31}[m]
    return datetime.date(y, m, d)
ends = {lbl: qend(lbl) for lbl in labels}
if not os.path.exists(PARQUET):
    print("price store not found (dry-run); win-rate left empty"); 
    json.dump(snap, open(os.path.join(ROOT,"snapshot.json"),"w"), indent=1); raise SystemExit(0)
import pyarrow.parquet as pq, pyarrow.compute as pc
syms = set(snap.get("stocks", {}).keys())
tab = pq.read_table(PARQUET, columns=["date","symbol","close"])
tab = tab.filter(pc.is_in(tab["symbol"], value_set=__import__("pyarrow").array(list(syms))))
import pandas as pd
df = tab.to_pandas(); df["date"] = pd.to_datetime(df["date"]).dt.date
got = 0
for sym, g in df.groupby("symbol"):
    g = g.sort_values("date")
    prices = {}
    for lbl, e in ends.items():
        sub = g[g["date"] <= e]
        if len(sub): prices[lbl] = round(float(sub.iloc[-1]["close"]), 2)
    if prices and sym in snap["stocks"]:
        snap["stocks"][sym]["prices"] = prices; got += 1
snap["meta"]["prices_filled"] = got
json.dump(snap, open(os.path.join(ROOT, "snapshot.json"), "w"), indent=1)
print(f"prices filled for {got} stocks")
