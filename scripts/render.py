#!/usr/bin/env python3
"""
Render breadth_history.csv into a self-contained dark-theme HTML dashboard.

Tabs: Table | Charts | Sectors | Compare | Regime | Scanner | Guide

Token discipline: this script prints ONE summary line per universe. Never print
or read the CSV into a model's context.
"""

import argparse, glob, json, os
import numpy as np, pandas as pd

# ---------------------------------------------------------------- columns
# Trend / structure / extremes / price lead. Momentum and range follow.
GROUPS = [
    ("Trend, % above DMA", [("pct_above_10dma", "10", None), ("pct_above_20dma", "20", None),
                            ("t2108", "T2108", None), ("pct_above_50dma", "50", None),
                            ("pct_above_150dma", "150 30wk", None),
                            ("pct_above_200dma", "200", None), ("pct_extended_50dma", "Ext", "ext50")]),
    ("MA structure", [("pct_10dma_gt_20dma", "10>20", None), ("pct_20dma_gt_50dma", "20>50", None),
                      ("pct_50dma_gt_200dma", "50>200", None)]),
    ("Extremes", [("new_52w_high", "52wH", "hi52"), ("new_52w_low", "52wL", "lo52"),
                  ("hl_ratio", "H/L", None)]),
    ("Nifty", [("nifty_close", "Close", None), ("nifty_chg_pct", "Chg%", None)]),
    ("Breadth", [("advances", "Adv", None), ("declines", "Dec", None)]),
    ("Daily momentum", [("up_4pct", "U4", "up4"), ("down_4pct", "D4", "dn4"),
                        ("net_4pct", "Net4", None), ("up_6pct", "U6", "up6"), ("down_6pct", "D6", "dn6"),
                        ("up_10pct", "U10", "up10"), ("down_10pct", "D10", "dn10"),
                        ("ratio_5d", "R5", None), ("ratio_10d", "R10", None)]),
    ("Range movers", [("up_25pct_21d", "U25m", "up25"), ("down_25pct_21d", "D25m", "dn25"),
                      ("up_50pct_21d", "U50m", "up50m"),
                      ("up_25pct_63d", "U25q", "up25q"), ("down_25pct_63d", "D25q", "dn25q"),
                      ("up_35pct_65d", "U35q", "up35q"), ("down_35pct_65d", "D35q", "dn35q"),
                      ("up_20pct_5d", "U20w", "up20_5d"), ("down_20pct_5d", "D20w", "dn20_5d")]),
]
COLS = [(k, l, lk) for _, cs in GROUPS for k, l, lk in cs]
PCT_FMT = {k for k, _, _ in COLS if k.startswith("pct_")} | {"t2108"}
NARROW = {"up_4pct", "down_4pct", "net_4pct", "up_6pct", "down_6pct", "up_10pct", "down_10pct",
          "ratio_5d", "ratio_10d", "up_25pct_21d", "down_25pct_21d", "up_50pct_21d",
          "up_25pct_63d", "down_25pct_63d", "up_35pct_65d", "down_35pct_65d",
          "up_20pct_5d", "down_20pct_5d", "advances", "declines"}

# ---------------------------------------------------------------- colour anchors
DMA_ANCHORS = [(0, 0.0), (15, 0.12), (30, 0.28), (42, 0.42), (50, 0.50),
               (58, 0.58), (70, 0.72), (85, 0.88), (100, 1.0)]

# India-calibrated. Bonde's US thresholds (2.0 / 0.5) do NOT transfer: the Indian
# 5-day ratio has a median near 1.7 because the EQ universe carries thousands of
# thin microcaps that clear 4% on trivial volume.
RATIO_ANCHORS_5 = [(0.3, 0.02), (0.5, 0.10), (0.9, 0.28), (1.7, 0.50),
                   (3.1, 0.70), (5.0, 0.88), (9.0, 1.0)]
RATIO_ANCHORS_10 = [(0.4, 0.02), (0.7, 0.10), (1.0, 0.28), (1.65, 0.50),
                    (2.5, 0.70), (3.5, 0.88), (6.0, 1.0)]

COUNT_PROFILES = {
    "WIDE": {   # ALL, NIFTY500, SMALLCAP250
        "advances": [(20, 0.05), (35, 0.2), (45, 0.4), (50, 0.5), (55, 0.6), (65, 0.8), (80, 0.95)],
        "up_4pct": [(0.5, 0.1), (2, 0.25), (3.5, 0.4), (5, 0.55), (7, 0.7), (10, 0.85), (15, 0.95)],
        "up_10pct": [(0.05, 0.1), (0.2, 0.25), (0.5, 0.42), (0.9, 0.55), (1.5, 0.72), (2.5, 0.88), (4, 0.97)],
        "net_4pct": [(-10, 0.05), (-5, 0.15), (-2, 0.35), (0, 0.5), (2, 0.65), (5, 0.85), (10, 0.95)],
        "up_25pct_21d": [(0.2, 0.1), (0.6, 0.2), (1.5, 0.4), (3, 0.55), (5, 0.7), (8, 0.85), (12, 0.95)],
        "up_25pct_63d": [(0.5, 0.08), (1.5, 0.2), (3, 0.38), (6, 0.55), (10, 0.72), (16, 0.88), (24, 0.97)],
        "up_20pct_5d": [(0.05, 0.1), (0.15, 0.2), (0.3, 0.4), (0.6, 0.55), (1, 0.7), (1.8, 0.85), (3, 0.95)],
        "new_52w_high": [(0.2, 0.1), (0.8, 0.2), (1.5, 0.35), (3, 0.5), (5, 0.65), (8, 0.8), (12, 0.95)],
    },
    "NARROW": {  # FNO, NIFTY50, NEXT50, MIDCAP150, sectors
        "advances": [(20, 0.05), (35, 0.2), (45, 0.4), (50, 0.5), (55, 0.6), (65, 0.8), (80, 0.95)],
        "up_4pct": [(0.3, 0.15), (0.8, 0.3), (1.5, 0.45), (2.5, 0.55), (4, 0.7), (6, 0.85), (10, 0.95)],
        "up_10pct": [(0.05, 0.15), (0.15, 0.3), (0.3, 0.45), (0.6, 0.58), (1, 0.75), (1.8, 0.9), (3, 0.98)],
        "net_4pct": [(-7, 0.05), (-3.5, 0.15), (-1, 0.35), (0, 0.5), (1, 0.65), (3.5, 0.85), (7, 0.95)],
        "up_25pct_21d": [(0.1, 0.1), (0.3, 0.2), (0.6, 0.4), (1.2, 0.55), (2, 0.7), (4, 0.85), (7, 0.95)],
        "up_25pct_63d": [(0.3, 0.08), (0.8, 0.2), (1.8, 0.38), (3.5, 0.55), (6, 0.72), (10, 0.88), (16, 0.97)],
        "up_20pct_5d": [(0.05, 0.15), (0.1, 0.3), (0.2, 0.45), (0.4, 0.55), (0.7, 0.7), (1, 0.85), (2, 0.95)],
        "new_52w_high": [(0.3, 0.1), (1, 0.2), (2, 0.35), (3.5, 0.5), (5.5, 0.65), (8, 0.8), (13, 0.95)],
    },
}
for prof in COUNT_PROFILES.values():
    prof["declines"] = prof["advances"]
    prof["down_4pct"] = prof["up_4pct"]
    prof["down_10pct"] = prof["up_10pct"]
    prof["down_25pct_21d"] = prof["up_25pct_21d"]
    prof["down_25pct_63d"] = prof["up_25pct_63d"]
    prof["down_20pct_5d"] = prof["up_20pct_5d"]
    prof["new_52w_low"] = prof["new_52w_high"]

INVERTED = {"declines", "down_4pct", "down_6pct", "down_10pct", "down_25pct_21d", "down_25pct_63d",
            "down_35pct_65d", "down_20pct_5d", "new_52w_low"}

SECTORS = ["SEC_BANK", "SEC_FINSRV", "SEC_IT", "SEC_PHARMA", "SEC_AUTO", "SEC_FMCG",
           "SEC_METAL", "SEC_ENERGY", "SEC_INFRA", "SEC_REALTY", "SEC_PSE", "SEC_MEDIA"]
SIZE_UNIVERSES = ["ALL", "LIQUID", "FNO", "NIFTY50", "NIFTYNEXT50", "MIDCAP150", "SMALLCAP250", "NIFTY500", "SEC_BANK", "SEC_IT"]
ULBL = {"ALL": "All NSE", "LIQUID": "Liquid", "FNO": "F&O", "NIFTY50": "Nifty 50", "NIFTYNEXT50": "Next 50",
        "MIDCAP150": "Midcap 150", "SMALLCAP250": "Smallcap 250", "NIFTY500": "Nifty 500",
        "SEC_BANK": "Bank", "SEC_FINSRV": "Fin Services", "SEC_IT": "IT", "SEC_PHARMA": "Pharma",
        "SEC_AUTO": "Auto", "SEC_FMCG": "FMCG", "SEC_METAL": "Metal", "SEC_ENERGY": "Energy",
        "SEC_INFRA": "Infra", "SEC_REALTY": "Realty", "SEC_PSE": "PSE", "SEC_MEDIA": "Media"}
WIDE_SET = {"ALL", "LIQUID", "NIFTY500", "SMALLCAP250"}


def _interp(anchors, v):
    return float(np.clip(np.interp(v, [a[0] for a in anchors], [a[1] for a in anchors]), 0, 1))


def shade(universe, key, value, n):
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    if key == "nifty_close":
        return None
    if key.startswith("pct_") or key == "t2108":
        if key == "pct_extended_50dma":      # froth gauge, not a bull gauge
            return round(_interp([(0, .5), (8, .62), (18, .75), (30, .5), (42, .28), (55, .1)], value), 2)
        return round(_interp(DMA_ANCHORS, value), 2)
    if key == "hl_ratio":
        return round(_interp([(0, 0), (.2, .12), (.4, .35), (.5, .5), (.65, .68), (.85, .9), (1, 1)], value), 2)
    if key == "ratio_5d":
        return round(_interp(RATIO_ANCHORS_5, value), 2)
    if key == "ratio_10d":
        return round(_interp(RATIO_ANCHORS_10, value), 2)
    if key == "nifty_chg_pct":
        return round(_interp([(-3, 0), (-1.5, .1), (-.5, .35), (0, .5), (.5, .65), (1.5, .9), (3, 1)], value), 2)
    prof = COUNT_PROFILES["WIDE" if universe in WIDE_SET else "NARROW"]
    ALIAS = {"up_6pct": "up_4pct", "down_6pct": "down_4pct",
             "up_35pct_65d": "up_25pct_63d", "down_35pct_65d": "down_25pct_63d",
             "up_50pct_21d": "up_25pct_21d"}
    anchors = prof.get(key) or prof.get(ALIAS.get(key, ""))
    if not anchors or not n:
        return None
    s = _interp(anchors, value / n * 100)
    return round(1.0 - s if key in INVERTED else s, 2)


# Action-oriented regime, Bonde style. Primary gauge is % above 50 DMA; the 5-day
# ratio and the 25%-in-quarter direction refine the call. Labels tell you what to DO.
REGIME_ORDER = ["Aggressive", "Normal", "Defensive", "Stand aside", "Recovery watch", "n/a"]
REGIME_TONE = {"Aggressive": 0.90, "Normal": 0.60, "Defensive": 0.28,
               "Stand aside": 0.08, "Recovery watch": 0.42, "n/a": 0.5}
REGIME_SIZE = {"Aggressive": "Full size, buy breakouts freely",
               "Normal": "Standard size, be selective",
               "Defensive": "Half size, tighten stops, favour leaders only",
               "Stand aside": "No new longs, protect capital",
               "Recovery watch": "Washed-out and turning up: scale in as thrust confirms",
               "n/a": "Insufficient history"}


def regime(row):
    a50 = row.get("pct_above_50dma", np.nan)
    if pd.isna(a50):
        return "n/a"
    r5 = row.get("ratio_5d", np.nan)
    if a50 < 12:
        # deep washout. If the 5-day ratio has turned up hard, it is a recovery setup.
        return "Recovery watch" if (not pd.isna(r5) and r5 >= 1.5) else "Stand aside"
    if a50 >= 58 and (pd.isna(r5) or r5 >= 1.0):
        return "Aggressive"
    if a50 >= 45:
        return "Normal"
    if a50 >= 25:
        return "Defensive"
    return "Stand aside"


def observations(g, universe):
    obs = []
    if len(g) < 12:
        return obs
    last = g.iloc[-1]
    reg = regime(last)
    obs.append(f"Regime: {reg} \u2192 {REGIME_SIZE.get(reg, '')}")
    a50 = g["pct_above_50dma"].values
    a10 = g["pct_above_10dma"].values
    a200 = g["pct_above_200dma"].values

    d5 = a50[-5:]
    if len(d5) == 5 and not np.isnan(d5).any():
        if all(d5[i] >= d5[i - 1] for i in range(1, 5)):
            obs.append(f"50 DMA breadth: rising 5 sessions, {d5[0]:.0f}\u2192{d5[-1]:.0f}")
        elif all(d5[i] <= d5[i - 1] for i in range(1, 5)):
            obs.append(f"50 DMA breadth: falling 5 sessions, {d5[0]:.0f}\u2192{d5[-1]:.0f}")

    if not np.isnan(a10[-1]) and not np.isnan(a50[-1]):
        gap = a10[-1] - a50[-1]
        if gap > 15:
            obs.append(f"Short term hot: 10 DMA {gap:.0f} pts over 50 DMA")
        elif gap < -12:
            obs.append(f"Short term soft: 10 DMA {abs(gap):.0f} pts under 50 DMA")

    r5 = last.get("ratio_5d", np.nan)
    if not pd.isna(r5):
        if r5 >= 5.0:
            obs.append(f"5-day ratio {r5:.1f}: aggressive extreme")
        elif r5 <= 0.5:
            obs.append(f"5-day ratio {r5:.2f}: defensive extreme (near lows)")

    if not pd.isna(a50[-1]) and not pd.isna(a200[-1]):
        if a50[-1] > 55 and a200[-1] > 55:
            obs.append("Trends aligned: bullish")
        elif a50[-1] < 40 and a200[-1] < 45:
            obs.append("Trends aligned: bearish")
        elif a50[-1] < 45 < a200[-1]:
            obs.append("Corrective: 50 DMA soft, 200 DMA firm")

    ext = last.get("pct_extended_50dma", np.nan)
    if not pd.isna(ext) and ext > 30:
        obs.append(f"Froth: {ext:.0f}% extended above 50 DMA")

    hl = last.get("hl_ratio", np.nan)
    if not pd.isna(hl):
        if hl > 0.85 and (last.get("new_52w_high", 0) + last.get("new_52w_low", 0)) > 10:
            obs.append("52wk: highs dominate, broad strength")
        elif hl < 0.2 and (last.get("new_52w_high", 0) + last.get("new_52w_low", 0)) > 10:
            obs.append("52wk: lows dominate, broad weakness")

    u50 = last.get("up_50pct_21d", np.nan)
    if not pd.isna(u50) and u50 > 20:
        obs.append(f"Top warning: {int(u50)} up 50%/month (>20)")

    flags = []
    for _, r in g.tail(8).iterrows():
        d = r["date"].strftime("%d/%m")
        if r.get("zweig", False):
            flags.append(f"ZWEIG THRUST {d}")
        if r.get("thrust", False):
            flags.append(f"thrust {d}")
        if r.get("div_bearish", False):
            flags.append(f"bear div {d}")
        if r.get("div_bullish", False):
            flags.append(f"bull div {d}")
    if flags:
        obs.append("Signals: " + ", ".join(flags[:4]))
    return obs[:6]


def regime_runs(g):
    """Compress the regime series into runs for the timeline tab."""
    runs = []
    for _, r in g.iterrows():
        lab = regime(r)
        if runs and runs[-1]["r"] == lab:
            runs[-1]["to"] = r["date"].strftime("%d/%m/%y")
            runs[-1]["n"] += 1
        else:
            runs.append({"r": lab, "from": r["date"].strftime("%d/%m/%y"),
                         "to": r["date"].strftime("%d/%m/%y"), "n": 1})
    return runs


def load_lists(csv_dir, keep=10):
    out = {}
    for f in sorted(glob.glob(os.path.join(csv_dir, "lists", "*.json")))[-keep:]:
        try:
            out[os.path.basename(f)[:-5]] = json.load(open(f))
        except Exception:
            pass
    return out


def build_actionables(df, sizes):
    """One consolidated action read, computed from the latest session of each size universe."""
    prim = "LIQUID" if "LIQUID" in sizes else "ALL"
    g = df[df.universe == prim].sort_values("date")
    if not len(g):
        return {}
    last = g.iloc[-1]
    reg = regime(last)
    a = {"primary": ULBL.get(prim, prim), "regime": reg, "size": REGIME_SIZE.get(reg, ""),
         "checks": [], "rotation": {}, "extremes": []}

    r5 = last.get("ratio_5d", np.nan)
    a50 = last.get("pct_above_50dma", np.nan)
    a200 = last.get("pct_above_200dma", np.nan)
    t = last.get("t2108", np.nan)
    ext = last.get("pct_extended_50dma", np.nan)
    u50 = last.get("up_50pct_21d", np.nan)
    hl = last.get("hl_ratio", np.nan)
    zw = bool(g.tail(10).get("zweig", pd.Series([False])).any()) if "zweig" in g else False

    def chk(label, ok, detail):
        a["checks"].append({"k": label, "s": ok, "d": detail})

    if not pd.isna(a50):
        chk("Intermediate trend", "green" if a50 >= 58 else "amber" if a50 >= 45 else "red",
            f"{a50:.0f}% above 50 DMA")
    if not pd.isna(a200):
        chk("Long-term trend", "green" if a200 >= 55 else "amber" if a200 >= 40 else "red",
            f"{a200:.0f}% above 200 DMA")
    if not pd.isna(r5):
        chk("5-day momentum", "green" if r5 >= 3 else "amber" if r5 >= 0.9 else "red",
            f"ratio {r5:.2f}" + (" (aggressive extreme)" if r5 >= 5 else " (defensive extreme)" if r5 <= 0.5 else ""))
    if not pd.isna(hl):
        chk("New highs vs lows", "green" if hl >= 0.7 else "amber" if hl >= 0.3 else "red",
            f"H/L ratio {hl:.2f}")
    if not pd.isna(ext):
        chk("Froth (extended)", "red" if ext >= 35 else "amber" if ext >= 25 else "green",
            f"{ext:.0f}% extended >15% above 50 DMA")
    if not pd.isna(u50):
        chk("Top warning (50%/mo)", "red" if u50 > 20 else "green",
            f"{int(u50)} stocks, Bonde flags >20")
    if zw:
        a["extremes"].append("Zweig Breadth Thrust fired in the last 10 sessions, a rare and historically bullish signal")

    # rotation, if sectors present
    secs = [u for u in SECTORS if u in df["universe"].unique()]
    if secs:
        rr = []
        for u in secs:
            gg = df[df.universe == u].sort_values("date")
            if len(gg):
                rr.append((ULBL.get(u, u), gg.iloc[-1].get("pct_above_50dma", np.nan)))
        rr = [x for x in rr if not pd.isna(x[1])]
        rr.sort(key=lambda x: -x[1])
        a["rotation"] = {"lead": rr[:3], "lag": rr[-3:]}
    return a


# crossover kinds: fast=10x20 (swing/trading), mid=10x50 (rotation), slow=50x200 (position/investing)
CROSS_KINDS = [("fast", "pct_above_10dma", "pct_above_20dma"),
               ("mid", "pct_above_10dma", "pct_above_50dma"),
               ("slow", "pct_50dma_gt_200dma", None)]


def sector_crossovers(df, pools, lookback=3):
    """Recent MA-line crossovers per pool (sector or segment). Three kinds:
    fast 10x20 (swing timing), mid 10x50 (rotation), slow 50x200 (position trend)."""
    out = []
    for u in pools:
        g = df[df.universe == u].sort_values("date")
        if len(g) < 6:
            continue
        dates = g["date"].values
        for kind, fast_col, slow_col in CROSS_KINDS:
            if fast_col not in g.columns:
                continue
            if slow_col is None:
                # slow: 50>200 line crossing the 50% mark (majority stacked bullish)
                series = g[fast_col].values
                for i in range(max(1, len(g) - lookback), len(g)):
                    if np.isnan(series[i]) or np.isnan(series[i-1]):
                        continue
                    up = series[i-1] <= 50 and series[i] > 50
                    dn = series[i-1] >= 50 and series[i] < 50
                    if up or dn:
                        out.append({"u": u, "label": ULBL.get(u, u), "kind": kind,
                                    "dir": "up" if up else "dn",
                                    "when": pd.Timestamp(dates[i]).strftime("%d/%m"),
                                    "a": round(float(series[i]), 0), "b": 50,
                                    "ago": len(g) - 1 - i})
                continue
            fa, sa = g[fast_col].values, g[slow_col].values
            for i in range(max(1, len(g) - lookback), len(g)):
                if np.isnan(fa[i]) or np.isnan(sa[i]) or np.isnan(fa[i-1]) or np.isnan(sa[i-1]):
                    continue
                up = fa[i-1] <= sa[i-1] and fa[i] > sa[i]
                dn = fa[i-1] >= sa[i-1] and fa[i] < sa[i]
                if up or dn:
                    out.append({"u": u, "label": ULBL.get(u, u), "kind": kind,
                                "dir": "up" if up else "dn",
                                "when": pd.Timestamp(dates[i]).strftime("%d/%m"),
                                "a": round(float(fa[i]), 0), "b": round(float(sa[i]), 0),
                                "ago": len(g) - 1 - i})
    out.sort(key=lambda x: x["ago"])
    return out


def signal_panel(df, sizes, opps=None):
    """Server-side action panel above the tabs: hero line, firing signals with
    forward-return base rates since 2019, sector rotation strip, posture and terse
    observations. Rendered as static HTML so it never depends on the client JS."""
    a = df[df.universe == "ALL"].sort_values("date").reset_index(drop=True)
    if len(a) < 130 or "nifty_close" not in a:
        return "", []
    last = a.iloc[-1]
    nif = a["nifty_close"].values

    def fwd(i, h):
        j = i + h
        return (nif[j] / nif[i] - 1) * 100 if j < len(nif) and nif[i] > 0 else np.nan

    def brate(mask):
        idx = np.where(np.asarray(mask))[0]
        keep, lk = [], -99
        for i in idx:
            if i - lk >= 5:
                keep.append(i); lk = i
        rr = [fwd(i, 60) for i in keep]; rr = [x for x in rr if not np.isnan(x)]
        med = np.median(rr) if rr else np.nan
        hit = 100 * np.mean([x > 0 for x in rr]) if rr else np.nan
        return len(keep), med, hit

    uc = a["universe_count"]
    washout = (a["pct_above_50dma"] < 12).values
    thrust = ((a["net_4pct"] >= 0.10 * uc) & (a["ratio_5d"] >= 3)).values
    wt = np.array([bool(thrust[i] and washout[max(0, i - 10):i + 1].any()) for i in range(len(a))])
    bear = a["div_bearish"].astype(bool).values if "div_bearish" in a else np.zeros(len(a), bool)
    bull = a["div_bullish"].astype(bool).values if "div_bullish" in a else np.zeros(len(a), bool)
    defs = [("Washout &lt;12%", washout, "buy trigger, strongest bottom tell"),
            ("Washout+Thrust", wt, "highest-payoff bottom signature"),
            ("Thrust", thrust, "momentum re-entry"),
            ("Bear divergence", bear, "weak, trim only"),
            ("Bull divergence", bull, "weak")]
    firing_now = []
    srows = ""
    signals_out = []
    for label, mask, read in defs:
        on = bool(mask[-1])
        if on:
            firing_now.append(label.replace("&lt;", "<"))
        n, med, hit = brate(mask)
        br = "n/a" if n == 0 or np.isnan(med) else f"n={n} &middot; {med:+.0f}% &middot; {hit:.0f}%"
        st = '<span class="on">FIRING</span>' if on else '<span class="off">-</span>'
        srows += f'<tr><td>{label}</td><td>{st}</td><td class="br">{br}</td></tr>'
        signals_out.append({"name": label.replace("&lt;", "<"),
                            "n": int(n),
                            "med": None if (n == 0 or np.isnan(med)) else round(float(med)),
                            "hit": None if (n == 0 or np.isnan(hit)) else round(float(hit)),
                            "firing": on})

    reg = regime(last)
    a50 = last.get("pct_above_50dma", np.nan)
    n50 = df[(df.universe == "NIFTY50") & (df.date == last.date)]["pct_above_50dma"]
    n50 = n50.iloc[0] if len(n50) else np.nan
    sc = df[(df.universe == "SMALLCAP250") & (df.date == last.date)]["pct_above_50dma"]
    sc = sc.iloc[0] if len(sc) else np.nan

    # posture
    if wt[-1] or (thrust[-1] and washout[max(0, len(a) - 11):].any()):
        posture = "Risk-on. Washout+thrust base rate strongly favors longs. Add on strength."
    elif washout[-1]:
        posture = "Capitulation zone. Accumulate in tranches, do not chase. Base rate +10% median at 60d."
    elif reg in ("Defensive", "Stand aside"):
        posture = "Stand aside / defensive. No leadership. Wait for washout+thrust, or breadth reclaim above 45%."
    elif reg == "Normal":
        posture = "Neutral. Trade selectively with the leaders, keep stops tight."
    else:
        posture = "Trend intact. Stay long leaders while breadth holds above 58%."

    # sector strip: rank by %>50DMA with 5-day slope
    secs = [u for u in df["universe"].unique() if str(u).startswith("SEC_")]
    chips = []
    for u in secs:
        gg = df[df.universe == u].sort_values("date")
        if len(gg) < 6:
            continue
        cur = gg.iloc[-1].get("pct_above_50dma", np.nan)
        slp = cur - gg.iloc[-6].get("pct_above_50dma", np.nan)
        if pd.isna(cur):
            continue
        chips.append((ULBL.get(u, u.replace("SEC_", "")), cur, slp))
    chips.sort(key=lambda x: -x[1])
    strip = ""
    for name, cur, slp in chips:
        cls = "hi" if cur >= 50 else "mid" if cur >= 30 else "lo"
        ar = "&#9650;" if slp > 1 else "&#9660;" if slp < -1 else "&middot;"
        strip += f'<span class="chip {cls}">{name} <b>{cur:.0f}</b><i>{ar}{abs(slp):.0f}</i></span>'

    fire = ", ".join(firing_now) if firing_now else "nothing firing"
    gap = "large-caps weakest" if (not pd.isna(n50) and not pd.isna(a50) and a50 - n50 > 8) else \
          "small-caps weakest" if (not pd.isna(sc) and not pd.isna(a50) and a50 - sc > 8) else "broadly even"
    hero = (f'REGIME <b>{reg}</b> &middot; ALL {a50:.0f}% &gt;50DMA &middot; '
            f'<span class="fire">{fire}</span> &middot; {gap} (Nifty50 {n50:.0f}%)')

    _n50 = "n/a" if pd.isna(n50) else f"{n50:.0f}"
    _sc = "n/a" if pd.isna(sc) else f"{sc:.0f}"
    obs = [("Regime", f"{reg} &middot; ALL {a50:.0f}% &gt;50DMA"),
           ("Cap spread", f"Nifty50 {_n50} vs Small {_sc} ({gap})"),
           ("Sector lead / lag", (f"{chips[0][0]} {chips[0][1]:.0f} &middot; {chips[-1][0]} {chips[-1][1]:.0f}" if chips else "n/a")),
           ("Signals", fire)]
    obshtml = "".join(f'<div class="sot"><span class="sok">{k}</span><span class="sov">{v}</span></div>' for k, v in obs)

    # Instrument-first action list (Bob trades Nifty F&O, Bank Nifty F&O, stock F&O), probability-honest
    op = opps or {}
    idxmap = {i.get("label"): i for i in op.get("index", [])}

    def _stance(i):
        if not i:
            return "no index data"
        t, vs = i.get("trend"), i.get("vol_state")
        s = ("buy dips, bull structures" if t == "up"
             else "sell rallies, bear structures" if t == "down"
             else "range, favour premium-selling")
        if vs == "coiled":
            s += "; coiled, watch for a range expansion (long straddle or strangle)"
        elif vs == "expanding":
            s += "; vol elevated, defined-risk only"
        return s

    if washout[-1]:
        nflip = " Washout firing now: high-odds long, base rate +10% at 60d, 90% hit."
    elif wt[-1]:
        nflip = " Washout+thrust firing: strongest long signal, +13% at 60d."
    else:
        nflip = f" No breadth extreme (ALL {a50:.0f}% above 50 DMA); flip long only if it washes under 12 (base rate then +10% at 60d, 90% hit)."
    hs = [r["s"] for r in op.get("shorts", []) if r.get("tag") == "High"][:5]
    hl = [r["s"] for r in op.get("longs", []) if r.get("tag") == "High"][:5]
    hf = [r["s"] for r in op.get("fades", [])][:3]
    stock_line = ("SHORT " + ", ".join(hs)) if hs else "no high-conviction shorts"
    stock_line += " &nbsp;|&nbsp; " + (("LONG " + ", ".join(hl)) if hl else "no high-conviction longs")
    if hf:
        stock_line += " &nbsp;|&nbsp; FADE " + ", ".join(hf)
    nit = ""
    if idxmap.get("Nifty IT"):
        nit = f'<div class="actrow"><span class="ain">NIFTY IT</span><span>{_stance(idxmap.get("Nifty IT"))}. No index F&amp;O; trade via IT stock F&amp;O (INFY, TCS, HCLTECH).</span></div>'
    action = (
        '<div class="actwrap"><div class="acthd">Action today &middot; F&amp;O first</div>'
        f'<div class="actrow"><span class="ain">NIFTY F&amp;O</span><span>{_stance(idxmap.get("Nifty 50"))}.{nflip}</span></div>'
        f'<div class="actrow"><span class="ain">BANK NIFTY F&amp;O</span><span>{_stance(idxmap.get("Bank Nifty"))}</span></div>'
        + nit +
        f'<div class="actrow"><span class="ain">STOCK F&amp;O</span><span>{stock_line} <a class="jl" onclick="jump(&#39;opps&#39;)">Opportunities &rarr;</a></span></div>'
        '<div class="actrow"><span class="ain">REST</span><span>Cash equities follow the same lean; commodities on MCX are parked.</span></div>'
        '</div>')

    # day-over-day breadth delta + bottom-line synthesis (mirrors the chat read, in the dashboard)
    prev = a.iloc[-2]["pct_above_50dma"] if len(a) >= 2 else np.nan
    delta = ""
    if not pd.isna(prev):
        dv = a50 - prev
        delta = f", {'up' if dv > 0.5 else 'down' if dv < -0.5 else 'flat'} from {prev:.0f}% prior"
    hl2 = [r["s"] for r in op.get("longs", []) if r.get("tag") == "High"][:4]
    hs2 = [r["s"] for r in op.get("shorts", []) if r.get("tag") == "High"][:4]
    if firing_now:
        bl = f"Edge: {firing_now[0]} firing (ALL {a50:.0f}%{delta}). Act on the base rate above, size to conviction."
    elif reg in ("Defensive", "Stand aside"):
        watch = []
        if hs2:
            watch.append("shorts " + ", ".join(hs2))
        if hl2:
            watch.append("longs " + ", ".join(hl2))
        wtxt = "; ".join(watch) if watch else "no high-conviction names today"
        bl = (f"No edge signal, {reg.lower()} tape (ALL {a50:.0f}%{delta}). {wtxt} are a ranked "
              f"watchlist to confirm on your chart and option chain, not an entry. Real edge only when a "
              f"base-rate signal fires (washout, thrust), and none is.")
    elif reg == "Normal":
        bl = f"Neutral tape (ALL {a50:.0f}%{delta}). Trade selectively with the leaders, keep stops tight."
    else:
        bl = f"Trend intact (ALL {a50:.0f}%{delta}). Stay with the leaders while breadth holds above 58%."

    return (action + f'<div class="hero">{hero}</div>'
            f'<div class="sigwrap"><div class="sigcol">'
            f'<div class="sighdr">Signals &middot; base rate = events / +60d median Nifty / hit</div>'
            f'<table class="sigtbl"><tr><th>Signal</th><th>Now</th><th>Base rate (2019+)</th></tr>{srows}</table></div>'
            f'<div class="sigcol"><div class="sighdr">Sector rotation &middot; %&gt;50DMA (5d slope)</div>'
            f'<div class="secstrip">{strip}</div></div></div>'
            f'<div class="posture"><b>POSTURE</b> {posture} <a class="jl" onclick="jump(&#39;guide&#39;)">what do these mean? Guide &rarr;</a></div>'
            f'<div class="sigobs">{obshtml}</div>' + f'<div class="botline"><b>Bottom line</b> {bl}</div>'), signals_out


