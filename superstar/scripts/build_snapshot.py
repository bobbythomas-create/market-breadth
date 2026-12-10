#!/usr/bin/env python3
import json, os, re, glob, datetime

ROSTER = json.load(open("data/roster.json"))
QUARTERS = ROSTER["meta"]["quarters"]           # oldest-first, 9 labels (Sep2024..Sep2026)
RAWDIR = "data/raw"

# Ticker alias normalisation (merge variants to one join key)
ALIAS = {"FINOLEXIND": "FINPIPE", "FINPIPE": "FINPIPE", "MAJESTICA": "MAJESAUT",
         "VASADENT": "DENTALKART", "HNDFDS": "HNDFDS"}

# Sector map for high-signal / frequent tickers; rest -> Unknown
SECTOR = {
 "RELIANCE":"Energy/Conglomerate","JIOFIN":"Financials","WIPRO":"IT","DMART":"Retail",
 "TITAN":"Consumer Durables","NEULANDLAB":"Pharma","LAURUSLABS":"Pharma","APLAPOLLO":"Metals/Steel",
 "SHAILY":"Industrials","SAFARI":"Consumer Durables","AURIONPRO":"IT","XPROINDIA":"Industrials",
 "STARHEALTH":"Insurance","FORTIS":"Healthcare","FEDERALBNK":"Banks","CANBK":"Banks",
 "SUDARSCHEM":"Chemicals","GREENLAM":"Building Materials","RKFORGE":"Auto Components","KILITCH":"Pharma",
 "GUJAPOLLO":"Industrials","AMRUTANJAN":"FMCG/Pharma","MAJESAUT":"Auto Components","ARROWGREEN":"Packaging",
 "GEOJITFSL":"Financials","DATAMATICS":"IT","KERALAYUR":"Pharma/FMCG","PDSL":"Textiles/Apparel",
 "STAR":"Pharma","AGI":"Packaging","RELIGARE":"Financials","KAMAHOLD":"Chemicals/Holding",
 "NSIL":"Holding","UFLEX":"Packaging","CENTUM":"Electronics","RUBFILA":"Chemicals",
 "HIGHENE":"Industrials","SAMBANDAM":"Textiles","THOMASCOTT":"Apparel","INFLAME":"Consumer Durables",
 "AVGLOG":"Logistics","SUNDROP":"FMCG","SHILPAMED":"Pharma","CONCORDBIO":"Pharma","CONCORDBIOTECH":"Pharma",
 "METROBRAND":"Retail","STYLEBAAZA":"Retail","WABAG":"Water/Infra","NCC":"Construction","CRISIL":"Financials",
 "JUBLPHARMA":"Pharma","JUBLINGREA":"Chemicals","NAZARA":"Media/Gaming","TATACOMM":"Telecom",
 "ESCORTS":"Auto","KARURVYSYA":"Banks","IKS":"Healthcare","CONCORDBIO":"Pharma","METROBRANDS":"Retail",
 "HDFCBANK":"Banks","ICICIBANK":"Banks","AXISBANK":"Banks","KOTAKBANK":"Banks","INDUSINDBK":"Banks",
 "BHARTIARTL":"Telecom","DIVISLAB":"Pharma","LT":"Capital Goods","M&M":"Auto","HINDALCO":"Metals",
 "NTPC":"Power","POWERGRID":"Power","BEL":"Defence","PHOENIXLTD":"Realty","NAUKRI":"Internet",
 "GODREJPROP":"Realty","BHARATFORG":"Auto Components","IRB":"Infrastructure","SUNPHARMA":"Pharma",
 "ETERNAL":"Internet","GLENMARK":"Pharma","MCX":"Financials","INDIGO":"Aviation","SHRIRAMFIN":"Financials",
 "VBL":"FMCG","HEROMOTOCO":"Auto","CHOLAFIN":"Financials","APOLLOHOSP":"Healthcare","HDFCAMC":"Financials",
 "NAVINFLUOR":"Chemicals","ICICIGI":"Insurance","HDFCLIFE":"Insurance","SRF":"Chemicals","CIPLA":"Pharma",
 "360ONE":"Financials","ADANIGREEN":"Power","ADANIENT":"Conglomerate","ADANIPORTS":"Infrastructure",
 "ITC":"FMCG","ADANIPOWER":"Power","ADANIENSOL":"Power","GMRAIRPORT":"Infrastructure","JSWENERGY":"Power",
 "PATANJALI":"FMCG","TIINDIA":"Auto Components","AUBANK":"Banks","MFSL":"Insurance","MANAPPURAM":"Financials",
 "AEGISLOG":"Logistics","HFCL":"Telecom Equip","GRANULES":"Pharma","LALPATHLAB":"Healthcare","RBLBANK":"Banks",
 "KEI":"Capital Goods","AVL":"Retail","TI":"FMCG","INOXWIND":"Capital Goods","WELCORP":"Metals/Steel",
 "ABCAPITAL":"Financials","CRAFTSMAN":"Auto Components","PNBHOUSING":"Financials","CEATLTD":"Auto Components",
 "USHAMART":"Metals/Steel","FIRSTCRY":"Internet","BBOX":"IT","CENTURYPLY":"Building Materials",
 "SAGCEM":"Cement","JSFB":"Banks","LODHA":"Realty","MAXHEALTH":"Healthcare","NHPC":"Power","MCX":"Financials",
 "KALYANKJIL":"Retail","HAVELLS":"Consumer Durables","AIAENG":"Capital Goods","MRF":"Auto Components",
 "PAGEIND":"Apparel","THERMAX":"Capital Goods","SUNDARMFIN":"Financials","INDIAMART":"Internet",
 "JYOTHYLAB":"FMCG","PAYTM":"Internet","SUNDRMFAST":"Auto Components","VMART":"Retail","GMMPFAUDLR":"Capital Goods",
 "CHEMPLASTS":"Chemicals","COHANCE":"Pharma","SAMMAANCAP":"Financials","INTELLECT":"IT","TDPOWERSYS":"Capital Goods",
 "AMBER":"Consumer Durables","PVRINOX":"Media","PGIL":"Apparel","GRAVITA":"Recycling","PRICOLLTD":"Auto Components",
 "ABREL":"Realty","GOKEX":"Apparel","NEWGEN":"IT","PRAJIND":"Capital Goods","ARVINDFASN":"Apparel",
 "RSYSTEMS":"IT","GANECOS":"Recycling","SPANDANA":"Financials","HATSUN":"FMCG","APTUS":"Financials",
 "SAREGAMA":"Media","IXIGO":"Internet","VAIBHAVGBL":"Retail","YASHO":"Chemicals","HARIOMPIPE":"Metals/Steel",
 "AFFLE":"Internet","SBFC":"Financials","NEOGEN":"Chemicals","RACLGEAR":"Auto Components","SCODATUBES":"Metals/Steel",
 "JKTYRE":"Auto Components","UJJIVANSFB":"Banks","ARTEMISMED":"Healthcare","EQUITASBNK":"Banks","HOMEFIRST":"Financials",
 "NORTHARC":"Financials","BLACKBUCK":"Logistics","NEPHROPLUS":"Healthcare","SHADOWFAX":"Logistics","PARAGMILK":"FMCG",
 "LENSKART":"Retail","URBANCO":"Internet","AEQUS":"Industrials","BLUESTONE":"Retail","CLEANMAX":"Power",
 "FEDERALBNK":"Banks","CUB":"Banks","IIFL":"Financials","LICHSGFIN":"Financials","IIFLCAPS":"Financials",
 "5PAISA":"Financials","REDINGTON":"IT Distribution","ACE":"Capital Goods","IEX":"Financials","ALIVUS":"Pharma",
 "KSCL":"Agri","WPIL":"Capital Goods","GLOBUSSPR":"Beverages","NIITMTS":"Education","MEDIASSIST":"Healthcare",
 "MATRIMONY":"Internet","AWHCL":"Waste Mgmt","EVERESTIND":"Building Materials","NIITLTD":"Education",
 "DCAL":"Pharma","APEX":"FMCG","FAIRCHEMOR":"Chemicals","DATAPATTNS":"Defence","RAINBOW":"Healthcare",
 "PARAS":"Defence","CAMS":"Financials","AZAD":"Defence","ABDL":"Beverages","IGIL":"Consumer Services",
 "DOMS":"Stationery","AAVAS":"Financials","ASKAUTOLTD":"Auto Components","CROMPTON":"Consumer Durables",
 "SAPPHIRE":"QSR","JLHL":"Healthcare","GALAXYSURF":"Chemicals","SAMHI":"Hotels","EPL":"Packaging",
 "INDIGOPNTS":"Paints","FLUOROCHEM":"Chemicals","SUDARSCHEM":"Chemicals","KRBL":"FMCG","TRIVENI":"Sugar",
 "DALMIASUG":"Sugar","AVADHSUGAR":"Sugar","MAGADSUGAR":"Sugar","UTTAMSUGAR":"Sugar","TCPLPACK":"Packaging",
 "VST":"FMCG","VSTIND":"FMCG","UBL":"Beverages","SUNDARMFIN":"Financials","AURUM":"Realty/PropTech",
 "ORIENTBELL":"Building Materials","DUROPLY":"Building Materials","SARDAPLY":"Building Materials",
 "RPSGVENT":"Services","AJMERA":"Realty","ALLCARGO":"Logistics","LTFOODS":"FMCG","DBREALTY":"Realty",
 "DEEPAKFERT":"Chemicals","HCC":"Construction","ICIL":"Textiles","MPSLTD":"IT","SARDAEN":"Metals/Mining",
 "KINGFA":"Chemicals","PDS":"Textiles/Apparel","FORTIS":"Healthcare","TATACOMM":"Telecom",
 "TMPV":"Auto","TMCV":"Auto","GENUSPOWER":"Capital Goods","NATCOPHARM":"Pharma","SCHNEIDER":"Capital Goods",
 "AMBER":"Consumer Durables","VADILENT":"FMCG","BENGALASM":"Holding","KANORICHEM":"Chemicals",
 "ATULAUTO":"Auto","ELECON":"Capital Goods","REPRO":"Services","VAIBHAVGBL":"Retail","TAC":"IT/Security",
 "THEJO":"Industrials","TIL":"Capital Goods","ADOR":"Capital Goods","AVANTEL":"Defence","DMCC":"Chemicals",
 "VALIANT":"Telecom Equip","SUNFLAG":"Metals/Steel","STYRENIX":"Chemicals","FREDUN":"Pharma","HNDFDS":"FMCG",
 "MODINATURAL":"FMCG","RUPA":"Apparel","SIYSIL":"Textiles","CARYSIL":"Consumer Durables","DYNAMATECH":"Capital Goods",
 "SGMART":"Metals/Trading","PLAZACABLE":"Capital Goods","PARAGONF":"Financials","CHOICEIN":"Financials",
 "IRIS":"IT","WINDMACHIN":"Capital Goods","PRATAAP":"FMCG","DIAMONDYD":"FMCG","INDOSTAR":"Financials",
 "SANGAMIND":"Textiles","THIRUMALCHM":"Chemicals","NOCIL":"Chemicals","ASTRAZEN":"Pharma","ATUL":"Chemicals",
 "DLINK":"IT Hardware","KGDENIM":"Textiles","ASAHIINDIA":"Auto Components","LMW":"Capital Goods",
 "ELGIEQUIP":"Capital Goods","BANARISUG":"Sugar","FINPIPE":"Building Materials","KAMDHENU":"Metals/Steel",
 "KAMOPAINTS":"Paints","ASTRAMICRO":"Defence","GQG":"x",
}

