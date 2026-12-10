#!/usr/bin/env python3
"""Detect patterns and compute conviction scores from a v2 snapshot.

Usage: python patterns.py snapshot.json -o patterns.json
Methodology: references/conviction.md. Change weights there and in CONFIG together.
"""
import argparse
import json
import sys
from collections import defaultdict

CONFIG = {
    "crowding": {1: 5, 2: 12, 3: 18, 4: 25},          # owners -> pts (4 means 4+)
    "weight": [(8, 20), (5, 15), (3, 10), (1, 5)],     # portfolio weight % thresholds
    "streak": {3: 20, 2: 14, 1: 7},                    # consecutive add quarters (3 means 3+)
    "stake": [(5, 15), (3, 11), (2, 8), (1, 4)],       # company stake % thresholds
    "duration": [(6, 10), (4, 7), (2, 4)],             # tenure quarters
    "overlap_pts": 10,
    "trim_penalty": -10,
    "exit_penalty": -15,
    "bands": [(70, "HIGH"), (45, "WATCH"), (0, "LOW")],
}


def tiered(value, tiers):
    for thresh, pts in tiers:
        if value >= thresh:
            return pts
    return 0


def streak_len(history, direction=1):
    """Consecutive quarters of increase (direction=1) or decrease (-1), ending at latest known."""
    vals = [v for v in (history or []) if v is not None]
    if len(vals) < 2:
        return 0
    n = 0
    for a, b in zip(reversed(vals[:-1]), reversed(vals[1:])):
        if (b - a) * direction > 1e-9:
            n += 1
        else:
            break
    return n


def tenure(history):
    vals = [v for v in (history or []) if v is not None and v > 0]
    return len(vals)


MCAP_BANDS = [(1000, "micro"), (25000, "small"), (float("inf"), "midlarge")]


def mcap_band(mcap_cr):
    if mcap_cr is None:
        return None
    for hi, name in MCAP_BANDS:
        if mcap_cr < hi:
            return name
    return "midlarge"


def compute_winrate(snap, stock_owners, stock_name):
    """Forward return of disclosed entries. Uses stocks[tk].prices: {quarter_label: close}.
    An 'entry' = a holding whose signal was 'new' in some quarter (detected via history
    going 0/None -> positive). Return measured 2Q and 4Q after the entry quarter."""
    quarters = snap.get("meta", {}).get("quarters", [])
    prices = {tk: (snap.get("stocks", {}).get(tk, {}) or {}).get("prices", {}) for tk in stock_owners}
    per_investor = defaultdict(lambda: {"entries": 0, "ret2_sum": 0.0, "ret2_n": 0, "ret4_sum": 0.0, "ret4_n": 0, "detail": []})

    for inv in snap["investors"]:
        for h in inv.get("holdings", []):
            tk = h.get("ticker") or h.get("stock", "").upper().replace(" ", "-")
            hist = h.get("history") or []
            px = prices.get(tk, {})
            for qi in range(len(hist)):
                prev = hist[qi - 1] if qi > 0 else None
                # entry: went from absent (0/None) to present (>0)
                if hist[qi] and (prev is None or prev == 0):
                    eq = quarters[qi] if qi < len(quarters) else None
                    rec = {"investor": inv["id"], "ticker": tk, "stock": stock_name.get(tk, tk), "entry_quarter": eq}
                    base = px.get(eq) if eq else None
                    for horizon, key in ((2, "ret2"), (4, "ret4")):
                        tgt_i = qi + horizon
                        tq = quarters[tgt_i] if tgt_i < len(quarters) else None
                        tgt = px.get(tq) if tq else None
                        if base and tgt:
                            r = round((tgt - base) / base * 100, 1)
                            rec[key] = r
                            per_investor[inv["id"]][f"{key}_sum"] += r
                            per_investor[inv["id"]][f"{key}_n"] += 1
                    per_investor[inv["id"]]["entries"] += 1
                    per_investor[inv["id"]]["detail"].append(rec)

    out = []
    for iid, d in per_investor.items():
        out.append({
            "investor": iid,
            "entries": d["entries"],
            "avg_ret_2q": round(d["ret2_sum"] / d["ret2_n"], 1) if d["ret2_n"] else None,
            "avg_ret_4q": round(d["ret4_sum"] / d["ret4_n"], 1) if d["ret4_n"] else None,
            "win_rate_2q": round(100 * sum(1 for r in d["detail"] if r.get("ret2", 0) > 0) / d["ret2_n"], 0) if d["ret2_n"] else None,
            "win_rate_4q": round(100 * sum(1 for r in d["detail"] if r.get("ret4", 0) > 0) / d["ret4_n"], 0) if d["ret4_n"] else None,
            "priced_entries": d["ret2_n"],
            "detail": sorted(d["detail"], key=lambda x: -(x.get("ret4") or x.get("ret2") or -999)),
        })
    return sorted(out, key=lambda x: -(x["avg_ret_4q"] if x["avg_ret_4q"] is not None else -999))


