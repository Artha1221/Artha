"""Official NSE data: exchange-filed XBRL results, shareholding, corporate actions and the daily bhavcopy.

Every download is cached under ecc/data_export/cache/, so rebuilds don't hit NSE again. Stdlib only.
Monetary XBRL facts are converted from rupees to ₹ crore; ratios stay as fractions (0.0111 = 1.11%).
"""

import csv
import http.client
import io
import json
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

CACHE = Path(__file__).parent / "cache"
API = "https://www.nseindia.com/api/"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/130.0 Safari/537.36", "Referer": "https://www.nseindia.com/"}
BHAV = "https://nsearchives.nseindia.com/content/cm/BhavCopy_NSE_CM_0_0_0_{:%Y%m%d}_F_0000.csv.zip"


def get(url, refresh=False):
    path = CACHE / re.sub(r"[^\w.-]", "_", url.split("//", 1)[1])[:180]
    if path.exists() and not refresh:
        return path.read_bytes()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
                data = r.read()
            break
        except (OSError, http.client.HTTPException) as e:  # includes a body cut off mid-download
            if attempt == 2 or getattr(e, "code", None) == 404:  # 404 = no file that day (holiday); don't retry
                raise
            time.sleep(2 ** attempt)
    time.sleep(0.5)  # be polite to NSE
    CACHE.mkdir(exist_ok=True)
    path.write_bytes(data)
    return data


def api(path, refresh=True):
    """Listings change as companies file, so API calls refresh by default; XBRL files never change."""
    return json.loads(get(API + path, refresh))


def day(text):
    return datetime.strptime(text.title(), "%d-%b-%Y").date()


def _latest_integrated_url(rows, symbol, end):
    urls = {row["xbrl"] for row in rows}
    if len(urls) == 1:
        return urls.pop()
    times = {}
    for row in rows:
        for field in ("revised_Date", "broadcast_Date", "creation_Date"):
            try:
                stamp = datetime.strptime((row.get(field) or "").title(), "%d-%b-%Y %H:%M:%S")
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"{symbol} {end}: cannot date competing integrated filings")
        url = row["xbrl"]
        times[url] = max(times.get(url, stamp), stamp)
    latest = max(times.values())
    winners = [url for url, stamp in times.items() if stamp == latest]
    if len(winners) != 1:
        raise ValueError(f"{symbol} {end}: competing integrated filings have the same latest timestamp")
    return winners[0]


def filings(symbol, consolidated):
    """Exchange-filed results with XBRL, keyed by period end: {date: xbrl_url}. Newer filings win."""
    out = {}
    for period in ("Annual", "Quarterly"):  # legacy listing, up to Dec 2024
        legacy = api(f"corporates-financial-results?index=equities&symbol={quote(symbol)}&period={period}")
        for x in legacy if isinstance(legacy, list) else []:  # companies listed after 2024 get {"data": [], "msg": "no data found"}
            if (x["consolidated"] == "Consolidated") == consolidated and x.get("xbrl", "").endswith(".xml"):
                out.setdefault(day(x["toDate"]), x["xbrl"])
    integrated = {}
    for x in api(f"integrated-filing-results?symbol={quote(symbol)}&type=Integrated%20Filing-%20Financials")["data"]:
        if x["consolidated"] == ("Consolidated" if consolidated else "Standalone") and (x.get("xbrl") or "").endswith(".xml"):
            integrated.setdefault(day(x["qe_Date"]), []).append(x)
    for end, rows in integrated.items():
        out[end] = _latest_integrated_url(rows, symbol, end)
    return dict(sorted(out.items()))