def load_brief(data_dir, latest_iso):
    """Mechanical brief: data/summary.json if current, else computed in-process."""
    p = os.path.join(data_dir, "summary.json")
    b = None
    try:
        if os.path.exists(p):
            b = json.load(open(p))
            if b.get("asof") != latest_iso:
                b = None
    except Exception:
        b = None
    if b is None:
        try:
            import summary as _summary
            b = _summary.build_summary(data_dir)
        except Exception as e:
            print("brief skipped:", e)
            return {}
    for grp in ("core", "more", "sectors"):
        for r in b.get(grp, []):
            n = r.get("n") or 0
            r["s50"] = shade(r["u"], "pct_above_50dma", r.get("a50"), n)
            r["s150"] = shade(r["u"], "pct_above_150dma", r.get("a150"), n)
            r["s200"] = shade(r["u"], "pct_above_200dma", r.get("a200"), n)
    return b


def load_note(path):
    """Claude analyst note: JSON {"asof": "YYYY-MM-DD", "points": ["..."]}."""
    if not path or not os.path.exists(path):
        return {}
    try:
        n = json.load(open(path))
        pts = [str(x) for x in (n.get("points") or []) if str(x).strip()]
        return {"asof": n.get("asof"), "points": pts} if pts else {}
    except Exception as e:
        print("note skipped:", e)
        return {}


def load_opps_hist(data_dir, keep):
    out = {}
    for f in sorted(glob.glob(os.path.join(data_dir, "opportunities", "*.json")))[-keep:]:
        try:
            out[os.path.basename(f)[:-5]] = json.load(open(f))
        except Exception:
            pass
    return out


def build(csv, out, rows, repo, note=None, inline_days=10):
    df = pd.read_csv(csv)
    df["date"] = pd.to_datetime(df["date"])
    if "pct_20dma_gt_40dma" in df.columns and "pct_20dma_gt_50dma" not in df.columns:
        df["pct_20dma_gt_50dma"] = df["pct_20dma_gt_40dma"]
    lists = load_lists(os.path.dirname(os.path.abspath(csv)), keep=inline_days)
    stocks_path = os.path.join(os.path.dirname(os.path.abspath(csv)), "stocks.json")
    stocks = json.load(open(stocks_path)) if os.path.exists(stocks_path) else {}
    opps_path = os.path.join(os.path.dirname(os.path.abspath(csv)), "opportunities.json")
    opps = json.load(open(opps_path)) if os.path.exists(opps_path) else {}
    fnoset = {}
    fpath = os.path.join(os.path.dirname(os.path.abspath(csv)), "fno_universe.parquet")
    if os.path.exists(fpath):
        try:
            fdf = pd.read_parquet(fpath)
            fdf["date"] = pd.to_datetime(fdf["date"])
            latest = fdf[fdf["date"] == fdf["date"].max()]
            fnoset = {s: 1 for s in latest["symbol"].astype(str)}
        except Exception:
            pass
    import json as _json
    cpath = os.path.join(os.path.dirname(os.path.abspath(csv)), "constituents.json")
    fnogrp = {}
    if os.path.exists(cpath):
        try:
            _con = _json.load(open(cpath))
            for _u, _members in _con.items():
                if isinstance(_members, list):
                    _hit = [m for m in _members if m in fnoset]
                    if _hit:
                        fnogrp[_u] = _hit
        except Exception:
            pass
    fw = {}
    fwpath = os.path.join(os.path.dirname(os.path.abspath(csv)), "frameworks.json")
    if os.path.exists(fwpath):
        try:
            fw = json.load(open(fwpath))
        except Exception:
            pass
    trader = {}
    tpath = os.path.join(os.path.dirname(os.path.abspath(csv)), "trader.json")
    if os.path.exists(tpath):
        try:
            trader = json.load(open(tpath))
        except Exception:
            pass
    changes = {}
    chpath = os.path.join(os.path.dirname(os.path.abspath(csv)), "changes.json")
    if os.path.exists(chpath):
        try:
            changes = json.load(open(chpath))
        except Exception:
            pass

    present = set(df["universe"].unique())
    sizes = [u for u in SIZE_UNIVERSES if u in present]
    sects = [u for u in SECTORS if u in present]

    payload, summary, series = {}, {}, {}
    for u in sizes + sects:
        g = df[df.universe == u].sort_values("date").reset_index(drop=True)
        lim = rows if u in sizes else min(rows or 60, 60)
        gg = g.iloc[-lim:] if lim else g
        recs = []
        for _, r in gg.iterrows():
            n = int(r["universe_count"])
            vs, cs_ = [], []
            for k, _, _ in COLS:
                val = r.get(k, np.nan)
                if pd.isna(val):
                    vs.append(None); cs_.append(None); continue
                if k in PCT_FMT or k.startswith("nifty") or k in ("hl_ratio", "ratio_5d", "ratio_10d"):
                    val = round(float(val), 3 if k == "hl_ratio" else 2)
                else:
                    val = int(val)
                vs.append(val); cs_.append(shade(u, k, val, n))
            rec = [r["date"].strftime("%d/%m/%y"), r["date"].strftime("%a"), n,
                   [x for x, k in [("BEAR DIV", "div_bearish"), ("BULL DIV", "div_bullish"),
                                   ("THRUST", "thrust")] if bool(r.get(k, False))],
                   vs, cs_, r["date"].strftime("%Y-%m-%d")]
            recs.append(rec)
        recs.reverse()
        last = gg.iloc[-1]
        payload[u] = {"rows": recs, "regime": regime(last), "label": ULBL.get(u, u),
                      "asof": last["date"].strftime("%d %b %Y"), "sessions": int(len(gg)),
                      "obs": observations(gg, u)}
        # chart series: FULL history (2019-present) so the JS can window it to any period
        sub = g
        def col(c): return [None if pd.isna(v) else round(float(v), 1) for v in sub[c]] if c in sub else []
        series[u] = {"d": [x.strftime("%d/%m/%y") for x in sub["date"]],
                     "a10": col("pct_above_10dma"), "a20": col("pct_above_20dma"),
                     "t2108": col("t2108"), "a50": col("pct_above_50dma"),
                     "a150": col("pct_above_150dma"), "a200": col("pct_above_200dma"), "g50": col("pct_50dma_gt_200dma"),
                     "nifty": [None if pd.isna(v) else round(float(v), 0) for v in sub["nifty_close"]],
                     "net4": [None if pd.isna(v) else int(v) for v in sub["net_4pct"]],
                     "zweig": [i for i, (_, r) in enumerate(sub.iterrows()) if bool(r.get("zweig", False))],
                     "thr": [i for i, (_, r) in enumerate(sub.iterrows()) if bool(r.get("thrust", False))]}
        _rc = {"Aggressive": "A", "Normal": "N", "Defensive": "D", "Stand aside": "S", "Recovery watch": "R"}
        series[u]["reg"] = "".join(_rc.get(regime(r), "x") for _, r in sub.iterrows())
        if u in sizes:
            summary[u] = {"asof": last["date"].strftime("%Y-%m-%d"), "n": int(last["universe_count"]),
                          "regime": regime(last), "a50": last.get("pct_above_50dma"),
                          "a200": last.get("pct_above_200dma"), "r5": last.get("ratio_5d"),
                          "flags": recs[0][3]}

    runs = regime_runs(df[df.universe == (sizes[0] if sizes else next(iter(present)))].sort_values("date"))
    actions = build_actionables(df, sizes)
    crossovers = sector_crossovers(df, sects)
    seg_crossovers = sector_crossovers(df, [u for u in sizes if u not in ("ALL",)])

    sigpanel, signals_list = signal_panel(df, sizes, opps)
    _dd = os.path.dirname(os.path.abspath(csv))
    brief = load_brief(_dd, df["date"].max().strftime("%Y-%m-%d"))
    notej = load_note(note)
    oppshist = load_opps_hist(_dd, inline_days)
    idxser = {}
    _ip = os.path.join(_dd, "index_series.json")
    if os.path.exists(_ip):
        try:
            with open(_ip) as _f:
                idxser = json.load(_f)
        except Exception:
            idxser = {}
    html = (TEMPLATE
            .replace("__BRIEF__", json.dumps(brief, separators=(",", ":")))
            .replace("__NOTE__", json.dumps(notej, separators=(",", ":")))
            .replace("__OPPSHIST__", json.dumps(oppshist, separators=(",", ":")))
            .replace("__INLINEDAYS__", str(int(inline_days)))
            .replace("__SIGNALPANEL__", sigpanel)
            .replace("__SIGNALS__", json.dumps(signals_list, separators=(",", ":")))
            .replace("__DATA__", json.dumps(payload, separators=(",", ":")))
            .replace("__SERIES__", json.dumps(series, separators=(",", ":")))
            .replace("__IDX__", json.dumps(idxser, separators=(",", ":")))
            .replace("__RUNS__", json.dumps(runs, separators=(",", ":")))
            .replace("__GROUPS__", json.dumps([[gl, [[k, l, lk] for k, l, lk in cs]] for gl, cs in GROUPS]))
            .replace("__NARROW__", json.dumps(sorted(NARROW)))
            .replace("__KEYS__", json.dumps([k for k, _, _ in COLS]))
            .replace("__LISTS__", json.dumps(lists, separators=(",", ":")))
            .replace("__SIZES__", json.dumps(sizes))
            .replace("__SECTS__", json.dumps(sects))
            .replace("__ULBL__", json.dumps(ULBL))
            .replace("__ACTIONS__", json.dumps(actions, separators=(",", ":")))
            .replace("__CROSS__", json.dumps(crossovers, separators=(",", ":")))
            .replace("__SEGCROSS__", json.dumps(seg_crossovers, separators=(",", ":")))
            .replace("__STOCKS__", json.dumps(stocks, separators=(",", ":")))
            .replace("__OPPS__", json.dumps(opps, separators=(",", ":")))
            .replace("__FNOSET__", json.dumps(fnoset, separators=(",", ":")))
            .replace("__FNOGRP__", json.dumps(fnogrp, separators=(",", ":")))
            .replace("__FW__", json.dumps(fw, separators=(",", ":")))
            .replace("__TRADER__", json.dumps(trader, separators=(",", ":")))
            .replace("__CHANGES__", json.dumps(changes, separators=(",", ":")))
            .replace("__REGSIZE__", json.dumps(REGIME_SIZE))
            .replace("__REPO__", repo or ""))
    with open(out, "w") as f:
        f.write(html)

    v = os.path.join(os.path.dirname(csv), "validation.txt")
    print(f"dashboard -> {out}  ({os.path.getsize(out)//1024} KB, {len(sizes)} size + {len(sects)} sector views)")
    for u, s in summary.items():
        print(f"[{u}] {s['asof']} n={s['n']} | >50DMA {s['a50']}% >200DMA {s['a200']}% "
              f"| R5 {s['r5']} | {s['regime']}" + (f" | {', '.join(s['flags'])}" if s["flags"] else ""))
    if brief:
        print(f"brief: {brief.get('asof')} | {brief.get('headline')}" + (f" | note {notej.get('asof')} ({len(notej.get('points', []))} pts)" if notej else " | no note"))
    print("validation:", open(v).read().strip().replace("\n", " / ") if os.path.exists(v) else "not found")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="color-scheme" content="dark"><title>Market Breadth</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
:root{box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px);background:#11161a;--bg:#11161a;--pnl:#171d23;--pnl2:#1d252c;--ink:#dfe6ea;--dim:#7d8d99;--rule:#2b353e;--acc:#4fa87a;--good:#3f9a63;--warn:#caa24f;--bad:#c2503c;--sans:"IBM Plex Sans",ui-sans-serif,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:"IBM Plex Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
*{box-sizing:border-box}
html{scroll-padding-top:env(safe-area-inset-top,0px)}
body{margin:0;background:var(--bg);color:var(--ink);font:15.5px/1.5 var(--sans);
 -webkit-font-smoothing:antialiased}
.wrap{max-width:1780px;margin:0 auto;padding:10px 14px 44px}
.top{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:baseline;justify-content:space-between;
 border-bottom:1px solid var(--rule);padding-bottom:7px}
h1{font-size:17px;margin:0;display:inline;letter-spacing:.01em;font-weight:650}
.as{color:var(--dim);font-size:12.5px;letter-spacing:.07em;text-transform:uppercase;margin-left:9px}
.tabs{display:flex;gap:4px;flex-wrap:wrap;margin:8px 0 12px;padding:5px;background:var(--pnl);
 border:1px solid var(--rule);border-radius:9px}
.tb{flex:1;text-align:center;white-space:nowrap;padding:8px 6px;border:1px solid transparent;background:transparent;cursor:pointer;font-size:13px;
 font-weight:600;border-radius:6px;color:var(--dim);white-space:nowrap;transition:background .12s,color .12s}
.tb:hover:not([aria-selected=true]){color:var(--ink);background:var(--pnl2)}
.tb[aria-selected=true]{background:var(--acc);color:#07140d;border-color:var(--acc);font-weight:700;
 box-shadow:0 1px 5px rgba(79,168,122,.4)}
.moredd{flex:0 0 auto;position:relative}
#moreBtn{color:var(--ink);padding-inline:16px}
.ctl{display:flex;gap:3px;align-items:center;flex-wrap:wrap}
.us{padding:3px 9px;border:1px solid var(--rule);background:var(--pnl);cursor:pointer;font-size:13px;
 font-weight:600;border-radius:3px;color:var(--dim);white-space:nowrap}