def compute_overlap(snap, stock_owners):
    """Jaccard similarity of holdings between every pair of full-depth investors."""
    holdings = {}
    for inv in snap["investors"]:
        if inv.get("holdings"):
            holdings[inv["id"]] = {
                (h.get("ticker") or h.get("stock", "").upper().replace(" ", "-"))
                for h in inv["holdings"] if h.get("stock")
            }
    ids = sorted(holdings)
    matrix = []
    for a in ids:
        row = []
        for b in ids:
            if a == b:
                row.append(None)
            else:
                inter = holdings[a] & holdings[b]
                union = holdings[a] | holdings[b]
                row.append(round(100 * len(inter) / len(union), 1) if union else 0.0)
        matrix.append(row)
    # top overlapping pairs with shared names
    pairs = []
    for i, a in enumerate(ids):
        for j in range(i + 1, len(ids)):
            b = ids[j]
            shared = sorted(holdings[a] & holdings[b])
            if shared:
                union = holdings[a] | holdings[b]
                pairs.append({"a": a, "b": b, "similarity": round(100 * len(shared) / len(union), 1),
                              "shared_count": len(shared), "shared": shared})
    return {"ids": ids, "matrix": matrix, "pairs": sorted(pairs, key=lambda p: -p["similarity"])[:20]}


def compute_new_entrants(snap, stock_owners, stock_name, stock_sector):
    """Stocks appearing in a superstar portfolio for the first time ever.
    Requires meta.known_tickers (union of tickers from prior snapshots). On a
    baseline run there is no prior universe, so EVERY stock would look new;
    return empty rather than emit false positives. Radar activates from run 2."""
    known = set(snap.get("meta", {}).get("known_tickers", []))
    if not known:
        return []
    quarters = snap.get("meta", {}).get("quarters", [])
    out = []
    for tk, owners in stock_owners.items():
        if tk not in known:
            out.append({
                "ticker": tk, "stock": stock_name.get(tk, tk), "sector": stock_sector.get(tk),
                "quarter": quarters[-1] if quarters else "latest",
                "investors": [o["id"] for o in owners],
                "owner_count": len(owners),
            })
    return sorted(out, key=lambda x: -x["owner_count"])


def compute_promoter_alignment(snap, stock_owners, stock_name):
    """Stocks where promoters are buying (SAST) alongside superstars.
    Reads stocks[tk].sast: {'promoter_action': 'buy'|'sell'|None, 'detail': '...', 'date': '...'}."""
    out = []
    for tk, owners in stock_owners.items():
        sast = (snap.get("stocks", {}).get(tk, {}) or {}).get("sast")
        if not sast:
            continue
        superstars_buying = [o["id"] for o in owners if o.get("signal") in ("new", "added")]
        if sast.get("promoter_action") == "buy" and superstars_buying:
            out.append({
                "ticker": tk, "stock": stock_name.get(tk, tk),
                "superstars_buying": superstars_buying,
                "promoter_detail": sast.get("detail"), "date": sast.get("date"),
                "double_confirmation": True,
            })
        elif sast.get("promoter_action") == "sell" and superstars_buying:
            out.append({
                "ticker": tk, "stock": stock_name.get(tk, tk),
                "superstars_buying": superstars_buying,
                "promoter_detail": sast.get("detail"), "date": sast.get("date"),
                "divergence": True,  # promoter selling while superstars buy = caution
            })
    return out


