#!/usr/bin/env python3
"""index_export.py

Export index close history to data/index_series.json for the dashboard's
Charts tab overlays. Reads the two parquet stores the pipeline already keeps:

  data/indices.parquet    date, nifty_close, niftynext50, midcap150_close,
                           nifty500_close, (smallcap250_close when present)
  data/index_ohlc.parquet date, index, open, high, low, close
                           (NIFTY50, BANKNIFTY, INDIAVIX, NIFTYIT, and any
                            index added to ingest.OHLC_INDICES later)

Output schema (compact, aligned to one master date axis in %d/%m/%y):
  {
    "d":   ["01/01/19", ...],              # master session dates
    "s":   {"NIFTY50":[25698, ...], ...},  # close per date, null where missing
    "lab": {"NIFTY50":"Nifty 50", ...},    # display labels
    "order":["NIFTY50","BANKNIFTY", ...]   # suggested overlay button order
  }

A series is emitted only if it carries at least MIN_PTS real points, so the
Charts tab overlay list is data-driven: indices without history (e.g. a
Smallcap 250 column that never populated) simply do not appear until a
backfill fills them. render.py reads this file; the daily workflow writes it.
"""
import argparse
import json
import os

import pandas as pd

MIN_PTS = 20

# Preferred source per tag. index_ohlc wins where both carry it (it is the
# adjusted OHLC store). Label is what the overlay button shows.
# (tag, label, source, column-or-index-name)
SPEC = [
    ("NIFTY50",     "Nifty 50",      "ohlc", "NIFTY50"),
    ("BANKNIFTY",   "Bank Nifty",    "ohlc", "BANKNIFTY"),
    ("NIFTYNEXT50", "Nifty Next 50", "idx",  "niftynext50"),
    ("MIDCAP150",   "Midcap 150",    "idx",  "midcap150_close"),
    ("SMALLCAP250", "Smallcap 250",  "idx",  "smallcap250_close"),
    ("NIFTY500",    "Nifty 500",     "idx",  "nifty500_close"),
    ("NIFTYIT",     "Nifty IT",      "ohlc", "NIFTYIT"),
]


def _load(path):
    return pd.read_parquet(path) if os.path.exists(path) else None


def build(data_dir):
    idx = _load(os.path.join(data_dir, "indices.parquet"))
    oh = _load(os.path.join(data_dir, "index_ohlc.parquet"))

    # master date axis = union of all dates seen in either store
    dates = set()
    if idx is not None:
        idx["date"] = pd.to_datetime(idx["date"])
        dates |= set(idx["date"])
    if oh is not None:
        oh["date"] = pd.to_datetime(oh["date"])
        dates |= set(oh["date"])
    master = sorted(dates)
    if not master:
        raise SystemExit("no index data found in " + data_dir)
    pos = {d: i for i, d in enumerate(master)}

    series, labels, order = {}, {}, []
    for tag, label, src, name in SPEC:
        arr = [None] * len(master)
        if src == "idx" and idx is not None and name in idx.columns:
            for d, v in zip(idx["date"], idx[name]):
                if pd.notna(v):
                    arr[pos[d]] = round(float(v))
        elif src == "ohlc" and oh is not None:
            sub = oh[oh["index"] == name]
            for d, v in zip(sub["date"], sub["close"]):
                if pd.notna(v):
                    arr[pos[d]] = round(float(v))
        if sum(1 for v in arr if v is not None) >= MIN_PTS:
            series[tag] = arr
            labels[tag] = label
            order.append(tag)

    return {
        "d": [d.strftime("%d/%m/%y") for d in master],
        "s": series,
        "lab": labels,
        "order": order,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", help="data directory")
    ap.add_argument("--out", default=None, help="output json (default <data>/index_series.json)")
    a = ap.parse_args()
    out = a.out or os.path.join(a.data, "index_series.json")
    payload = build(a.data)
    with open(out, "w") as f:
        json.dump(payload, f, separators=(",", ":"))
    span = f"{payload['d'][0]} to {payload['d'][-1]}" if payload["d"] else "empty"
    print(f"index_series -> {out}  ({os.path.getsize(out)//1024} KB)")
    print(f"  dates: {len(payload['d'])} ({span})")
    for t in payload["order"]:
        n = sum(1 for v in payload["s"][t] if v is not None)
        print(f"  {t:12s} {payload['lab'][t]:14s} {n} pts")


if __name__ == "__main__":
    main()
