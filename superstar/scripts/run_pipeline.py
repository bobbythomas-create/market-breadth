#!/usr/bin/env python3
"""
Superstar Tracker pipeline orchestrator (runs on GitHub Actions).
Order: fetch -> build -> (SAFETY NET) -> prices -> patterns -> diff -> render -> publish.
Isolated: lives entirely under /superstar, reads the price store READ-ONLY, writes
nothing outside /superstar. It cannot affect market-breadth.

SAFETY NET: if the live fetch fails or returns too little data, the run does NOT end
red. It falls back to the last good snapshot and still publishes, flagging the status
on the dashboard, so the public link is never broken by a blocked fetch.
"""
import json, os, subprocess, sys, datetime, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
SNAPDIR = os.path.join(ROOT, "snapshots")
SITE = os.path.join(ROOT, "site")
SNAP = os.path.join(ROOT, "snapshot.json")
PREV = os.path.join(DATA, "latest_snapshot.json")
TODAY = datetime.date.today().isoformat()
MIN_INVESTORS = 30     # a healthy live fetch yields ~70+ full-depth investors

def run(*cmd, check=True):
    print("+", " ".join(cmd)); return subprocess.run(cmd, check=check, cwd=ROOT)

def full_depth(snap):
    return sum(1 for i in snap.get("investors", []) if i.get("holdings"))

def main():
    prev = json.load(open(PREV)) if os.path.exists(PREV) else None
    src = os.environ.get("SUPERSTAR_SOURCE", "trendlyne")
    snap = None

    # 1) FETCH + BUILD (live). Any failure here is caught; we fall back below.
    try:
        run(sys.executable, "-I", f"scripts/src_{src}.py")
        run(sys.executable, "-I", "scripts/build_snapshot.py")
        cand = json.load(open(SNAP))
        if full_depth(cand) >= MIN_INVESTORS:
            snap = cand
            snap["meta"]["fetch_status"] = f"live ({src})"
        else:
            print(f"SAFETY NET: live fetch gave only {full_depth(cand)} full investors (<{MIN_INVESTORS}).")
    except subprocess.CalledProcessError as e:
        print("SAFETY NET: live fetch/build failed:", e)

    # 2) FALLBACK to last good snapshot so the run still publishes
    if snap is None:
        if prev is None:
            print("No live data and no previous snapshot; cannot build."); sys.exit(1)
        snap = prev
        snap["meta"]["fetch_status"] = ("fallback: live fetch unavailable this run, "
                                        "republished the last good snapshot")
        print("SAFETY NET engaged: republishing last good snapshot.")

    # 3) known_tickers carry-forward (new-entrant radar) + baseline flag
    known = set()
    if prev:
        known |= set(prev.get("meta", {}).get("known_tickers", []))
        known |= set(prev.get("stocks", {}).keys())
    known |= set(snap.get("stocks", {}).keys())
    snap["meta"]["known_tickers"] = sorted(known)
    snap["meta"]["baseline"] = prev is None
    json.dump(snap, open(SNAP, "w"), indent=1)

    # 3b) PRICE HOOK (win-rate): quarter-end closes from the breadth store (read-only)
    run(sys.executable, "-I", "scripts/price_hook.py", check=False)

    # 4) PATTERNS
    run(sys.executable, "-I", "scripts/patterns.py", "snapshot.json", "-o", "patterns.json")

    # 5) DIFF vs previous (change infographic), only if a real previous run exists
    changes_arg = []
    if prev is not None and snap is not prev:
        run(sys.executable, "-I", "scripts/diff_snapshots.py", PREV, "snapshot.json",
            "-o", "changes.json", check=False)
        if os.path.exists(os.path.join(ROOT, "changes.json")):
            changes_arg = ["-c", "changes.json"]

    # 6) ACCURACY line (hybrid)
    run(sys.executable, "-I", "scripts/accuracy_check.py", check=False)

    # 7) RENDER
    run(sys.executable, "-I", "scripts/render_dashboard.py", "snapshot.json",
        "-p", "patterns.json", *changes_arg, "-o", "dashboard.html")

    # 8) PUBLISH to site/ (GitHub Pages)
    os.makedirs(SITE, exist_ok=True)
    shutil.copy(os.path.join(ROOT, "dashboard.html"), os.path.join(SITE, "index.html"))

    # 9) ARCHIVE for next run's diff + history. Only overwrite the baseline on a LIVE run,
    #    so a fallback run never overwrites good data with itself.
    os.makedirs(SNAPDIR, exist_ok=True)
    if snap.get("meta", {}).get("fetch_status", "").startswith("live"):
        shutil.copy(SNAP, os.path.join(SNAPDIR, f"superstar_snapshot_{TODAY}.json"))
        shutil.copy(SNAP, PREV)
    print("DONE:", TODAY, "|", snap["meta"].get("fetch_status"))

if __name__ == "__main__":
    main()