def norm_tk(tk):
    tk = (tk or "NA").strip().upper()
    return ALIAS.get(tk, tk)

def pnum(s):
    s = s.strip()
    if s in ("", "x", "-", "NA"): return None
    try: return float(s)
    except: return None

def parse_raw(path):
    out = {}  # ticker -> {name, value, hist[9 newest-first]}
    for line in open(path):
        line = line.strip()
        if not line or "|" not in line: continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 6:
            tk, nm, _sec, val, _lat, hist = parts
        elif len(parts) == 5:
            tk, nm, val, _lat, hist = parts
        else:
            continue
        tk = norm_tk(tk)
        if tk in ("NA", ""):
            tk = re.sub(r'[^A-Z0-9]', '', nm.upper())[:14] or "NA"
        qs = [pnum(x) for x in hist.split(";")]
        while len(qs) < 9: qs.append(None)
        qs = qs[:9]
        v = pnum(val)
        if tk not in out:
            out[tk] = {"name": nm, "value": v, "hist": qs[:]}
        else:
            o = out[tk]
            if v is not None and (o["value"] is None or v > o["value"]):
                o["value"] = v; o["name"] = nm
            o["hist"] = [max([x for x in (a, b) if x is not None], default=None)
                         for a, b in zip(o["hist"], qs)]
    return out