def facts(url, end, fiscal_start_month=4):
    """Facts for the period the filing reports (ending `end`), without segment breakdowns:
    {tag: {(start, end): value}}; start is None for instants. Comparative columns are skipped."""
    root = ET.fromstring(get(url))
    periods = {}
    for c in root.iter():
        if c.tag.endswith("}context") and c.find(".//{*}segment") is None and c.find(".//{*}scenario") is None:
            p = {e.tag.split("}")[1]: date.fromisoformat(e.text.strip()[:10]) for e in c.find("{*}period")}
            periods[c.get("id")] = (p.get("startDate"), p.get("endDate") or p.get("instant"))
    # NSE result filings name their main columns by position. Older files mis-date "FourD" (year to date) as the
    # quarter or omit these contexts entirely, so derive them from the period end.
    periods.setdefault('OneD', (date(end.year, end.month - 2, 1), end))  # preserve filed half-year periods
    periods.setdefault('OneI', (None, end))
    periods['FourD'] = (date(end.year - (end.month < fiscal_start_month), fiscal_start_month, 1), end)
    out = {}
    for e in root:
        ctx, unit = e.get("contextRef"), e.get("unitRef") or ""
        if ctx in periods and periods[ctx][1] == end and e.text and re.fullmatch(r"-?\d+(\.\d+)?", e.text.strip()):
            v = float(e.text)
            money = unit.upper().startswith("INR") and "SHARE" not in unit.upper()  # INR, INR1…; not INRPerShare
            # shortcut: some older filings omit unitRef (e.g. HDFC FY24 Assets); a unitless value ≥ 1e7 is taken
            # as rupees. A unitless share count would be misread; switch to schema lookups if that ever appears.
            money = money or (not unit and abs(v) >= 1e7)
            out.setdefault(e.tag.split("}")[1], {})[periods[ctx]] = v / 1e7 if money else v
    return out


def series(symbol, consolidated, since=date.min):
    """All filed facts for a company across filings for periods ending on or after `since`: {tag: {(start, end): value}}."""
    out = {}
    for end, url in filings(symbol, consolidated).items():
        if end < since:
            continue
        for tag, vals in facts(url, end).items():
            out.setdefault(tag, {}).update(vals)
    return out


def quarter(s, tag, end):
    """Value for the three months ending `end`, or None."""
    return next((v for (a, b), v in s.get(tag, {}).items() if b == end and a and 80 < (b - a).days < 100), None)


def year(s, tag, end):
    return next((v for (a, b), v in s.get(tag, {}).items() if b == end and a and 360 < (b - a).days < 370), None)


def instant(s, tag, end):
    return s.get(tag, {}).get((None, end))


def bhav(symbol, on):
    """Official NSE close and previous close for `symbol` (EQ series) on trading day `on`."""
    with zipfile.ZipFile(io.BytesIO(get(BHAV.format(on)))) as z:
        rows = csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8"))
        r = next(r for r in rows if r["TckrSymb"] == symbol and r["SctySrs"] == "EQ")
        return float(r["ClsPric"]), float(r["PrvsClsgPric"])


def close(symbol, on):
    return bhav(symbol, on)[0]


def bhav_all(on):
    """Every EQ-series row of the official NSE bhavcopy for `on`: {symbol: (open, high, low, close, volume, prev_close)}.
    Raises urllib.error.HTTPError 404 on non-trading days."""
    with zipfile.ZipFile(io.BytesIO(get(BHAV.format(on)))) as z:
        rows = csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8"))
        return {r["TckrSymb"]: (float(r["OpnPric"]), float(r["HghPric"]), float(r["LwPric"]), float(r["ClsPric"]),
                                int(float(r["TtlTradgVol"] or 0)), float(r["PrvsClsgPric"]))
                for r in rows if r["SctySrs"] in ("EQ", "BE", "RR", "IV")}  # RR = REITs, IV = InvITs


def index_close(name, on):
    """Official NSE closing value of index `name` (e.g. "Nifty 50") on trading day `on`."""
    text = get(f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{on:%d%m%Y}.csv").decode("utf-8")
    return next(float(r["Closing Index Value"]) for r in csv.DictReader(io.StringIO(text)) if r["Index Name"] == name)


def shareholding(symbol):
    """Promoter and public holding by quarter: {date: (promoter_pct, public_pct)}."""
    return {day(x["date"]): (float(x["pr_and_prgrp"]), float(x["public_val"]))
            for x in api(f"corporate-share-holdings-master?index=equities&symbol={quote(symbol)}")}


def dividends(symbol):
    """Dividend corporate actions: [(ex_date, subject)]."""
    return [(day(x["exDate"]), x["subject"]) for x in api(f"corporates-corporateActions?index=equities&symbol={quote(symbol)}")
            if "dividend" in x["subject"].lower() and x["exDate"] != "-"]
