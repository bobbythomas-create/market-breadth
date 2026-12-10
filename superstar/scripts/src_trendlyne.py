#!/usr/bin/env python3
"""
BACKUP SOURCE: Trendlyne superstar-shareholder pages -> data/roster.json + data/raw/*.txt
Mirrors the proven chat logic (index pages -> roster; detail pages -> per-stock 9Q history).

IMPORTANT (honesty): this runs on a GitHub Actions cloud IP. Trendlyne may serve a
JS-shell or rate-limit a cloud server. This module is written to the known page
shape but MUST be confirmed on the first supervised run; if blocked, the pipeline
falls back / we switch primary to src_filings.py. Polite: 1 req at a time, sleeps.
"""
import os, re, time, json, sys
import requests
from bs4 import BeautifulSoup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data"); RAW = os.path.join(DATA, "raw")
os.makedirs(RAW, exist_ok=True)
IDX = {"individual": "https://trendlyne.com/portfolio/superstar-shareholders/index/individual/",
       "fii": "https://trendlyne.com/portfolio/superstar-shareholders/index/fii/"}
HEAD = {"User-Agent": "Mozilla/5.0 (compatible; superstar-tracker/1.0)"}
QUARTERS = ["Sep 2024","Dec 2024","Mar 2025","Jun 2025","Sep 2025","Dec 2025","Mar 2026","Jun 2026","Sep 2026"]

def get(url, tries=3):
    for i in range(tries):
        try:
            r = requests.get(url, headers=HEAD, timeout=40)
            if r.status_code == 200 and len(r.text) > 2000:
                return r.text
        except Exception as e:
            print("retry", i, url, e)
        time.sleep(4*(i+1))
    return None

def slug(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def parse_index(html, typ):
    soup = BeautifulSoup(html, "lxml"); rows = []
    for a in soup.select('a[href*="/portfolio/superstar-shareholders/"]'):
        href = a.get("href", "")
        m = re.search(r'/superstar-shareholders/(\d+)/latest/([^/]+)/?', href)
        if not m: continue
        name = a.get_text(strip=True)
        if not name or len(name) < 3: continue
        rows.append({"id": slug(name), "name": name, "n": 0, "value_cr": None, "chg": None,
                     "url": "https://trendlyne.com" + href if href.startswith("/") else href})
    # dedup by id, keep first
    seen = {}; [seen.setdefault(r["id"], r) for r in rows]
    return list(seen.values())

def parse_detail(html):
    """Return pipe lines: TICKER | Name | value_cr | latest | p1;..;p9 (newest-first)."""
    soup = BeautifulSoup(html, "lxml"); out = []
    for tr in soup.select("table tr"):
        link = tr.select_one('a[href*="/equity/share-holding/"]')
        if not link: continue
        href = link.get("href", "")
        m = re.search(r'/share-holding/\d+/([^/]+)/', href)
        tk = m.group(1) if m and not m.group(1).isdigit() else re.sub(r'[^A-Z0-9]','',link.get_text(strip=True).upper())[:14]
        tds = [td.get_text(strip=True) for td in tr.find_all("td")]
        nums = [c for c in tds if re.match(r'^[\d,.\-%]+$', c) or c in ("-","")]
        # heuristic: last 9 numeric-ish cells are the quarter %s (newest-first on page)
        qs = []
        for c in tds:
            cc = c.replace("%","").replace(",","")
            qs.append(cc if re.match(r'^\d+(\.\d+)?$', cc) else ("x" if c in ("-","","x") else None))
        qcells = [c for c in qs if c is not None][-9:]
        while len(qcells) < 9: qcells = ["x"] + qcells
        val = None
        mval = re.search(r'([\d,]+\.?\d*)\s*Cr', " ".join(tds))
        if mval: val = mval.group(1).replace(",","")
        out.append(f"{tk} | {link.get_text(strip=True)} | {val or 'x'} | {qcells[0]} | {';'.join(qcells)}")
    return out

def main():
    roster = {"meta": {"filing_quarter": "Sep 2026",
              "quarters": QUARTERS, "quarter_label": "Q2 FY27 (Sep 2026 filings)"},
              "individuals": [], "fiis": []}
    for typ, url in IDX.items():
        html = get(url)
        if not html:
            print("INDEX FETCH FAILED:", typ); continue
        rows = parse_index(html, typ)
        roster["individuals" if typ == "individual" else "fiis"] = rows
        print(typ, "investors:", len(rows))
        for r in rows:
            h = get(r["url"]); time.sleep(2)
            if not h: print("  detail failed", r["id"]); continue
            lines = parse_detail(h)
            if lines:
                open(os.path.join(RAW, r["id"] + ".txt"), "w").write("\n".join(lines) + "\n")
    json.dump(roster, open(os.path.join(DATA, "roster.json"), "w"), indent=1)
    print("roster written")

if __name__ == "__main__":
    main()