def signal_of(qs):
    s26, j26 = qs[0], qs[1]
    older = any(x is not None for x in qs[1:])
    if s26 is not None and not older: return "new"
    if s26 is not None and j26 is not None:
        if s26 > j26 + 0.05: return "added"
        if s26 < j26 - 0.05: return "trimmed"
        return "hold"
    if s26 is not None: return "new"
    return "hold"  # s26 None but held recently (unfiled latest)

investors = []
stocks = {}
for typ, key in (("individual", "individuals"), ("fii", "fiis")):
    for r in ROSTER[key]:
        inv = {"id": r["id"], "name": r["name"], "type": typ,
               "portfolio_value_cr": r["value_cr"], "value_change_pct": r.get("chg"),
               "num_stocks": r["n"],
               "sources": ["trendlyne-index", "trendlyne-detail"]}
        path = os.path.join(RAWDIR, r["id"] + ".txt")
        holdings = []
        if os.path.exists(path):
            raw = parse_raw(path)
            for tk, d in raw.items():
                qs = d["hist"]                 # newest-first
                s26, j26 = qs[0], qs[1]
                if s26 is None and j26 is None:
                    continue                   # not a current holding; drop stale/ancient
                cur = s26 if s26 is not None else j26
                hist_oldest = list(reversed(qs))  # align to meta.quarters (oldest-first)
                qoq = (round(s26 - j26, 2) if (s26 is not None and j26 is not None) else None)
                sig = signal_of(qs)
                sec = SECTOR.get(tk, "Unknown")
                holdings.append({"stock": d["name"], "ticker": tk, "sector": sec,
                                 "value_cr": d["value"], "holding_pct": cur,
                                 "qoq_change_pct": qoq, "signal": sig,
                                 "history": hist_oldest})
                if tk not in stocks:
                    stocks[tk] = {"name": d["name"], "sector": sec}
            holdings.sort(key=lambda h: (h["value_cr"] or 0), reverse=True)
        if holdings:
            inv["holdings"] = holdings
            # top sectors by value
            secsum = {}
            tot = sum(h["value_cr"] or 0 for h in holdings) or 1
            for h in holdings:
                secsum[h["sector"]] = secsum.get(h["sector"], 0) + (h["value_cr"] or 0)
            inv["top_sectors"] = [{"name": s, "pct": round(100*v/tot, 1)}
                                  for s, v in sorted(secsum.items(), key=lambda x: -x[1])[:3]]
            inv["recent_buys"] = [{"stock": h["stock"], "change_pct": h["qoq_change_pct"]}
                                  for h in holdings if h["signal"] in ("new", "added")][:5]
            inv["recent_sells"] = [{"stock": h["stock"], "change_pct": h["qoq_change_pct"]}
                                   for h in holdings if h["signal"] == "trimmed"][:5]
        investors.append(inv)

