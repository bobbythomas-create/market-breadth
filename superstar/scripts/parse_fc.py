#!/usr/bin/env python3
# Parse a Firecrawl scrape JSON (Trendlyne investor page) markdown holdings table
# into pipe lines: TICKER | Name | value_cr | sep2026pct | q1;..;q9  (newest-first)
import json, sys, re, glob

def tonum(cell):
    cell = cell.strip()
    if not cell or cell == '-' or cell.lower() == 'x':
        return None
    m = re.match(r'([\d,]+\.?\d*)\s*(Cr|L|K)?', cell)
    if not m: return None
    v = float(m.group(1).replace(',', ''))
    u = m.group(2)
    if u == 'L': v *= 0.01
    elif u == 'K': v *= 0.00001
    return round(v, 3)

def pct(cell):
    cell = cell.strip().replace('%', '')
    if not cell or cell == '-': return 'x'
    try:
        float(cell); return cell
    except: return 'x'

def main(injson, outpath):
    d = json.load(open(injson))
    md = d.get('markdown', '')
    rows = []
    for line in md.splitlines():
        if 'share-holding' not in line: continue
        if not line.strip().startswith('|'): continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        # find the name/url cell
        nm = None; url = None; ci = None
        for i, c in enumerate(cells):
            m = re.search(r'\[([^\]]+)\]\((https?://[^)\s]+)', c)
            if m:
                nm, url, ci = m.group(1).strip(), m.group(2), i
                break
        if nm is None: continue
        # ticker from url: /equity/share-holding/<id>/<TICKER>/latest/...
        tk = 'NA'
        parts = url.split('/')
        if 'share-holding' in parts:
            k = parts.index('share-holding')
            if k+2 < len(parts):
                cand = parts[k+2]
                tk = cand if cand and not cand.isdigit() else 'NA'
        if tk == 'NA':
            tk = re.sub(r'[^A-Z0-9]', '', nm.upper())[:12] or 'NA'
        rest = cells[ci+1:]
        # rest: value, qty, change, q(Sep26..Sep24)x9, [history]
        value = tonum(rest[0]) if len(rest) > 0 else None
        qs = rest[3:12] if len(rest) >= 12 else rest[3:]
        qs = [pct(x) for x in qs]
        while len(qs) < 9: qs.append('x')
        qs = qs[:9]
        latest = qs[0]
        vv = value if value is not None else 'x'
        rows.append(f"{tk} | {nm} | {vv} | {latest} | {';'.join(qs)}")
    open(outpath, 'w').write('\n'.join(rows) + '\n')
    print(f"{outpath}: {len(rows)} rows")

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
