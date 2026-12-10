#!/usr/bin/env python3
"""Diff two superstar snapshot JSONs into changes.json.

Usage: python diff_snapshots.py previous.json current.json -o changes.json
"""
import argparse
import json
import sys
from collections import defaultdict


def stock_names(items):
    return {(i.get("stock") or "").strip() for i in (items or []) if i.get("stock")}


def holdings_map(inv):
    return {h["stock"]: h for h in inv.get("holdings", []) if h.get("stock")}


def diff_investor(prev, curr):
    out = {"id": curr["id"], "status": "tracked"}
    pv, cv = prev.get("portfolio_value_cr"), curr.get("portfolio_value_cr")
    if pv is not None and cv is not None:
        out["value_change_cr"] = round(cv - pv, 2)
        out["value_change_pct"] = round((cv - pv) / pv * 100, 2) if pv else None

    ph, ch = holdings_map(prev), holdings_map(curr)
    if ph or ch:
        out["new_positions"] = sorted(set(ch) - set(ph))
        out["exited"] = sorted(set(ph) - set(ch))
        out["added"] = sorted(
            s for s in set(ph) & set(ch)
            if (ch[s].get("holding_pct") or 0) > (ph[s].get("holding_pct") or 0)
        )
        out["trimmed"] = sorted(
            s for s in set(ph) & set(ch)
            if (ch[s].get("holding_pct") or 0) < (ph[s].get("holding_pct") or 0)
        )
    else:
        # Summary-level fallback: use recent_buys/sells deltas
        out["new_positions"] = sorted(stock_names(curr.get("recent_buys")) - stock_names(prev.get("recent_buys")))
        out["trimmed"] = sorted(stock_names(curr.get("recent_sells")) - stock_names(prev.get("recent_sells")))
        out["exited"] = []
        out["added"] = []
    return out


def consensus(current):
    bought, sold = defaultdict(set), defaultdict(set)
    for inv in current["investors"]:
        buys = stock_names(inv.get("recent_buys")) | {
            h["stock"] for h in inv.get("holdings", []) if h.get("signal") in ("new", "added")
        }
        sells = stock_names(inv.get("recent_sells")) | {
            h["stock"] for h in inv.get("holdings", []) if h.get("signal") in ("trimmed", "exited")
        }
        for s in buys:
            bought[s].add(inv["id"])
        for s in sells:
            sold[s].add(inv["id"])
    fmt = lambda d: sorted(
        ({"stock": s, "investors": sorted(ids), "count": len(ids)} for s, ids in d.items() if len(ids) >= 2),
        key=lambda x: -x["count"],
    )
    return {"bought": fmt(bought), "sold": fmt(sold)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("previous")
    ap.add_argument("current")
    ap.add_argument("-o", "--output", default="changes.json")
    args = ap.parse_args()

    with open(args.previous) as f:
        prev = json.load(f)
    with open(args.current) as f:
        curr = json.load(f)

    prev_map = {i["id"]: i for i in prev["investors"]}
    curr_map = {i["id"]: i for i in curr["investors"]}

    changes = {
        "meta": {
            "previous": prev.get("meta", {}).get("generated_at", "?")[:10],
            "current": curr.get("meta", {}).get("generated_at", "?")[:10],
        },
        "consensus": consensus(curr),
        "investors": [
            diff_investor(prev_map[i], curr_map[i]) for i in curr_map if i in prev_map
        ],
        "list_changes": {
            "entered_list": sorted(set(curr_map) - set(prev_map)),
            "dropped_from_list": sorted(set(prev_map) - set(curr_map)),
        },
    }

    with open(args.output, "w") as f:
        json.dump(changes, f, indent=2)
    n_moves = sum(
        len(c.get(k, [])) for c in changes["investors"]
        for k in ("new_positions", "exited", "added", "trimmed")
    )
    print(f"Wrote {args.output}: {len(changes['investors'])} investors diffed, "
          f"{n_moves} position changes, "
          f"{len(changes['consensus']['bought'])} consensus buys, "
          f"{len(changes['consensus']['sold'])} consensus sells")


if __name__ == "__main__":
    sys.exit(main())