snap = {
 "meta": {
   "generated_at": datetime.datetime.now().astimezone().isoformat(),
   "quarter_label": ROSTER["meta"]["quarter_label"],
   "filing_quarter": ROSTER["meta"]["filing_quarter"],
   "quarters": QUARTERS,
   "sources_used": ["trendlyne-individual-index", "trendlyne-fii-index", "trendlyne-detail"],
   "baseline": True,
   "valuation_note": ("Holdings reflect the Sep 2026 (Q2 FY27) shareholding filings, the latest "
      "COMPLETE quarter; some companies file late so the newest column can understate. Portfolio "
      "values are marked to recent prices and move with the market, not just with stake changes. "
      "Only stakes >=1% are disclosed, so an absent position may simply be below 1%."),
   "gaps": [
     "Baseline run: no previous snapshot, so QoQ diff, new-entrant radar, win-rate and promoter-alignment tabs are limited.",
     "No Screener fundamentals fetched (user choice): Screener-tab quality gates inactive.",
     "Large portfolios (Mukul, Dheeraj via Firecrawl = full; others top-by-value): Sangeetha, Sharad Kanayalal Shah, Ashok Kumar Jain, Dipak Kanayalal Shah, big FIIs captured at top holdings depth, long micro-cap tail truncated.",
     "Sectors mapped for ~200 high-signal tickers; long tail shows 'Unknown'.",
     "No intra-quarter bulk/block or news layer pulled this run.",
     "Multi-entity rows (e.g. Damani DMART, Ambani Reliance) collapsed to the principal disclosed stake per stock."
   ]
 },
 "investors": investors,
 "stocks": stocks
}
json.dump(snap, open("snapshot.json", "w"), indent=1)
nind = sum(1 for i in investors if i["type"]=="individual")
nfii = sum(1 for i in investors if i["type"]=="fii")
full = sum(1 for i in investors if i.get("holdings"))
hcount = sum(len(i.get("holdings",[])) for i in investors)
print(f"investors: {len(investors)} ({nind} ind + {nfii} fii), full-depth: {full}, holdings rows: {hcount}, unique stocks: {len(stocks)}")