.us[aria-selected=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
select{border:1px solid var(--rule);background:var(--pnl);color:var(--ink);padding:3px 6px;border-radius:3px;font:inherit;font-size:13px}
.pane{display:none}.pane.on{display:block}
/* pills */
.pills{display:flex;flex-wrap:wrap;border:1px solid var(--rule);background:var(--pnl);border-radius:3px;margin-bottom:8px}
.pill{padding:5px 13px;border-right:1px solid var(--rule);min-width:86px}
.pill:last-child{border-right:0}
.pill .k{font-size:9px;letter-spacing:.11em;text-transform:uppercase;color:var(--dim)}
.pill .v{font:17px/1.25 var(--mono);font-variant-numeric:tabular-nums;margin-top:2px}
.pill.reg{min-width:184px}.pill.reg .v{font-family:inherit;font-size:14.5px;font-weight:700}
/* bars */
.bars{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:9px 18px;
 border:1px solid var(--rule);background:var(--pnl);border-radius:3px;padding:9px 13px;margin-bottom:8px}
.bg{}
.bl{font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin-bottom:3px}
.bt{height:17px;background:#0d1216;border-radius:2px;position:relative;overflow:hidden}
.bf{height:100%;border-radius:2px}
.bv{position:absolute;right:6px;top:0;font:12.5px/17px var(--mono);color:var(--ink);text-shadow:0 0 4px #000}
/* obs */
.obs{border:1px solid var(--rule);background:var(--pnl);border-radius:3px;padding:7px 13px;margin-bottom:8px;
 font-size:13px;line-height:1.7;color:var(--ink)}
.obs b{color:var(--dim);font-size:10px;letter-spacing:.11em;text-transform:uppercase;display:block;margin-bottom:2px;font-weight:600}
.obs span{display:inline-block;margin-right:16px;color:#c3ced6}
.obs span::before{content:"";display:inline-block;width:4px;height:4px;border-radius:50%;background:var(--acc);
 margin-right:6px;vertical-align:2px}
/* table */
.tw{overflow:auto;max-height:72vh;border:1px solid var(--rule);border-radius:3px;background:var(--pnl)}
table{border-collapse:separate;border-spacing:0;width:100%;
 font:10.5px var(--mono);font-variant-numeric:tabular-nums}
thead th{position:sticky;background:#0d1216;color:var(--ink);z-index:2}
tr.grp th{top:0;font-size:9px;letter-spacing:.14em;text-transform:uppercase;font-weight:600;
 padding:3px 4px;color:var(--dim);border-bottom:1px solid var(--rule)}
tr.col th{top:19px;font-size:12px;font-weight:600;padding:3px 4px;text-align:right;white-space:nowrap;color:#9fb0bc}
th.gs,td.gs{border-left:2px solid var(--rule)}
td{padding:2px 3px;text-align:right;white-space:nowrap;border-bottom:1px solid #202931;color:#c3ced6;font-weight:400}
td.nb{color:var(--ink);font-weight:400}
.tvb{font-size:13px;padding:4px 11px;border:1px solid #2c6b45;background:#132a1e;color:#6fd39a;border-radius:3px;cursor:pointer;font-weight:600;margin:0 4px 6px 0}
.tvb:hover{background:#183a26}
td.nar,th.nar{max-width:none}
td.d,th.d{text-align:left;position:sticky;left:0;background:var(--pnl);z-index:1;color:var(--ink);
 border-right:2px solid var(--rule);font-weight:600;padding-left:7px}
th.d{background:#0d1216;z-index:4}
td.fg{text-align:left;padding:1px 3px;background:var(--pnl)}
tr:hover td{filter:brightness(1.18)}
.fl{display:inline-block;font-size:8.5px;padding:1px 3px;border-radius:2px;margin-right:2px;
 letter-spacing:.04em;font-family:ui-sans-serif,sans-serif;font-weight:700}
.fl.BEAR{background:#c2503c;color:#fff}.fl.BULL{background:#3f9a63;color:#fff}
.fl.THRUST{background:#d8b34a;color:#241d05}
td.lk{cursor:pointer}td.lk:hover{outline:1.5px solid var(--ink);outline-offset:-1.5px}
/* charts */
.card{border:1px solid var(--rule);background:var(--pnl);border-radius:3px;padding:11px 13px;margin-bottom:9px}
.card h3{margin:0 0 8px;font-size:14px;font-weight:650;color:var(--ink);letter-spacing:.02em}
.card .cap{font-size:13px;color:var(--dim);margin-top:6px;line-height:1.5}
svg{display:block;width:100%}
/* compare / sector rows */
.cr{display:flex;align-items:center;gap:9px;margin-bottom:3px}
.cn{width:96px;font-size:12.5px;font-weight:600;text-align:right;flex-shrink:0;color:#b7c3cc}
.ct{flex:1;height:16px;background:#0d1216;border-radius:2px;position:relative;overflow:hidden;max-width:460px}
.cf{height:100%;border-radius:2px}
.cv{font:11px var(--mono);width:46px;text-align:right;flex-shrink:0;color:var(--ink)}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(330px,1fr));gap:9px}
.gridh{display:grid;grid-template-columns:repeat(auto-fit,minmax(540px,1fr));gap:9px}
.cr2{display:grid;grid-template-columns:96px minmax(60px,150px) 38px minmax(0,1fr) 44px;gap:8px;align-items:center;margin-bottom:3px}
.cr2 .cn{width:auto}.cr2 .ct{max-width:none}
.hs{display:flex;height:16px;gap:0;border-radius:2px;overflow:hidden;cursor:crosshair}
.hs i{flex:1;min-width:0}
.hs i.hi,.hm .hc.hi{box-shadow:inset 0 0 0 1.5px #f4f7f9}
.hd{font:11px var(--mono);text-align:right}
.hhead{display:grid;grid-template-columns:96px minmax(60px,150px) 38px minmax(0,1fr) 44px;gap:8px;font-size:11px;color:var(--dim);margin-bottom:4px}
.ftip{position:fixed;pointer-events:none;z-index:60;background:#0b0f12;border:1px solid #3a4650;border-radius:5px;padding:6px 9px;font:12px/1.45 var(--sans);color:var(--ink);opacity:0;max-width:300px;box-shadow:0 4px 14px rgba(0,0,0,.5)}
.lbwrap{display:grid;grid-template-columns:1.15fr .85fr;gap:10px;margin-bottom:8px}
@media(max-width:900px){.lbwrap{grid-template-columns:1fr}}
.lbcard{border:1px solid var(--rule);background:var(--pnl);border-radius:4px;padding:9px 12px}
.lbcard h4{margin:0 0 7px;font-size:12.5px;font-weight:700;color:var(--ink);letter-spacing:.02em}
.lbcard h4 .sub{font-weight:400;color:var(--dim);font-size:11px;margin-left:6px}
.lbsel{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 8px}
.lbrow{display:grid;grid-template-columns:70px 1fr 42px 46px 54px;align-items:center;gap:7px;padding:2px 3px;border-radius:3px;cursor:pointer}
.lbrow:hover{background:var(--pnl2)}
.lbl{font-size:11.5px;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lbar{height:13px;background:#0d1216;border-radius:2px;overflow:hidden}
.lbf{height:100%;border-radius:2px}
.lbv{font-family:var(--mono);font-size:11.5px;text-align:right;color:var(--ink)}
.lbd{font-family:var(--mono);font-size:11px;text-align:right}
.lbd.up{color:#5cc287}.lbd.dn{color:#e07a63}.lbd.fl{color:var(--dim)}
.lbspk{width:54px;height:15px;display:block}
.lbquad text{font-family:var(--sans)}
.lbnote{font-size:10.5px;color:var(--dim);margin-top:6px}
.ftip .fd{font-weight:700;margin-bottom:3px;color:#fff}
.ftip .fr{display:flex;justify-content:space-between;gap:12px}.ftip .fr i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.mrg{display:grid;grid-template-columns:1fr 1fr;gap:6px 18px}@media(max-width:760px){.mrg{grid-template-columns:1fr}}
.mrg h5{margin:0;font-size:11.5px;letter-spacing:.06em;text-transform:uppercase;color:var(--acc)}
/* regime timeline */
.rt{display:flex;height:26px;border-radius:2px;overflow:hidden;border:1px solid var(--rule)}
.rt div{position:relative}
.rl{display:flex;gap:13px;flex-wrap:wrap;margin-top:8px;font-size:13px;color:var(--dim)}
.rl i{display:inline-block;width:11px;height:11px;border-radius:2px;margin-right:4px;vertical-align:-1px}
table.runs{width:100%;font:11px var(--mono);margin-top:11px;display:block;overflow-x:auto;max-width:100%}
table.runs td{color:var(--ink);font-weight:400;padding:3px 6px;text-align:left;border-bottom:1px solid #202931}
table.runs td.n{text-align:right;color:var(--dim)}
.tw td.n{text-align:right;color:var(--ink)}
.tw td.nb{color:var(--ink)}
/* scanner */
.sc{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:5px;margin-top:9px}
.si{background:#0d1216;border:1px solid var(--rule);border-radius:2px;padding:5px 8px;font:11px var(--mono)}
.si b{display:block;color:var(--acc);font-size:13px}
.si span{color:var(--dim);font-size:12px}
/* guide */
.gd{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:9px;align-items:start}
div.gs{border:1px solid var(--rule);background:var(--pnl);border-radius:3px;padding:11px 13px}
.gs table.two{width:100%}
.gs h4{margin:0 0 7px;font-size:12.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--acc);font-weight:650}
.gs dl{margin:0;font-size:13px;line-height:1.6}
.gs dt{font-weight:700;color:var(--ink);margin-top:7px}
.gs dt:first-child{margin-top:0}
.gs dd{margin:1px 0 0;color:#aab8c2}
.gs table{width:100%;font-size:12.5px;font-family:inherit;margin-top:4px;table-layout:fixed}
.gs table td{color:#aab8c2;font-weight:400;padding:3px 6px;border-bottom:1px solid #202931;text-align:left;
 vertical-align:top;word-break:break-word;overflow-wrap:anywhere;white-space:normal}
.gs table td:first-child{color:var(--ink);width:34%}
.gs table.two td:last-child{text-align:right;font-family:var(--mono);color:var(--ink);width:40%;white-space:normal}
.gs table td{white-space:normal}
.note{border-left:2px solid var(--acc);padding:7px 11px;background:#141c19;font-size:13px;line-height:1.6;
 color:#c3ced6;margin:9px 0}
/* overlay */
#ov{position:fixed;inset:0;background:rgba(4,8,10,.72);display:none;align-items:center;justify-content:center;z-index:9}
#ov.on{display:flex}
#bx{background:var(--pnl);border:1px solid var(--rule);border-radius:4px;max-width:760px;max-height:78vh;overflow:auto;padding:15px 18px}
#bx h3{margin:0 0 2px;font-size:15px}#bx .sub{color:var(--dim);font-size:13px;margin-bottom:9px}
#bx .sy{font:11px var(--mono);columns:4;column-gap:17px;line-height:1.75;color:#c3ced6}
#bx button{margin-top:11px;border:1px solid var(--rule);background:var(--pnl2);color:var(--ink);
 padding:4px 12px;cursor:pointer;font:inherit;font-size:13px;border-radius:3px}
.lg{display:flex;gap:10px;align-items:center;margin-top:8px;color:var(--dim);font-size:12.5px;flex-wrap:wrap}
canvas.gr{width:150px;height:10px;border-radius:2px}
.tip{position:absolute;pointer-events:none;background:#0b0f12;border:1px solid var(--rule);border-radius:3px;
 padding:5px 8px;font:10.5px var(--mono);color:var(--ink);opacity:0;transition:opacity .08s;
 white-space:nowrap;z-index:5;box-shadow:0 4px 12px rgba(0,0,0,.5)}
.tip .tk{color:var(--dim)}.tip .tv{color:var(--ink);font-weight:600}
.chartbox{cursor:crosshair}
.xstrip{display:flex;gap:6px;flex-wrap:wrap;padding:7px 11px;border:1px solid var(--rule);background:var(--pnl);
 border-radius:3px;margin-bottom:8px;align-items:center}
.xchip{font-size:13px;padding:2px 8px;border-radius:10px;font-weight:600;letter-spacing:.02em}
.xchip.up{background:#183a26;color:#6fd39a;border:1px solid #2c6b45}
.xchip.dn{background:#3a1c17;color:#e0916f;border:1px solid #6b3226}
.xmk{margin-left:5px;font-size:10.5px;vertical-align:1px}
.xmk.up{color:#5cc287}.xmk.dn{color:#e07a63}
.rtx{position:relative;height:14px;margin-top:2px;font:9px var(--mono);color:var(--dim)}
.rtx span{position:absolute;top:0;white-space:nowrap}
.jl{color:var(--acc);cursor:pointer;font-size:12.5px;text-decoration:underline;text-underline-offset:2px}
.jl:hover{color:#6fd39a}
.seg{display:inline-flex;align-items:center;gap:3px;border:1px solid var(--rule);border-radius:4px;padding:3px 5px;background:var(--pnl)}
.sl{font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:var(--dim);margin-right:3px}
.sb{font-size:13px;padding:3px 9px;border:0;background:transparent;color:var(--dim);cursor:pointer;border-radius:3px;font-weight:600}
.sb.on{background:var(--acc);color:#08110c}.sb:hover:not(.on){color:var(--ink)}
.fno{color:#6f9fd8;font-size:12.5px;margin-left:4px;vertical-align:1px}
.chgstrip{display:flex;gap:6px;flex-wrap:wrap;align-items:center;padding:7px 11px;border:1px solid var(--rule);
 background:var(--pnl);border-radius:3px;margin-bottom:8px}
.chgstrip.quiet{color:var(--dim)}
.cl{font-size:10px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim);margin-right:4px}
.chip2{font-size:13px;padding:2px 9px;border-radius:3px;border:1px solid var(--rule);background:#0d1216;color:#c3ced6}
.chip2 b{font-size:10px;letter-spacing:.05em;margin-right:4px}
.insights{border:1px solid var(--rule);background:var(--pnl);border-radius:3px;padding:8px 12px;margin-bottom:9px}
.ins{font-size:14px;line-height:1.6;color:#c3ced6}
.ins.cross{margin-top:4px;padding-top:5px;border-top:1px solid var(--rule);color:var(--ink)}
.mread{background:#141c22;border:1px solid var(--rule);border-left:3px solid var(--acc);border-radius:3px;
 padding:9px 13px;margin-bottom:9px;font-size:14px;line-height:1.55}
.mread .mr-line{color:#c3ced6;margin-bottom:4px}
.mread .mr-line:last-of-type{margin-bottom:0}
.mread .mr-inv b{color:#8fb8e8}
.mread .mr-trd{color:#c9c3a8}
.mread .mr-cap{color:var(--dim);font-size:12.5px;margin-top:5px}
.il{font-size:10px;letter-spacing:.1em;font-weight:700;margin-right:8px;display:inline-block;min-width:44px}
.rmd{border-radius:3px;padding:8px 12px;margin-bottom:9px;font-size:14px;line-height:1.5}
.rmd.on{background:#3a1512;border:1.5px solid #c2503c;color:#f0b8ab}
.rmd.on b{color:#ff6b52}
.rmd.soft{background:var(--pnl);border:1px solid var(--rule);color:var(--dim);font-size:12.5px}
.rmd:not(.on):not(.soft){background:#3a2a12;border:1px solid #a07a30;color:#e0c68a}
.rmd code{background:#0d1216;padding:1px 5px;border-radius:2px;font-size:12.5px}
.rbadge{font:12.5px/1 ui-sans-serif;font-weight:700;padding:4px 10px;border-radius:12px;letter-spacing:.03em;white-space:nowrap}
.verdict{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;
 border:2px solid var(--rule);border-radius:4px;background:var(--pnl);padding:14px 18px;margin-bottom:9px}
.vlabel{font-size:30px;font-weight:800;letter-spacing:-.01em;line-height:1}
.vsub{color:#c3ced6;font-size:14.5px;margin-top:4px}
.vright{text-align:right}
.vreg{font-size:19.5px;font-weight:700}
.vmeta{color:var(--dim);font-size:13px;margin-top:2px;letter-spacing:.03em}
.moredd{position:relative;display:inline-block}
.mm{display:none;position:absolute;right:0;top:100%;margin-top:3px;background:var(--pnl);border:1px solid var(--rule);
 border-radius:4px;z-index:8;min-width:130px;box-shadow:0 6px 16px rgba(0,0,0,.5);overflow:hidden}
.mm.on{display:block}
.mi{padding:7px 13px;font-size:13px;color:var(--dim);cursor:pointer;white-space:nowrap}
.mi:hover{background:var(--pnl2);color:var(--ink)}
@media(max-width:600px){.verdict{flex-direction:column;align-items:flex-start}.vright{text-align:left}}
footer{margin-top:9px;color:var(--dim);font-size:12.5px;line-height:1.55}
@media(max-width:760px){.pill{min-width:64px}.pill.reg{min-width:100%}.ct{max-width:180px}.cn{width:72px}}
.sigpanel{border:1px solid var(--rule);background:var(--pnl);border-radius:4px;padding:8px 10px;margin:2px 0 9px;overflow-x:auto;max-width:100%}
.sigpanel .hero{font-size:14.5px;font-weight:600;color:var(--ink);border-bottom:1px solid var(--rule);padding-bottom:6px;margin-bottom:7px}
.sigpanel .hero b{color:var(--acc)}
.sigpanel .fire{color:#c9a24f}
.sigwrap{display:flex;gap:14px;flex-wrap:wrap}
.sigcol{flex:1;min-width:280px}
.sighdr{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--dim);margin-bottom:4px}
.sigtbl{width:100%;border-collapse:collapse;font-size:12.5px}
.sigtbl th{text-align:left;color:var(--dim);font-weight:600;padding:2px 6px;border-bottom:1px solid var(--rule)}
.sigtbl td{padding:2px 6px;border-bottom:1px solid var(--rule)}
.sigtbl .br,.sigtbl .rd{color:var(--dim);white-space:nowrap}
.sigtbl .on{color:#c9a24f;font-weight:700}
.sigtbl .off{color:var(--dim)}
.secstrip{display:flex;flex-wrap:wrap;gap:4px}
.chip{border:1px solid var(--rule);border-radius:3px;padding:2px 6px;font-size:13px;background:var(--pnl2)}
.chip b{color:var(--ink)}
.chip i{color:var(--dim);font-style:normal;margin-left:4px;font-size:12px}
.chip.hi{border-color:var(--acc)}
.chip.lo{border-color:#7a4a3e}
.posture{margin-top:8px;padding:6px 8px;background:var(--pnl2);border-radius:3px;font-size:13px;color:var(--ink)}
.posture b{color:var(--acc);margin-right:4px}
.sigobs{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:8px 0 0}
.sot{background:var(--pnl2);border:1px solid var(--rule);border-radius:3px;padding:5px 9px;min-width:0}
.sok{display:block;font-size:9.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--dim);font-weight:600;margin-bottom:2px}
.sov{display:block;font-size:12.5px;color:var(--ink);line-height:1.35}
@media(max-width:860px){.sigobs{grid-template-columns:1fr 1fr}}
@media(max-width:520px){.sigobs{grid-template-columns:1fr}}
.botline{margin-top:8px;padding:7px 9px;background:var(--pnl2);border-left:2px solid var(--acc);border-radius:3px;font-size:13px;color:var(--ink);line-height:1.55}
.botline b{color:var(--acc);margin-right:5px}
.leg{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 4px;padding:5px 7px;background:var(--pnl2);border-radius:3px}
.lg-i{display:flex;align-items:center;gap:5px;font-size:13px;color:var(--dim)}
.lg-i b{width:14px;height:3px;display:inline-block;border-radius:1px}
.readnote{font-size:13px;color:var(--dim);line-height:1.5}
.readnote b{color:var(--ink)}
.tcomm{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-top:9px;font-size:12px;color:var(--dim);line-height:1.5}
.tcomm b{color:var(--acc);display:block;margin-bottom:2px;font-size:10.5px;text-transform:uppercase;letter-spacing:.05em}
@media(max-width:820px){.tcomm{grid-template-columns:1fr}}
.ctrlbar{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:flex-start;background:var(--pnl);border:1px solid var(--rule);border-radius:4px;padding:8px 12px;margin-bottom:9px}
.cg{display:flex;flex-direction:column;gap:3px;min-width:0}
.cgl{font-size:9.5px;letter-spacing:.11em;text-transform:uppercase;color:var(--dim);font-weight:600}
.cgv{font-size:13px;color:var(--ink);font-weight:600}
.cgv .hint{font-weight:400;color:var(--dim);font-size:11.5px;margin-left:5px}
.ctrlbar .metsel,.ctrlbar .ressel{margin-bottom:0}
.rnge{align-items:center;gap:5px}
.rnge input[type=date]{background:var(--pnl2);border:1px solid var(--rule);color:var(--ink);border-radius:3px;padding:2px 6px;font:inherit;font-size:12px;color-scheme:dark}
.metsel,.ressel{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:5px}
.mchip,.rchip{background:var(--pnl2);border:1px solid var(--rule);color:var(--dim);border-radius:3px;padding:2px 8px;font-size:12px;cursor:pointer}
.mchip.on{color:var(--ink);background:var(--pnl);font-weight:600}
.rchip.on{color:var(--ink);background:var(--pnl);font-weight:600;border-color:var(--acc)}
.actwrap{border:1px solid var(--acc);background:var(--pnl);border-radius:4px;padding:7px 9px;margin-bottom:8px}
.acthd{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--acc);font-weight:700;margin-bottom:5px}
.actrow{display:grid;grid-template-columns:118px 1fr;gap:8px;padding:3px 0;border-bottom:1px solid var(--rule);font-size:13px;align-items:baseline}
.actrow:last-child{border-bottom:0}
.ain{font-weight:700;color:var(--ink);font-size:13px;letter-spacing:.02em}
.obar{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center;font-size:14px;margin-bottom:6px}
.ixrow{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px}
.ixchip{border:1px solid var(--rule);border-radius:3px;padding:3px 8px;font-size:13px;background:var(--pnl2);color:var(--dim)}
.ixchip b{color:var(--ink);text-transform:capitalize}.ixchip i{font-style:normal}
.ixchip.up{border-color:var(--acc)}.ixchip.down{border-color:#8f3a2c}
.onote2{font-size:12.5px;color:var(--dim);line-height:1.5;margin-bottom:8px}
.onote2 b{color:var(--ink)}
.ogrid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
@media(max-width:820px){.ogrid{grid-template-columns:1fr}}
.ocol{border:1px solid var(--rule);border-radius:4px;background:var(--pnl);padding:7px 8px}
.ohd{font-weight:700;font-size:14px;color:var(--ink);border-bottom:1px solid var(--rule);padding-bottom:4px;margin-bottom:4px}
.ohd i{font-style:normal;color:var(--dim);font-weight:600}
.onote{font-size:12px;color:var(--dim);margin-bottom:5px}
.oemp{font-size:12.5px;color:var(--dim);padding:6px 0}
.orow{display:grid;grid-template-columns:34px 84px 34px 1fr;gap:5px;align-items:baseline;padding:3px 0;border-bottom:1px solid var(--rule);font-size:12.5px}
.obadge{font-size:9px;font-weight:700;letter-spacing:.03em;padding:1px 3px;border-radius:2px;text-align:center}
.obadge.new{background:var(--acc);color:#08110c}.obadge.cont{background:var(--pnl2);color:var(--dim)}
.osym{font-weight:700;color:var(--ink);font-size:12.5px;overflow-wrap:anywhere}
.otag{font-weight:700;font-size:12.5px}
.owhy{color:var(--dim);font-size:13px}
.oexpr{display:block;color:var(--dim);font-size:11.5px;margin-top:3px;line-height:1.45;border-top:1px dotted var(--rule);padding-top:3px}
.oexpr b{color:#9ab0a2}
.brief{border:1px solid var(--rule);background:var(--pnl);border-radius:4px;padding:10px 13px 6px;margin-bottom:9px}
.brief h2{font-size:15.5px;margin:0 0 2px;font-weight:650;color:var(--ink)}
.brief .bsub{color:var(--dim);font-size:12.5px;margin-bottom:9px}
.brief h4{font-size:13.5px;margin:12px 0 5px;font-weight:650;color:var(--ink)}
.brief ul{margin:0;padding-left:18px}.brief li{font-size:13.5px;line-height:1.5;color:#c9d3da;margin:2px 0}
.brief li b{color:var(--ink)}
.btw{overflow-x:auto;max-width:100%}
table.bt{width:auto;min-width:520px;border-collapse:collapse;font-size:13px}
table.bt th{background:transparent;position:static;color:var(--dim);font-weight:600;text-align:right;padding:4px 9px;border-bottom:1px solid var(--rule);white-space:nowrap}
table.bt th:first-child,table.bt td:first-child{text-align:left}
table.bt td{padding:3px 9px;border-bottom:1px solid #202931;font-variant-numeric:tabular-nums}
table.bt td.up{color:#6fc792}table.bt td.dn{color:#e07b67}
table.bt .pos{display:inline-block;padding:1px 8px;border-radius:9px;font-size:12px;font-weight:650;color:#f0f4f6}
.brief details{margin-top:6px}.brief summary{cursor:pointer;color:var(--dim);font-size:12.5px;padding:3px 0}
.brief summary:hover,.brief summary:focus-visible{color:var(--ink)}
.bflip{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:4px 18px}
.bflip .k{font-size:12.5px;font-weight:650;margin-bottom:2px}
/* ===== Today hybrid (status strip, decision card, tiles, signals, heatmap) ===== */
.txstrip{display:grid;grid-template-columns:repeat(5,1fr);gap:1px;background:var(--rule);border:1px solid var(--rule);border-radius:7px;overflow:hidden;margin-bottom:13px}
.txst{background:var(--pnl);padding:8px 12px;min-width:0}
.txst .k{font-size:11.5px;letter-spacing:.03em;color:#a9b9c4;font-weight:600}
.txst .v{font-family:var(--mono);font-size:19px;margin-top:3px;line-height:1.1}
.txst .s{font-size:12px;color:#93a3ae;margin-top:2px}
.tvm{border:1px solid var(--rule);background:var(--pnl2);color:#cfd9df;border-radius:4px;font:600 11px var(--sans);padding:2px 6px;cursor:pointer;margin:4px 4px 0 0}
.tvm:hover{border-color:var(--acc);color:#fff}
.ref{color:var(--warn);cursor:pointer;font-size:12px;font-weight:600;border-bottom:1px dotted var(--warn);white-space:nowrap;margin-left:4px}
.flash{outline:2px solid var(--warn);outline-offset:2px;transition:outline .3s}
ul.blt{margin:6px 0 0;padding-left:18px;font-size:13px;color:#b4c2cb;line-height:1.5}ul.blt li{margin:2px 0}ul.blt b{color:#e6edf1}
.dolist{margin:4px 0 0;padding-left:18px}.dolist li{margin:3px 0}
.fcard{border:1px solid var(--rule);background:var(--pnl);border-radius:8px;padding:11px 14px;margin-bottom:14px}
.fcard h3{margin:0 0 6px;font-size:14px}
.fgrp{margin:8px 0 2px}.fgrp .ft{font-weight:700;font-size:13px;margin-right:6px}
.uchip{display:inline-block;border:1px solid var(--rule);background:var(--pnl2);border-radius:12px;padding:1px 9px;font-size:12.5px;margin:2px 3px 2px 0;cursor:pointer}
.uchip:hover{border-color:var(--acc)}
.hm{display:grid;gap:1px;align-items:stretch;font-size:12px}
.hm .hl{padding:0 8px 0 0;white-space:nowrap;color:#c9d4da;display:flex;align-items:center}
.hm .hc{height:20px}
.hm .hn{padding-left:8px;white-space:nowrap;font-weight:700;display:flex;align-items:center;font-size:11.5px}
.hm .sep{grid-column:1/-1;height:6px}
.hmx{position:relative;height:16px;font-size:11px;color:var(--dim);margin-top:3px}
.twrap{display:grid;grid-template-columns:repeat(auto-fill,minmax(285px,1fr));gap:10px}
.tcard{border:1px solid var(--rule);background:var(--pnl);border-radius:6px;padding:8px 10px}
.tcard .th{display:flex;justify-content:space-between;align-items:center;font-weight:650;font-size:13.5px}
.tcard .tg{font-size:11.5px;font-weight:700;padding:1px 8px;border-radius:10px;color:#0c1410}
.tcard .tv{font-family:var(--mono);font-size:11.5px;margin:3px 0 2px;display:flex;gap:9px;flex-wrap:wrap}
.tleg{display:flex;gap:14px;flex-wrap:wrap;font-size:12.5px;margin:4px 0 8px}
.tleg i{display:inline-block;width:16px;height:3px;border-radius:2px;margin-right:5px;vertical-align:3px}
.rgrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:9px}
@media(max-width:760px){.rgrid{grid-template-columns:1fr}}
.txst .v.up,.txup{color:#78cf9c}.txst .v.dn,.txdn{color:#e8897a}
.txpill{display:inline-block;padding:2px 9px;border-radius:20px;font-size:12.5px;font-weight:700}
@media(max-width:760px){.txstrip{grid-template-columns:repeat(2,1fr)}}
.txdecide{background:linear-gradient(180deg,#16241d,#14201a);border:1px solid var(--acc);border-left:4px solid var(--acc);border-radius:8px;padding:14px 16px;margin-bottom:14px}
.txdecide .eye{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--acc);font-weight:700;margin-bottom:4px}
.txdecide h2{font-size:16.5px;margin:0 0 9px;line-height:1.35;font-weight:600;text-wrap:balance}
.txdl{display:grid;gap:7px;margin:0;padding:0;list-style:none}
.txdl li{display:grid;grid-template-columns:20px 1fr;gap:9px;font-size:13.5px;line-height:1.5}
.txdl .ic{font-family:var(--mono);color:var(--acc);font-weight:600}
.txdl b{color:#fff}
.txact{margin-top:11px;padding:9px 12px;background:#101a14;border:1px solid #2c4636;border-radius:6px;font-size:13px;line-height:1.5}
.txact .k{font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:var(--acc);font-weight:700;margin-right:7px}
.txsh{display:flex;justify-content:space-between;align-items:baseline;margin:16px 0 7px}
.txsh h3{font-size:12px;letter-spacing:.07em;text-transform:uppercase;color:var(--dim);font-weight:600;margin:0}
.txsh a{font-size:12px}
.txtiles{display:grid;grid-template-columns:repeat(6,1fr);gap:8px}
.txtile{background:var(--pnl);border:1px solid var(--rule);border-radius:7px;padding:9px 11px}
.txtile .u{font-size:11.5px;color:var(--dim);font-weight:600;margin-bottom:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.txtile .big{font-family:var(--mono);font-size:24px;font-weight:600;line-height:1}
.txtile .row{display:flex;justify-content:space-between;align-items:baseline;margin-top:5px;font-size:11.5px}
.txtile .d5{font-family:var(--mono)}
.txtile .ps{font-size:9.5px;padding:1px 6px;border-radius:10px;font-weight:600}
.txbar{height:4px;border-radius:2px;background:#0c1115;margin-top:7px;overflow:hidden}
.txbar i{display:block;height:100%}
@media(max-width:900px){.txtiles{grid-template-columns:repeat(3,1fr)}}
@media(max-width:480px){.txtiles{grid-template-columns:repeat(2,1fr)}}
.txsig{display:grid;grid-template-columns:repeat(5,1fr);gap:8px}
.txsc{background:var(--pnl);border:1px solid var(--rule);border-radius:7px;padding:9px 11px}
.txsc .nm{font-size:13px;font-weight:600;margin-bottom:2px}
.txsc .now{font-size:10px;font-weight:700;letter-spacing:.04em;text-transform:uppercase}
.txsc .now.off{color:var(--dim)}.txsc .now.on{color:var(--warn)}
.txsc .br{font-family:var(--mono);font-size:12px;color:var(--dim);margin-top:7px;border-top:1px solid var(--rule);padding-top:6px}
.txsc .br b{color:var(--good)}
.txsc.fire{border-color:var(--warn)}
.txsignote{font-size:12.5px;color:var(--dim);margin-top:8px;background:var(--pnl2);border-radius:6px;padding:7px 10px}
@media(max-width:760px){.txsig{grid-template-columns:repeat(2,1fr)}}
.txheat{display:grid;grid-template-columns:repeat(6,1fr);gap:6px}
.txhc{border-radius:6px;padding:9px 10px;border:1px solid rgba(255,255,255,.06)}
.txhc .hn{font-size:12.5px;font-weight:600}
.txhc .hv{font-family:var(--mono);font-size:19px;font-weight:600;margin-top:2px;line-height:1}
.txhc .hd5{font-family:var(--mono);font-size:11px;margin-top:2px;opacity:.88}
@media(max-width:900px){.txheat{grid-template-columns:repeat(4,1fr)}}
@media(max-width:480px){.txheat{grid-template-columns:repeat(2,1fr)}}
.txdetails{margin-top:16px;border-top:1px solid var(--rule);padding-top:8px}
.txdetails>summary{cursor:pointer;color:var(--dim);font-size:12.5px;font-weight:600;padding:4px 0;list-style:none}
.txdetails>summary:hover{color:var(--ink)}
.txdetails>summary::before{content:"\\25b8 ";color:var(--acc)}
.txdetails[open]>summary::before{content:"\\25be "}
.txflips{margin-top:9px;display:flex;flex-wrap:wrap;gap:7px 14px;align-items:baseline;font-size:12.5px;border-top:1px dashed #2c4636;padding-top:8px}
.txflips .k{font-size:10px;letter-spacing:.09em;text-transform:uppercase;color:var(--dim);font-weight:700}
.txflips .fup{color:#78cf9c}.txflips .fdn{color:#e8897a}
.txstruct{font-size:12px;color:var(--dim);margin-top:3px;line-height:1.45}
.txsize{margin-top:8px;font-size:12.5px;color:#c9d3da;background:var(--pnl2);border-left:3px solid var(--acc);border-radius:5px;padding:8px 11px;line-height:1.5}
.txsize b{color:var(--ink)}
.txmeters{display:grid;gap:9px;background:var(--pnl);border:1px solid var(--rule);border-radius:7px;padding:11px 13px}
.txm-h{display:flex;justify-content:space-between;gap:10px;font-size:12.5px;margin-bottom:4px}
.txm-h .mut{color:var(--dim)}
.txm-b{height:7px;border-radius:4px;background:#0c1115;overflow:hidden}
.txm-b i{display:block;height:100%;border-radius:4px}
/* brief read-out tables (numbers, F&O posture, flips) */
.ntbl{width:100%;border-collapse:collapse;font-size:13.5px}
.ntbl td{padding:4px 10px 4px 0;border-bottom:1px solid #202931;vertical-align:top;line-height:1.5}
.ntbl tr:last-child td{border-bottom:0}
.ntbl .nk{color:var(--ink);font-weight:650;white-space:nowrap;width:1%;padding-right:16px}
.ntbl .nv{color:#c9d3da;font-variant-numeric:tabular-nums;white-space:nowrap;padding-right:16px}
.ntbl .nv.up{color:#6fc792}.ntbl .nv.dn{color:#e07b67}
.ntbl .nv2{color:#c9d3da}
.ntbl.fno .nk{color:var(--acc)}
.bnw{font-size:12px;color:var(--dim);margin:5px 0 2px}
.bempty{font-size:13px;color:var(--dim);padding:4px 0}
.ftbl{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:2px}
.ftbl th{text-align:left;padding:4px 12px 5px 0;border-bottom:1px solid var(--rule);font-weight:650;font-size:12.5px}
.ftbl th.bull{color:#6fc792}.ftbl th.bear{color:#e07b67}
.ftbl td{width:50%;vertical-align:top;padding:5px 16px 5px 0}
.ftbl ul{margin:0;padding-left:17px}.ftbl li{font-size:13px;line-height:1.5;color:#c9d3da;margin:3px 0}
.bline{margin:12px 0 6px;padding:8px 11px;border-left:3px solid var(--acc);background:var(--pnl2);font-size:13.5px;line-height:1.5;color:#d4dde3}
.bnote{margin:4px 0 13px;padding:11px 14px;border:1px solid var(--acc);border-left:4px solid var(--acc);
 background:#14211b;border-radius:5px}
.bnote .nh{font-size:12px;font-weight:700;color:var(--acc);margin-bottom:6px;text-transform:uppercase;letter-spacing:.06em}
.bnote .nh span{color:var(--dim);font-weight:600;text-transform:none;letter-spacing:0;margin-left:7px}
.bnote ul{margin:0;padding-left:18px}.bnote li{font-size:14px;line-height:1.55;color:#dfe8ec;margin:4px 0}
.bnote li b{color:#fff}
.bnote.stale{border-color:#d8b34a;border-left-color:#d8b34a;background:#231c0f}.bnote.stale .nh{color:#d8b34a}
.chip{display:inline-block;padding:0 6px;margin:1px 2px 1px 0;border-radius:3px;background:var(--pnl2);font-size:12.5px;white-space:nowrap}
.chip i{font-style:normal;color:var(--dim);font-size:11.5px;margin-left:3px}
</style></head><body><div class="wrap">
<div class="top"><div><h1>Market Breadth</h1><span class="as" id="as"></span></div>
<div style="display:flex;gap:10px;align-items:center">
<span class="rbadge" id="rbadge"></span>
<div class="ctl" id="usel"></div></div></div>
<div class="sigpanel">__SIGNALPANEL__</div>
<div class="tabs" id="tabs"></div>

<div class="pane on" id="p-today"></div>
<div class="pane" id="p-trader"></div>
<div class="pane" id="p-screen"></div>
<div class="pane" id="p-opps"></div>
<div class="pane" id="p-table">
  <div class="pills" id="pills"></div><div class="bars" id="bars"></div><div class="obs" id="obs"></div>
  <div style="margin-bottom:7px"><select id="rows"><option value="60">60 sessions</option>
  <option value="120">120</option><option value="250" selected>250</option><option value="0">All</option></select></div>
  <div class="tw"><table id="t"><thead></thead><tbody></tbody></table></div>
  <div class="lg"><span>Fixed thresholds, India-calibrated</span><canvas class="gr" id="gc" width="150" height="10"></canvas>
  <span>bearish to bullish. Counts graded as share of universe</span><span>shaded cells with a hover outline open the stock list</span></div>
</div>

<div class="pane" id="p-charts"></div>
<div class="pane" id="p-sectors"></div>
<div class="pane" id="p-trend"></div>
<div class="pane" id="p-segments"></div>
<div class="pane" id="p-regime"></div>
<div class="pane" id="p-scanner"></div>

<div class="pane" id="p-guide"></div>
<div class="pane" id="p-reference"></div>

<footer id="ft"></footer></div>
<div id="tvmsg" style="position:fixed;bottom:16px;left:50%;transform:translateX(-50%);background:#183a26;border:1px solid #2c6b45;color:#6fd39a;padding:8px 16px;border-radius:4px;font-size:14px;opacity:0;transition:opacity .2s;z-index:20;pointer-events:none;max-width:90vw"></div>
<div id="ov"><div id="bx"><h3 id="bh"></h3><div class="sub" id="bs"></div><div class="sy" id="by"></div>
<button onclick="document.getElementById('ov').classList.remove('on')">Close</button></div></div>
<script>
const KEYS=__KEYS__,KI={};__KEYS__.forEach((k,i)=>KI[k]=i);
const DATA=__DATA__,SER=__SERIES__,RUNS=__RUNS__,GROUPS=__GROUPS__,NARROW=new Set(__NARROW__),
 LISTS=__LISTS__,SIZES=__SIZES__,SECTS=__SECTS__,ULBL=__ULBL__,REPO="__REPO__",ACTIONS=__ACTIONS__,REGSIZE=__REGSIZE__,CROSS=__CROSS__,SEGCROSS=__SEGCROSS__,STOCKS=__STOCKS__,OPPS=__OPPS__,FNOSET=__FNOSET__,FNOGRP=__FNOGRP__,FW=__FW__,TRADER=__TRADER__,CHANGES=__CHANGES__;
const BRIEF=__BRIEF__,NOTE=__NOTE__,OPPSHIST=__OPPSHIST__,INLINEDAYS=__INLINEDAYS__,SIGNALS=__SIGNALS__;
const IDX=__IDX__;const IDXMAP={};if(IDX&&IDX.d){IDX.d.forEach((ds,i)=>IDXMAP[ds]=i);}
const LBL={up4:"up 4%+",dn4:"down 4%+",up10:"up 10%+",dn10:"down 10%+",hi52:"at a 52-week high",
 lo52:"at a 52-week low",up25:"up 25%+ in 21 sessions",dn25:"down 25%+ in 21 sessions",
 up25q:"up 25%+ in a quarter",dn25q:"down 25%+ in a quarter",up20_5d:"up 20%+ in 5 sessions",
 dn20_5d:"down 20%+ in 5 sessions",ext50:"more than 15% above its 50 DMA"};
let U=SIZES[0]||SECTS[0],N=250,TAB="today",CHW=0;
const RCOL={"Aggressive":"#2c8f57","Normal":"#5b8f3f","Defensive":"#9c7a30","Stand aside":"#8f3a2c","Recovery watch":"#3f7a8a","n/a":"#3a444d"};
const D_=0,WD_=1,N_=2,F_=3,V_=4,C_=5,ISO_=6;
let CMETS=new Set(['a50']),CRES='D';
let COV=new Set((IDX&&IDX.order&&IDX.order.length)?[IDX.order[0]]:[]),CSCALE='rebase',CFROM='',CTO='';
const gv=(r,k)=>{const i=KI[k];return i==null?null:r[V_][i]};
const gc=(r,k)=>{const i=KI[k];return i==null?null:r[C_][i]};

/* ---- colour ---- */
const ST=[[0,.58,.21,.16],[.20,.72,.38,.24],[.35,.80,.61,.30],[.47,.16,.20,.24],
 [.53,.20,.30,.24],[.65,.30,.56,.33],[.80,.24,.62,.38],[1,.16,.72,.44]];
function clr(s){if(s==null)return'transparent';let a=ST[0],b=ST[ST.length-1];
 for(let i=0;i<ST.length-1;i++){if(s>=ST[i][0]&&s<=ST[i+1][0]){a=ST[i];b=ST[i+1];break}}
 const t=(s-a[0])/(b[0]-a[0]||1);
 return`rgb(${(a[1]+t*(b[1]-a[1]))*255|0},${(a[2]+t*(b[2]-a[2]))*255|0},${(a[3]+t*(b[3]-a[3]))*255|0})`}
const bc=v=>clr(Math.max(0,Math.min(1,v/100)));
const cellText=s=>{if(s==null)return "";return (s<0.28||s>0.74)?"#f0f4f6":"#14201a";};
const fmt=(k,v)=>v==null?'':k==='nifty_close'?v.toLocaleString('en-IN',{maximumFractionDigits:0})
 :k==='hl_ratio'?v.toFixed(2):(k==='ratio_5d'||k==='ratio_10d')?v.toFixed(1)
 :(k.startsWith('pct_')||k==='t2108')?v.toFixed(0):k==='nifty_chg_pct'?v.toFixed(2):v;

/* ---- chrome ---- */
function usel(){const e=document.getElementById('usel');
 const list=(TAB==='sectors')?SECTS:SIZES;
 e.innerHTML=list.map(u=>`<div class="us" data-u="${u}" aria-selected="${u===U}">${u==='SEC_BANK'?'Bank Nifty':u==='SEC_IT'?'Nifty IT':(ULBL[u]||u)}</div>`).join('');
 e.style.display=(TAB==='today'||TAB==='trader'||TAB==='screen'||TAB==='segments'||TAB==='guide'||TAB==='reference'||TAB==='regime'||TAB==='sectors'||TAB==='trend')?'none':'flex';
 e.querySelectorAll('.us').forEach(t=>t.onclick=()=>{U=t.dataset.u;usel();draw()})}
const PRIMARY=[['today','Today'],['opps','Opportunities'],['trader','Trader'],['screen','Screen'],['sectors','Sectors'],['trend','Trend'],['regime','Regime'],['charts','Charts'],['table','Table'],['segments','Segments'],['scanner','Scanner'],['guide','Guide'],['reference','Reference']];
const MORE=[];
function selectTab(k){TAB=k;
 document.querySelectorAll('.pane').forEach(p=>p.classList.toggle('on',p.id==='p-'+TAB));
 document.querySelectorAll('.tb').forEach(x=>x.setAttribute('aria-selected',x.dataset.t===k));
 const md=document.getElementById('moreBtn');if(md)md.setAttribute('aria-selected',MORE.some(([mk])=>mk===k));
 usel();draw();}
function tabs(){
 const prim=PRIMARY.map(([k,l])=>`<div class="tb" data-t="${k}" aria-selected="${k===TAB}">${l}</div>`).join('');
 const moreItems=MORE.map(([k,l])=>`<div class="mi" data-t="${k}">${l}</div>`).join('');
 document.getElementById('tabs').innerHTML=prim;
 document.querySelectorAll('.tb[data-t]').forEach(t=>t.onclick=()=>selectTab(t.dataset.t));}

/* ---- table pane ---- */
/* ---- TradingView export (used across all tabs/subtabs) ---- */
function tvCopy(syms,label){
 syms=syms.filter(Boolean);
 const txt=syms.map(s=>'NSE:'+s).join(',');
 const done=()=>{const b=document.getElementById('tvmsg');if(b){b.textContent=(label||'Copied')+': '+syms.length+' symbols \u2192 clipboard (NSE: format, paste into a TradingView watchlist)';b.style.opacity='1';setTimeout(()=>b.style.opacity='0',3500);}};
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(done,()=>tvFallback(txt,done));}
 else tvFallback(txt,done);
}
function tvFallback(txt,cb){const t=document.createElement('textarea');t.value=txt;t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();try{document.execCommand('copy');}catch(e){}document.body.removeChild(t);cb&&cb();}
function tvMini(syms,label,txt){if(!syms||!syms.length)return '';const arr=JSON.stringify(syms);return `<button class="tvm" title="Copy ${syms.length} symbols in NSE: format, then paste into a TradingView watchlist" onclick='tvCopy(${arr},"${label}")'>&#128203; ${txt} ${syms.length} &rarr; TV</button>`;}
function jumpTo(t,id){selectTab(t);setTimeout(()=>{const e=document.getElementById(id);if(e){e.scrollIntoView({behavior:'smooth',block:'start'});e.classList.add('flash');setTimeout(()=>e.classList.remove('flash'),1800)}},80);}
function goU(u,t){U=u;selectTab(t||'table');}
function compactFiring(s){const m=s.match(/^Signal firing \((.*)\): (.*)$/);if(!m)return esc(s);
 const g={};m[1].split(', ').forEach(x=>{const mm=x.match(/^(.*?) in (.*)$/);if(mm)(g[mm[1]]=g[mm[1]]||[]).push(mm[2]);});
 return 'Signals firing: '+Object.entries(g).map(([k,v])=>`<b>${esc(k)}</b> &times;${v.length}`).join(', ')+` <a class="ref" onclick="jumpTo('today','firing')">&#9432; which, why</a>`;}
function doBullets(t){if(!t)return'';const ss=t.split(/(?<=\.)\s+(?=[A-Z])/).map(x=>x.trim()).filter(Boolean);
 return `<ul class="dolist">${ss.map(x=>`<li>${compactFiring(x.replace(/\.$/,''))}</li>`).join('')}</ul>`;}
function firingCard(){
 const DEF={'BEAR DIV':{c:'#e8897a',t:'Bear divergence',b:['<b>Rule:</b> Nifty 50 close at a 20-day high, but this universe&rsquo;s % above 50 DMA is not at its own 20-day high','<b>Same Nifty price is used for every universe:</b> many flags = one price event, checked against each breadth series','<b>Meaning:</b> index rising on fewer stocks. Tighten stops; not a sell signal','<b>Source:</b> Table tab, Flags column. Click a chip to open that universe']},
  'BULL DIV':{c:'#78cf9c',t:'Bull divergence',b:['<b>Rule:</b> Nifty 50 at a 20-day low, breadth not at its 20-day low','<b>Meaning:</b> selling is narrowing. The more reliable of the two divergences','<b>Source:</b> Table tab, Flags column']},
  'THRUST':{c:'#6fc3d6',t:'Breadth thrust',b:['<b>Rule:</b> &ge;10% of the universe up 4% in a day and &ge;3&times; the down-4% count','<b>Meaning:</b> broad buying. Durable-low signature only when it shows up in All NSE','<b>Caveat:</b> sectors have 10 to 15 stocks, so a sector thrust can trigger on very few names']}};
 const g={};[...new Set([...SIZES,...SECTS])].forEach(u=>{const d=DATA[u];if(!d||!d.rows[0])return;(d.rows[0][3]||[]).forEach(f=>{(g[f]=g[f]||[]).push(u)})});
 const ks=Object.keys(g);
 const body=ks.length?ks.map(k=>{const D=DEF[k]||{c:'#ccc',t:k,b:[]};
  return `<div class="fgrp"><span class="ft" style="color:${D.c}">${D.t} &times;${g[k].length}</span>${[['Cap',g[k].filter(u=>!u.startsWith('SEC_'))],['Sector',g[k].filter(u=>u.startsWith('SEC_'))]].filter(x=>x[1].length).map(([l,a])=>`<div><span style="color:var(--dim);font-size:12px;display:inline-block;width:52px">${l} ${a.length}</span>${a.map(u=>`<span class="uchip" onclick="goU('${u}','table')">${esc(ULBL[u]||u)}</span>`).join('')}</div>`).join('')}
   <ul class="blt">${D.b.map(x=>`<li>${x}</li>`).join('')}</ul></div>`}).join(''):'<div class="cap">No flags firing on the latest session.</div>';
 return `<div class="fcard" id="firing"><h3>Signals firing on the latest session <a class="ref" onclick="jumpTo('guide','g-flags')">&#9432; definitions</a></h3>${body}</div>`;}
function ftipEl(){let t=document.getElementById('ftip');if(!t){t=document.createElement('div');t.id='ftip';t.className='ftip';document.body.appendChild(t);}return t;}
function colTrack(root){if(!root)return;let last=null;
 root.addEventListener('mouseover',e=>{const c=e.target.closest('[data-c]');if(!c||!root.contains(c))return;
  const k=c.dataset.c,grp=c.closest('[data-tg]')||root;
  if(last)last.forEach(x=>x.classList.remove('hi'));
  last=[...grp.querySelectorAll('[data-c="'+k+'"]')];last.forEach(x=>x.classList.add('hi'));
  const t=ftipEl();
  t.innerHTML=`<div class="fd">${c.dataset.d||''}</div>`+last.map(x=>`<div class="fr"><span><i style="background:${x.style.background}"></i>${x.dataset.l||''}</span><b>${x.dataset.v||''}</b></div>`).join('');
  t.style.opacity='1';});
 root.addEventListener('mousemove',e=>{const t=ftipEl();const w=t.offsetWidth,h=t.offsetHeight;
  let x=e.clientX+14,y=e.clientY+14;if(x+w>innerWidth-6)x=e.clientX-w-14;if(y+h>innerHeight-6)y=Math.max(6,innerHeight-h-6);
  t.style.left=x+'px';t.style.top=y+'px';});
 root.addEventListener('mouseleave',()=>{ftipEl().style.opacity='0';if(last)last.forEach(x=>x.classList.remove('hi'));last=null;});}
let HP=126;
const SKEY={pct_above_50dma:'a50',pct_above_200dma:'a200',pct_above_10dma:'a10',pct_above_20dma:'a20',pct_50dma_gt_200dma:'g50'};
function histRow(u,lab,m,v,mk){const S=SER[u],sk=SKEY[m],arr=S&&S[sk];let cells='',dl='';
 if(arr){const L=arr.length,st=Math.max(0,L-HP),step=Math.max(1,Math.ceil((L-st)/84));let j=0;
  for(let i=st;i<L;i+=step){const ii=Math.min(L-1,i+step-1),x=arr[ii];
   cells+=`<i data-c="${j++}" data-l="${lab}" data-d="${S.d[ii]}" data-v="${x==null?'--':Math.round(x)+'%'}" style="background:${x==null?'#222':bc(x)}"></i>`;}
  const a0=arr[st];if(a0!=null&&v!=null){const dd=v-a0;dl=`<span class="hd" style="color:${dd>0?'#78cf9c':dd<0?'#e8897a':'var(--dim)'}">${dd>0?'+':''}${Math.round(dd)}</span>`;}}
 return `<div class="cr2"><span class="cn">${lab}${mk||''}</span><div class="ct"><div class="cf" style="width:${v}%;background:${bc(v)}"></div></div><span class="cv">${v.toFixed(0)}%</span><div class="hs">${cells}</div>${dl||'<span></span>'}</div>`;}
function histHead(){const lbl={63:'3M',126:'6M',250:'1Y'};return `<div class="hhead"><span></span><span>Today</span><span></span><span>History, oldest left (${lbl[HP]}) &middot; hover to track</span><span style="text-align:right">&Delta; ${lbl[HP]}</span></div>`;}
function histCtl(fn){return `<div class="xstrip"><span class="sl">History window</span>${[[63,'3M'],[126,'6M'],[250,'1Y']].map(([n,l])=>`<button class="sb ${HP===n?'on':''}" onclick="HP=${n};${fn}()">${l}</button>`).join('')}<span style="color:var(--dim);font-size:12px">Bar = today &middot; strip = each session shaded on the same scale &middot; &Delta; = change over window</span></div>`;}
function tvChip(syms,label){const arr=JSON.stringify(syms);return `<button class="tvb" onclick='tvCopy(${arr},"${label}")'>&#128203; ${label} (${syms.length}) &rarr; TradingView</button>`;}

/* ---- screen ---- */
/* ---- trader ---- */
let SQTAB='squeeze';let XKIND='all';
function gaugeBar(pct,label,inv){if(pct==null)return `<div class="bg"><div class="blt">${label}</div><div class="bt"><div class="bv" style="right:auto;left:6px;color:var(--dim)">n/a</div></div></div>`;
 const col=inv?(pct>=80?'#c2503c':pct<=20?'#3f9a63':'#9c9a30'):(pct>=80?'#3f9a63':pct<=20?'#c2503c':'#9c9a30');
 return `<div class="bg"><div class="blt">${label}</div><div class="bt"><div class="bf" style="width:${pct}%;background:${col}"></div><div class="bv">${pct}%</div></div></div>`;}
function traderPane(){const T=TRADER,el=document.getElementById('p-trader');
 if(!T||!T.index){el.innerHTML='<div class="card"><h3>Trader</h3><div class="cap">trader.json not found. Run trader.py in the pipeline after ingest. VIX and index-squeeze signals need index_ohlc.parquet; stock squeeze needs the OHLC-widened price store (one backfill re-run).</div></div>';return}
 const v=T.index.vix||{},ix=T.index.indices||[],fb=T.fno||{};
 // VIX card
 let ivState=v.ivrank==null?'':v.ivrank>=70?'RICH, sellers favoured':v.ivrank<=30?'CHEAP, buyers favoured':'MID';
 let ivCol=v.ivrank==null?'var(--dim)':v.ivrank>=70?'#e07a63':v.ivrank<=30?'#6fd39a':'#c9a04a';
 const hv=v.hv||{};
 const vixCard=`<div class="card"><h3>India VIX, index options vol</h3>
  <div style="display:flex;gap:16px;flex-wrap:wrap;align-items:baseline;margin-bottom:9px">
   <div><span style="font-size:27.5px;font-weight:800">${v.level??'--'}</span><span class="cap"> VIX level</span></div>
   <div style="color:${ivCol};font-weight:700">${ivState}</div></div>
  <div class="bars" style="border:0;padding:0;background:none;margin-bottom:8px">
   ${gaugeBar(v.ivrank,'IV Rank (52wk)')}${gaugeBar(v.ivpctile,'IV Percentile')}</div>
  <table class="runs"><tbody>
   <tr><td>Realised vol 10d / 20d / 30d</td><td class="n">${hv['10']??'--'} / ${hv['20']??'--'} / ${hv['30']??'--'}%</td></tr>
   <tr><td>Variance risk premium (VIX &minus; 30d HV)</td><td class="n" style="color:${v.vrp_30d>0?'#6fd39a':'#e07a63'}">${v.vrp_30d==null?'--':(v.vrp_30d>0?'+':'')+v.vrp_30d} ${v.vrp_pctile!=null?'('+v.vrp_pctile+' pctile)':''}</td></tr>
   <tr><td>Expected move, 1 week (1&sigma;)</td><td class="n">${v.exp_move_1w_pct??'--'}%${v.exp_move_1w_pts?' &middot; '+v.exp_move_1w_pts+' pts':''}</td></tr>
   ${v.divergence?'<tr><td style="color:#e07a63">VIX-Nifty divergence</td><td class="n" style="color:#e07a63">both rising, rally options distrust</td></tr>':''}
  </tbody></table>
  <div class="cap" style="margin-top:6px">IV Rank high = premium rich (favours selling); low = cheap (favours buying). VRP is context, not a standalone trigger. 30d HV is the VIX-matched window. <a class="jl" onclick="jump('reference')">method &rarr;</a></div></div>`;
 // index squeeze cards
 const SG={squeeze:'coiled: trading range unusually tight, a range expansion often follows',expansion:'already moving: range unusually wide',normal:'average range: neither coiled nor stretched'};
 const idxCards=ix.map(i=>{const st=i.state,col=st==='squeeze'?'#c9a04a':st==='expansion'?'#3f9a63':'var(--dim)';
  return `<div class="card" style="flex:1;min-width:200px"><h3>${i.label}</h3>
   <div style="font-size:20.5px;font-weight:700;color:${col};text-transform:uppercase">${st}</div>
   ${SG[st]?`<div class="cap" style="margin-top:1px">${SG[st]}</div>`:''}
   ${i.atr_pctile!=null?`<div class="cap">ATR percentile ${i.atr_pctile}% &middot; ${i.atr_pct}% of price <a class="jl" onclick="jump('guide')">?</a></div>`:'<div class="cap">needs index OHLC (arrives after next run)</div>'}</div>`;}).join('');
 // fno squeeze / events
 const evRows=(fb.events||[]).map(e=>`<tr><td class="d">${e.s}${FNOSET&&FNOSET[e.s]?'':''}</td><td class="n" style="color:${e.chg>0?'#6fd39a':'#e07a63'}">${e.chg>0?'+':''}${e.chg}%</td><td class="n">${e.px}</td></tr>`).join('');
 const sqRows=(fb.squeeze||[]).slice(0,30).map(x=>`<tr><td class="d">${x.s}${FNOSET&&FNOSET[x.s]?'':''}</td><td class="n">${x.atr_pctile}%</td><td class="n">${x.atr_pct}%</td><td class="n" style="color:${x.lean==='up'?'#6fd39a':'#e07a63'}">${x.lean==='up'?'\u2191':'\u2193'}</td><td class="n">${x.px}</td><td class="n" style="color:${x.chg>0?'#6fd39a':'#e07a63'}">${x.chg>0?'+':''}${x.chg}</td></tr>`).join('');
 const noOhlc=!fb.has_ohlc;
 el.innerHTML=`
 <div class="note">Volatility context for F&O. Every gauge here is a regime read, not a signal to enter. Confirm with your own chart, option chain and event calendar. Data ${T.asof||''}.</div>

 ${vixCard}
 <div style="display:flex;gap:9px;flex-wrap:wrap;margin-bottom:9px">${idxCards}</div>
 <div class="card">
  <div style="display:flex;gap:4px;margin-bottom:8px">
   <button class="sb ${SQTAB==='squeeze'?'on':''}" onclick="SQTAB='squeeze';traderPane()">Squeeze scan</button>
   <button class="sb ${SQTAB==='events'?'on':''}" onclick="SQTAB='events';traderPane()">&plusmn;8% events</button></div>
  ${(fb.fired&&fb.fired.length)?`<div style="margin-bottom:6px">${tvChip(fb.fired.map(f=>f.s),'Squeeze fires')}</div><div class="obs" style="margin-bottom:8px"><b style="color:#d8b34a">Squeeze FIRES today \u2014 coil just broke</b>${fb.fired.slice(0,10).map(f=>`<span>${f.s} <span style="color:${f.lean==='up'?'#6fd39a':'#e07a63'}">${f.lean==='up'?'\u2191':'\u2193'}</span> ${f.chg>0?'+':''}${f.chg}%</span>`).join('')}</div>`:''}
  ${SQTAB==='squeeze'?(noOhlc?`<div class="cap">Stock squeeze scan needs the OHLC-widened price store. It activates one backfill re-run after you deploy the new ingest. Until then, index squeeze (above) and event movers work.</div>`
    :`<div class="obs"><b>Most coiled F&O stocks</b><span>Lowest ATR percentile = tightest range = expansion setup loading</span></div>
    <div class="cap" style="margin-bottom:5px">ADR = 20-day average daily range (Qullamaggie). India floor 4% (green) isolates real momentum; below that a name is too quiet to expand much. Ext = today&rsquo;s move &divide; ADR: under 0.5x has room, over 1x is already extended (wait or pass).</div>
    <div style="margin-bottom:6px">${tvChip((fb.squeeze||[]).slice(0,30).map(x=>x.s),'Coiled F&O')} ${tvChip((fb.squeeze||[]).filter(x=>x.hi_adr&&(x.ext==null||x.ext<1)).map(x=>x.s),'Coiled + high-ADR, not extended')}</div>
    <div class="tw" style="max-height:52vh"><table><thead><tr><th class="d">Symbol</th><th>ATR %ile</th><th>ADR</th><th>Ext</th><th>Lean</th><th>Price</th><th>Day%</th></tr></thead><tbody>${sqRows}</tbody></table></div>`)
   :(evRows?`<div class="obs"><b>Today&rsquo;s &plusmn;8% movers in F&O</b><span>Event-driven. Check the news before fading or chasing.</span></div>
    <div style="margin-bottom:6px">${tvChip((fb.events||[]).map(e=>e.s),'Events')}</div>
    <div class="tw"><table><thead><tr><th class="d">Symbol</th><th>Change</th><th>Price</th></tr></thead><tbody>${evRows}</tbody></table></div>`
    :`<div class="cap">No F&O stock moved more than 8% today. On event-heavy days (results, news) this list populates.</div>`)}
 </div>`;}

let RSMODE='rsu',SCRSTRICT=true,SCRSEC='ALL',SCRFW=false,RSTYPE='rank';
function fwList(sym){return (FW&&FW.map&&FW.map[sym])||[];}
function fwCell(sym){const l=fwList(sym);if(!l.length)return '<span style="color:#4a5560">, </span>';
 const col=l.length>=3?'#6fd39a':l.length>=2?'#c3d68a':'#9fb0bc';
 return `<span style="color:${col}" title="${l.join(', ')}">${l.length>=2?'\u2605 ':''}${l.length} fw</span>`;}
function currentScreenRows(){if(!STOCKS||!STOCKS.stocks)return [];
 let r=STOCKS.stocks.filter(x=>SCRSTRICT?x.strict:true);
 if(SCRFW)r=r.filter(x=>fwList(x.s).length>0);
 if(SCRSEC!=='ALL')r=r.filter(x=>x.sec===SCRSEC);
 const mkey={rsu:'mru',rss:'mrs',rsn:'mrn'}[RSMODE];
 const gv2=x=>RSTYPE==='mans'?(x[mkey]?x[mkey][0]:null):x[RSMODE];
 return r.slice().sort((a,b)=>{const av=gv2(a),bv=gv2(b);if(av==null)return 1;if(bv==null)return -1;return bv-av;});}
let OPPSDATA=null,OPPSDATE=null;
function convColor(t){return t==='High'?'#5cc287':t==='Med'?'#c9a24f':'#8a94a0';}
/* concrete way to express each idea (defined-risk first for the retail user) */
function oExpr(side){const s=(side||'').toLowerCase();
 if(s==='long')return 'buy the breakout or a pullback to the 10/20 DMA; stop under the base. Defined-risk: bull call spread.';
 if(s==='short')return 'sell a breakdown or lower high; stop above resistance. Defined-risk: bear put spread.';
 if(s==='fade')return 'counter-trend, small size, stop just past the extreme. Options: credit spread against the move.';
 return 'confirm direction on your own chart first.';}
function oppsCol(title,arr,note,side){
 if(!arr||!arr.length)return `<div class="ocol"><div class="ohd">${title}</div><div class="oemp">none this session</div></div>`;
 const rows=arr.map(r=>`<div class="orow">
   <span class="obadge ${r.state==='NEW'?'new':'cont'}">${r.state||''}</span>
   <span class="osym">${r.s}</span>
   <span class="otag" style="color:${convColor(r.tag)}">${r.tag}</span>
   <span class="owhy">${r.why}<span class="oexpr"><b>Trade:</b> ${oExpr(side)}</span></span></div>`).join('');
 return `<div class="ocol"><div class="ohd">${title} <i>${arr.length}</i></div><div class="onote">${note}</div>${rows}</div>`;
}
function oppsPane(){
 const el=document.getElementById('p-opps');if(!el)return;
 const O=OPPSDATA||OPPS||{};
 if(!O.asof){el.innerHTML=`<div class="note">Opportunities not generated yet. Add opportunities.py to the pipeline after ingest.</div>`;return;}
 const dates=O.dates||[O.asof],cur=OPPSDATE||O.asof;
 const opts=dates.slice().reverse().map(d=>`<option value="${d}" ${d===cur?'selected':''}>${d}${d===dates[dates.length-1]?' (latest)':''}</option>`).join('');
 const ix=(O.index||[]).map(i=>`<span class="ixchip ${i.trend}">${i.label} <b>${i.trend}</b> ${i.ret1>=0?'+':''}${i.ret1}% <i>${i.vol_state}</i> &middot; ${i.posture}</span>`).join('');
 el.innerHTML=`
  <div class="obar">
   <div>Opportunities <span class="as">${cur}</span> &middot; F&amp;O universe ${O.universe||''} &middot; ${(O.longs||[]).length} long / ${(O.shorts||[]).length} short / ${(O.fades||[]).length} fade</div>
   <div>Session <select id="oppsdate" onchange="oppsLoad(this.value)">${opts}</select></div></div>
  <div class="ixrow">${ix||'index n/a'}</div>
  <div style="margin:2px 0 7px">${tvChip((O.longs||[]).map(r=>r.s),'Longs')} ${tvChip((O.shorts||[]).map(r=>r.s),'Shorts')} ${tvChip((O.fades||[]).map(r=>r.s),'Fades')} ${tvChip([].concat((O.longs||[]).map(r=>r.s),(O.shorts||[]).map(r=>r.s),(O.fades||[]).map(r=>r.s)),'All ideas')}</div>
  <div class="onote2">Every idea is a two-way possibility; the tape decides direction. Conviction = move size, volume and trend alignment. Fades are counter-trend, lower conviction by design. Confirm on your chart and option chain before acting. Research, not advice. <b>NEW</b> fired this session, <b>CONT</b> also present in the prior one.</div>
  <div class="ogrid">
   ${oppsCol('Longs',O.longs,'up-momentum, RS leaders, Stage 2, breakouts, episodic pivots','long')}
   ${oppsCol('Shorts',O.shorts,'down-momentum, RS laggards, Stage 4, breakdowns, gap-downs','short')}
   ${oppsCol('Fades: mean reversion',O.fades,'stretched from the 20 DMA after a fast move, exhaustion or reversal bar','fade')}
  </div>`;
}
async function oppsLoad(date){
 if(date===OPPS.asof){OPPSDATA=OPPS;OPPSDATE=null;oppsPane();return;}
 if(OPPSHIST&&OPPSHIST[date]){OPPSDATA=OPPSHIST[date];OPPSDATE=date;oppsPane();return;}
 if(REPO){try{const r=await fetch(`https://raw.githubusercontent.com/${REPO}/main/data/opportunities/${date}.json`);
   if(r.ok){OPPSDATA=await r.json();OPPSDATE=date;oppsPane();return;}}catch(e){}}
 OPPSDATE=date;OPPSDATA=null;oppsPane();
}
function screenPane(){const el=document.getElementById('p-screen');
 if(!STOCKS||!STOCKS.stocks){el.innerHTML='<div class="card"><h3>Stock screen</h3><div class="cap">stocks.json not found. Run screen.py in the pipeline after ingest to generate the Stage-2 / RS screen.</div></div>';return}
 const A=ACTIONS;
 const rsLabel={rsu:'vs Universe',rss:'vs Sector',rsn:'vs Nifty 50'};
 let rows=STOCKS.stocks.filter(x=>SCRSTRICT?x.strict:true);
 if(SCRFW)rows=rows.filter(x=>fwList(x.s).length>0);
 // sector filter
 const secs=[...new Set(STOCKS.stocks.map(x=>x.sec).filter(Boolean))].sort();
 if(SCRSEC!=='ALL')rows=rows.filter(x=>x.sec===SCRSEC);
 // sort by chosen RS desc, nulls last
 const mkey={rsu:'mru',rss:'mrs',rsn:'mrn'}[RSMODE];
 const getv=x=>RSTYPE==='mans'?(x[mkey]?x[mkey][0]:null):x[RSMODE];
 rows=rows.slice().sort((a,b)=>{const av=getv(a),bv=getv(b);
  if(av==null&&bv==null)return 0;if(av==null)return 1;if(bv==null)return -1;return bv-av;});
 const cap=rows.length;rows=rows.slice(0,120);
 const stg={'2':'#3f9a63','1':'#9c9a30','3':'#d8875a','4':'#c2503c','?':'#5d6b63'};
 const rcell=v=>{if(v==null)return '<td class="nb">, </td>';const sh=Math.max(0,Math.min(1,(v-1)/98));return `<td style="background:${clr(sh)};color:${cellText(sh)}">${v}</td>`;};
 const mcell=m=>{if(!m)return '<td class="nb">, </td>';const v=m[0],up=m[1]>0;
  const col=v>0?(up?'#6fd39a':'#c3d68a'):(up?'#e8b979':'#e07a63');
  return `<td class="nb" style="color:${col}" title="${up?'rising':'falling'}">${v>0?'+':''}${v.toFixed(0)}${up?'\u2191':'\u2193'}</td>`;};
 const body=rows.map(x=>`<tr>
  <td class="d">${x.s}${(typeof FNOSET!=='undefined'&&FNOSET[x.s])?'<span class="fno" title="F&O stock">&#8857;</span>':''}</td>
  <td class="fg">${x.sec||', '}</td>
  <td style="color:${stg[x.stg]};font-weight:700">${x.stg}</td>
${RSTYPE==='mans'?(mcell(x.mru)+mcell(x.mrs)+mcell(x.mrn)):(rcell(x.rsu)+rcell(x.rss)+rcell(x.rsn))}
  <td class="nb" style="color:${x.fh!=null&&x.fh>-8?'#7fd6a0':'#c3ced6'}">${x.fh==null?'':x.fh.toFixed(1)}</td>
  <td class="nb">${x.fl==null?'':'+'+x.fl}</td>
  <td class="nb">${x.px==null?'':x.px.toLocaleString('en-IN')}</td>
  <td class="nb">${x.strict?'<span class="fl BULL">8/8</span>':'<span style="color:#9fb0bc">'+x.pc+'/8</span>'}</td>
  <td class="nb" style="text-align:left">${fwCell(x.s)}</td></tr>`).join('');
 const marketNote=A&&(A.regime==='Stand aside'||A.regime==='Defensive')
  ?`<div class="note" style="border-color:#c2503c"><ul class="blt" style="margin:0"><li>Regime: <b>${A.regime}</b></li><li>Best stock in a weak tape still fails (O&rsquo;Neil, Minervini, Bonde)</li><li>Watchlist, not a buy list, until the regime turns</li></ul></div>`
  :`<div class="note">Market regime is <b>${A?A.regime:'?'}</b>. Names below pass a Stage-2 trend template. Cross-check each against liquidity and your own fundamentals before acting.</div>`;
 el.innerHTML=`
 <div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px;align-items:center">
  <div class="seg"><span class="sl">RS type</span>
   <button class="sb ${RSTYPE==='rank'?'on':''}" onclick="RSTYPE='rank';screenPane()">Rank (IBD)</button>
   <button class="sb ${RSTYPE==='mans'?'on':''}" onclick="RSTYPE='mans';screenPane()">Mansfield</button></div>
  <div class="seg"><span class="sl">Benchmark</span>
   ${['rsu','rss','rsn'].map(m=>`<button class="sb ${RSMODE===m?'on':''}" onclick="RSMODE='${m}';screenPane()">${rsLabel[m]}</button>`).join('')}</div>
  <div class="seg"><span class="sl">Filter</span>
   <button class="sb ${SCRSTRICT?'on':''}" onclick="SCRSTRICT=true;screenPane()">Strict 8/8</button>
   <button class="sb ${!SCRSTRICT?'on':''}" onclick="SCRSTRICT=false;screenPane()">Relaxed</button></div>
  <div class="seg"><span class="sl">Playbook</span>
   <button class="sb ${!SCRFW?'on':''}" onclick="SCRFW=false;screenPane()">All</button>
   <button class="sb ${SCRFW?'on':''}" onclick="SCRFW=true;screenPane()">In a framework</button></div>
  <button class="tvb" style="margin-left:auto" onclick='tvCopy(currentScreenRows().map(x=>x.s),"Screen")'>&#128203; Copy list &rarr; TradingView</button>
  <select onchange="SCRSEC=this.value;screenPane()">
   <option value="ALL"${SCRSEC==='ALL'?' selected':''}>All sectors</option>
   ${secs.map(sc=>`<option value="${sc}"${SCRSEC===sc?' selected':''}>${sc}</option>`).join('')}</select>
 </div>
 ${marketNote}
 <div class="obs"><b>Key observations</b>
  <span>${STOCKS.n_strict} names pass strict Stage-2</span>
  <span>Universe with RS: ${STOCKS.universe}</span>
  <span>Showing ${rows.length} of ${cap} ${SCRSTRICT?'strict':'passing'}${SCRSEC!=='ALL'?' in '+SCRSEC:''}, ranked ${rsLabel[RSMODE]}</span>
  <span>as of ${STOCKS.asof}</span>
  ${(()=>{const c=STOCKS.stocks.filter(x=>x.strict&&fwList(x.s).length>0);return c.length?`<span style="color:#6fd39a">${c.length} strict names also in your Playbook</span>`:'';})()}</div>
 <div class="tw"><table><thead><tr>
  <th class="d" title="NSE trading symbol. &#8857; marks an F&O stock.">Symbol</th><th title="Nifty sector the stock belongs to">Sector</th><th title="Weinstein stage: 2 advancing (buy), 1 basing, 3 topping, 4 declining (avoid/short)">Stg</th>
<th title="${RSTYPE==='mans'?'Mansfield relative strength vs the whole universe. Positive and rising = leadership.':'Relative strength percentile (1-99) vs the whole universe. Higher = stronger.'}">${RSTYPE==='mans'?'MR-U':'RS-U'}</th><th title="${RSTYPE==='mans'?'Mansfield RS vs the stock&#39;s own sector':'RS percentile vs the stock&#39;s own Nifty sector'}">${RSTYPE==='mans'?'MR-Sec':'RS-Sec'}</th><th title="${RSTYPE==='mans'?'Mansfield RS vs Nifty 50':'RS percentile vs Nifty 50'}">${RSTYPE==='mans'?'MR-N50':'RS-N50'}</th><th title="Percent below the 52-week high. Closer to 0 = near its high.">% frm hi</th><th title="Percent above the 52-week low">% frm lo</th><th title="Last close (INR)">Price</th><th title="8/8 = passes all 8 Stage-2 trend-template rules; otherwise how many of 8 it passes">Template</th><th title="How many of your framework screens the name appears in. &#9733; = 2 or more.">Playbook</th></tr></thead>
  <tbody>${body}</tbody></table></div>
 <div class="cap" style="margin-top:6px">Stage: <span style="color:#3f9a63">2 advancing</span> &middot; <span style="color:#9c9a30">1 basing</span> &middot; <span style="color:#d8875a">3 topping</span> &middot; <span style="color:#c2503c">4 declining</span>.
  RS is a 1-99 percentile of weighted 3/6/12-month return. RS-Sec ranks within the stock&rsquo;s Nifty sector; blank means the stock is not in a tracked sector index.
  Playbook column: how many of your framework screens the name appears in. &#9733; marks 2+, the multi-screen consensus. &#8857; on a symbol marks an F&O stock.
  RS type: <b>Rank</b> is the IBD 1-99 percentile (O&rsquo;Neil/Minervini). <b>Mansfield</b> is Weinstein&rsquo;s benchmark-relative line: % above the stock&rsquo;s own 52-week ratio to the benchmark, with &#8593; rising / &#8595; falling. Positive and rising is the leadership zone; positive but falling is decelerating.
  <a class="jl" onclick="jump('reference')">method &amp; sources &rarr;</a></div>`;}

function pills(d){const r=d.rows[0],p=[];
 p.push(`<div class="pill reg"><div class="k">Regime &middot; ${d.label}</div><div class="v" style="color:${RCOL[d.regime]||'inherit'}">${d.regime}</div></div>`);
 [['pct_above_10dma','&gt;10 DMA','%'],['pct_above_50dma','&gt;50 DMA','%'],['pct_above_200dma','&gt;200 DMA','%'],
  ['ratio_5d','5-day ratio',''],['hl_ratio','H/L ratio','']].forEach(([k,l])=>{
  const v=gv(r,k);p.push(`<div class="pill"><div class="k">${l}</div><div class="v">${
   v==null?'--':(k.startsWith('pct_')?v.toFixed(1)+'%':v.toFixed(2))}</div></div>`)});
 const n4=gv(r,'net_4pct');
 p.push(`<div class="pill"><div class="k">Net 4%</div><div class="v" style="color:${n4>0?'#5cc287':'#e07a63'}">${n4>0?'+':''}${n4}</div></div>`);
 p.push(`<div class="pill"><div class="k">Universe</div><div class="v">${r[N_]}</div></div>`);
 if(r[F_].length)p.push(`<div class="pill"><div class="k">Flags</div><div class="v">${
  r[F_].map(f=>`<span class="fl ${f.split(' ')[0]}">${f}</span>`).join(' ')}</div></div>`);
 document.getElementById('pills').innerHTML=p.join('');
 document.getElementById('as').textContent=`as of ${d.asof} · ${r[N_]} stocks · ${d.sessions} sessions`}
function bars(d){const r=d.rows[0];
 document.getElementById('bars').innerHTML=[['pct_above_10dma','% above 10 DMA'],
  ['pct_above_50dma','% above 50 DMA'],['pct_above_200dma','% above 200 DMA'],
  ['pct_extended_50dma','% extended, >15% above 50 DMA']].map(([k,l])=>{const v=gv(r,k);
  if(v==null)return'';return`<div class="bg"><div class="blt">${l}</div><div class="bt">
  <div class="bf" style="width:${v}%;background:${k==='pct_extended_50dma'?'#c9a04a':bc(v)}"></div>
  <div class="bv">${v.toFixed(1)}%</div></div></div>`}).join('')}
function obsP(d,el){const e=document.getElementById(el||'obs');
 if(!d.obs||!d.obs.length){e.style.display='none';return}
 e.style.display='';e.innerHTML='<b>Key observations</b>'+d.obs.map(o=>`<span>${o}</span>`).join('')}
function head(){const g=['<th class="d" rowspan="2">Date</th><th rowspan="2">Flags</th>'],c=[];
 GROUPS.forEach(([gl,cs],i)=>{g.push(`<th colspan="${cs.length}" class="${i?'gs':''}">${gl}</th>`);
  cs.forEach(([k,l],j)=>c.push(`<th class="${!j&&i?'gs ':''}${NARROW.has(k)?'nar':''}">${l}</th>`))});
 document.querySelector('#t thead').innerHTML=`<tr class="grp">${g.join('')}</tr><tr class="col">${c.join('')}</tr>`}
function body(d){document.querySelector('#t tbody').innerHTML=(N?d.rows.slice(0,N):d.rows).map(r=>{
 const td=[];GROUPS.forEach(([gl,cs],i)=>cs.forEach(([k,l,lk],j)=>{const s=gc(r,k),vv=gv(r,k);
  const cl=[!j&&i?'gs':'',NARROW.has(k)?'nar':'',s==null?'nb':'',lk&&vv>0?'lk':''].filter(Boolean).join(' ');
  td.push(`<td class="${cl}" style="${s==null?'':'background:'+clr(s)+';color:'+cellText(s)}"${
   lk&&vv>0?` data-i="${r[ISO_]}" data-k="${lk}"`:''}>${fmt(k,vv)}</td>`)}));
 return`<tr><td class="d" title="${r[D_]} ${r[WD_]}">${String(r[WD_]).slice(0,2)} ${String(r[D_]).slice(0,5)}</td><td class="fg">${
  r[F_].map(f=>`<span class="fl ${f.split(' ')[0]}">${f}</span>`).join('')}</td>${td.join('')}</tr>`}).join('');
 document.querySelectorAll('td.lk').forEach(t=>t.onclick=()=>show(t.dataset.i,t.dataset.k))}

/* ---- charts ---- */
function line(vals,w,h,lo,hi,col,fill){const n=vals.length;if(!n)return'';
 const pts=vals.map((v,i)=>v==null?null:[i/(n-1)*w,h-(v-lo)/(hi-lo)*h]).filter(Boolean);
 const d=pts.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join(' ');
 return(fill?`<path d="${d} L ${w} ${h} L 0 ${h} Z" fill="${fill}"/>`:'')+
  `<path d="${d}" fill="none" stroke="${col}" stroke-width="1.4"/>`}
const PRESETS=[['1M',21],['3M',63],['6M',120],['1Y',250],['3Y',756],['All',0]];
const OVPAL={NIFTY50:'#d8b34a',BANKNIFTY:'#e0884a',NIFTYNEXT50:'#c98bd8',MIDCAP150:'#49b0c0',NIFTY500:'#9aa7b2',SMALLCAP250:'#7bd0a0',NIFTYIT:'#d86a6a'};
function dnum(ds){const p=ds.split('/');return (2000+ +p[2])*10000+(+p[1])*100+(+p[0]);}
function chartPane(){const s0=SER[U],d=DATA[U];if(!s0)return;
 const W=1000,H=180;
 const hasIdx=!!(IDX&&IDX.order&&IDX.order.length);
 const tot=s0.d.length;
 // window: custom date range overrides preset
 let st,en;
 if(CFROM||CTO){const lo=CFROM?+CFROM.replace(/-/g,''):0,hi=CTO?+CTO.replace(/-/g,''):99999999;
  st=0;while(st<tot-1&&dnum(s0.d[st])<lo)st++;
  en=tot-1;while(en>0&&dnum(s0.d[en])>hi)en--;
  if(en<st){st=0;en=tot-1;}}
 else{st=CHW?Math.max(0,tot-CHW):0;en=tot-1;}
 const sl=a=>(a||[]).slice(st,en+1);
 const s={d:s0.d.slice(st,en+1),a10:sl(s0.a10),a20:sl(s0.a20),a50:sl(s0.a50),a150:sl(s0.a150),a200:sl(s0.a200),t2108:sl(s0.t2108),net4:sl(s0.net4),
   zweig:(s0.zweig||[]).filter(i=>i>=st&&i<=en).map(i=>i-st),thr:(s0.thr||[]).filter(i=>i>=st&&i<=en).map(i=>i-st)};
 const n=s.d.length;
 const FAM=[['a10','%>10'],['a20','%>20'],['t2108','T2108'],['a50','%>50'],['a150','%>150 (30wk)'],['a200','%>200']];
 const PAL={a10:'#8bd0c0',a20:'#b98bd8',t2108:'#d8b34a',a50:'#5a8fd8',a150:'#e0884a',a200:'#6f9fd8'};
 function ridxOf(dates,res){if(res==='D')return dates.map((_,i)=>i);const last={},order=[];dates.forEach((ds,i)=>{const p=ds.split('/'),dt=new Date(2000+ +p[2],+p[1]-1,+p[0]);const key=res==='M'?p[2]+p[1]:(2000+ +p[2])+'-'+Math.floor((dt-new Date(dt.getFullYear(),0,1))/6048e5);if(!(key in last))order.push(key);last[key]=i;});return order.map(k=>last[k]);}
 const ridx=ridxOf(s.d,CRES),rn=ridx.length;
 const selM=FAM.map(x=>x[0]).filter(k=>CMETS.has(k));if(!selM.length)selM.push('a50');
 const prim=selM[0],MLBL=(FAM.find(x=>x[0]===prim)||['','%>50'])[1];
 // regime bands + neutral line
 const bands=[[0,15,'#3a1c17'],[15,30,'#41291c'],[30,45,'#3d3520'],[45,60,'#25341f'],[60,100,'#1b3a26']];
 const bandsSvg=bands.map(([a,b,c])=>`<rect x="0" y="${H-b/100*H}" width="${W}" height="${(b-a)/100*H}" fill="${c}" opacity=".55"/>`).join('');
 const y50=(H-0.5*H).toFixed(1),t50=`<line x1="0" y1="${y50}" x2="${W}" y2="${y50}" stroke="#8090a0" stroke-width=".7" stroke-dasharray="5 4"/><text x="6" y="${(+y50-4).toFixed(1)}" fill="#aeb9c2" font-size="11.5">50</text>`;
 const ayLbl=[30,45,60].map(v=>{const y=(H-v/100*H).toFixed(1);return `<line x1="0" y1="${y}" x2="${W}" y2="${y}" stroke="#5a6b77" stroke-width=".5" stroke-dasharray="4 4" opacity=".55"/><text x="6" y="${(+y-3).toFixed(1)}" fill="#8ea1ad" font-size="11">${v}</text>`;}).join('');
 // breadth metric lines (left axis 0-100), solid
 let tlines='';selM.forEach(k=>{const arr=s[k]||[];const pts=ridx.map((i,j)=>{const v=arr[i];return v==null?null:`${(j/(rn-1)*W).toFixed(1)},${(H-v/100*H).toFixed(1)}`;}).filter(Boolean).join(' ');tlines+=`<polyline points="${pts}" fill="none" stroke="${PAL[k]}" stroke-width="1.9"/>`;});
 // index overlays (right axis), dashed
 const ov=[...COV].filter(t=>hasIdx&&IDX.s[t]);
 let ovlines='',ryAxis='',ovBaseNote='';const ovInfo={};
 if(ov.length){
  // align each overlay to this window by date lookup, then sample at ridx
  const aligned={};ov.forEach(t=>{const full=IDX.s[t];aligned[t]=s.d.map(ds=>{const p=IDXMAP[ds];return p==null?null:full[p];});});
  let rlo=Infinity,rhi=-Infinity;const plot={};
  ov.forEach(t=>{const a=aligned[t];let base=null;for(let j=0;j<rn;j++){const v=a[ridx[j]];if(v!=null){base=v;break;}}
   ovInfo[t]={base:base};
   const vals=ridx.map(i=>{const v=a[i];if(v==null)return null;return CSCALE==='rebase'?(base?v/base*100:null):v;});
   plot[t]=vals;vals.forEach(v=>{if(v!=null){if(v<rlo)rlo=v;if(v>rhi)rhi=v;}});});
  if(rlo===Infinity){rlo=90;rhi=110;}
  const pad=(rhi-rlo)*0.06||1;rlo-=pad;rhi+=pad;
  const ry=v=>H-(v-rlo)/(rhi-rlo)*H;
  ov.forEach(t=>{const vals=plot[t];const pts=vals.map((v,j)=>v==null?null:`${(j/(rn-1)*W).toFixed(1)},${ry(v).toFixed(1)}`).filter(Boolean).join(' ');ovlines+=`<polyline points="${pts}" fill="none" stroke="${OVPAL[t]||'#9aa7b2'}" stroke-width="1.6" stroke-dasharray="5 3"/>`;});
  if(CSCALE==='rebase'){const y100=ry(100).toFixed(1);ovlines+=`<line x1="0" y1="${y100}" x2="${W}" y2="${y100}" stroke="#6b7a86" stroke-width=".6" stroke-dasharray="2 3" opacity=".7"/>`;}
  // right axis ticks
  const ticks=4;ryAxis=Array.from({length:ticks+1},(_,i)=>{const v=rlo+(rhi-rlo)*i/ticks,y=ry(v).toFixed(1);const lab=CSCALE==='rebase'?Math.round(v):(v>=1000?Math.round(v).toLocaleString('en-IN'):v.toFixed(0));return `<text x="${W-5}" y="${(+y+(i===0?-3:i===ticks?10:3)).toFixed(1)}" fill="#8ea1ad" font-size="11" text-anchor="end">${lab}</text>`;}).join('');
  ovBaseNote=CSCALE==='rebase'?`<li>Indices dashed, rebased to 100 at window start (right axis). Breadth solid, 0 to 100 (left).</li>`
   :`<li>Index dashed at raw price (right axis). Raw mode shows one index at a time.</li>`;
 }
 // x-axis date labels
 const tx=[0,.25,.5,.75,1].map(ff=>`<text x="${(ff*W).toFixed(1)}" y="${H+14}" fill="#7d8d99" font-size="11.5" text-anchor="${ff?ff===1?'end':'middle':'start'}">${s.d[ridx[Math.round(ff*(rn-1))]]}</text>`).join('');
 // markers
 const mk=s.zweig.map(i=>{const j=ridx.indexOf(i);return j<0?'':`<circle cx="${(j/(rn-1)*W).toFixed(1)}" cy="6" r="3.6" fill="#e8d24a" stroke="#111"/>`;}).join('')
   +s.thr.map(i=>{const j=ridx.indexOf(i);return j<0?'':`<circle cx="${(j/(rn-1)*W).toFixed(1)}" cy="6" r="2.2" fill="#5cc287"/>`;}).join('');
 // header value + commentary
 const parr=s[prim]||[],nowv=Math.round(parr[ridx[rn-1]]??0),thi=Math.max(...ridx.map(i=>parr[i]||0)),thiJ=ridx.findIndex(i=>(parr[i]||0)===thi),tprior=Math.round(parr[ridx[Math.max(0,rn-6)]]??nowv),tdir=nowv>tprior+1?'rising':nowv<tprior-1?'falling':'flat';
 const tleg=selM.map(k=>{const arr=s[k]||[],v=Math.round(arr[ridx[rn-1]]??0),nm=(FAM.find(x=>x[0]===k)||['',''])[1];return `<span class="lg-i"><b style="background:${PAL[k]};height:3px"></b>${nm} ${v}</span>`;}).join('')
   +ov.map(t=>{const info=ovInfo[t]||{};const a=s.d.map(ds=>{const p=IDXMAP[ds];return p==null?null:IDX.s[t][p];});let lastv=null;for(let j=rn-1;j>=0;j--){const v=a[ridx[j]];if(v!=null){lastv=v;break;}}const chg=(info.base&&lastv!=null)?((lastv/info.base-1)*100):null;return `<span class="lg-i"><b style="background:${OVPAL[t]||'#9aa7b2'};height:0;border-top:2px dashed ${OVPAL[t]||'#9aa7b2'};width:16px"></b>${IDX.lab[t]}${chg!=null?' '+(chg>=0?'+':'')+chg.toFixed(1)+'%':''}</span>`;}).join('');
 const tcomm=`<div class="tcomm"><div><b>1 &middot; The move</b>${MLBL} from ${Math.round(thi)} (${s.d[ridx[thiJ]]}) to ${nowv} now, ${(nowv-Math.round(thi))>=0?'+':''}${nowv-Math.round(thi)} pts, ${nowv>=50?'above':'below'} neutral 50.</div><div><b>2 &middot; Recent</b>Last few ${CRES==='M'?'months':CRES==='W'?'weeks':'sessions'} ${tdir} (was ${tprior}). ${nowv>=60?'Broad participation.':nowv<=25?'Corrective, few holding.':'Mid-range, mixed.'}</div><div><b>3 &middot; Read</b>${nowv>=50?'Over half the universe above its 50 DMA; trend has support.':'Under half above the 50 DMA; carried by fewer stocks.'}</div></div>`;
 // controls
 const metUI=FAM.map(([k,l])=>`<button class="mchip ${CMETS.has(k)?'on':''}" style="${CMETS.has(k)?'border-color:'+PAL[k]:''}" onclick="toggleMet('${k}')">${l}</button>`).join('');
 const ovUI=hasIdx?IDX.order.map(t=>`<button class="mchip ${COV.has(t)?'on':''}" style="${COV.has(t)?'border-color:'+(OVPAL[t]||'#9aa7b2'):''}" onclick="toggleOv('${t}')">${IDX.lab[t]}</button>`).join(''):'<span style="color:var(--dim);font-size:12px">no index history yet</span>';
 const perUI=PRESETS.map(([l,v])=>`<button class="rchip ${(!CFROM&&!CTO&&CHW===v)?'on':''}" onclick="setPreset(${v})">${l}</button>`).join('');
 const resUI=[['D','Daily'],['W','Weekly'],['M','Monthly']].map(([k,l])=>`<button class="rchip ${CRES===k?'on':''}" onclick="setRes('${k}')">${l}</button>`).join('');
 const scUI=[['rebase','Rebase 100'],['raw','Raw level']].map(([k,l])=>`<button class="rchip ${CSCALE===k?'on':''}" onclick="setScale('${k}')">${l}</button>`).join('');
 const rangeUI=`<input type="date" id="cfrom" value="${CFROM}" onchange="setRange()"><span style="color:var(--dim)">to</span><input type="date" id="cto" value="${CTO}" onchange="setRange()">${(CFROM||CTO)?`<button class="rchip" onclick="clearRange()">Clear</button>`:''}`;
 document.getElementById('p-charts').innerHTML=`
 <div class="obs" id="obsC"></div>
 <div class="ctrlbar">
  <div class="cg"><span class="cgl">Universe</span><span class="cgv">${d.label} <span class="hint">change in the selector above</span></span></div>
  <div class="cg"><span class="cgl">Breadth lines</span><div class="metsel">${metUI}</div></div>
  <div class="cg"><span class="cgl">Index overlay</span><div class="metsel">${ovUI}</div></div>
  <div class="cg"><span class="cgl">Scale</span><div class="ressel">${scUI}</div></div>
  <div class="cg"><span class="cgl">Period</span><div class="ressel">${perUI}</div></div>
  <div class="cg"><span class="cgl">Custom range</span><div class="ressel rnge">${rangeUI}</div></div>
  <div class="cg"><span class="cgl">Resolution</span><div class="ressel">${resUI}</div></div>
 </div>
 <div class="card"><h3>Breadth vs price, ${d.label}<span style="float:right;color:${nowv>=50?'#5cc287':'#c2503c'};font-weight:700;font-size:23px">${nowv}</span></h3>
  <div class="chartbox" id="cb0" style="position:relative"><svg id="svg0" viewBox="0 0 ${W} ${H+20}" preserveAspectRatio="none" style="height:290px">${bandsSvg}${ayLbl}${t50}${ovlines}${tlines}${mk}${ryAxis}${tx}<line id="ch0" x1="0" y1="0" x2="0" y2="${H}" stroke="#e8eef2" stroke-width="1" opacity="0"/></svg><div class="tip" id="tip0"></div></div>
  <div class="leg">${tleg}<span class="lg-i"><b style="background:#e8d24a;width:8px;height:8px;border-radius:50%"></b>Zweig thrust</span><span class="lg-i"><b style="background:#5cc287;width:8px;height:8px;border-radius:50%"></b>4% thrust</span></div>
  ${tcomm}
  <ul class="blt">${ovBaseNote}<li>Gold/index up while breadth falls = fewer stocks carrying the move, fragile. Breadth up while index flat = buying building underneath.</li><li>Hover to track every line &middot; <a class="jl" onclick="jump('guide')">Guide &rarr;</a> &middot; <a class="jl" onclick="jump('reference')">Reference &rarr;</a></li></ul></div>
 <div class="card"><h3>Net 4% movers, ${d.label}</h3>
  <div class="chartbox" id="cb2" style="position:relative">
  <svg id="svg2" viewBox="0 0 ${W} 100" preserveAspectRatio="none" style="height:110px">
   <line x1="0" y1="50" x2="${W}" y2="50" stroke="#2b353e"/>${(function(){const n4max=Math.max(1,...s.net4.map(v=>Math.abs(v||0)));return s.net4.map((v,i)=>{const x=i/n*W,bw=Math.max(1.2,W/n-0.6),hh=Math.abs(v||0)/n4max*46;return`<rect x="${x.toFixed(1)}" y="${(v>=0?50-hh:50).toFixed(1)}" width="${bw.toFixed(1)}" height="${hh.toFixed(1)}" fill="${v>=0?'#3f9a63':'#c2503c'}"/>`}).join('')})()}
   <line id="ch2" x1="0" y1="0" x2="0" y2="100" stroke="#e8eef2" stroke-width="1" opacity="0"/></svg>
  <div class="tip" id="tip2"></div></div>
  <ul class="blt"><li>Bar = stocks up 4% minus stocks down 4%, each session</li><li>Tall green clusters after a decline = thrust signature; sustained red under a flat index = distribution</li></ul></div>`;
 wireTip('cb0','svg0','ch0','tip0',rn,j=>{const i=ridx[j];const rows=[['Date',s.d[i]]];selM.forEach(k=>rows.push([(FAM.find(x=>x[0]===k)||['',k])[1],fmtp((s[k]||[])[i])]));
   ov.forEach(t=>{const p=IDXMAP[s.d[i]],raw=p==null?null:IDX.s[t][p];if(raw==null){rows.push([IDX.lab[t],'']);return;}const base=(ovInfo[t]||{}).base;rows.push([IDX.lab[t],CSCALE==='rebase'&&base?(Math.round(raw/base*1000)/10)+' ('+((raw/base-1)*100>=0?'+':'')+((raw/base-1)*100).toFixed(1)+'%)':Math.round(raw).toLocaleString('en-IN')]);});return rows;});
 wireTip('cb2','svg2','ch2','tip2',n,i=>[['Date',s.d[i]],['Net 4%',(s.net4[i]>0?'+':'')+(s.net4[i]??'')]]);
 obsP(d,'obsC')}
function toggleOv(t){if(CSCALE==='raw'){COV=COV.has(t)?new Set():new Set([t]);}else{if(COV.has(t))COV.delete(t);else COV.add(t);}chartPane();}
function setScale(k){CSCALE=k;if(k==='raw'&&COV.size>1)COV=new Set([[...COV][0]]);chartPane();}
function setPreset(v){CHW=v;CFROM='';CTO='';chartPane();}
function setRange(){const a=document.getElementById('cfrom'),b=document.getElementById('cto');CFROM=a?a.value:'';CTO=b?b.value:'';chartPane();}
function clearRange(){CFROM='';CTO='';chartPane();}
function toggleMet(k){if(CMETS.has(k)){if(CMETS.size>1)CMETS.delete(k);}else CMETS.add(k);chartPane();}
function setRes(k){CRES=k;chartPane();}
function fmtp(v){return v==null?'':v.toFixed(1)+'%'}
function wireTip(box,svg,ch,tip,n,rowFn){
 const b=document.getElementById(box),sv=document.getElementById(svg),cl=document.getElementById(ch);
 if(!b||!sv)return;
 b.onmousemove=e=>{const r=b.getBoundingClientRect();const fx=(e.clientX-r.left)/r.width;
  let i=Math.round(fx*(n-1));i=Math.max(0,Math.min(n-1,i));
  const vb=sv.viewBox.baseVal.width,x=i/(n-1)*vb;
  if(cl){cl.setAttribute('x1',x);cl.setAttribute('x2',x);cl.setAttribute('opacity','.6');}
  const rows=rowFn(i).filter(([k,v])=>v!==''&&v!=null);const t=ftipEl();
  t.innerHTML=(rows.length?`<div class="fd">${rows[0][1]}</div>`:'')+rows.slice(1).map(([k,v])=>`<div class="fr"><span>${k}</span><b>${v}</b></div>`).join('');
  t.style.opacity='1';const w=t.offsetWidth,h=t.offsetHeight;let px=e.clientX+14,py=e.clientY+14;
  if(px+w>innerWidth-6)px=e.clientX-w-14;if(py+h>innerHeight-6)py=Math.max(6,innerHeight-h-6);t.style.left=px+'px';t.style.top=py+'px';};
 b.onmouseleave=()=>{if(cl)cl.setAttribute('opacity','0');ftipEl().style.opacity='0';};}

/* ---- leadership board (sectors + segments) ---- */
let LMET='m50',LRSW=63,LBINFO={};
const LBCODE={NIFTY50:'N50',NIFTY500:'N500',NIFTYNEXT50:'NN50',MIDCAP150:'Mid',SMALLCAP250:'Sml',ALL:'ALL',LIQUID:'Liq',FNO:'F&O'};
const RSMAP={NIFTY50:'NIFTY50',NIFTYNEXT50:'NIFTYNEXT50',MIDCAP150:'MIDCAP150',NIFTY500:'NIFTY500',SEC_BANK:'BANKNIFTY',SEC_IT:'NIFTYIT'};
function lbLast(a){if(!a)return null;for(let i=a.length-1;i>=0;i--)if(a[i]!=null)return a[i];return null;}
function lbAgo(a,k){if(!a)return null;let c=0;for(let i=a.length-1;i>=0;i--){if(a[i]!=null){if(c===k)return a[i];c++;}}return null;}
function lbClamp(v,lo,hi){return Math.max(lo,Math.min(hi,v));}
function lbRS(u){const tag=RSMAP[u];if(!tag||!IDX||!IDX.s||!IDX.s[tag]||!IDX.s.NIFTY50)return null;
 const s=SER[u];if(!s)return null;const d=s.d,i1=d.length-1,i0=Math.max(0,i1-LRSW);
 const uN=IDX.s[tag][IDXMAP[d[i1]]],u0=IDX.s[tag][IDXMAP[d[i0]]],nN=IDX.s.NIFTY50[IDXMAP[d[i1]]],n0=IDX.s.NIFTY50[IDXMAP[d[i0]]];
 if(uN==null||u0==null||nN==null||n0==null||u0===0||n0===0)return null;
 return ((uN/u0)/(nN/n0)-1)*100;}
function lbCol(v){return v>=60?'#3f9a63':v>=45?'#9ab04a':v>=30?'#caa24f':v>=15?'#d07a4a':'#c2503c';}
function lbMetric(x,m){return m==='m50'?x.str:m==='comp'?x.comp:m==='m150'?x.m150:x.rs;}
function lbSpark(arr){if(!arr)return '';const a=arr.filter(v=>v!=null).slice(-40);if(a.length<2)return '';
 const lo=Math.min(...a),hi=Math.max(...a),rg=(hi-lo)||1,W=54,H=15;
 const pts=a.map((v,i)=>`${(i/(a.length-1)*W).toFixed(1)},${(H-(v-lo)/rg*H).toFixed(1)}`).join(' ');
 return `<svg class="lbspk" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="${a[a.length-1]>=a[0]?'#5cc287':'#e07a63'}" stroke-width="1.2"/></svg>`;}
function lbBuild(unis){LBINFO={};const list=[];
 unis.forEach(u=>{const s=SER[u];if(!s)return;const str=lbLast(s.a50);if(str==null)return;
  const m150=lbLast(s.a150),m200=lbLast(s.a200),a5=lbAgo(s.a50,5),mom=(a5!=null)?str-a5:0;
  const comp=0.45*str+0.25*(m150==null?str:m150)+0.15*(m200==null?str:m200)+0.15*lbClamp(50+4*mom,0,100);
  const info={u,lbl:ULBL[u]||u,str,m150,m200,mom,comp,rs:lbRS(u),spark:s.a50};
  LBINFO[u]=info;list.push(info);});
 return list;}
function lbQuad(list){const W=430,H=270,pad=26,M=Math.max(8,...list.map(x=>Math.abs(x.mom)));
 const X=v=>pad+(lbClamp(v,0,100)/100)*(W-2*pad),Y=v=>H/2-(lbClamp(v,-M,M)/M)*(H/2-pad),vx=X(50),hy=H/2;
 const grid=`<line x1="${vx}" y1="${pad-8}" x2="${vx}" y2="${H-pad+8}" stroke="#2b353e"/><line x1="${pad-8}" y1="${hy}" x2="${W-pad+8}" y2="${hy}" stroke="#2b353e"/>`+
  `<text x="${W-pad+4}" y="${pad-2}" text-anchor="end" fill="#5a8f6a" font-size="10">LEADING</text>`+
  `<text x="${pad-4}" y="${pad-2}" text-anchor="start" fill="#8a8f5a" font-size="10">IMPROVING</text>`+
  `<text x="${W-pad+4}" y="${H-pad+8}" text-anchor="end" fill="#9a6a5a" font-size="10">WEAKENING</text>`+
  `<text x="${pad-4}" y="${H-pad+8}" text-anchor="start" fill="#9a5a5a" font-size="10">LAGGING</text>`;
 const dots=list.map(x=>{const cx=X(x.str),cy=Y(x.mom),code=LBCODE[x.u]||(x.lbl||'').slice(0,4);
  return `<g onmouseenter="lbTip(event,'${x.u}')" onmousemove="lbTip(event,'${x.u}')" onmouseleave="lbHide()" style="cursor:pointer" onclick="goU('${x.u}','table')"><circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="4.5" fill="${lbCol(x.str)}" stroke="#0b0f12" stroke-width=".8"/><text x="${(cx+6).toFixed(1)}" y="${(cy+3).toFixed(1)}" fill="#7d8d99" font-size="9.5">${esc(code)}</text></g>`;}).join('');
 return `<svg viewBox="0 0 ${W} ${H}" class="lbquad" style="width:100%;height:auto">${grid}${dots}</svg>`;}
function leadBoardHTML(unis,kind,paneFn){const list=lbBuild(unis);if(!list.length)return '';
 const sel=[['m50','%>50 + mom'],['comp','Composite'],['m150','%>150'],['rs','RS vs Nifty']].map(([k,l])=>`<button class="rchip ${LMET===k?'on':''}" onclick="LMET='${k}';${paneFn}()">${l}</button>`).join('');
 const rsw=LMET==='rs'?' <span style="color:var(--dim);font-size:11px">win</span> '+[[63,'3M'],[126,'6M'],[250,'1Y']].map(([n,l])=>`<button class="rchip ${LRSW===n?'on':''}" onclick="LRSW=${n};${paneFn}()">${l}</button>`).join(''):'';
 let rows=list.slice();if(LMET==='rs')rows=rows.filter(x=>x.rs!=null);
 rows.sort((a,b)=>{const av=lbMetric(a,LMET),bv=lbMetric(b,LMET);if(av==null)return 1;if(bv==null)return -1;return bv-av;});
 let rlo=0,rhi=100;if(LMET==='rs'&&rows.length){const vs=rows.map(x=>x.rs);rlo=Math.min(0,...vs);rhi=Math.max(0,...vs);}
 const bars=rows.map(x=>{const v=lbMetric(x,LMET);let w,col,vt;
   if(LMET==='rs'){const sp=(rhi-rlo)||1;w=(v-rlo)/sp*100;col=v>=0?'#3f9a63':'#c2503c';vt=(v>=0?'+':'')+v.toFixed(1);}
   else{w=lbClamp(v,0,100);col=lbCol(v);vt=Math.round(v);}
   const d=x.mom,dc=d>0.5?'up':d<-0.5?'dn':'fl',ar=d>0.5?'▲':d<-0.5?'▼':'–';
   return `<div class="lbrow" onclick="goU('${x.u}','table')" onmouseenter="lbTip(event,'${x.u}')" onmousemove="lbTip(event,'${x.u}')" onmouseleave="lbHide()"><span class="lbl">${esc(x.lbl)}</span><div class="lbar"><div class="lbf" style="width:${w.toFixed(0)}%;background:${col}"></div></div><span class="lbv">${vt}</span><span class="lbd ${dc}">${ar}${Math.abs(d)>=0.5?Math.abs(d).toFixed(0):''}</span>${lbSpark(x.spark)}</div>`;}).join('');
 const hidden=LMET==='rs'?list.length-rows.length:0;
 const ml={m50:'bar: % &gt; 50 DMA &middot; arrow: 5-session change',comp:'0.45×%&gt;50 + 0.25×%&gt;150 + 0.15×%&gt;200 + 0.15×mom',m150:'% &gt; 150 DMA (30-week stage line)',rs:'price RS vs Nifty 50, '+(LRSW===63?'3M':LRSW===126?'6M':'1Y')}[LMET];
 return `<div class="lbsel">${sel}${rsw}</div><div class="lbwrap"><div class="lbcard"><h4>Leaders &rarr; laggards<span class="sub">${kind==='sec'?'12 sectors':'cap segments'}</span></h4>${bars}<div class="lbnote">${ml}${hidden?` &middot; ${hidden} hidden, no index price yet`:''}</div></div><div class="lbcard"><h4>Rotation map<span class="sub">strength × momentum</span></h4>${lbQuad(list)}<div class="lbnote">x: % &gt; 50 DMA &middot; y: 5-session change &middot; colour: strength</div></div></div>`;}
function lbTip(ev,u){const x=LBINFO[u];if(!x)return;const t=ftipEl();
 const rows=[['% &gt; 50 DMA',fmtp(x.str)],['5-session Δ',(x.mom>=0?'+':'')+x.mom.toFixed(1)],['% &gt; 150 DMA',fmtp(x.m150)],['% &gt; 200 DMA',fmtp(x.m200)]];
 if(x.rs!=null)rows.push(['RS vs Nifty',(x.rs>=0?'+':'')+x.rs.toFixed(1)+'%']);
 t.innerHTML=`<div class="fd">${esc(x.lbl)}</div>`+rows.filter(r=>r[1]!==''&&r[1]!=null).map(r=>`<div class="fr"><span>${r[0]}</span><b>${r[1]}</b></div>`).join('');
 t.style.opacity='1';const w=t.offsetWidth,h=t.offsetHeight;let px=ev.clientX+14,py=ev.clientY+14;
 if(px+w>innerWidth-6)px=ev.clientX-w-14;if(py+h>innerHeight-6)py=Math.max(6,innerHeight-h-6);t.style.left=px+'px';t.style.top=py+'px';}
function lbHide(){ftipEl().style.opacity='0';}

/* ---- sectors ---- */
function sectorPane(){if(!SECTS.length){document.getElementById('p-sectors').innerHTML=
  '<div class="card"><h3>Sector breadth</h3><div class="cap">Sector data has not been ingested yet. Run the pipeline with the updated ingest script to populate the twelve NSE sectoral indices.</div></div>';return}
 const rank=SECTS.map(u=>({u,r:DATA[u]?DATA[u].rows[0]:null})).filter(x=>x.r)
  .sort((a,b)=>(gv(b.r,'pct_above_50dma')||0)-(gv(a.r,'pct_above_50dma')||0));
 const top=rank.slice(0,3).map(x=>ULBL[x.u]).join(', '),bot=rank.slice(-3).map(x=>ULBL[x.u]).join(', ');
 const XMAP={};CROSS.forEach(c=>{XMAP[c.u]=c.dir});
 const rows=(m,sortSelf)=>{let R=rank;
  if(sortSelf){R=rank.slice().sort((a,b)=>(gv(b.r,m)||0)-(gv(a.r,m)||0));}
  return R.map(x=>{const v=gv(x.r,m);if(v==null)return'';
  const mk=XMAP[x.u]?`<span class="xmk ${XMAP[x.u]}">${XMAP[x.u]==='up'?'\u25b2':'\u25bc'}</span>`:'';
  return histRow(x.u,ULBL[x.u],m,v,mk)}).join('');};
 const kindLbl={fast:'10\u00d720 fast',mid:'10\u00d750',slow:'50\u00d7200 slow'};
 const cf=(typeof XKIND==='undefined')?'all':XKIND;
 const cross=CROSS.filter(c=>cf==='all'||c.kind===cf);
 const ups=cross.filter(c=>c.dir==='up'),dns=cross.filter(c=>c.dir==='dn');
 const strip=`<div class="xstrip">
   <span class="sl">Crossovers</span>
   ${['all','fast','mid','slow'].map(k=>`<button class="sb ${cf===k?'on':''}" onclick="XKIND='${k}';sectorPane()">${k==='all'?'All':kindLbl[k]||k}</button>`).join('')}
   ${cross.length?cross.slice(0,8).map(c=>`<span class="xchip ${c.dir}" title="${kindLbl[c.kind]||c.kind}">${c.dir==='up'?'\u25b2':'\u25bc'} ${c.label} <span style="opacity:.6">${kindLbl[c.kind]||''}</span> ${c.when}</span>`).join('')
     :'<span style="color:var(--dim)">none in last 3 sessions</span>'}</div>`;
 const cbnobs=[];
 if(ups.length)cbnobs.push(`<span style="color:#5cc287">Turning up: ${ups.map(c=>c.label).join(', ')}</span>`);
 if(dns.length)cbnobs.push(`<span style="color:#e07a63">Rolling over: ${dns.map(c=>c.label).join(', ')}</span>`);
 document.getElementById('p-sectors').innerHTML=`
 ${leadBoardHTML(SECTS,'sec','sectorPane')}
 ${cbnobs.length?`<div class="obs">${cbnobs.join('')}</div>`:''}
 <div class="tvsec"><span class="sl">Copy sector F&amp;O &rarr; TradingView</span>${SECTS.filter(u=>typeof FNOGRP!=='undefined'&&FNOGRP[u]).map(u=>tvChip(FNOGRP[u],ULBL[u]||u)).join(' ')||'<span style="color:var(--dim)">n/a</span>'}</div>
 ${strip}
 ${histCtl('sectorPane')}
 <div class="gridh">
  <div class="card" data-tg><h3>% above 50 DMA &middot; intermediate trend</h3>${histHead()}${rows('pct_above_50dma')}
   <ul class="blt"><li>&gt;60 participating &middot; &lt;30 being sold</li></ul></div>
  <div class="card" data-tg><h3>% above 200 DMA &middot; long-term structure</h3>${histHead()}${rows('pct_above_200dma')}
   <ul class="blt"><li>Strong here, weak on 50 DMA = correcting inside an uptrend (pullback entries)</li></ul></div>
  <div class="card" data-tg><h3>% above 10 DMA &middot; who is turning now</h3>${histHead()}${rows('pct_above_10dma','st')}
   <ul class="blt"><li>Earliest rotation tell</li><li>Rising up this list vs its 50 DMA rank = accelerating; slipping = stalling</li></ul></div>
  <div class="card" data-tg><h3>% above 20 DMA &middot; bridge between 10 and 50</h3>${histHead()}${rows('pct_above_20dma','st')}
   <ul class="blt"><li>Green on 10 and 20, amber on 50 = first leg of a turn</li></ul></div></div>
 <div class="card"><h3>Rotation read</h3><ul class="blt">
  <li>Work the four panels short to long</li>
  <li>High on 10/20, low on 50/200 = turning up: watch</li>
  <li>High on 50/200, fading on 10/20 = distribution starting</li>
  <li>All four aligned = cleanest longs</li></ul></div>`;
 document.querySelectorAll('#p-sectors .card[data-tg]').forEach(colTrack);}

/* ---- compare ---- */
function comparePane(){/* segments */
 const segStrip=(typeof SEGCROSS!=='undefined'&&SEGCROSS.length)?`<div class="xstrip"><span class="sl">Segment crossovers</span>${SEGCROSS.slice(0,8).map(c=>{const kl={fast:'10\u00d720',mid:'10\u00d750',slow:'50\u00d7200'};return `<span class="xchip ${c.dir}">${c.dir==='up'?'\u25b2':'\u25bc'} ${c.label} <span style="opacity:.6">${kl[c.kind]||''}</span> ${c.when}</span>`;}).join('')}</div>`:'';
 const M=[['pct_above_50dma','% above 50 DMA'],['pct_above_200dma','% above 200 DMA'],
  ['pct_above_10dma','% above 10 DMA'],['pct_50dma_gt_200dma','50 DMA above 200 DMA']];
 const get=(u,k)=>DATA[u]?gv(DATA[u].rows[0],k):null;
 const a=get('ALL','pct_above_50dma'),f=get('FNO','pct_above_50dma');
 const sm=get('SMALLCAP250','pct_above_50dma'),n5=get('NIFTY50','pct_above_50dma');
 const o=[];
 if(a!=null&&f!=null)o.push(`<span>F&amp;O vs ALL 50 DMA: ${f.toFixed(0)} vs ${a.toFixed(0)} (${(f-a>=0?'+':'')+(f-a).toFixed(0)})</span>`);
 if(sm!=null&&n5!=null)o.push(`<span>Smallcap vs Nifty 50: ${sm.toFixed(0)} vs ${n5.toFixed(0)} (${(sm-n5>=0?'+':'')+(sm-n5).toFixed(0)})</span>`);
 document.getElementById('p-segments').innerHTML=`${leadBoardHTML(SIZES,'seg','comparePane')}${o.length?`<div class="obs">${o.join('')}</div>`:''}<div class="tvsec"><span class="sl">Copy segment F&amp;O &rarr; TradingView</span>${SIZES.filter(u=>typeof FNOGRP!=='undefined'&&FNOGRP[u]).map(u=>tvChip(FNOGRP[u],(u==='SEC_BANK'?'Bank Nifty':u==='SEC_IT'?'Nifty IT':ULBL[u]||u))).join(' ')||'<span style="color:var(--dim)">n/a</span>'}</div>`+segStrip+
 histCtl('comparePane')+`<div class="gridh">`+M.map(([k,l])=>`<div class="card" data-tg><h3>${l}</h3>${histHead()}`+
  SIZES.map(u=>{const v=get(u,k);if(v==null)return'';return histRow(u,ULBL[u]||u,k,v)}).join('')
  +`</div>`).join('')+`</div>`;
 document.querySelectorAll('#p-segments .card[data-tg]').forEach(colTrack);}

/* ---- regime timeline ---- */
let RTW=520;  // regime timeline window; default 2 years
function parseDMY(x){const p=x.split('/');return new Date(2000+ +p[2], +p[1]-1, +p[0]);}
let RHP=126;
function regHeat(){const host=document.getElementById('p-regime');if(!host)return;
 const CODE={A:'Aggressive',N:'Normal',D:'Defensive',S:'Stand aside',R:'Recovery watch',x:'n/a'};
 const M=SER.ALL;if(!M||!M.reg)return;
 const caps=['ALL','NIFTY50','MIDCAP150','SMALLCAP250'].filter(u=>SER[u]);
 const lastA=u=>{const a=SER[u].a50;for(let i=a.length-1;i>=0;i--)if(a[i]!=null)return a[i];return -1};
 const secs=SECTS.filter(u=>SER[u]&&SER[u].reg).sort((a,b)=>lastA(b)-lastA(a));
 const dmy=s=>{const[d,m,y]=s.split('/');return new Date(2000+ +y,m-1,+d)};
 let idx=[];const n=M.d.length;
 if(RHP<=126){for(let i=Math.max(0,n-RHP);i<n;i++)idx.push(i);}
 else{const st=Math.max(0,n-RHP);for(let i=st;i<n;i++){const a=dmy(M.d[i]),b=i+1<n?dmy(M.d[i+1]):null;if(!b||b.getDay()<a.getDay()||(b-a)>4*864e5)idx.push(i);}}
 const dates=idx.map(i=>M.d[i]);
 const row=u=>{const S=SER[u],mp={};S.d.forEach((d,i)=>mp[d]=S.reg[i]);
  const lb=esc(u==='SEC_BANK'?'Bank':u==='SEC_IT'?'IT':(ULBL[u]||u));
  const cells=dates.map((d,j)=>{const c=mp[d]||'x';return `<div class="hc" data-c="${j}" data-l="${lb}" data-d="${d}" data-v="${CODE[c]}" style="background:${RCOL[CODE[c]]}"></div>`}).join('');
  const cur=CODE[mp[dates[dates.length-1]]||'x'];
  return `<div class="hl" style="cursor:pointer" onclick="goU('${u}','table')">${esc(u==='SEC_BANK'?'Bank':u==='SEC_IT'?'IT':(ULBL[u]||u))}</div>${cells}<div class="hn" style="color:${RCOL[cur]}">${cur}</div>`};
 // month ticks
 let ticks='',last='';dates.forEach((d,i)=>{const l=dmy(d).toLocaleDateString('en-GB',{month:'short'});if(l!==last){ticks+=`<span style="position:absolute;left:${(i/dates.length*100).toFixed(1)}%">${l}</span>`;last=l;}});
 // changes in last 5 sessions
 const chg=[...caps,...secs].filter(u=>{const r=SER[u].reg;return r.slice(-1)!==r.slice(-6,-5)}).map(u=>`${esc(ULBL[u]||u)} ${CODE[SER[u].reg.slice(-6,-5)]} &rarr; ${CODE[SER[u].reg.slice(-1)]}`);
 const agg=[...secs].filter(u=>SER[u].reg.slice(-1)==='A').map(u=>esc(ULBL[u]||u));
 const weak=[...secs].filter(u=>'SR'.includes(SER[u].reg.slice(-1))).map(u=>esc(ULBL[u]||u));
 const html=`<div class="card" id="regheat"><h3>Regime by universe and sector &middot; daily
  <span style="float:right;font-weight:400">${[[63,'3M'],[126,'6M'],[250,'12M (weekly)']].map(([v,l])=>`<span class="rchip${RHP===v?' on':''}" onclick="RHP=${v};regimePane()">${l}</span>`).join(' ')}</span></h3>
  <ul class="blt" style="margin-bottom:8px"><li><b>Aggressive now:</b> ${agg.join(', ')||'none'}</li><li><b>Stand aside now:</b> ${weak.join(', ')||'none'}</li><li><b>Changed in last 5 sessions:</b> ${chg.join(' &middot; ')||'none'}</li></ul>
  <div class="hm" style="grid-template-columns:110px repeat(${dates.length},minmax(0,1fr)) 110px">${caps.map(row).join('')}<div class="sep"></div>${secs.map(row).join('')}</div>
  <div style="display:grid;grid-template-columns:110px 1fr 110px"><span></span><div class="hmx">${ticks}</div></div>
  <div class="rl">${Object.keys(RCOL).filter(k=>k!=='n/a').map(k=>`<span><i style="background:${RCOL[k]}"></i>${k}</span>`).join('')}</div>
  <ul class="blt"><li>Rows: cap segments on top, then sectors strongest to weakest by % above 50 DMA</li><li>6M daily reads best on a laptop; 12M switches to weekly (last session of each week)</li><li>Hover anywhere: tracker shows that day for every row; click a name to open its table <a class="ref" onclick="jumpTo('regime','regdefs')">&#9432; regime rules</a></li></ul></div>`;
 host.insertAdjacentHTML('afterbegin',html);colTrack(document.getElementById('regheat'));}
function regimePane(){const RC=RCOL;
 let R=RUNS;
 if(RTW){let acc=0;R=[];for(let i=RUNS.length-1;i>=0;i--){R.unshift(RUNS[i]);acc+=RUNS[i].n;if(acc>=RTW)break;}}
 const tot=R.reduce((s,r)=>s+r.n,0);
 const bar=R.map(r=>`<div style="flex:${r.n};background:${RC[r.r]}" title="${r.r} · ${r.from} to ${r.to} · ${r.n} sessions"></div>`).join('');
 // month/year ticks along the axis
 let ticks='',cum=0,lastLbl='';
 R.forEach(r=>{const dt=parseDMY(r.from);const lbl=dt.toLocaleDateString('en-GB',{month:'short',year:'2-digit'});
  const mid=(cum+r.n/2)/tot*100;
  const mo=dt.getMonth();if(lbl!==lastLbl&&(tot<300||mo%3===0)){ticks+=`<span style="position:absolute;left:${((cum)/tot*100).toFixed(1)}%;transform:translateX(-1px)">${lbl}</span>`;lastLbl=lbl;}
  cum+=r.n;});
 const cur=RUNS[RUNS.length-1];
 const longest=RUNS.slice().sort((a,b)=>b.n-a.n)[0];
 const tbl=RUNS.slice().reverse().slice(0,14).map(r=>
  `<tr><td style="color:${RC[r.r]};font-weight:700">${r.r}</td><td>${r.from} &rarr; ${r.to}</td><td class="n">${r.n} sess</td></tr>`).join('');
 document.getElementById('p-regime').innerHTML=`
 <div style="margin-bottom:7px"><select id="rtw">
  <option value="120">6 months</option><option value="250">1 year</option>
  <option value="520">2 years</option><option value="0">All history</option></select></div>
 <div class="obs"><b>Key observations</b>
  <span>Now: ${cur.r}, ${cur.n} sessions</span>
  <span>Longest run: ${longest.r}, ${longest.n} sess</span>
  <span>${RUNS.length} changes / ${RUNS.reduce((s,r)=>s+r.n,0)} sessions</span></div>
 <div class="card"><h3>Regime timeline, All NSE, oldest left</h3><div class="rt">${bar}</div>
  <div class="rtx">${ticks}</div>
  <div class="rl">${Object.keys(RCOL).filter(k=>k!=='n/a').map(k=>`<span><i style="background:${RCOL[k]}"></i>${k}</span>`).join('')}</div>
  <ul class="blt"><li>Each block = one continuous run; width = length</li><li>Short alternating blocks = choppy market, signals unreliable</li><li>Long blocks = trend worth positioning behind</li></ul></div>
 <div class="rgrid"><div class="card"><h3>Recent regime runs &middot; All NSE</h3><table class="runs">${tbl}</table></div>
 <div class="card" id="regdefs"><h3>What each regime means &middot; how it is set</h3>
  <ul class="blt">
   <li><b>Inputs:</b> % of stocks above 50 DMA (<b>a50</b>) and 5-day up/down 4% ratio (<b>r5</b>)</li>
   <li><b>Computed</b> daily, for each universe separately, same rule everywhere</li></ul>
  <table class="runs" style="margin-top:8px"><tbody>
   <tr><td style="color:${RC['Aggressive']};font-weight:700">Aggressive</td><td>a50 &ge; 58 and r5 &ge; 1.0</td><td>Full size, buy breakouts in leaders</td></tr>
   <tr><td style="color:${RC['Normal']};font-weight:700">Normal</td><td>a50 45 to 58 (or &ge;58 with r5 &lt; 1)</td><td>Normal size, selective</td></tr>
   <tr><td style="color:${RC['Defensive']};font-weight:700">Defensive</td><td>a50 25 to 45</td><td>Half size, tight stops, leaders only</td></tr>
   <tr><td style="color:${RC['Stand aside']};font-weight:700">Stand aside</td><td>a50 &lt; 25</td><td>No new longs, protect capital</td></tr>
   <tr><td style="color:${RC['Recovery watch']};font-weight:700">Recovery watch</td><td>a50 &lt; 12 and r5 &ge; 1.5</td><td>Scale in as thrust confirms</td></tr>
  </tbody></table>
  <ul class="blt"><li>Sectors hold 10 to 15 stocks: they flip often. Read runs, not single days</li><li>Bands are fixed, not percentiles: long amber stretches are real</li></ul></div></div>`;
 regHeat();
 const sel=document.getElementById('rtw');if(sel){sel.value=String(RTW);sel.onchange=e=>{RTW=+e.target.value;regimePane()}}}

/* ---- trend: 10/20/50/200 DMA overlays ---- */
let TRG='sec',TRP=63,TSM=1;
const TCOL={a10:'#9fd8ef',a20:'#4c9be8',a50:'#e0b040',a200:'#d0647a'};
function stackTag(v){const[a,b,c,d]=[v.a10,v.a20,v.a50,v.a200];if([a,b,c,d].some(x=>x==null))return['n/a','#3a444d'];
 const lt=c-d,st=(a+b)/2-c;
 if(Math.min(a,b,c,d)>=70)return['Uptrend','#5cc287'];if(Math.max(a,b,c,d)<=25)return['Downtrend','#e07a63'];
 if(lt>5)return st>-8?['Uptrend','#5cc287']:['Pulling back','#d8b04f'];
 if(lt<-5)return st>8?['Turning up','#6fc3d6']:['Downtrend','#e07a63'];
 return st>8?['Turning up','#6fc3d6']:st<-8?['Rolling over','#e0905a']:['Flat / coiled','#8d9aa3'];}
function miniSVG(S,n,id){const W=270,H=112,L=S.d.length,st=Math.max(0,L-n),cnt=L-st;
 const x=i=>((i-st)/(cnt-1||1))*W,y=v=>H-4-(v/100)*(H-8);
 let g=[20,50,80].map(v=>`<line x1="0" x2="${W}" y1="${y(v)}" y2="${y(v)}" stroke="${v===50?'#45525c':'#262f37'}" stroke-dasharray="${v===50?'0':'2 3'}"/><text x="${W-2}" y="${y(v)-2}" fill="#6c7b86" font-size="9" text-anchor="end">${v}</text>`).join('');
 const sm=(k,i)=>{if(!TSM)return S[k][i];let t=0,c=0;for(let j=Math.max(0,i-4);j<=i;j++){if(S[k][j]!=null){t+=S[k][j];c++}}return c?t/c:null};
 const line=k=>{let p='';for(let i=st;i<L;i++){const v=sm(k,i);if(v==null)continue;p+=(p?'L':'M')+x(i).toFixed(1)+','+y(v).toFixed(1)}return `<path d="${p}" fill="none" stroke="${TCOL[k]}" stroke-width="${k==='a50'||k==='a200'?2.1:1.3}" stroke-opacity="${k==='a10'?0.75:1}"/>`};
 return `<div class="chartbox" id="tb_${id}" style="position:relative"><svg id="ts_${id}" viewBox="0 0 ${W} ${H}" width="100%" style="display:block">${g}${['a200','a50','a20','a10'].map(line).join('')}<line id="tc_${id}" x1="0" y1="0" x2="0" y2="${H}" stroke="#e8eef2" stroke-width="1" opacity="0"/></svg><div class="tip" id="tt_${id}"></div></div>`;}
function trendPane(){const el=document.getElementById('p-trend');
 const list=(TRG==='sec'?SECTS:SIZES).filter(u=>SER[u]);
 const lastv=(S,k)=>{for(let i=S[k].length-1;i>=0;i--)if(S[k][i]!=null)return S[k][i];return null};
 const cards=list.map(u=>{const S=SER[u],v={a10:lastv(S,'a10'),a20:lastv(S,'a20'),a50:lastv(S,'a50'),a200:lastv(S,'a200')};
  const[tg,tc]=stackTag(v);const L=S.a50.length,p10=S.a50[L-11];const sl=(v.a50!=null&&p10!=null)?v.a50-p10:null;
  return {u,v,tg,tc,sl,h:`<div class="tcard"><div class="th"><span style="cursor:pointer" onclick="goU('${u}','charts')">${esc(u==='SEC_BANK'?'Bank Nifty':u==='SEC_IT'?'Nifty IT':(ULBL[u]||u))}</span><span class="tg" style="background:${tc}">${tg}</span></div>
   <div class="tv">${['a10','a20','a50','a200'].map(k=>`<span style="color:${TCOL[k]}">${k.slice(1)}: ${v[k]!=null?Math.round(v[k]):'--'}</span>`).join('')}<span style="color:${sl>0?'#78cf9c':sl<0?'#e8897a':'#8d9aa3'}">50d slope ${sl!=null?(sl>0?'+':'')+Math.round(sl)+' /10d':''}</span></div>
   ${miniSVG(S,TRP,u)}</div>`}});
 const ord={'Uptrend':0,'Turning up':1,'Flat / coiled':2,'Pulling back':3,'Rolling over':4,'Downtrend':5,'n/a':6};
 cards.sort((a,b)=>ord[a.tg]-ord[b.tg]||(b.v.a50||0)-(a.v.a50||0));
 const cnt={};cards.forEach(c=>cnt[c.tg]=(cnt[c.tg]||0)+1);
 el.innerHTML=`<div class="card"><h3>Trend set-up &middot; % of stocks above 10 / 20 / 50 / 200 DMA
  <span style="float:right;font-weight:400">${[['sec','Sectors'],['cap','Cap segments']].map(([k,l])=>`<span class="rchip${TRG===k?' on':''}" onclick="TRG='${k}';trendPane()">${l}</span>`).join(' ')} &nbsp; <span class="rchip${TSM?' on':''}" onclick="TSM=TSM?0:1;trendPane()">Smooth 5d</span> &nbsp; ${[[63,'3M'],[126,'6M'],[250,'1Y']].map(([n,l])=>`<span class="rchip${TRP===n?' on':''}" onclick="TRP=${n};trendPane()">${l}</span>`).join(' ')}</span></h3>
  <div class="tleg">${[['a10','10 DMA (fastest)'],['a20','20 DMA'],['a50','50 DMA (regime)'],['a200','200 DMA (long trend)']].map(([k,l])=>`<span><i style="background:${TCOL[k]}"></i>${l}</span>`).join('')}</div>
  <ul class="blt">
   <li><b>Two tests:</b> trend = 50 vs 200 line &middot; momentum = average of 10 and 20 vs 50 line</li>
   <li><b style="color:#5cc287">Uptrend</b>: 50 above 200; short lines not breaking below 50</li>
   <li><b style="color:#6fc3d6">Turning up</b>: short lines rising through 50 while 50 is at or below 200. Early turn, Stage 1 to 2 watch</li>
   <li><b style="color:#d8b04f">Pulling back</b>: 50 above 200, short lines dropped below 50. Dip inside an uptrend</li>
   <li><b style="color:#e0905a">Rolling over</b> / <b style="color:#e07a63">Downtrend</b>: short lines below 50, 50 at or below 200</li>
   <li><b style="color:#8d9aa3">Flat / coiled</b>: all lines bunched mid-range. Wait for the break</li>
   <li>All lines &ge;70 = Uptrend; all &le;25 = Downtrend, whatever the order</li>
   <li><b>Now:</b> ${Object.entries(cnt).map(([k,v])=>`${k} ${v}`).join(' &middot; ')}</li>
   <li>Sorted by set-up, then strength &middot; hover a chart to track values &middot; click a name for its full chart</li></ul></div>
  <div class="twrap">${cards.map(c=>c.h).join('')}</div>`;
 list.forEach(u=>{const S=SER[u],L=S.d.length,st=Math.max(0,L-TRP),f=v=>v==null?'--':Math.round(v)+'%';
  wireTip('tb_'+u,'ts_'+u,'tc_'+u,'tt_'+u,L-st,i=>[['Date',S.d[st+i]],['10 DMA',f(S.a10[st+i])],['20 DMA',f(S.a20[st+i])],['50 DMA',f(S.a50[st+i])],['200 DMA',f(S.a200[st+i])]]);});}

/* ---- scanner ---- */
function scannerPane(){const d=DATA[U],iso=d.rows[0][ISO_],L=LISTS[iso]&&LISTS[iso][U];
 const el=document.getElementById('p-scanner');
 if(!L){el.innerHTML=`<div class="card"><h3>Momentum scanner</h3><div class="cap">Stock lists for ${iso} are not bundled in this file.
  Lists are kept for the last 90 sessions in the repo and load on demand when you click a table cell.</div></div>`;return}
 const S=k=>new Set(L[k]||[]);
 const up4=S('up4'),hi=S('hi52'),u25=S('up25'),u25q=S('up25q'),u20=S('up20_5d'),ext=S('ext50');
 const score={};const add=(s,w,tag)=>s.forEach(x=>{score[x]=score[x]||{n:0,t:[]};score[x].n+=w;score[x].t.push(tag)});
 add(up4,1,'4%');add(hi,2,'52wH');add(u25,1,'25%m');add(u25q,1,'25%q');add(u20,2,'20%5d');add(ext,1,'ext');
 const hits=Object.entries(score).filter(([,v])=>v.n>=3).sort((a,b)=>b[1].n-a[1].n).slice(0,60);
 el.innerHTML=`<div class="obs"><b>Key observations</b>
  <span>${hits.length} names clear the multi-signal filter on ${iso}</span>
  <span>Universe: ${ULBL[U]||U}</span>
  <span>Ranked by how many bullish screens each name appears in</span></div>
 <div class="card"><h3>Momentum scanner, names appearing in three or more bullish screens</h3>
  ${hits.length?`<div style="margin-bottom:7px">${tvChip(hits.map(([s])=>s),'Scanner')}</div><div class="sc">${hits.map(([s,v])=>`<div class="si"><b>${s}</b><span>${v.t.join(' · ')}</span></div>`).join('')}</div>`
   :'<div class="cap">No names clear the filter today. That is itself information: momentum is not concentrating.</div>'}
  <div class="cap"><b style="color:#aab8c2">How to use</b><ul class="blt">
   <li>Starting list, not a buy list</li>
   <li>Each name is confirmed across several timeframes: where continuation is likeliest</li>
   <li>Heaviest weight: 52-week highs and 20% in 5 days (scarcest signals)</li>
   <li>Check yourself: liquidity, news vs technical move, stop placement</li>
   <li><b>ext</b> tag = already &gt;15% above 50 DMA: higher drawdown risk</li>
   <li>Works in broad uptrends; false positives in distribution <a class="ref" onclick="jump('regime')">&#9432; Regime</a></li></ul></div></div>`}

/* ---- guide ---- */
function verdict(A,greens,reds){
 const r=A.regime;
 if(r==='Aggressive')return['PRESS','#3f9a63','Full size. Buy breakouts in leading sectors.'];
 if(r==='Recovery watch')return['SCALE IN','#3f7a8a','Washout turning up. Add as thrust confirms.'];
 if(r==='Stand aside')return['STAND ASIDE','#c2503c','No new longs. Protect capital.'];
 if(r==='Defensive')return['TRIM','#d8875a','Half size. Tighten stops. Leaders only.'];
 // Normal: tilt by checklist
 if(greens>=reds*2)return['HOLD, LEAN LONG','#5b8f3f','Standard size. Selective new risk on greens.'];
 if(reds>greens)return['HOLD, DEFENSIVE','#d8875a','Standard-to-half size. Wait for confirmation.'];
 return['HOLD','#9c9a30','Standard size. Be selective.'];}
function regimeBadge(){const A=ACTIONS;const b=document.getElementById('rbadge');if(!b||!A)return;
 b.textContent=A.regime;b.style.background=RCOL[A.regime]||'#3a444d';
 b.style.color=(A.regime==='Normal'||A.regime==='Defensive')?'#1a1205':'#08110c';}
function refreshReminder(){const F=(typeof FW!=='undefined')?FW:{};
 if(!F.built)return `<div class="rmd"><b>Framework data not loaded.</b> Upload your Screener CSVs to <code>frameworks/</code> in the repo. See the refresh checklist in Reference.</div>`;
 const built=new Date(F.built),days=Math.floor((Date.now()-built)/86400000);
 const ss=F.superstar_present?'':' &middot; superstar list not yet added (placeholder)';
 if(days>=90)return `<div class="rmd on"><b>&#9888; Framework data is ${days} days old.</b> Refresh your Screener exports (and superstar list), fundamentals update each results season. See the checklist in Reference.${ss}</div>`;
 if(!F.superstar_present)return `<div class="rmd soft">Framework data ${days}d old &middot; superstar list not yet added (placeholder, optional).</div>`;
 return '';}
function changesStrip(){const C=(typeof CHANGES!=='undefined')?CHANGES:{};
 if(!C.changes||!C.changes.length)return `<div class="chgstrip quiet"><span class="cl">What changed</span><span style="color:var(--dim)">Quiet since ${C.prev_asof||'last run'} \u2014 nothing material moved</span></div>`;
 const bk={invest:'#6f9fd8',trade:'#d8b34a',both:'#6fd39a'};
 return `<div class="chgstrip"><span class="cl">What changed</span>${C.changes.map(c=>
  `<span class="chip2" style="border-color:${bk[c.book]||'#555'}"><b style="color:${bk[c.book]||'#999'}">${c.tag}</b> ${c.msg}</span>`).join('')}</div>`;}

function narrativeRead(){
 const A=(typeof ACTIONS!=='undefined')?ACTIONS:{};
 const T=(typeof TRADER!=='undefined')?TRADER:{};
 const v=(T.index&&T.index.vix)||{};
 const nifty=(T.index&&T.index.indices||[]).find(i=>i.tag==='NIFTY50')||{};
 const prim=A.primary==='Liquid'?'LIQUID':'ALL';
 const g=(typeof DATA!=='undefined')?DATA[prim]:null;
 if(!g||!g.rows||!g.rows.length)return '';
 const rows=g.rows; const r0=rows[0];
 const a50=gv(r0,'pct_above_50dma'),a10=gv(r0,'pct_above_10dma');
 // 5-session 10DMA trend
 let a10trend='';
 if(rows.length>=5){const now=gv(rows[0],'pct_above_10dma'),then=gv(rows[4],'pct_above_10dma');
  if(now!=null&&then!=null){const d=now-then; a10trend=d>=6?'recovering':d<=-6?'rolling over':'flat';}}
 const net4=gv(r0,'net_4pct');
 // small caps
 const sc=(typeof DATA!=='undefined'&&DATA.SMALLCAP250)?gv(DATA.SMALLCAP250.rows[0],'pct_above_50dma'):null;
 // regime words
 const reg=A.regime||'Normal';
 const trendWord=a10trend||'flat';
 const invB=[`Regime <b>${reg}</b>`,`${A.primary||prim}: ${a50!=null?a50.toFixed(0):'--'}% above 50 DMA`,`Short-term (10 DMA ${a10!=null?a10.toFixed(0):'--'}%): ${trendWord}`,`Net 4% movers: ${net4>0?'+':''}${net4}`];
 if(sc!=null)invB.push(`Small-caps ${sc.toFixed(0)}%${sc<45?' (soft spot)':''}`);
 invB.push(`<b>Read:</b> ${reg==='Aggressive'?'press exposure':reg==='Defensive'||reg==='Stand aside'?'stay defensive':'hold, be selective'}`);
 const vixWord=v.ivrank==null?'':v.ivrank<=20?'options very cheap':v.ivrank<=35?'options cheap':v.ivrank>=70?'options rich':'vol mid-range';
 const fired=(T.fno&&T.fno.fired)||[];const trdB=[];
 if(v.level!=null){
  const nsg={squeeze:'coiled, tight range',expansion:'range already wide',normal:'average range'}[nifty.state]||'';
  trdB.push(`India VIX ${v.level} &middot; IV rank ${v.ivrank} &middot; ${vixWord}`);
  trdB.push(`Nifty: ${nifty.state||'--'}${nsg?' ('+nsg+')':''}`);
  const cheapCoil=v.ivrank!=null&&v.ivrank<=35&&nifty.state==='squeeze';
  if(cheapCoil&&a10trend==='recovering')trdB.push('<b>Set-up:</b> cheap vol + coil + firming breadth. Own optionality');
  else if(cheapCoil)trdB.push('<b>Set-up:</b> cheap vol + coil. Own optionality');
  else if(v.ivrank>=70)trdB.push('<b>Set-up:</b> rich vol. Sell premium into strength');
  if(v.exp_move_1w_pts)trdB.push(`Expected 1-week move &plusmn;${v.exp_move_1w_pts} pts`);
  if(fired.length)trdB.push(`Squeeze fires: ${fired.length} F&amp;O stock${fired.length>1?'s':''} broke a tight range`);
 }
 return `<div class="mread"><div class="mrg">
   <div><h5>Investing</h5><ul class="blt">${invB.map(x=>`<li>${x}</li>`).join('')}</ul></div>
   ${trdB.length?`<div><h5>Trading</h5><ul class="blt">${trdB.map(x=>`<li>${x}</li>`).join('')}</ul></div>`:''}</div>
   <div class="mr-cap">Auto read &middot; ${g.asof||''} &middot; research, not advice &middot; <a class="jl" onclick="jump('today')">Today &rarr;</a></div>
 </div>`;
}

function insightsPanel(A,greens,reds){
 // succinct cross-book read, keyword style, auto-generated
 const T=(typeof TRADER!=='undefined')?TRADER:{},v=(T.index&&T.index.vix)||{};
 const nifty=(T.index&&T.index.indices||[]).find(i=>i.tag==='NIFTY50')||{};
 const pr=DATA[A.primary==='Liquid'?'LIQUID':'ALL'],row=pr?pr.rows[0]:null;
 const a10=row?gv(row,'pct_above_10dma'):null,a50=row?gv(row,'pct_above_50dma'):null;
 const inv=[],trd=[],cross=[];
 // investing keywords
 if(a50!=null)inv.push(`50 DMA ${a50.toFixed(0)}%`);
 if(a10!=null&&a50!=null){const g=a10-a50;inv.push(g<-10?`short-term soft (${g.toFixed(0)})`:g>10?`short-term hot (+${g.toFixed(0)})`:'short-term neutral');}
 inv.push(A.regime==='Aggressive'?'press':A.regime==='Defensive'||A.regime==='Stand aside'?'defend':'selective');
 // trading keywords
 if(v.ivrank!=null)trd.push(v.ivrank<=30?`options cheap (IVR ${v.ivrank})`:v.ivrank>=70?`options rich (IVR ${v.ivrank})`:`vol mid (IVR ${v.ivrank})`);
 if(nifty.state)trd.push(`Nifty ${nifty.state}`);
 if(v.exp_move_1w_pts)trd.push(`\u00b11wk \u2248${v.exp_move_1w_pts} pts`);
 const fired=(T.fno&&T.fno.fired)||[];if(fired.length)trd.push(`${fired.length} coil fires`);
 // cross-book synthesis
 const weakening=a10!=null&&a50!=null&&(a10<a50-8);
 const cheapCoil=v.ivrank!=null&&v.ivrank<=30&&nifty.state==='squeeze';
 if(weakening&&cheapCoil)cross.push('Breadth leaking + cheap vol + Nifty coiled \u2014 calm before a move. Invest: hold/trim. Trade: own optionality, watch fires.');
 else if(cheapCoil)cross.push('Cheap vol + Nifty coiled \u2014 expansion setup loading. Own optionality over selling premium.');
 else if(A.regime==='Aggressive'&&v.ivrank>=70)cross.push('Strong breadth + rich vol \u2014 favour selling premium into strength.');
 return `<div class="insights">
  <div class="ins"><span class="il" style="color:#6f9fd8">INVEST</span> ${inv.join(' \u00b7 ')} <a class="jl" onclick="jump('screen')">screen &rarr;</a></div>
  <div class="ins"><span class="il" style="color:#d8b34a">TRADE</span> ${trd.join(' \u00b7 ')} ${trd.length?`<a class="jl" onclick="jump('trader')">trader tab &rarr;</a>`:''}</div>
  ${cross.length?`<div class="ins cross"><span class="il" style="color:#6fd39a">READ</span> ${cross.join(' ')}</div>`:''}
 </div>`;}
function todayPane(){const A=ACTIONS;const el=document.getElementById('p-today');
 if(!A||!A.checks){el.innerHTML='<div class="card"><h3>Today</h3><div class="cap">No data.</div></div>';return}
 const dot=s=>`<span style="display:inline-block;width:9px;height:9px;border-radius:50%;background:${s==='green'?'#3f9a63':s==='amber'?'#d8b34a':'#c2503c'};margin-right:7px;vertical-align:0"></span>`;
 const checks=A.checks.map(c=>`<tr><td style="width:22px">${dot(c.s)}</td><td style="font-weight:600">${c.k}</td><td style="color:#aab8c2">${c.d}</td></tr>`).join('');
 const greens=A.checks.filter(c=>c.s==='green').length,reds=A.checks.filter(c=>c.s==='red').length;
 const lean=reds>greens?'risk-off, protect capital':greens>=reds*2?'constructive, press advantage':'mixed, stay selective';
 let rot='';
 if(A.rotation&&A.rotation.lead){
  rot=`<div class="card"><h3>Sector rotation, where to fish</h3>
   <div class="cr"><span class="cn" style="color:#5cc287">Leading</span><span style="color:#aab8c2">${A.rotation.lead.map(x=>x[0]+' '+x[1].toFixed(0)+'%').join(' &middot; ')}</span></div>
   <div class="cr"><span class="cn" style="color:#e07a63">Lagging</span><span style="color:#aab8c2">${A.rotation.lag.map(x=>x[0]+' '+x[1].toFixed(0)+'%').join(' &middot; ')}</span></div>
   <div class="cap">Momentum setups work best in leading sectors. Avoid fighting the laggards even with a good stock thesis; breadth is against you there.</div></div>`;}
 const ex=A.extremes&&A.extremes.length?`<div class="note">${A.extremes.join('<br>')}</div>`:'';
 const [vw,vc,vs]=verdict(A,greens,reds);
 // live flags from latest primary row
 const pr=DATA[A.primary==='Liquid'?'LIQUID':'ALL'];
 const flags=pr?pr.rows[0][F_]:[];
 const flagHtml=flags.length?flags.map(f=>`<span class="fl ${f.split(' ')[0]}">${f}</span>`).join(' '):'<span style="color:var(--dim)">none</span>';
 // crossovers
 const ups=(typeof CROSS!=='undefined'?CROSS:[]).filter(c=>c.dir==='up'),dns=(typeof CROSS!=='undefined'?CROSS:[]).filter(c=>c.dir==='dn');
 el.innerHTML=`
 <div class="txsh" style="margin-top:4px"><h3>Deeper detail</h3></div>
 ${refreshReminder()}
 ${changesStrip()}
 ${ex}
 <div class="grid2">
  <div class="card"><h3>Checklist</h3><table class="runs"><tbody>${checks}</tbody></table>
   <div class="cap" style="margin-top:6px">Mechanical read, not a recommendation. <a class="jl" onclick="jump('guide')">what do these mean? &rarr;</a></div></div>
  <div class="card"><h3>Sector rotation &amp; flags</h3>
   ${A.rotation&&A.rotation.lead?`<div class="cr"><span class="cn" style="color:#5cc287">Fish here</span><span style="color:#aab8c2">${A.rotation.lead.map(x=>x[0]+' '+x[1].toFixed(0)+'%').join(' &middot; ')}</span></div>
   <div class="cr"><span class="cn" style="color:#e07a63">Avoid</span><span style="color:#aab8c2">${A.rotation.lag.map(x=>x[0]+' '+x[1].toFixed(0)+'%').join(' &middot; ')}</span></div>`:''}
   ${ups.length?`<div class="cr"><span class="cn" style="color:#5cc287">Turning up</span><span style="color:#aab8c2">${ups.map(c=>c.label).join(', ')}</span></div>`:''}
   ${dns.length?`<div class="cr"><span class="cn" style="color:#e07a63">Rolling over</span><span style="color:#aab8c2">${dns.map(c=>c.label).join(', ')}</span></div>`:''}
   <div class="cr"><span class="cn">Live flags</span><span>${flagHtml}</span></div>
   ${(typeof STOCKS!=='undefined'&&STOCKS.n_strict)?`<div class="cr"><span class="cn" style="color:#6fd39a">Stage-2 names</span><span style="color:#aab8c2">${STOCKS.n_strict} pass strict template &nbsp;<a class="jl" onclick="jump('screen')">screen &rarr;</a></span></div>`:''}
   <div class="cap" style="margin-top:6px"><a class="jl" onclick="jump('sectors')">full sector view &rarr;</a> &nbsp; <a class="jl" onclick="jump('scanner')">momentum scanner &rarr;</a></div></div>
 </div>
 <div class="card" style="margin-bottom:9px"><h3>Notes &amp; reminders</h3>
  <div class="cap" style="line-height:1.65">
   <b>Calibration.</b> Fade and burst thresholds are India-tuned on this store. The ATR-based ones (extension, run gate, squeeze) are regime-robust; the fixed-percent burst and breadth ratios were set on a mostly-rising sample, so re-check once a strong up-leg is in the record (see <a class="jl" onclick="jump('reference')">Reference &rarr;</a>). F&amp;O conviction here is a ranking, not an entry: your chart and the option chain make the trade.<br>
   <b>Parked builds.</b> Commodities (gold, silver, crude on MCX) for the opportunity engine; architecture (price store out of git, GitHub Pages, precomputed signals.json). Say the word to pick these up.
  </div></div>
 <div class="gs"><h4>How serious Indian breadth traders act on this</h4>
  <table><tbody>
   <tr><td>Regime sets exposure</td><td>Aggressive full, Normal standard, Defensive half, Stand aside cash &nbsp;<a class="jl" onclick="jump('regime')">Regime &rarr;</a></td></tr>
   <tr><td>Only add on green checklist</td><td>Three or more greens before pressing new risk</td></tr>
   <tr><td>Fish in leading sectors</td><td>Breakouts where sector breadth &gt; 60% &nbsp;<a class="jl" onclick="jump('sectors')">Sectors &rarr;</a></td></tr>
   <tr><td>Trim into froth</td><td>Ext &gt; 35% or 50%/month &gt; 20: scale out &nbsp;<a class="jl" onclick="jump('table')">Table &rarr;</a></td></tr>
   <tr><td>Buy washouts, not tops</td><td>Act on defensive extremes and Zweig thrusts &nbsp;<a class="jl" onclick="jump('charts')">Charts &rarr;</a> <a class="jl" onclick="jump('guide')">what&rsquo;s a defensive extreme? &rarr;</a></td></tr>
   <tr><td>Divergence tightens stops</td><td>Bear div is not a sell: raise stops on open longs</td></tr>
  </tbody></table></div>`;}

function referencePane(){document.getElementById('p-reference').innerHTML=`
 <div class="gs" style="grid-column:1/-1;border-color:#a07a30"><h4 style="color:#e0c68a">Framework refresh checklist, every quarter</h4>
  <dl><dt>Why quarterly</dt><dd>The Playbook frameworks are fundamental screens (ROCE, EPS growth, Piotroski, cash conversion). Fundamentals only move when results are declared, which is quarterly in India. So refresh a few weeks after each results season, once reporting is largely complete: <b>mid-Feb</b> (Q3), <b>mid-May</b> (Q4/annual, the most important), <b>mid-Aug</b> (Q1), <b>mid-Nov</b> (Q2). The dashboard shows a red reminder once the data passes 90 days.</dd>
  <dt>How to refresh</dt><dd>1. In Screener, re-run each of your 8 saved screens and export the CSV. 2. In the repo, open <code>frameworks/</code>, click each file, pencil icon, select-all, delete, paste the new CSV, commit. Same method you used to upload them. 3. The bridge updates on the next pipeline run; the red reminder clears automatically.</dd>
  <dt>The 8 frameworks</dt><dd>Coffee Can, Consistent Compounder, GARP, Cash-is-King, Peter Lynch, Vijay Malik, Piotroski, 100-Bagger.</dd>
  <dt>Superstar list (placeholder)</dt><dd>Not yet active. When the superstar-tracker can export a symbol list, save it as <code>frameworks/superstar.csv</code> with an <code>NSE Code</code> column and it maps automatically alongside the others, on the same quarterly cadence. Until then this slot is a documented placeholder.</dd>
  <dt>Keep the header row</dt><dd>Each CSV must keep its <code>NSE Code</code> column header. The bridge reads that column; nothing else in the file matters to it.</dd></dl></div>
 <div class="gs"><h4>Primary sources on this methodology</h4><table class="two"><tbody>
  <tr><td>Stockbee Market Monitor page</td><td>stockbee.blogspot.com/p/mm.html</td></tr>
  <tr><td>Using breadth to avoid crashes (2011)</td><td>stockbee.blogspot.com/2011/08/how-to-use-market-breadth-to-avoid.html</td></tr>
  <tr><td>Open-source implementation, backtested regimes</td><td>github.com/dcimring/stockbee-dashboard</td></tr>
  <tr><td>Nitin R, Chartink build (your workbook&rsquo;s origin)</td><td>finallynitin.substack.com/p/stockbee-market-monitor</td></tr>
  <tr><td>Bonde on edge (video)</td><td>Investors Underground, &ldquo;How to Find Your Edge with Pradeep Bonde&rdquo;</td></tr>
  <tr><td>Martin Zweig, Breadth Thrust (book)</td><td>Winning on Wall Street</td></tr>
  <tr><td>Stan Weinstein, 30-week stage analysis</td><td>Secrets for Profiting in Bull and Bear Markets</td></tr>
  <tr><td>Gregory Morris, the breadth reference (book)</td><td>The Complete Guide to Market Breadth Indicators</td></tr>
  <tr><td>Stage Analysis, 50/150/200 and 30-week breadth, weekend videos</td><td>stageanalysis.net</td></tr>
  <tr><td>Plain-English breadth primer</td><td>thetrading.tools/market-breadth</td></tr>
 </tbody></table>
 <h4 style="margin-top:10px">Watch (high-value videos)</h4>
 <dl>
  <dt>Moving-average breadth, how to read participation (David Keller, StockCharts TV)</dt><dd>youtube.com/watch?v=INF6jADMrGM</dd>
  <dt>Understanding the Stockbee Market Monitor for swing trading</dt><dd>youtube.com/watch?v=XMtlW9ZuU0M</dd>
  <dt>Stockbee, using breadth to avoid crashes (article, the method in the author&rsquo;s words)</dt><dd>stockbee.blogspot.com/p/mm.html</dd>
  <dt>Channels worth subscribing</dt><dd>StockCharts TV (Keller, breadth and stage), Stage Analysis (30-week, stageanalysis.net), Trade With Trend (Raunak Agarwal, India price-action)</dd>
 </dl></div>
 <div class="gs"><h4>Next phase build (backlog, nothing running yet)</h4>
  <dl>
   <dt>Data tasks (quick)</dt><dd>Run the index-backfill to light up the Nifty IT context row. Add froth and 50%/month names as their own TradingView chips.</dd>
   <dt>Engine upgrades (Qullamaggie, Raunak)</dt><dd>ADR% filter and column (rank momentum by daily range, 4%+ floor); a parabolic-short class (3+ up days, extended, tradable in any regime); breakout base-quality (a prior 30 to 100% move then a 2 to 8 week contraction on volume); a 1/3/6-month top-performers leaders view; volume dry-up on pullbacks; Bullish Percent Index as a second market gauge.</dd>
   <dt>Opportunity scope</dt><dd>Commodities on MCX (gold, silver, crude) in the engine.</dd>
   <dt>Analytics (optional)</dt><dd>A standalone base-rate event log with forward returns; a divergence base-rate table; a dedicated Nifty overlay on the regime timeline (the participation chart already carries one).</dd>
   <dt>Architecture</dt><dd>Move the price store out of git (git-lfs or de-commit); GitHub Pages to view without re-rendering; a small precomputed signals.json; a "what skipped, what is stale" line in validation.</dd>
   <dt>Ops (minor)</dt><dd>Try an odd cron minute (~14:07 UTC) to cut the GitHub scheduler delay. Consider removing the Scanner tab (redundant with Opportunities).</dd>
   <dt>Learning</dt><dd>Turn the dashboard into a narrated learning video (script ready to write on request).</dd>
   <dt>Tracked separately</dt><dd>Superstar / FII / DII quarterly tracker, moved to its own chat and the /superstar-tracker skill.</dd>
  </dl></div>
 <div class="gs"><h4>The single most important idea</h4>
  <dl><dd>Breadth is most useful at extremes and close to noise between them. The 5-day ratio reaching an extreme is the actionable event, not the day-to-day wiggle. There is an asymmetry worth burning in: extremely bearish breadth is a reliable bullish signal, while extremely bullish breadth has a poor record of calling tops, because tops are gradual and bottoms are violent. Use breadth to add risk after washouts and to trim risk gradually, never to time exits precisely.</dd></dl></div>
 <div class="gs"><h4>India calibration, measured on this store</h4><table class="two"><tbody>
  <tr><td>Daily sigma (all NSE)</td><td>2.82%</td></tr>
  <tr><td>4% up movers, median day</td><td>4.9% of universe</td></tr>
  <tr><td>Bonde&rsquo;s US thrust bar</td><td>4.2%, below the Indian median</td></tr>
  <tr><td>India daily tier added</td><td>6% (fires 2.6% of days)</td></tr>
  <tr><td>25%/month</td><td>transfers well (2.3%)</td></tr>
  <tr><td>50%/month</td><td>transfers almost exactly (0.26% vs US 0.28%)</td></tr>
  <tr><td>25%/quarter (US)</td><td>over-fires in India (5.6%)</td></tr>
  <tr><td>India quarter tier added</td><td>35%/65d (3.1%)</td></tr>
 </tbody></table>
  <div class="cap">History now spans 2019 to present (1,900+ sessions) including the 2020 COVID crash and the 2022 correction, so the washout and thrust readings are measured against real drawdowns, not just a rising sample. The base rates in the top signal panel are computed on this full record. Still a small number of extreme events, so weight them rather than worship them.</div></div>
 <div class="gs"><h4>India calibration: what is applied, and when to re-check</h4>
  <dl>
   <dt>India-specific thresholds</dt><dd>4% single-day mover (US uses 4.2%, below the Indian median); 5.0 and 0.5 five-day ratio extremes (US uses 2.0); T2108, the 6% daily tier and the 35%/65d quarter tier, all measured on this store; the 4% ADR floor (Bonde) for momentum; and the F&amp;O and NSE sector universes. The opportunity engine adds ATR-based extension and an ATR-normalised run gate that self-adjust to the volatility regime.</dd>
   <dt>Regime-robust vs not</dt><dd>ATR-based signals hold across regimes by construction: the 2.5-ATR stretch fires on 9 to 14% of stock-days in every year from 2019, including the 2020 crash. Fixed-percent gates (the 4% burst, the breadth ratios) do not self-adjust and were set on a mostly-rising 2024-onward sample.</dd>
   <dt>Re-check cadence</dt><dd>Re-measure the fixed-percent thresholds every 6 months, and after any regime change (a crash, or a turn from a rising to a falling market), because a 4% move means less when volatility is high. The ATR-based thresholds need no periodic tuning. This is the trading equivalent of the quarterly framework refresh above.</dd>
   <dt>Still missing, next phase</dt><dd>A per-stock ADR filter and ranking (Qullamaggie), a parabolic-short class, breakout base-quality (a prior 30 to 100% move then a 2 to 8 week contraction), and volume dry-up on pullbacks (Raunak Agarwal). Queued.</dd>
  </dl></div>
 <div class="gs"><h4>Momentum school: how breakout traders use this</h4>
  <dl><dt>Qullamaggie, the market filter</dt><dd>His only top-down rule: when the 10-day and 20-day are sloping down and breakouts keep failing, go to cash or trade small. On this dashboard that is the % above 10 DMA and 20 DMA lines rolling over together, and the Net 4% bars turning persistently red. He does not trade breakouts into weak breadth.</dd>
  <dt>Where he fishes</dt><dd>Only in leading groups. The Sectors tab, ranked by 10 and 20 DMA, is that filter. He buys the top 1-2% of performers surfing their 10/20 DMA, never below the 50 DMA, so a name in the Scanner tab tagged 52wH and up-in-5d, in a top-3 sector, is his archetype.</dd>
  <dt>Episodic Pivots</dt><dd>Gap-ups above 10% on heavy volume after a catalyst. Your U10 column is the daily count of these; a rising U10 in a strong regime means EP setups are firing across the market.</dd>
  <dt>Minervini, breadth confirmation</dt><dd>His Stage-2 template wants the broad market in a confirmed uptrend before pressing risk, and stacked moving averages (50 above 150 above 200) on individual names. The MA structure columns are the market-wide version of that stacking check.</dd>
  <dt>Weinstein, the 30-week line</dt><dd>Stage analysis turns on the 30-week MA. <b>Now live</b> as the 150-day (30-week) bar in the DMA gauge, sitting between the 50 and 200 DMA reads as the intermediate stage gauge. A rising 30-week line with price above it is Stage 2 (advance); a falling one with price below is Stage 4 (decline).</dd></dl></div>`;}

function guidePane(){document.getElementById('p-guide').innerHTML=`
 <div class="note"><ul class="blt" style="margin:0">
  <li><b>Part 1:</b> what each tab shows &middot; <b>Part 2:</b> concepts used everywhere</li>
  <li>Use breadth at extremes, not the middle</li>
  <li>Very bearish breadth marks bottoms well; very bullish breadth marks tops poorly</li></ul></div>

 <div class="txsh"><h3>Part 1 &middot; How each tab reads</h3></div>
 <div class="gd">
  <div class="gs"><h4>Today</h4><table><tbody>
   <tr><td>Status strip</td><td>Regime &middot; All NSE % &gt;50 DMA &middot; VIX &middot; Nifty &middot; 52W highs/lows + TV copy</td></tr>
   <tr><td>What matters</td><td>Headline &middot; Claude note &middot; Do bullets &middot; flip triggers. Read first</td></tr>
   <tr><td>Signals firing</td><td>Flags by universe &middot; rule, meaning, source &middot; click to open</td></tr>
   <tr><td>Regime tiles</td><td>6 core universes &middot; % &gt;50 DMA &middot; 5d change &middot; posture</td></tr>
   <tr><td>Signals strip</td><td>5 base-rate signals &middot; firing or not &middot; track record</td></tr>
   <tr><td>Sector heat</td><td>12 sectors by % &gt;50 DMA, strongest first</td></tr>
   <tr><td>F&amp;O posture</td><td>Index lean &middot; vol &middot; ranked long/short/fade &middot; TV copy</td></tr>
  </tbody></table></div>
  <div class="gs"><h4>Opportunities</h4><table><tbody>
   <tr><td>Long / Short / Fade</td><td>Ranked single-stock F&amp;O ideas &middot; fade = counter-trend, capped lower</td></tr>
   <tr><td>Conviction</td><td>High / Med / Low = setup-quality rank. <b>Not a win-rate</b></td></tr>
   <tr><td>NEW / CONT</td><td>First appearance vs carried over &middot; session selector for past days</td></tr>
  </tbody></table></div>
  <div class="gs"><h4>Trader</h4><table><tbody>
   <tr><td>India VIX</td><td>Level &middot; IV rank &middot; IV percentile &middot; VRP &middot; 1-week move</td></tr>
   <tr><td>Index state</td><td>Squeeze = coiled &middot; Expansion = moving &middot; Normal = average</td></tr>
   <tr><td>Squeeze scan</td><td>Most coiled F&amp;O stocks &middot; fired = coil broke &middot; &plusmn;8% movers</td></tr>
  </tbody></table></div>
  <div class="gs"><h4>Screen &middot; Scanner</h4><table><tbody>
   <tr><td>Screen</td><td>Stage-2 leaders ranked by RS &middot; playbook overlap &middot; TV copy</td></tr>
   <tr><td>Stage</td><td>1 basing &middot; 2 advancing (buy) &middot; 3 topping &middot; 4 declining (avoid/short)</td></tr>
   <tr><td>Scanner</td><td>Names in 3+ bullish screens &middot; a watchlist, not a buy list</td></tr>
  </tbody></table></div>
  <div class="gs"><h4>Sectors &middot; Segments</h4><table><tbody>
   <tr><td>Bars</td><td>Today&rsquo;s % above 10/20/50/200 DMA</td></tr>
   <tr><td>History strip</td><td>Same metric each session, 3M/6M/1Y &middot; hover to track</td></tr>
   <tr><td>&Delta;</td><td>Change over the window</td></tr>
   <tr><td>Crossovers</td><td>Recent 10&times;20, 10&times;50, 50&times;200 breadth crosses</td></tr>
  </tbody></table></div>
  <div class="gs"><h4>Trend &middot; Regime &middot; Charts</h4><table><tbody>
   <tr><td>Trend</td><td>10/20/50/200 DMA lines per sector &middot; set-up tag</td></tr>
   <tr><td>Regime</td><td>Daily regime heatmap by universe &middot; timeline &middot; runs &middot; rules</td></tr>
   <tr><td>Charts</td><td>Breadth trend + participation vs price &middot; D/W/M &middot; tracker</td></tr>
   <tr><td>Table</td><td>Every metric, every session &middot; click a count for its stock list</td></tr>
  </tbody></table></div>
 </div>

 <div class="txsh"><h3>Part 2 &middot; Concepts and definitions (apply across tabs)</h3></div>

 <div class="gs" style="grid-column:1/-1"><h4>The signals table, column by column</h4>
  <table><tbody>
   <tr><td style="width:120px">Now</td><td>Whether the signal is firing today. "not firing" = dash.</td></tr>
   <tr><td>n</td><td>How many times it has fired since 2019, de-clustered, so a multi-day washout counts once, not five times.</td></tr>
   <tr><td>+X%</td><td>Median Nifty return 60 sessions after the signal fired.</td></tr>
   <tr><td>hit%</td><td>Share of those events where Nifty was higher 60 days later.</td></tr>
  </tbody></table>
  <div class="cap" style="margin:4px 0 7px">Shown on: the <a class="jl" onclick="jump('today')">Today</a> tab (Signals strip) and the top action panel on every other tab.</div>
  <table style="margin-top:4px"><thead><tr><th style="width:118px">Signal</th><th style="width:28%">Condition (as the dashboard computes it)</th><th style="width:16%">Base rate 2019+</th><th>Example action / trade</th></tr></thead><tbody>
   <tr><td>Washout &lt;12%</td><td>% above 50 DMA falls below 12 (seller capitulation)</td><td>n20 &middot; +10% &middot; 90%</td><td>Accumulate in tranches, do not chase. Index: buy Nifty on a reversal bar or a bull call spread. Stocks: start Stage-1 basers.</td></tr>
   <tr><td>Washout+Thrust</td><td>A washout, then a thrust day (within ~10 sessions)</td><td>n4 &middot; +13% &middot; 100%</td><td>Strongest long. Add on strength: long Nifty future or bull call spread; buy leaders breaking out of bases.</td></tr>
   <tr><td>Thrust</td><td>Net 4% movers (up minus down) &ge;10% of the universe AND the 5-day up:down ratio &ge;3</td><td>n58 &middot; +6% &middot; 78%</td><td>Momentum re-entry. Press leading-sector breakouts; long future or debit call spread, stop under the thrust day&rsquo;s low.</td></tr>
   <tr><td>Bear divergence</td><td>Nifty at a 20-day high while % above 40 DMA is not</td><td>n90 &middot; +3% &middot; 66%</td><td>Not a sell. Raise stops on open longs; buy a protective put or put on a collar over index exposure.</td></tr>
   <tr><td>Bull divergence</td><td>Nifty at a 20-day low while % above 40 DMA is not</td><td>n45 &middot; +3% &middot; 62%</td><td>Early bottoming hint. Build a watchlist; take a small defined-risk long (bull call spread) only once price confirms.</td></tr>
  </tbody></table>
  <div class="cap">Base rates are the only real probabilities here, and they count only when a signal fires. Small samples: weight them, do not worship them.</div>
  <div class="cap" style="border-left:2px solid var(--acc);padding-left:8px;margin-top:6px"><b style="color:var(--acc)">Does this hold in India?</b> Directionally, yes. These rates are measured on this store&rsquo;s own 2019-present NSE data, and independent work finds Nifty breadth thrusts were followed by a higher index roughly 77 to 81% of the time over the next three months since 2011. The honest caveat is modest sample sizes and some in-sample fitting, which is why the signals are a probability tilt, not a switch.</div></div>

 <div class="gs" style="grid-column:1/-1"><h4>The NIFTY F&amp;O action line, how it is built</h4>
  <div class="cap" style="margin-bottom:6px">Shown on: the <a class="jl" onclick="jump('today')">Today</a> F&amp;O table, and the NIFTY F&amp;O line on the top panel of other tabs.</div>
  <table><tbody>
   <tr><td style="width:180px">"sell rallies, bear structures"</td><td>The directional lean, from Nifty's trend. Trend down = lean short, favour bearish structures (bear put or bear call spread). Trend up = the opposite; range = favour premium-selling.</td></tr>
   <tr><td>"flip long only on a washout &lt;12"</td><td>The contrarian trigger, from breadth. Weak breadth alone is not a buy; only a capitulation washout under 12 flips the lean to long, where the base rate is +10% median at 60 days, 90% hit.</td></tr>
   <tr><td>"coiled" / "vol elevated"</td><td>Added when index volatility is unusually tight (watch for a range expansion, long straddle or strangle) or already wide (defined-risk only).</td></tr>
  </tbody></table></div>

 <div class="gd">
 <div class="gs" style="grid-column:1/-1"><h4>Key terms, definition and a worked example</h4>
  <div class="cap" style="margin-bottom:6px">Where each shows: breadth terms on <a class="jl" onclick="jump('today')">Today</a> and the panel; ADR / ATR on the <a class="jl" onclick="jump('trader')">Trader</a> tab; crossovers on the <a class="jl" onclick="jump('sectors')">Sectors</a> tab; the net-4% chart on <a class="jl" onclick="jump('charts')">Charts</a>.</div>
  <table><thead><tr><th style="width:130px">Term</th><th style="width:46%">Definition</th><th>Worked example</th></tr></thead><tbody>
  <tr><td>T2108</td><td>Percent of stocks above their 40-day moving average, the oldest breadth gauge (Worden). Below 20 oversold, above 80 overbought. Leads the 50 DMA slightly because 40 &lt; 50.</td><td>T2108 = 47 means 47% of the universe is above its 40 DMA, a middling tape.</td></tr>
  <tr><td>Defensive extreme</td><td>The 5-day ratio at or below 0.5: 4% decliners outnumbered 4% gainers about 2:1 over the week. A signal to prepare to buy, not to sell.</td><td>A ratio of 0.45 after a three-week slide has historically sat within days of an intermediate low.</td></tr>
  <tr><td>Aggressive extreme</td><td>The 5-day ratio at or above 5.0, India-calibrated (US uses 2.0).</td><td>A ratio of 6 after a washout confirms a thrust: press long exposure. The same reading late in an extended run means less.</td></tr>
  <tr><td>5-day ratio</td><td>Sum of the last five sessions&rsquo; 4%-up counts divided by the sum of 4%-down counts.</td><td>90 up-4% and 30 down-4% over the week gives 3.0: firmly bullish, short of the 5.0 extreme.</td></tr>
  <tr><td>Divergence (bear)</td><td>Nifty prints a fresh 20-session high while % above <b>40 DMA</b> does not; fewer stocks carry the tape. Raise stops, it is not a sell.</td><td>Index at a new high but 40 DMA breadth stuck at 52 versus 60 a month ago.</td></tr>
  <tr><td>Zweig thrust</td><td>The 10-day advance ratio races from below 0.40 to above 0.615 within ten sessions. Rare and unambiguous.</td><td>It has fired only nine times in this record; each marked the start of a strong multi-week advance.</td></tr>
  <tr><td>Crossover (10&times;50)</td><td>A sector&rsquo;s % above 10 DMA crossing above its % above 50 DMA, the first sign a laggard is turning up. The Sectors tab flags these.</td><td>Infra 10 DMA rising through its 50 DMA line, before the 50 DMA itself improves.</td></tr>
  <tr><td>Base rate</td><td>When this exact signal fired before, what usually happened next. Odds, not a promise; samples are small, so weight them.</td><td>&ldquo;Washout n=20, +60d +10%, hit 90%&rdquo;: washout fired 20 times since 2019; median outcome Nifty +10% sixty sessions later, higher in 18 of 20.</td></tr>
  <tr><td>Rolling over</td><td>A breadth number that was high and rising and has turned down. Momentum flipping up to down: cut longs, watch for shorts.</td><td>IT went from 50% of its stocks above the 50 DMA to 30% and falling.</td></tr>
  <tr><td>Washout / Thrust</td><td>Washout = under 12% of stocks above their 50 DMA (capitulation). Thrust = net 4% movers exceed 10% of the universe and the 5-day up:down ratio is at least 3 (buyers seizing control).</td><td>A washout followed within days by a thrust is the durable-low signature; base rate n=4 since 2019, +60d +13%, every instance higher.</td></tr>
  <tr><td>Net 4% chart</td><td>Each bar is stocks up 4% minus stocks down 4% that day.</td><td>Tall green bars after a decline = a thrust (funds buying); sustained red under a flat index = quiet distribution; a single tall red like &minus;471 is a one-day flush.</td></tr>
  <tr><td>ATR percentile</td><td>Where today&rsquo;s average daily range sits against the stock&rsquo;s own last ~100 sessions. Low (under ~20) = coiled, expansion often follows; high (over ~80) = already moving. A volatility clock, not a direction.</td><td>ATR percentile 12% means the stock is quieter than 88% of its own recent year: coiled.</td></tr>
  <tr><td>% of price (ADR)</td><td>Average daily range as a fraction of price. Bigger = more room to pay multiples of risk (momentum wants 4%+); smaller = better for premium-selling.</td><td>0.85% means the stock typically swings about 0.85% a day.</td></tr>
 </tbody></table></div>
 <div class="gs"><h4>Regime, action labels</h4><table><tbody>
  <tr><td style="color:#2c8f57;font-weight:700">Aggressive</td><td>&ge;58% above 50 DMA, ratio &ge;1</td><td>Full size, buy breakouts freely</td></tr>
  <tr><td style="color:#5b8f3f;font-weight:700">Normal</td><td>45&ndash;58% above 50 DMA</td><td>Standard size, be selective</td></tr>
  <tr><td style="color:#9c7a30;font-weight:700">Defensive</td><td>25&ndash;45% above 50 DMA</td><td>Half size, tighten stops, leaders only</td></tr>
  <tr><td style="color:#8f3a2c;font-weight:700">Stand aside</td><td>&lt;25%, no upturn</td><td>No new longs, protect capital</td></tr>
  <tr><td style="color:#3f7a8a;font-weight:700">Recovery watch</td><td>&lt;12% but 5d ratio turning up</td><td>Scale in as thrust confirms</td></tr>
 </tbody></table></div>
 <div class="gs"><h4>India-calibrated ratio thresholds</h4><table class="two"><tbody>
  <tr><td>5-day ratio, aggressive extreme</td><td>&ge; 5.0</td></tr>
  <tr><td>5-day ratio, neutral band</td><td>0.9 &ndash; 3.1</td></tr>
  <tr><td>5-day ratio, defensive extreme</td><td>&le; 0.5</td></tr>
  <tr><td>10-day ratio, aggressive</td><td>&ge; 3.5</td></tr>
  <tr><td>10-day ratio, defensive</td><td>&le; 0.7</td></tr>
 </tbody></table>
  <div class="cap">Bonde&rsquo;s US thresholds (2.0 / 0.5) do not transfer. The Indian 5-day median is 1.7 on a bull-heavy sample.</div></div>
 <div class="gs"><h4>Bonde scaled count signals</h4><table class="two"><tbody>
  <tr><td>Breadth thrust (fund buying)</td><td>~110 stocks up 4% on All NSE</td></tr>
  <tr><td>Correction developing</td><td>~255 stocks down 4%, repeated</td></tr>
  <tr><td>Seller capitulation</td><td>25%/quarter count very low</td></tr>
  <tr><td>Top warning</td><td>&gt;20 stocks up 50% in a month</td></tr>
 </tbody></table></div>
 <div class="gs" id="g-flags"><h4>Flags</h4><table><tbody>
  <tr><td style="font-weight:700">ZWEIG</td><td>10-day advance ratio crosses 0.40 to 0.615 within 10 sessions. Rare, historically precedes major advances.</td></tr>
  <tr><td style="font-weight:700">THRUST</td><td>&ge;10% of universe up 4%, and &ge;3&times; the down-4% count. Durable-low signature after declines.</td></tr>
  <tr><td style="font-weight:700">BEAR DIV</td><td>Nifty 20-day high, % above 50 DMA not confirming. Raise stops, not a sell.</td></tr>
  <tr><td style="font-weight:700">BULL DIV</td><td>Nifty 20-day low, % above 50 DMA not confirming. The more reliable of the two.</td></tr>
 </tbody></table></div>
 <div class="gs"><h4>Column glossary</h4><table><tbody>
  <tr><td>% &gt;10/20/50/200 DMA</td><td>Share above that SMA. 50 is the regime gauge.</td></tr>
  <tr><td>T2108</td><td>% above 40 DMA. Bonde&rsquo;s classic intermediate gauge.</td></tr>
  <tr><td>Ext</td><td>% more than 15% above 50 DMA. Froth, not strength. &gt;30 is stretched.</td></tr>
  <tr><td>10&gt;20, 20&gt;50, 50&gt;200</td><td>MA stacking. Cleaner than raw percent-above.</td></tr>
  <tr><td>52wH/L, H/L</td><td>New highs, lows, and highs/(highs+lows). &gt;0.85 broad strength.</td></tr>
  <tr><td>U4/D4/Net4</td><td>Up or down 4%+, close to close. The daily pulse.</td></tr>
  <tr><td>U6/D6</td><td>6%+ tier, India-calibrated to match Bonde&rsquo;s US 4%.</td></tr>
  <tr><td>U10/D10</td><td>10%+, genuine dislocation.</td></tr>
  <tr><td>R5/R10</td><td>Stockbee ratios: 5 or 10 sessions of 4% up divided by 4% down.</td></tr>
  <tr><td>U25m/U50m</td><td>25% and 50% moves over 21 sessions. 50m&gt;20 is a top warning.</td></tr>
  <tr><td>U25q/U35q</td><td>25% (US) and 35% (India tier) over 65 sessions. Regime-defining.</td></tr>
  <tr><td>U20w</td><td>20%+ in 5 sessions. Momentum burst.</td></tr>
 </tbody></table></div>
 <div class="gs"><h4>Colour logic</h4>
  <dl><dd>Fixed absolute thresholds, never percentiles. Percentage columns graded 0&ndash;100 with tighter transitions across the 42&ndash;58 regime boundary. Counts converted to a share of the day&rsquo;s universe first, so a number means the same as the universe grows. Down-columns inverted, so red always reads bearish. Long mid-tone stretches are the truth, not a fault.</dd></dl></div>
 <div class="gs"><h4>Regime timeline, how to read it</h4>
  <dl><dd>Each block is a continuous run at one regime, width proportional to length. Long blocks mean a trend worth positioning behind; rapid alternation means a chopping market where signals whipsaw, so cut size and shorten holds. Fast moves from Aggressive to Defensive tend to resolve back up; slow grinds tend not to.</dd></dl></div>
 </div>`}

/* ---- stock list overlay ---- */
async function show(iso,k){const o=document.getElementById('ov');
 document.getElementById('bh').textContent=`${ULBL[U]||U} · ${LBL[k]||k}`;
 document.getElementById('bs').textContent=iso;document.getElementById('by').textContent='loading...';
 o.classList.add('on');
 let L=LISTS[iso];
 if(!L&&REPO){try{const r=await fetch(`https://raw.githubusercontent.com/${REPO}/main/data/lists/${iso}.json`);
  if(r.ok){L=await r.json();LISTS[iso]=L}}catch(e){}}
 const s=L&&L[U]&&L[U][k];
 document.getElementById('by').textContent=s&&s.length?s.join('   ')
  :`Not in this page (last ${INLINEDAYS} sessions are embedded). Full list: github.com/${REPO}/blob/main/data/lists/${iso}.json (kept 90 sessions).`;
 document.getElementById('bs').textContent=`${iso}${s?' · '+s.length+' stocks':''}`}

/* ---- daily brief (summary.json + optional Claude note) ---- */
const esc=t=>String(t==null?'':t).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function lumText(s){if(s==null)return'var(--ink)';const m=clr(s).match(/\d+/g);if(!m)return'var(--ink)';
 const L=(0.299*m[0]+0.587*m[1]+0.114*m[2])/255;return L>0.55?'#10181d':'#f0f4f6'}
function briefRows(rs){return rs.map(r=>{const c=(v,s)=>`<td style="background:${clr(s)};color:${lumText(s)}">${v==null?'n/a':v.toFixed(1)}</td>`;
 const d=r.d5==null?'<td>n/a</td>':`<td class="${r.d5>0?'up':r.d5<0?'dn':''}">${r.d5>0?'+':''}${r.d5.toFixed(1)}</td>`;
 return `<tr><td>${esc(r.label)} <span style="color:var(--dim);font-size:11.5px">${r.n}</span></td>${c(r.a50,r.s50)}${d}${c(r.a150,r.s150)}${c(r.a200,r.s200)}<td><span class="pos" style="background:${RCOL[r.posture]||'#3a444d'}">${esc(r.posture)}</span></td></tr>`}).join('')}
function briefTable(rs){return `<div class="btw"><table class="bt"><thead><tr><th>Universe</th><th>%&gt;50 DMA</th><th>5d chg</th><th>%&gt;150 DMA</th><th>%&gt;200 DMA</th><th>Posture</th></tr></thead><tbody>${briefRows(rs)}</tbody></table></div>`}
/* split a sentence into a (topic, detail) pair for a 2-col read */
function splitNum(s){s=String(s||'');let i=s.indexOf(': ');
 if(i>0&&i<=30)return[s.slice(0,i),s.slice(i+2)];
 i=s.indexOf('. ');if(i>0&&i<=24)return[s.slice(0,i),s.slice(i+2)];
 return['',s];}
function numbersTable(arr){if(!arr||!arr.length)return'<div class="bempty">nothing flagged today</div>';
 return `<table class="ntbl"><tbody>${arr.map(x=>{const[a,b]=splitNum(x);
  return `<tr><td class="nk">${esc(a)}</td><td class="nv">${esc(b)}</td></tr>`}).join('')}</tbody></table>`;}
function flipTable(fl){const row=(arr)=>(arr&&arr.length)?arr.map(x=>`<li>${esc(x)}</li>`).join(''):'<li style="color:var(--dim)">none</li>';
 return `<table class="ftbl"><thead><tr><th class="bull">Flips bullish if</th><th class="bear">Flips bearish if</th></tr></thead>
  <tbody><tr><td><ul>${row(fl.bull)}</ul></td><td><ul>${row(fl.bear)}</ul></td></tr></tbody></table>`;}
/* %>50 DMA band -> bar colour + heatmap tint */
function txBand(v){if(v==null)return{bar:'#3a444d',heat:'#1a2129'};
 const bar=v>=60?'var(--good)':v>=45?'#6a9a5f':v>=25?'var(--warn)':'var(--bad)';
 const heat=v>=45?'#1f3d2b':v>=28?'#24402f':v>=20?'#2e3826':v>=12?'#3a3320':v>=7?'#3a281c':v>=3?'#3c231a':'#3f1f18';
 return{bar,heat};}
/* distance-to-trigger meters, from core %>50 DMA */
function txMeters(B){const core=B.core||[];
 const all=core.find(r=>/all nse/i.test(r.label))||core[0]||{};
 const n50=core.find(r=>/nifty 50/i.test(r.label))||{};
 const rows=[];
 if(all.a50!=null){rows.push({l:'Breadth reclaim (turns constructive)',now:all.a50,tgt:45,dir:'up'});
  rows.push({l:'Washout (high-odds bounce setup)',now:all.a50,tgt:12,dir:'down'});}
 if(n50.a50!=null)rows.push({l:'Nifty 50 breadth reclaim',now:n50.a50,tgt:30,dir:'up'});
 if(!rows.length)return'';
 return `<div class="txsh"><h3>Distance to triggers &middot; % above 50 DMA</h3><a class="jl" onclick="jump('guide')">?</a></div>
  <div class="txmeters">${rows.map(r=>{let fill,gaptxt;
   if(r.dir==='up'){fill=Math.max(2,Math.min(100,r.now/r.tgt*100));const g=r.tgt-r.now;gaptxt=g<=0?'reached':'+'+g.toFixed(1)+' to go';}
   else{fill=r.now<=r.tgt?100:Math.max(2,Math.min(100,(25-r.now)/(25-r.tgt)*100));const g=r.now-r.tgt;gaptxt=g<=0?'reached':g.toFixed(1)+' to go (downside)';}
   const col=fill>=85?'var(--warn)':'var(--acc)';
   return `<div class="txm"><div class="txm-h"><span>${r.l}</span><span class="num">${r.now.toFixed(1)} &rarr; ${r.tgt} <span class="mut">${gaptxt}</span></span></div><div class="txm-b"><i style="width:${fill}%;background:${col}"></i></div></div>`}).join('')}</div>`;}
function briefHTML(){const B=BRIEF;if(!B||!B.asof)return'';
 const dt=new Date(B.asof+'T00:00:00').toLocaleDateString('en-GB',{weekday:'short',day:'numeric',month:'short',year:'numeric'});
 let note='';
 if(NOTE&&NOTE.points&&NOTE.points.length){const st=NOTE.asof!==B.asof;
  note=`<div class="bnote${st?' stale':''}"><div class="nh">What matters today <span>Claude note &middot; ${esc(NOTE.asof||'undated')}${st?' &middot; older than the data, read with care':''}</span></div><ul>${NOTE.points.map(p=>`<li>${esc(p)}</li>`).join('')}</ul></div>`}
 const F=B.fno||{},V=F.vol||{};
 const chips=a=>(a&&a.length)?a.map(x=>`<span class="chip">${esc(x.s)}<i>${esc(x.conv||'')}${x.state?' '+esc(x.state):''}</i></span>`).join(''):'<span style="color:var(--dim)">none</span>';
 const more=(n,k)=>n>k?` <span style="color:var(--dim);font-size:12px">+${n-k} more on Opportunities</span>`:'';
 // F&O posture: a volatility row (index rows are built after regime is known)
 const volRow=V.vix!=null?`<tr><td class="nk">Volatility</td><td class="nv">VIX ${V.vix}</td><td class="nv2">IV rank ${V.ivrank}, VRP pctile ${V.vrp_pctile}; expected 1-week move &plusmn;${V.exp_1w_pct}% (${V.exp_1w_pts} pts). ${esc(V.hint)}</td></tr>`:'';
 // name row with a TradingView copy chip
 const nameRow=(label,arr,n)=>{const syms=(arr||[]).map(x=>x.s);
  return `<tr><td class="nk">${label}</td><td class="nv2" colspan="2">${chips(arr)}${more(n,(arr||[]).length)} ${syms.length?tvChip(syms,label):''}</td></tr>`;}
 const fl=B.flips||{};
 const A=(typeof ACTIONS!=='undefined')?ACTIONS:{};
 const T=(typeof TRADER!=='undefined')?TRADER:{};
 const vx=(T.index&&T.index.vix)||{};
 const reg=A.regime||(B.core&&B.core[0]&&B.core[0].posture)||'--';
 const all=(B.core||[])[0]||{};
 const nif=(F.index||[]).find(x=>/nifty 50/i.test(x.label||''))||{};
 const allrow=(typeof DATA!=='undefined'&&DATA.ALL&&DATA.ALL.rows)?DATA.ALL.rows[0]:null;
 const hi52=allrow?gv(allrow,'new_52w_high'):null,lo52=allrow?gv(allrow,'new_52w_low'):null;
 const prow=(typeof DATA!=='undefined'&&DATA.ALL&&DATA.ALL.rows[5])||null;
 const L52=(allrow&&LISTS[allrow[6]]&&LISTS[allrow[6]].ALL)||{};
 const regCol=(typeof RCOL!=='undefined'&&RCOL[reg])||'#3a444d';
 const noNew=(reg==='Stand aside'||reg==='Defensive');
 const spot=allrow?gv(allrow,'nifty_close'):null,emp=V.exp_1w_pts;
 const nrange=(spot!=null&&emp)?`${Math.round(spot-emp).toLocaleString('en-IN')}–${Math.round(spot+emp).toLocaleString('en-IN')}`:'';
 // F&O index rows with a concrete defined-risk structure per trend
 const structFor=t=>t==='down'?'bear call spread (sell above the 1-week upper band) or bear put spread'
   :t==='up'?'bull call spread'
   :'iron condor or short strangle inside the 1-week range';
 const idxRows=(F.index||[]).map(x=>`<tr><td class="nk">${esc(x.label)}</td><td class="nv ${x.ret1>0?'up':x.ret1<0?'dn':''}">${x.ret1>0?'+':''}${x.ret1}%</td><td class="nv2">${esc(x.posture)}<div class="txstruct">${noNew?`<b style="color:#e8a393">No new index risk (${esc(reg)}).</b> If you must express it: `:'Structure: '}${structFor(x.trend)} (defined risk).</div></td></tr>`).join('');
 // ---- status strip ----
 const d5=all.d5,d5c=d5>0?'up':d5<0?'dn':'';
 const strip=`<div class="txstrip">
  <div class="txst"><div class="k">Regime</div><div class="v"><span class="txpill" style="background:${regCol};color:#0c1410">${esc(reg)}</span></div><div class="s">${esc((A.size||'').split(',')[0]||'')}</div></div>
  <div class="txst"><div class="k">All NSE &middot; % above 50 DMA</div><div class="v">${all.a50!=null?all.a50.toFixed(1)+'%':'--'}</div><div class="s ${d5c}">${d5!=null?(d5>0?'+':'')+d5.toFixed(1)+' in 5d':''}</div></div>
  <div class="txst"><div class="k">India VIX</div><div class="v">${vx.level??'--'}</div><div class="s">${vx.ivrank!=null?'IV rank '+vx.ivrank:''}</div></div>
  <div class="txst"><div class="k">Nifty 50</div><div class="v ${nif.ret1>0?'up':nif.ret1<0?'dn':''}">${nif.ret1!=null?(nif.ret1>0?'+':'')+nif.ret1+'%':'--'}</div><div class="s">${esc(nif.trend?('trend '+nif.trend):'')}${nrange?` &middot; 1wk ${nrange}`:''}</div></div>
  <div class="txst"><div class="k">52-week highs / lows &middot; All NSE${allrow?' ('+Number(allrow[2]).toLocaleString('en-IN')+' stocks)':''}</div><div class="v"><span class="txup">${hi52!=null?hi52:'--'}</span> / <span class="txdn">${lo52!=null?lo52:'--'}</span></div><div class="s">${hi52!=null&&lo52!=null?(lo52>hi52?'lows lead by '+(lo52-hi52):'highs lead by '+(hi52-lo52)):''}${prow?` &middot; 5d ago ${gv(prow,'new_52w_high')} / ${gv(prow,'new_52w_low')}`:''}</div>
   <div>${tvMini(L52.hi52||[],'52W highs','Highs')}${tvMini(L52.lo52||[],'52W lows','Lows')}</div></div>
 </div>`;
 // ---- decision card ----
 const head=`${esc(reg)}. ${esc(B.headline?B.headline.charAt(0).toUpperCase()+B.headline.slice(1):'')}.`;
 const pts=(NOTE&&NOTE.points&&NOTE.points.length)?NOTE.points:(B.numbers||[]).slice(0,3);
 const stale=NOTE&&NOTE.points&&NOTE.points.length&&NOTE.asof!==B.asof;
 const decide=`<div class="txdecide">
  <div class="eye">What matters today${(NOTE&&NOTE.points&&NOTE.points.length)?` &middot; Claude note ${esc(NOTE.asof||'')}${stale?' (older than data)':''}`:''}</div>
  <h2>${head}</h2>
  <ul class="txdl">${pts.map((p,i)=>`<li><span class="ic">${i+1}</span><span>${esc(p)}</span></li>`).join('')}</ul>
  ${B.bottom?`<div class="txact"><span class="k">Do</span>${doBullets(B.bottom)}</div>`:''}
  ${((fl.bull&&fl.bull.length)||(fl.bear&&fl.bear.length))?`<div class="txflips"><span class="k">Flips if</span>${(fl.bull&&fl.bull[0])?`<span class="fup">&#9650; ${esc(fl.bull[0])}</span>`:''}${(fl.bear&&fl.bear[0])?`<span class="fdn">&#9660; ${esc(fl.bear[0])}</span>`:''}</div>`:''}
 </div>`;
 // ---- regime tiles ----
 const tiles=`<div class="txsh"><h3>Regime at a glance &middot; % above 50 DMA</h3><a class="jl" onclick="jump('table')">Table &rarr;</a></div>
  <div class="txtiles">${(B.core||[]).map(r=>{const bd=txBand(r.a50);const dc=r.d5>0?'up':r.d5<0?'dn':'';
   return `<div class="txtile"><div class="u">${esc(r.label)}</div><div class="big">${r.a50!=null?r.a50.toFixed(1):'--'}</div>
    <div class="row"><span class="d5 ${dc}">${r.d5!=null?(r.d5>0?'+':'')+r.d5.toFixed(1):''}</span><span class="ps" style="background:${(typeof RCOL!=='undefined'&&RCOL[r.posture])||'#3a444d'};color:#0c1410">${esc(r.posture)}</span></div>
    <div class="txbar"><i style="width:${Math.max(2,Math.min(100,r.a50||0))}%;background:${bd.bar}"></i></div></div>`}).join('')}</div>`;
 // ---- signals ----
 const sg=(typeof SIGNALS!=='undefined'&&SIGNALS)||[];
 const firing=sg.filter(s=>s.firing).map(s=>s.name);
 const sigcards=sg.map(s=>`<div class="txsc${s.firing?' fire':''}"><div class="nm">${esc(s.name)}</div>
   <div class="now ${s.firing?'on':'off'}">${s.firing?'firing':'not firing'}</div>
   <div class="br">${s.n?`n${s.n} &middot; <b>${s.med>0?'+':''}${s.med}%</b> &middot; ${s.hit}%`:'n/a'}</div></div>`).join('');
 const signals=`<div class="txsh"><h3>Signals &middot; base rate = events / +60d median Nifty / hit</h3><a class="jl" onclick="jump('guide')">How these work &rarr; Guide</a></div>
  <div class="txsig">${sigcards}</div>
  <ul class="blt"><li>Firing now: ${firing.length?esc(firing.join(', ')):'none'} <a class="ref" onclick="jumpTo('today','firing')">&#9432;</a></li><li>Base rates count only when a signal fires</li><li>Sector or Next-50 washouts are context, not one of these triggers</li></ul>`;
 // ---- sector heatmap ----
 const heat=`<div class="txsh"><h3>Sector rotation &middot; % above 50 DMA, strongest to weakest</h3><a class="jl" onclick="jump('sectors')">Sectors &rarr;</a></div>
  <div class="txheat">${(B.sectors||[]).map(r=>{const bd=txBand(r.a50);const dc=r.d5>0?'up':r.d5<0?'dn':'';
   return `<div class="txhc" style="background:${bd.heat}"><div class="hn">${esc(r.label)}</div><div class="hv">${r.a50!=null?Math.round(r.a50):'--'}</div><div class="hd5 ${dc}">${r.d5!=null?(r.d5>0?'+':'')+Math.round(r.d5)+' 5d':''}</div></div>`}).join('')}</div>`;
 // ---- F&O ----
 const fno=`<div class="txsh"><h3>F&amp;O posture &middot; mechanical</h3><a class="jl" onclick="jump('opps')">Opportunities &rarr;</a></div>
  <table class="ntbl fno"><tbody>
   ${idxRows}${volRow}
   ${nameRow('Longs',F.longs,F.n_longs)}
   ${nameRow('Shorts',F.shorts,F.n_shorts)}
   ${nameRow('Fades',F.fades,F.n_fades)}
   ${F.squeeze&&F.squeeze.length?`<tr><td class="nk">Squeeze fired</td><td class="nv2" colspan="2">${F.squeeze.map(esc).join('; ')} <span style="color:var(--dim)">(coil just broke, a move may be starting)</span></td></tr>`:''}
  </tbody></table>
  <ul class="blt"><li>Conviction = ranking of setup quality, not a win-rate</li><li>NIFTY F&amp;O line = mechanical lean <a class="ref" onclick="jump('guide')">&#9432; how it is built</a></li></ul>
  ${(()=>{const m={Aggressive:1.0,Normal:0.7,Defensive:0.4,'Stand aside':0,'Recovery watch':0.3}[reg];
   const mt=m==null?'--':'×'+m;
   const tail=m===0?'So no new directional risk today: stand aside or manage existing only.':m==null?'':`Today's starter size = conviction R &times; ${m}.`;
   return `<div class="txsize"><b>Starter size</b><ul class="blt"><li>Size = conviction &times; regime multiplier</li><li>High / Med / Low = 1.0 / 0.6 / 0.3 R (R = your fixed rupee risk per trade)</li><li>Multiplier now (<b>${esc(reg)}</b>): <b>${mt}</b>${tail?' &middot; '+tail.replace(/\.$/,''):''}</li><li>Set R once; never exceed it</li></ul></div>`;})()}`;
 // ---- details ----
 const details=`<details class="txdetails"><summary>Details: all universes, what the numbers say, and what flips the read</summary>
   <h4>All cap segments</h4>${briefTable(B.more||[])}
   <h4>All sectors</h4>${briefTable(B.sectors||[])}
   <h4>What the numbers say</h4>${numbersTable(B.numbers||[])}
   <h4>What flips the read</h4>${flipTable(fl)}
  </details>`;
 return `<div class="brief">
 <div class="bsub">Data through ${dt}. Mechanical read from the pipeline${(NOTE&&NOTE.points&&NOTE.points.length)?', Claude note in the card':''}. Research, not advice.</div>
 ${strip}
 ${(typeof changesStrip==='function')?changesStrip():''}
 ${decide}
 ${firingCard()}
 ${tiles}
 ${signals}
 ${txMeters(B)}
 ${heat}
 ${fno}
 ${details}
</div>`}

/* ---- draw ---- */
function jump(t){selectTab(t);}
function injectRead(paneId){
 if(TAB==='today')return; // today already shows the full read
 const pane=document.getElementById(paneId);if(!pane)return;
 const html=narrativeRead();if(!html)return;
 // remove any prior read, then prepend
 const old=pane.querySelector(':scope > .mread');if(old)old.remove();
 pane.insertAdjacentHTML('afterbegin',html);
}
function draw(){const d=DATA[U];
 regimeBadge();
 const sp=document.querySelector('.sigpanel');if(sp)sp.style.display=(TAB==='today')?'none':'';
 if(TAB==='today'){todayPane();const _b=briefHTML();if(_b)document.getElementById('p-today').insertAdjacentHTML('afterbegin',_b);return;}
 if(TAB==='screen'){screenPane();injectRead('p-screen');return;}
 if(TAB==='opps'){oppsPane();injectRead('p-opps');return;}
 if(TAB==='trader'){traderPane();injectRead('p-trader');return;}
 if(TAB==='reference'){referencePane();injectRead('p-reference');return;}
 if(TAB==='guide'){guidePane();injectRead('p-guide');return;}
 if(TAB==='regime'){regimePane();injectRead('p-regime');return;}
 if(TAB==='segments'){comparePane();injectRead('p-segments');return;}
 if(TAB==='sectors'){sectorPane();injectRead('p-sectors');return;}
 if(TAB==='trend'){trendPane();return;}
 if(!d)return;
 if(TAB==='table'){pills(d);bars(d);obsP(d);body(d);}
 else if(TAB==='charts')chartPane();
 else if(TAB==='scanner')scannerPane();
 // table/charts/scanner share the p-table etc; inject into their pane
 const pmap={table:'p-table',charts:'p-charts',scanner:'p-scanner'};
 if(pmap[TAB])injectRead(pmap[TAB]);
}
document.getElementById('rows').onchange=e=>{N=+e.target.value;body(DATA[U])};
document.getElementById('ov').onclick=e=>{if(e.target.id==='ov')e.currentTarget.classList.remove('on')};
document.getElementById('ft').innerHTML='Source: NSE UDiFF bhavcopy, series EQ. Prices chained on close over previous close, so splits and bonuses are adjusted. F&amp;O and index segments are point-in-time from NSE constituent files. Thresholds are calibrated on this dashboard&rsquo;s own Indian history, not imported from US studies. Research tooling, not investment advice.';
tabs();usel();head();draw();
try{const c=document.getElementById('gc'),x=c&&c.getContext&&c.getContext('2d');
 if(x)for(let i=0;i<150;i++){x.fillStyle=clr(i/149);x.fillRect(i,0,1,10)}}catch(e){}
</script></body></html>"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="data/breadth_history.csv")
    ap.add_argument("--out", default="dashboard.html")
    ap.add_argument("--rows", type=int, default=250)
    ap.add_argument("--repo", default="bobbythomas-create/market-breadth")
    ap.add_argument("--note", default=None, help="Claude analyst note JSON {asof, points[]}; omitted in the nightly run")
    ap.add_argument("--inline-days", type=int, default=10, help="sessions of opportunity snapshots and stock lists embedded inline")
    a = ap.parse_args()
    build(a.csv, a.out, a.rows, a.repo, note=a.note, inline_days=a.inline_days)
