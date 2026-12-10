#!/usr/bin/env python3
"""
Superstar Tracker pipeline orchestrator (runs on GitHub Actions).
Order: fetch -> build snapshot -> merge known_tickers + load previous -> patterns
       -> diff vs previous -> render -> publish to site/.
Isolated: lives entirely under /superstar in the repo, reads the price store
READ-ONLY, writes nothing outside /superstar. It cannot affect market-breadth.
"""
import json, os, subprocess, sys, datetime, glob, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                      # /superstar
DATA = os.path.join(ROOT, "data")
SNAPDIR = os.path.join(ROOT, "snapshots")
SITE = os.path.join(ROOT, "site")
PREV = os.path.join(DATA, "latest_snapshot.json")
TODAY = datetime.date.today().isoformat()

def run(*cmd):
    print("+", " ".join(cmd)); subprocess.run(cmd, check=True, cwd=ROOT)

def main():
    # 1) FETCH  (writes data/roster.json + data/raw/*.txt). Hybrid source.
    #    Primary = exchange filings (src_filings), backup = Trendlyne (src_trendlyne).
    #    On first supervised run we confirm which the runner can reach, then set PRIMARY.
    src = os.environ.get("SUPERSTAR_SOURCE", "trendlyne")   # flip to 'filings' after validation
    run(sys.executable, "-I", f"scripts/src_{src}.py")

    # 2) BUILD snapshot from fetched raw files
    run(sys.executable, "-I", "scripts/build_snapshot.py")
    snap = json.load(open(os.path.join(ROOT, "snapshot.json")))

    # 3) Carry forward known_tickers (powers new-entrant radar) + merge history from prev
    prev = json.load(open(PREV)) if os.path.exists(PREV) else None
    known = set()
    if prev:
        known |= set(prev.get("meta", {}).get("known_tickers", []))
        known |= set(prev.get("stocks", {}).keys())
    known |= set(snap.get("stocks", {}).keys())
    snap["meta"]["known_tickers"] = sorted(known)
    snap["meta"]["baseline"] = prev is None
    json.dump(snap, open(os.path.join(ROOT, "snapshot.json"), "w"), indent=1)

    # 3b) PRICE HOOK (win-rate): fill quarter-end closes from the breadth price store (read-only)
    run(sys.executable, "-I", "scripts/price_hook.py")

    # 4) PATTERNS (conviction, streaks, clusters, overlap, win-rate, radar, promoter)
    run(sys.executable, "-I", "scripts/patterns.py", "snapshot.json", "-o", "patterns.json")

    # 5) DIFF vs previous (change infographic). Only if a previous snapshot exists.
    changes_arg = []
    if prev:
        run(sys.executable, "-I", "scripts/diff_snapshots.py", PREV, "snapshot.json", "-o", "changes.json")
        changes_arg = ["-c", "changes.json"]

    # 6) ACCURACY check (hybrid): compare primary source vs Trendlyne sample
    try:
        run(sys.executable, "-I", "scripts/accuracy_check.py")
    except Exception as e:
        print("accuracy check skipped:", e)

    # 7) RENDER dashboard
    run(sys.executable, "-I", "scripts/render_dashboard.py", "snapshot.json",
        "-p", "patterns.json", *changes_arg, "-o", "dashboard.html")

    # 8) PUBLISH to site/ (GitHub Pages serves /superstar/site)
    os.makedirs(SITE, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "dashboard.html"), os.path.join(SITE, "index.html"))

    # 9) Archive snapshot for next run's diff + history
    os.makedirs(SNAPDIR, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "snapshot.json"), os.path.join(SNAPDIR, f"superstar_snapshot_{TODAY}.json"))
    shutil.copy(os.path.join(ROOT, "snapshot.json"), PREV)
    print("DONE:", TODAY)

if __name__ == "__main__":
    main()