def compute_mcap_lens(snap):
    """Per-investor split of portfolio value across micro/small/mid+large bands."""
    stocks = snap.get("stocks", {})
    out = []
    for inv in snap["investors"]:
        if not inv.get("holdings"):
            continue
        bands = {"micro": 0.0, "small": 0.0, "midlarge": 0.0, "unknown": 0.0}
        for h in inv["holdings"]:
            tk = h.get("ticker") or h.get("stock", "").upper().replace(" ", "-")
            mcap = ((stocks.get(tk, {}) or {}).get("fundamentals", {}) or {}).get("mcap_cr")
            band = mcap_band(mcap) or "unknown"
            bands[band] += h.get("value_cr") or 0
        total = sum(bands.values()) or 1
        out.append({
            "investor": inv["id"],
            "bands_cr": {k: round(v, 1) for k, v in bands.items()},
            "bands_pct": {k: round(100 * v / total, 1) for k, v in bands.items()},
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("snapshot")
    ap.add_argument("-o", "--output", default="patterns.json")
    args = ap.parse_args()
    with open(args.snapshot) as f:
        snap = json.load(f)

    quarters = snap.get("meta", {}).get("quarters", [])
    latest_q = quarters[-1] if quarters else "latest"
    inv_type = {i["id"]: i.get("type", "individual") for i in snap["investors"]}

    # ---- gather per-stock ownership ----
    stock_owners = defaultdict(list)   # ticker -> [owner dict]
    stock_name = {}
    stock_sector = {}
    acc_streaks, dist_streaks = [], []
    cluster_entries = defaultdict(list)
    exit_clusters = defaultdict(list)
    sector_net = defaultdict(lambda: defaultdict(int))  # sector -> quarter idx -> net adds

    for inv in snap["investors"]:
        pv = inv.get("portfolio_value_cr") or 0
        holdings = inv.get("holdings")
        # Baseline fallback: no full holdings, synthesize from summary layer
        # (top_holdings give weight/value; recent_buys give signals).
        if not holdings:
            buy_names = {b.get("stock") for b in inv.get("recent_buys", [])}
            sell_names = {s.get("stock") for s in inv.get("recent_sells", [])}
            holdings = []
            for h in inv.get("top_holdings", []):
                nm = h.get("stock")
                sig = "added" if nm in buy_names else ("trimmed" if nm in sell_names else "hold")
                holdings.append({"stock": nm, "ticker": h.get("ticker"),
                                 "value_cr": h.get("value_cr"), "holding_pct": None,
                                 "signal": sig, "history": [], "sector": None})
            # recent_buys not already in top_holdings count as new entries
            for b in inv.get("recent_buys", []):
                if b.get("stock") not in {x["stock"] for x in holdings}:
                    holdings.append({"stock": b.get("stock"), "ticker": b.get("ticker"),
                                     "value_cr": None, "holding_pct": None,
                                     "signal": "new", "history": [], "sector": None})
        for h in holdings:
            tk = h.get("ticker") or h.get("stock", "").upper().replace(" ", "-")
            stock_name[tk] = h.get("stock", tk)
            if h.get("sector"):
                stock_sector[tk] = h["sector"]
            s_add = streak_len(h.get("history"), 1)
            s_dist = streak_len(h.get("history"), -1)
            owner = {
                "id": inv["id"],
                "type": inv_type[inv["id"]],
                "holding_pct": h.get("holding_pct"),
                "portfolio_weight_pct": round((h.get("value_cr") or 0) / pv * 100, 2) if pv else None,
                "qoq_change_pct": h.get("qoq_change_pct"),
                "signal": h.get("signal", "hold"),
                "streak": s_add,
                "tenure_q": tenure(h.get("history")),
            }
            stock_owners[tk].append(owner)
            if s_add >= 2:
                acc_streaks.append({"id": inv["id"], "ticker": tk, "stock": stock_name[tk], "quarters": s_add})
            if s_dist >= 2:
                dist_streaks.append({"id": inv["id"], "ticker": tk, "stock": stock_name[tk], "quarters": s_dist})
            if h.get("signal") == "new":
                cluster_entries[tk].append(inv["id"])
            if h.get("signal") == "exited":
                exit_clusters[tk].append(inv["id"])
            if h.get("sector") and h.get("history"):
                hist = h["history"]
                for qi in range(1, len(hist)):
                    if hist[qi] is not None and hist[qi - 1] is not None:
                        d = hist[qi] - hist[qi - 1]
                        if abs(d) > 1e-9:
                            sector_net[h["sector"]][qi] += 1 if d > 0 else -1

    # ---- conviction scores ----
    conviction = []
    for tk, owners in stock_owners.items():
        n = len(owners)
        crowding = CONFIG["crowding"][min(n, 4)]
        weight = tiered(max((o["portfolio_weight_pct"] or 0) for o in owners), CONFIG["weight"])
        best_streak = max(o["streak"] for o in owners)
        streak = CONFIG["streak"].get(min(best_streak, 3), 0) if best_streak else 0
        stake = tiered(max((o["holding_pct"] or 0) for o in owners), CONFIG["stake"])
        dur = tiered(max(o["tenure_q"] for o in owners), CONFIG["duration"])
        types = {o["type"] for o in owners}
        overlap = CONFIG["overlap_pts"] if {"individual", "fii"} <= types else 0
        deductions = 0
        if any(o["signal"] == "trimmed" for o in owners):
            deductions += CONFIG["trim_penalty"]
        if any(o["signal"] == "exited" for o in owners):
            deductions += CONFIG["exit_penalty"]
        score = max(0, crowding + weight + streak + stake + dur + overlap + deductions)
        band = next(b for t, b in CONFIG["bands"] if score >= t)
        conviction.append({
            "ticker": tk, "stock": stock_name[tk], "sector": stock_sector.get(tk),
            "score": score, "band": band,
            "components": {"crowding": crowding, "weight": weight, "streak": streak,
                           "stake": stake, "duration": dur, "overlap": overlap, "deductions": deductions},
            "owners": sorted(owners, key=lambda o: -(o["portfolio_weight_pct"] or 0)),
        })
    conviction.sort(key=lambda c: -c["score"])

    overlap_list = [
        {"ticker": tk, "stock": stock_name[tk],
         "individuals": [o["id"] for o in ow if o["type"] == "individual"],
         "fiis": [o["id"] for o in ow if o["type"] == "fii"]}
        for tk, ow in stock_owners.items()
        if {"individual", "fii"} <= {o["type"] for o in ow}
    ]

    out = {
        "conviction": conviction,
        "accumulation_streaks": sorted(acc_streaks, key=lambda x: -x["quarters"]),
        "distribution_streaks": sorted(dist_streaks, key=lambda x: -x["quarters"]),
        "cluster_entries": [
            {"ticker": tk, "stock": stock_name[tk], "quarter": latest_q, "investors": ids}
            for tk, ids in cluster_entries.items() if len(ids) >= 2
        ],
        "exit_clusters": [
            {"ticker": tk, "stock": stock_name[tk], "quarter": latest_q, "investors": ids}
            for tk, ids in exit_clusters.items() if len(ids) >= 2
        ],
        "cross_type_overlap": overlap_list,
        "sector_rotation": [
            {"sector": s, "net_adds_by_quarter": [q.get(i, 0) for i in range(1, len(quarters))]}
            for s, q in sorted(sector_net.items())
        ],
        "win_rate": compute_winrate(snap, stock_owners, stock_name),
        "overlap": compute_overlap(snap, stock_owners),
        "new_entrants": compute_new_entrants(snap, stock_owners, stock_name, stock_sector),
        "promoter_alignment": compute_promoter_alignment(snap, stock_owners, stock_name),
        "mcap_lens": compute_mcap_lens(snap),
    }
    with open(args.output, "w") as f:
        json.dump(out, f, indent=2)
    hi = sum(1 for c in conviction if c["band"] == "HIGH")
    wr_priced = sum(w["priced_entries"] for w in out["win_rate"])
    print(f"Wrote {args.output}: {len(conviction)} stocks scored ({hi} HIGH), "
          f"{len(acc_streaks)} accumulation streaks, {len(out['cluster_entries'])} cluster entries, "
          f"{len(overlap_list)} individual+FII overlaps | v3: {len(out['new_entrants'])} new entrants, "
          f"{len(out['promoter_alignment'])} promoter-aligned, {wr_priced} priced entries for win-rate, "
          f"{len(out['overlap']['pairs'])} overlap pairs, {len(out['mcap_lens'])} mcap profiles")


if __name__ == "__main__":
    sys.exit(main())
