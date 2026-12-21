"""Live & snapshot auto-updater for consensus targets, broker/SEBI reports, TTM fundamentals, and NSE filings (stdlib only)."""

from __future__ import annotations

import http.cookiejar
import json
import logging
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SNAPSHOT_PATH = DATA / "live_market.json"
IST = timezone(timedelta(hours=5, minutes=30))
TTL_SECONDS = 6 * 3600
FAIL_TTL_SECONDS = 1800
REPORT_WINDOW_DAYS = 100
TRENDLYNE_TTL_SECONDS = 2 * 3600

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
NSE_HEADERS = {"User-Agent": UA, "Referer": "https://www.nseindia.com/"}

SHORT_ALIASES = {
    "SUNPHARMA": "Sun Pharma",
    "HDFCBANK": "HDFC Bank",
    "ICICIBANK": "ICICI Bank",
    "KOTAKBANK": "Kotak Bank",
    "AXISBANK": "Axis Bank",
    "INDUSINDBK": "IndusInd Bank",
    "SBIN": "SBI",
    "TCS": "TCS",
    "INFY": "Infosys",
    "HINDUNILVR": "HUL",
    "LT": "L&T",
    "M&M": "Mahindra",
    "DRREDDY": "Dr Reddy",
    "BAJFINANCE": "Bajaj Finance",
    "BAJAJFINSV": "Bajaj Finserv",
    "MARUTI": "Maruti Suzuki",
    "BHARTIARTL": "Bharti Airtel",
    "ADANIENT": "Adani Enterprises",
    "ADANIPORTS": "Adani Ports",
    "TATASTEEL": "Tata Steel",
    "TATAMOTORS": "Tata Motors",
    "TMPV": "Tata Motors",
    "TATAPOWER": "Tata Power",
    "TATACONSUM": "Tata Consumer",
    "POWERGRID": "Power Grid",
    "NTPC": "NTPC",
    "ONGC": "ONGC",
    "IOC": "Indian Oil",
    "BPCL": "BPCL",
    "HPCL": "HPCL",
    "JIOFIN": "Jio Financial",
    "ETERNAL": "Zomato",
    "DMART": "DMart",
    "SBILIFE": "SBI Life",
    "HDFCLIFE": "HDFC Life",
    "ICICIGI": "ICICI Lombard",
    "SHRIRAMFIN": "Shriram Finance",
    "CHOLAFIN": "Cholamandalam",
    "MUTHOOTFIN": "Muthoot Finance",
    "BSE": "BSE",
    "MCX": "MCX",
    "CDSL": "CDSL",
    "CAMS": "CAMS",
}

BROKERS = [
    "Choice Institutional Equities", "Choice Institutional", "Choice Equity", "Choice Broking",
    "Kotak Institutional Equities", "Kotak Institutional", "Kotak Securities",
    "ICICI Securities", "ICICI Securities Limited", "ICICI Direct", "HDFC Securities", "HDFC Sec", "Motilal Oswal",
    "Nuvama", "Nuvama Institutional", "Axis Securities", "Axis Direct", "Axis Capital", "Prabhudas Lilladher",
    "PL Capital", "Emkay Global", "Emkay",
    "JM Financial", "Mirae Asset Sharekhan", "Sharekhan", "Elara Capital", "Anand Rathi",
    "Geojit", "KRChoksey", "DRChoksey", "Systematix", "Ventura", "Yes Securities",
    "IDBI Capital", "SBI Securities", "Bajaj Broking", "LKP Securities", "Dolat Capital",
    "Nomura", "CLSA", "Jefferies", "Goldman Sachs", "Morgan Stanley", "JPMorgan", "JP Morgan",
    "Citigroup", "Citi", "HSBC", "UBS", "Bernstein", "Macquarie", "Bank of America", "BofA",
    "Investec", "IIFL", "DAM Capital", "Antique", "Nirmal Bang", "Centrum", "Monarch",
    "SMC Global", "Mehta Equities", "Bonanza", "Angel One", "Swastika", "StoxBox", "BP Equities",
    "Hem Securities", "Sushil Finance", "InCred", "InCred Equities", "Avendus", "Spark Capital", "PhillipCapital",
    "Philip Capital", "Equirus", "Chola Securities", "BOB Capital", "SMIFS", "Arihant Capital",
    "Asit C Mehta", "Khandwala", "Reliance Securities",
]
SEBI_ANALYSTS = [
    "Sumeet Bagadia", "Kunal Bothra", "Anuj Gupta", "Kunal Rambhia", "Sandeep Jain",
    "Gaurav Bissa", "Vaishali Parekh", "Rajesh Palviya", "Ganesh Dongre", "Mehul Kothari",
    "Nilesh Jain", "Avinash Gorakshakar", "Prakash Gaba", "Simi Bhaumik", "Hemen Kapadia",
    "SEBI-registered", "SEBI registered",
]
BROKER_RE = re.compile(r"\b(" + "|".join(re.escape(b) for b in sorted(BROKERS, key=len, reverse=True)) + r")\b", re.I)
SEBI_RE = re.compile(r"\b(" + "|".join(re.escape(s) for s in sorted(SEBI_ANALYSTS, key=len, reverse=True)) + r")\b", re.I)
TP_AFTER_RE = re.compile(
    r"(?:target\s*(?:price)?\s*(?:of|at|to|cut\s*to|raised\s*to|hiked\s*to|slashed\s*to|set\s*at|up\s*to|pegged\s*at)?|\btp\b\s*(?:of|at)?)\s*(?:rs\.?|inr|₹)\s*(\d[\d,]*(?:\.\d+)?)",
    re.I,
)
TP_BEFORE_RE = re.compile(r"(?:rs\.?|inr|₹)\s*(\d[\d,]*(?:\.\d+)?)\s*(?:target\s*(?:price)?|tp\b)", re.I)
SCAM_RE = re.compile(r"\b(fraud\w*|scam\w*|impersonat\w*|fake\s+tip)\b", re.I)
SOCIAL_SOURCE_RE = re.compile(r"\b(facebook|instagram|telegram|youtube|twitter|x\.com|reddit|whatsapp)\b", re.I)

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
_INDEX_SYMBOLS = {"NIFTY", "NIFTY50", "BANKNIFTY", "SENSEX", "FINNIFTY", "MIDCPNIFTY"}
_SKIP_REPORT_TYPES = {
    "daily note", "ipo subscribe", "ipo avoid", "ipo neutral", "ipo",
    "economy", "sector", "derivative", "commodity", "currency",
}
_TL_TR_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_TL_TD_RE = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S | re.I)
_TL_LD_RE = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S | re.I)
_TL_DATE_RE = re.compile(r"\b(\d{1,2}\s+[A-Za-z]{3,4}\s+20\d{2})\b", re.I)
_TL_STOCK_RE = re.compile(r"/research-reports/stock/\d+/([A-Z0-9&.-]+)/|/equity/\d+/([A-Z0-9&.-]+)/", re.I)
_TL_BROKER_RE = re.compile(r'<a\b[^>]*href="[^"]*?/research-reports/broker/[^"]*"[^>]*>(.*?)</a>', re.S | re.I)
_TL_POST_RE = re.compile(r'href="(https://trendlyne\.com/posts/\d+/[^"\s<>]+)"', re.I)
_TL_PDF_TITLE_RE = re.compile(r'<a\b[^>]*href="https://trendlyne\.com/get-document/post/pdf/\d+/?"[^>]*>(.*?)</a>', re.S | re.I)
_TL_STOCK_NAME_RE = re.compile(r'<a\b[^>]*href="https://trendlyne\.com/research-reports/stock/\d+/[^"]*"[^>]*>(.*?)</a>', re.S | re.I)
_TL_TP_RE = re.compile(r"(?:price\s+target\s+of|target\s*(?:price)?\s*(?:of|at)?)\s*(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d+)?)", re.I)

NEWS_GROUPS = [
    ("Results", r"financial result|outcome of board meeting|board meeting intimation"),
    ("Corporate actions", r"dividend|record date|bonus|split|buy ?back|rights issue"),
    ("Deals", r"merger|amalgamation|acquisition|scheme of arrangement|demerger|joint venture|fund raising|qip"),
    ("Leadership", r"director|appointment|resignation|cessation|management|kmp"),
    ("Ratings", r"credit rating"),
    ("Clarifications", r"news verification|clarification"),
    ("Press and presentations", r"press release|investor presentation"),
    ("Legal", r"litigation|dispute|penalt|order"),
]

_LOCK = threading.Lock()
_SNAPSHOT: dict | None = None
_BUNDLE_CACHE: dict[str, dict] = {}
_NEWS_CACHE: dict[str, tuple[float, list]] = {}
_PRESS_CACHE: dict[str, tuple[float, list]] = {}
_TRENDLYNE_CACHE: dict[str, object] = {"ts": 0.0, "by_symbol": {}}
_YAHOO_SESSION: dict[str, object] = {"opener": None, "crumb": "", "ts": 0.0}

TRUSTED_NEWS_PUBLISHERS = (
    "The Economic Times", "Economic Times", "Mint", "Livemint", "Moneycontrol",
    "Business Standard", "CNBC-TV18", "CNBC TV18", "Reuters", "Bloomberg",
    "NDTV Profit", "Financial Express", "The Hindu BusinessLine", "BusinessLine",
    "Business Today", "ET Now", "Fortune India", "Reuters India",
)
TRUSTED_PUB_RE = re.compile(
    r"\b(?:" + "|".join(re.escape(p) for p in TRUSTED_NEWS_PUBLISHERS) + r")\b",
    re.I,
)


def _load_snapshot() -> dict:
    global _SNAPSHOT
    with _LOCK:
        if _SNAPSHOT is not None:
            return _SNAPSHOT
        if SNAPSHOT_PATH.exists():
            try:
                _SNAPSHOT = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
                return _SNAPSHOT
            except Exception:
                pass
        _SNAPSHOT = {"companies": {}}
        return _SNAPSHOT


def _raw_num(block: dict, key: str):
    val = block.get(key)
    if isinstance(val, dict):
        val = val.get("raw")
    return float(val) if isinstance(val, (int, float)) else None


def _round_opt(val: float | None, digits: int = 2) -> float | None:
    if val is None:
        return None
    return round(val, digits)


def _cr(val: float | None) -> float | None:
    return round(val / 1e7, 2) if val is not None else None


def _pct(val: float | None) -> float | None:
    return round(val * 100.0, 2) if val is not None else None


def short_company_name(symbol: str, full_name: str) -> str:
    sym = (symbol or "").upper()
    if sym in SHORT_ALIASES:
        return SHORT_ALIASES[sym]
    name = re.sub(r"\([^)]*\)", "", full_name or "").strip()
    name = re.sub(r"\b(Limited|Ltd\.?|Private|Pvt\.?|Industries|Industry|Company|Corporation|Corp\.?|Enterprises)\b", "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip(" ,.-")
    return name or sym


def _yahoo_opener(force_refresh: bool = False):
    with _LOCK:
        now = time.monotonic()
        if not force_refresh and _YAHOO_SESSION["opener"] is not None and _YAHOO_SESSION["crumb"] and now - float(_YAHOO_SESSION["ts"]) < 1800:
            return _YAHOO_SESSION["opener"], str(_YAHOO_SESSION["crumb"])

    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    op.addheaders = [("User-Agent", UA)]
    try:
        op.open("https://fc.yahoo.com", timeout=6)
    except Exception:
        pass
    crumb = op.open("https://query2.finance.yahoo.com/v1/test/getcrumb", timeout=6).read().decode("utf-8", errors="ignore").strip()
    if not crumb:
        raise RuntimeError("Empty Yahoo crumb")
    with _LOCK:
        _YAHOO_SESSION["opener"] = op
        _YAHOO_SESSION["crumb"] = crumb
        _YAHOO_SESSION["ts"] = time.monotonic()
    return op, crumb


def fetch_yahoo_summary(symbol: str, timeout: int = 6) -> tuple[dict | None, dict | None]:
    sym = (symbol or "").upper()
    mods = "financialData,defaultKeyStatistics,recommendationTrend,summaryDetail"
    payload = None
    for retry in range(2):
        try:
            op, crumb = _yahoo_opener(force_refresh=(retry == 1))
            url = f"https://query2.finance.yahoo.com/v10/finance/quoteSummary/{urllib.parse.quote(sym)}.NS?modules={mods}&crumb={urllib.parse.quote(crumb)}"
            with op.open(url, timeout=timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            break
        except Exception as exc:
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403) and retry == 0:
                continue
            logger.warning("Yahoo summary fetch failed for %s: %s", sym, exc)
            return None, None

    summary = (payload or {}).get("quoteSummary") or {}
    if summary.get("error"):
        logger.warning("Yahoo summary error for %s: %s", sym, summary["error"])
    res = summary.get("result") or []
    if not res:
        return None, None
    item = res[0]
    fd = item.get("financialData") or {}
    ks = item.get("defaultKeyStatistics") or {}
    sd = item.get("summaryDetail") or {}
    trends = (item.get("recommendationTrend") or {}).get("trend") or []
    cur_trend = trends[0] if trends else {}
    now_iso = datetime.now(IST).date().isoformat()

    analysts = _raw_num(fd, "numberOfAnalystOpinions")
    mean = _raw_num(fd, "targetMeanPrice")
    low = _raw_num(fd, "targetLowPrice")
    high = _raw_num(fd, "targetHighPrice")
    median = _raw_num(fd, "targetMedianPrice")
    ratings = {
        k: int(cur_trend[k])
        for k in ("strongBuy", "buy", "hold", "sell", "strongSell")
        if isinstance(cur_trend.get(k), (int, float))
    }
    consensus = None
    if (analysts and mean) or ratings:
        consensus = {
            "analysts": int(analysts) if analysts else sum(ratings.values()),
            "low": _round_opt(low),
            "mean": _round_opt(mean),
            "high": _round_opt(high),
            "median": _round_opt(median),
            "recommendationKey": fd.get("recommendationKey") or None,
            "recommendationMean": _round_opt(_raw_num(fd, "recommendationMean")),
            "ratings": ratings or None,
            "source": "Analyst Consensus",
            "updatedAt": now_iso,
        }

    de_pct = _raw_num(fd, "debtToEquity")
    fundamentals = {
        "trailingEps": _round_opt(_raw_num(ks, "trailingEps")),
        "forwardEps": _round_opt(_raw_num(ks, "forwardEps")),
        "roePct": _pct(_raw_num(fd, "returnOnEquity")),
        "roaPct": _pct(_raw_num(fd, "returnOnAssets")),
        "profitMarginPct": _pct(_raw_num(fd, "profitMargins")),
        "operatingMarginPct": _pct(_raw_num(fd, "operatingMargins")),
        "grossMarginPct": _pct(_raw_num(fd, "grossMargins")),
        "debtToEquityPct": _round_opt(de_pct),
        "deRatio": _round_opt(de_pct / 100.0) if de_pct is not None else None,
        "currentRatio": _round_opt(_raw_num(fd, "currentRatio")),
        "quickRatio": _round_opt(_raw_num(fd, "quickRatio")),
        "revenueGrowthPct": _pct(_raw_num(fd, "revenueGrowth")),
        "earningsGrowthPct": _pct(_raw_num(fd, "earningsGrowth")),
        "totalRevenueCr": _cr(_raw_num(fd, "totalRevenue")),
        "ebitdaCr": _cr(_raw_num(fd, "ebitda")),
        "freeCashflowCr": _cr(_raw_num(fd, "freeCashflow")),
        "operatingCashflowCr": _cr(_raw_num(fd, "operatingCashflow")),
        "totalCashCr": _cr(_raw_num(fd, "totalCash")),
        "totalDebtCr": _cr(_raw_num(fd, "totalDebt")),
        "bookValue": _round_opt(_raw_num(ks, "bookValue")),
        "priceToBook": _round_opt(_raw_num(ks, "priceToBook")),
        "trailingPe": _round_opt(_raw_num(sd, "trailingPE")),
        "forwardPe": _round_opt(_raw_num(sd, "forwardPE")),
        "marketCapCr": _cr(_raw_num(sd, "marketCap")),
    }
    fundamentals = {k: v for k, v in fundamentals.items() if v is not None}
    if fundamentals:
        fundamentals["updatedAt"] = now_iso
    return consensus, (fundamentals or None)


def _normalize_iso_date(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if m := re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", s):
        return m.group(1)
    if m := re.fullmatch(r"(20\d{2}-\d{2})", s):
        return f"{m.group(1)}-01"
    if m := re.search(r"\b(\d{1,2})\s+([A-Za-z]{3,4})\.?\s+(20\d{2})\b", s):
        mon = _MONTHS.get(m.group(2).lower())
        if mon:
            return f"{int(m.group(3)):04d}-{mon:02d}-{int(m.group(1)):02d}"
    if m := re.search(r"\b([A-Za-z]{3,4})\.?\s+(\d{1,2}),?\s+(20\d{2})\b", s):
        mon = _MONTHS.get(m.group(1).lower())
        if mon:
            return f"{int(m.group(3)):04d}-{mon:02d}-{int(m.group(2)):02d}"
    return ""


def _classify_stance(text: str) -> str:
    return (
        "Buy" if re.search(r"\b(buy|outperform|overweight|accumulate|add|bullish|upgrade|subscribe)\b", text, re.I) else
        "Sell" if re.search(r"\b(sell|underperform|underweight|reduce|downgrade|avoid)\b", text, re.I) else
        "Hold" if re.search(r"\b(hold|neutral|equalweight)\b", text, re.I) else
        "Report"
    )


def _pub_norm(pub: str) -> str:
    s = re.sub(r"\b(limited|ltd|research|private|pvt)\b", "", (pub or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def _extract_target(title: str, ref_price: float | None = None) -> float | None:
    match = TP_AFTER_RE.search(title) or TP_BEFORE_RE.search(title)
    if not match:
        return None
    try:
        tp = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    if tp < 10 or tp > 250000:
        return None
    if ref_price and ref_price > 0 and (tp < ref_price * 0.35 or tp > ref_price * 3.0):
        return None
    return round(tp, 2)


def parse_broker_rss(xml_bytes: bytes, symbol: str, short_name: str, ref_price: float | None = None, limit: int = 12) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    sym_l = (symbol or "").lower()
    name_l = short_name.lower()
    tokens = [t for t in name_l.split() if len(t) >= 3]
    cutoff = (datetime.now(IST) - timedelta(days=REPORT_WINDOW_DAYS)).strftime("%Y-%m-%d")
    parsed, seen = [], set()

    for it in root.findall(".//item"):
        raw_title = (it.findtext("title") or "").strip()
        if not raw_title or SCAM_RE.search(raw_title):
            continue
        src = (it.findtext("source") or "").strip()
        tail_src = m.group(1) if (m := re.search(r"\s+-\s+([^-]+)$", raw_title)) else ""
        if SOCIAL_SOURCE_RE.search(src) or SOCIAL_SOURCE_RE.search(tail_src):
            continue
        title_l = raw_title.lower()
        if sym_l not in title_l and name_l not in title_l and not (len(tokens) >= 2 and all(t in title_l for t in tokens[:2])):
            continue
        bm = BROKER_RE.search(raw_title)
        sm = SEBI_RE.search(raw_title)
        tp = _extract_target(raw_title, ref_price=ref_price)
        if not bm and not sm and not tp:
            continue
        link = (it.findtext("link") or "").strip()
        pub_raw = (it.findtext("pubDate") or "").strip()
        dt = ""
        if pub_raw:
            try:
                dt = parsedate_to_datetime(pub_raw).astimezone(IST).strftime("%Y-%m-%d")
            except Exception:
                dt = ""
        if dt and dt < cutoff:
            continue
        is_sebi = bool(sm and not bm)
        publisher = bm.group(1) if bm else (sm.group(1) if sm and "sebi" not in sm.group(1).lower() else src or "SEBI Registered Desk")
        stance = _classify_stance(raw_title)
        key = (_pub_norm(publisher), round(tp) if tp else title_l[:48])
        if key in seen:
            continue
        seen.add(key)
        clean_title = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip()
        parsed.append({
            "kind": "SEBI Registered Analyst" if is_sebi else "Broker Research",
            "publisher": publisher,
            "title": clean_title[:160],
            "date": dt,
            "url": link,
            "target": tp,
            "horizon": "Latest quarter",
            "stance": stance,
            "thesis": raw_title[:240],
        })

    parsed.sort(key=lambda r: (r["date"] or "", r["target"] is not None), reverse=True)
    return parsed[:limit]


def fetch_broker_reports(symbol: str, company_name: str, ref_price: float | None = None, timeout: int = 6) -> list[dict]:
    short_name = short_company_name(symbol, company_name)
    q = f'intitle:"{short_name}" ("target" OR "initiates" OR "research report" OR "brokerage" OR "ICICI Direct" OR "Motilal Oswal" OR "SEBI") when:{REPORT_WINDOW_DAYS}d'
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return parse_broker_rss(resp.read(), symbol, short_name, ref_price=ref_price)
    except Exception as exc:
        logger.warning("Broker RSS fetch failed for %s: %s", symbol, exc)
        return []


def _strip_tags(raw: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", raw or ""))).strip()


def parse_trendlyne_reports_html(html: str, cutoff_iso: str) -> tuple[list[tuple[str, dict]], str | None]:
    """Parse public Trendlyne research report rows, keeping only public /posts/ URLs."""
    items: list[tuple[str, dict]] = []
    oldest: str | None = None

    for tr_m in _TL_TR_RE.finditer(html or ""):
        tr_html = tr_m.group(1)
        review_ld = {}
        for ld_raw in _TL_LD_RE.findall(tr_html):
            try:
                ld_obj = json.loads(unescape(ld_raw))
                if isinstance(ld_obj, dict) and ld_obj.get("@type") == "Review":
                    review_ld = ld_obj
                    break
            except Exception:
                pass

        tr_clean = _TL_LD_RE.sub("", tr_html)
        tds = [_strip_tags(td) for td in _TL_TD_RE.findall(tr_clean)]
        dt_iso = ""
        for cell in tds[:3]:
            if m_dt := _TL_DATE_RE.search(cell):
                dt_iso = _normalize_iso_date(m_dt.group(1))
                break
        if not dt_iso and review_ld.get("datePublished"):
            dt_iso = _normalize_iso_date(str(review_ld["datePublished"]))
        if not dt_iso:
            continue

        if oldest is None or dt_iso < oldest:
            oldest = dt_iso
        if dt_iso < cutoff_iso:
            continue

        m_sym = _TL_STOCK_RE.search(tr_html)
        sym = (m_sym.group(1) or m_sym.group(2)).upper() if m_sym else ""
        if not sym or sym in _INDEX_SYMBOLS:
            continue

        m_post = _TL_POST_RE.search(tr_html)
        post_url = m_post.group(1) if m_post else str(review_ld.get("url") or "")
        if "trendlyne.com/posts/" not in post_url or "get-document" in post_url:
            continue

        m_pub = _TL_BROKER_RE.search(tr_clean)
        publisher = _strip_tags(m_pub.group(1)) if m_pub else str((review_ld.get("author") or {}).get("name") or "").strip()
        if not publisher or "consensus" in publisher.lower():
            continue

        raw_type = (tds[8] if len(tds) > 8 else "").strip()
        type_l = raw_type.lower()
        if type_l in _SKIP_REPORT_TYPES or type_l.startswith("ipo ") or "daily note" in type_l:
            continue

        desc = unescape(str(review_ld.get("description") or "")).strip()
        stance = _classify_stance(raw_type or desc)

        tp: float | None = None
        if len(tds) > 5:
            raw_tp = tds[5].replace(",", "").strip()
            if re.fullmatch(r"\d+(?:\.\d+)?", raw_tp):
                cand = float(raw_tp)
                if 10 <= cand <= 250000:
                    tp = round(cand, 2)
        if tp is None and desc:
            if m_tp := _TL_TP_RE.search(desc):
                cand = float(m_tp.group(1).replace(",", ""))
                if 10 <= cand <= 250000:
                    tp = round(cand, 2)

        m_sname = _TL_STOCK_NAME_RE.search(tr_clean)
        stock_name = _strip_tags(m_sname.group(1)) if m_sname else sym
        m_title = _TL_PDF_TITLE_RE.search(tr_clean)
        raw_title = _strip_tags(m_title.group(1)) if m_title else ""
        norm_sname = re.sub(r"\b(limited|ltd\.?)\b", "", stock_name, flags=re.I).strip(" .")
        norm_rtitle = re.sub(r"\b(limited|ltd\.?)\b", "", raw_title, flags=re.I).strip(" .")
        if not raw_title or raw_title.lower() in ("pdf", "post", "cache") or (norm_sname and norm_rtitle.lower() == norm_sname.lower()):
            tp_part = f"; target of Rs {int(round(tp))}" if tp else ""
            title = f"{stance if stance != 'Report' else 'Research'} {stock_name}{tp_part}: {publisher}"
        else:
            title = raw_title

        thesis = desc or (f"{publisher} {stance} note on {stock_name}" + (f" with target price ₹{tp:,.0f}." if tp else "."))
        items.append((sym, {
            "kind": "Broker Research",
            "publisher": publisher,
            "title": title[:160],
            "date": dt_iso,
            "url": post_url,
            "target": tp,
            "horizon": "Latest quarter",
            "stance": stance,
            "thesis": thesis[:200],
        }))

    return items, oldest


def _fetch_trendlyne_page(page: int, cutoff_iso: str, timeout: int = 10) -> tuple[list[tuple[str, dict]], str | None, bool]:
    url = f"https://trendlyne.com/research-reports/all/?page={page}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", "ignore")
        rows, oldest = parse_trendlyne_reports_html(html, cutoff_iso)
        return rows, oldest, True
    except Exception as exc:
        logger.warning("Trendlyne page %s fetch failed: %s", page, exc)
        return [], None, False


def fetch_trendlyne_recent_reports(
    days: int = REPORT_WINDOW_DAYS,
    max_pages: int = 200,
    workers: int = 4,
    timeout: int = 10,
    allowed_symbols: set[str] | None = None,
) -> dict[str, list[dict]]:
    """Fetch public broker research report rows from Trendlyne within `days` lookback."""
    cutoff_iso = (datetime.now(IST) - timedelta(days=days)).strftime("%Y-%m-%d")
    by_symbol: dict[str, list[dict]] = {}
    batch_size = max(1, workers)
    consecutive_empty = 0

    for start in range(1, max_pages + 1, batch_size):
        pages = list(range(start, min(max_pages + 1, start + batch_size)))
        batch_results: dict[int, tuple[list[tuple[str, dict]], str | None, bool]] = {}
        with ThreadPoolExecutor(max_workers=len(pages)) as pool:
            futs = {pool.submit(_fetch_trendlyne_page, pg, cutoff_iso, timeout): pg for pg in pages}
            for fut in as_completed(futs):
                batch_results[futs[fut]] = fut.result()

        reached_cutoff = False
        for pg in pages:
            rows, oldest, ok = batch_results[pg]
            if not ok or oldest is None:
                consecutive_empty += 1
                continue
            consecutive_empty = 0
            for sym, entry in rows:
                if allowed_symbols is not None and sym not in allowed_symbols:
                    continue
                by_symbol.setdefault(sym, []).append(entry)
            if oldest < cutoff_iso:
                reached_cutoff = True

        if reached_cutoff or consecutive_empty >= 3:
            break

    return {sym: merge_papers([], entries, window_days=days, limit=15) for sym, entries in by_symbol.items()}


def _cached_trendlyne_latest(timeout: int = 3) -> dict[str, list[dict]]:
    now = time.monotonic()
    with _LOCK:
        if now - float(_TRENDLYNE_CACHE["ts"]) < TRENDLYNE_TTL_SECONDS:
            return _TRENDLYNE_CACHE["by_symbol"]  # type: ignore[return-value]
    by_sym = fetch_trendlyne_recent_reports(days=14, max_pages=3, workers=3, timeout=timeout)
    with _LOCK:
        if by_sym or float(_TRENDLYNE_CACHE["ts"]) == 0.0:
            _TRENDLYNE_CACHE["by_symbol"] = by_sym
            _TRENDLYNE_CACHE["ts"] = time.monotonic() - (0 if by_sym else TRENDLYNE_TTL_SECONDS - FAIL_TTL_SECONDS)
        return _TRENDLYNE_CACHE["by_symbol"]  # type: ignore[return-value]


def compute_consensus(yahoo_cons: dict | None, papers: list[dict] | None) -> dict | None:
    """Combine broad all-analyst consensus with latest-quarter broker/SEBI targets cleanly."""
    targets = [float(p["target"]) for p in (papers or []) if isinstance(p.get("target"), (int, float)) and p["target"] > 0]
    if yahoo_cons and yahoo_cons.get("mean"):
        low = yahoo_cons.get("low")
        high = yahoo_cons.get("high")
        if targets:
            low = min(low, min(targets)) if low else min(targets)
            high = max(high, max(targets)) if high else max(targets)
        return {**yahoo_cons, "low": _round_opt(low), "high": _round_opt(high)}
    if not targets:
        return yahoo_cons
    return {
        "analysts": len(targets),
        "low": round(min(targets), 2),
        "mean": round(sum(targets) / len(targets), 2),
        "high": round(max(targets), 2),
        "median": round(sorted(targets)[len(targets) // 2], 2),
        "recommendationKey": None,
        "recommendationMean": None,
        "ratings": None,
        "source": "Latest-Quarter Broker Targets",
        "updatedAt": datetime.now(IST).date().isoformat(),
    }


def cached_bundle(symbol: str) -> dict:
    """Return warm in-memory live bundle if cached, else snapshot entry (no network I/O)."""
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _BUNDLE_CACHE.get(sym)
        if hit and now < hit.get("expires", 0.0):
            return hit
    return (_load_snapshot().get("companies") or {}).get(sym) or {}


def _snapshot_is_fresh(snap: dict) -> bool:
    upd = (snap or {}).get("updatedAt") or ""
    if not upd:
        return False
    try:
        dt = datetime.fromisoformat(upd)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        return (datetime.now(IST) - dt).total_seconds() < TTL_SECONDS
    except Exception:
        return False


def get_live_bundle(symbol: str, company_name: str, ref_price: float | None = None) -> dict:
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        cached = _BUNDLE_CACHE.get(sym)
        if cached and now < cached.get("expires", 0.0):
            return cached

    snapshot = _load_snapshot()
    snap_entry = (snapshot.get("companies") or {}).get(sym)
    if os.environ.get("ARTHA_DISABLE_LIVE_MARKET") == "1":
        return snap_entry or {"consensus": None, "fundamentals": None, "reports": []}

    today = datetime.now(IST).date().isoformat()
    if snap_entry and (_snapshot_is_fresh(snapshot) or (snap_entry.get("consensus", {}) or {}).get("updatedAt") == today):
        entry = {**snap_entry, "expires": now + TTL_SECONDS}
        with _LOCK:
            _BUNDLE_CACHE[sym] = entry
        return entry

    if cached and snap_entry:
        return snap_entry

    consensus, fundamentals = fetch_yahoo_summary(sym, timeout=4)
    rss_reports = fetch_broker_reports(sym, company_name, ref_price=ref_price, timeout=4)
    tl_reports = _cached_trendlyne_latest(timeout=3).get(sym, [])
    combined_reports = merge_papers(
        (snap_entry or {}).get("reports") or [],
        tl_reports + rss_reports,
        ref_price=ref_price,
    )
    if consensus or fundamentals or combined_reports:
        entry = {
            "consensus": consensus or (snap_entry or {}).get("consensus"),
            "fundamentals": fundamentals or (snap_entry or {}).get("fundamentals"),
            "reports": combined_reports,
            "expires": now + TTL_SECONDS,
        }
    else:
        entry = {
            **(snap_entry or {"consensus": None, "fundamentals": None, "reports": []}),
            "expires": now + FAIL_TTL_SECONDS,
        }
    with _LOCK:
        _BUNDLE_CACHE[sym] = entry
    return entry


def merge_papers(
    base_papers: list[dict],
    live_reports: list[dict],
    ref_price: float | None = None,
    window_days: int = REPORT_WINDOW_DAYS,
    limit: int = 12,
) -> list[dict]:
    merged, seen_keys, seen_urls = [], set(), set()
    cutoff = (datetime.now(IST) - timedelta(days=window_days)).strftime("%Y-%m-%d")
    for src in (live_reports or []) + (base_papers or []):
        pub = (src.get("publisher") or "").strip()
        dt = _normalize_iso_date(src.get("date") or "")
        if dt and dt < cutoff:
            continue
        if not dt and not (BROKER_RE.search(pub) or SEBI_RE.search(pub) or src.get("target")):
            continue
        tp = src.get("target")
        if isinstance(tp, (int, float)) and ref_price and ref_price > 0 and (tp < ref_price * 0.25 or tp > ref_price * 4.0):
            tp = None
        url = (src.get("url") or "").strip()
        if url and url in seen_urls:
            continue
        key = (_pub_norm(pub), round(tp) if isinstance(tp, (int, float)) else (src.get("title") or "").lower()[:45])
        if key in seen_keys:
            continue
        if url:
            seen_urls.add(url)
        seen_keys.add(key)
        merged.append({**src, "date": dt or src.get("date") or "", "target": tp})
    merged.sort(
        key=lambda r: (
            r.get("date") or "",
            isinstance(r.get("target"), (int, float)) and r.get("target") > 0,
        ),
        reverse=True,
    )
    return merged[:limit]


def _news_group(category: str) -> str | None:
    return next((g for g, pat in NEWS_GROUPS if re.search(pat, category or "", re.I)), None)


def merge_live_news(symbol: str, existing_raw: list[dict]) -> list[dict]:
    """Fetch fresh NSE corporate announcements for a company and merge ahead of snapshot items."""
    if os.environ.get("ARTHA_DISABLE_LIVE_MARKET") == "1":
        return existing_raw
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _NEWS_CACHE.get(sym)
        if hit and now < hit[0]:
            return hit[1] or existing_raw
    incoming = []
    try:
        url = f"https://www.nseindia.com/api/corporate-announcements?index=equities&symbol={urllib.parse.quote(sym)}"
        req = urllib.request.Request(url, headers=NSE_HEADERS)
        with urllib.request.urlopen(req, timeout=4) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        since = datetime.now(IST).replace(tzinfo=None) - timedelta(days=365)
        by_pdf = {}
        for a in raw if isinstance(raw, list) else []:
            if (a.get("symbol") or "").upper() != sym:
                continue
            when = datetime.strptime(a["an_dt"], "%d-%b-%Y %H:%M:%S")
            grp = _news_group(a.get("desc", ""))
            if when >= since and grp:
                item = {
                    "date": when.strftime("%Y-%m-%d %H:%M"),
                    "group": grp,
                    "category": a.get("desc", ""),
                    "text": " ".join((a.get("attchmntText") or "").split()),
                    "pdf": a.get("attchmntFile") or "",
                }
                if (same := by_pdf.get(item["pdf"])) and item["pdf"]:
                    if item["category"] not in same["category"]:
                        same["category"] += " · " + item["category"]
                else:
                    by_pdf[item["pdf"] or id(item)] = item
        incoming = sorted(by_pdf.values(), key=lambda x: x["date"], reverse=True)
    except Exception:
        with _LOCK:
            _NEWS_CACHE[sym] = (now + FAIL_TTL_SECONDS, [])
        return existing_raw

    saved = {(r.get("pdf") or r.get("url") or (r.get("date"), r.get("text", ""))): r for r in existing_raw}
    for row in incoming:
        key = row.get("pdf") or (row["date"], row.get("text", ""))
        old = saved.get(key, {})
        kept = {k: old[k] for k in ("summary", "url") if k in old and old.get("text") == row["text"]}
        saved[key] = {**row, **kept}
    merged = sorted(saved.values(), key=lambda r: r.get("date", ""), reverse=True)[:80]
    with _LOCK:
        _NEWS_CACHE[sym] = (now + TTL_SECONDS, merged)
    return merged


def parse_company_news_rss(xml_bytes: bytes, symbol: str, short_name: str, limit: int = 6) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    sym_l = (symbol or "").lower()
    name_l = short_name.lower()
    tokens = [t for t in name_l.split() if len(t) >= 3]
    cutoff = (datetime.now(IST) - timedelta(days=45)).strftime("%Y-%m-%d")
    items, seen = [], set()

    for it in root.findall(".//item"):
        raw_title = (it.findtext("title") or "").strip()
        src = (it.findtext("source") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not raw_title or not link or SCAM_RE.search(raw_title):
            continue
        if not (TRUSTED_PUB_RE.search(src) or TRUSTED_PUB_RE.search(raw_title)):
            continue
        title_l = raw_title.lower()
        if sym_l not in title_l and name_l not in title_l and not (len(tokens) >= 2 and all(t in title_l for t in tokens[:2])):
            continue
        clean_title = re.sub(r"\s+-\s+[^-]+$", "", raw_title).strip()
        dedupe = re.sub(r"\W+", "", clean_title.lower())[:55]
        if dedupe in seen:
            continue
        seen.add(dedupe)

        dt = ""
        pub_raw = (it.findtext("pubDate") or "").strip()
        if pub_raw:
            try:
                dt = parsedate_to_datetime(pub_raw).astimezone(IST).strftime("%Y-%m-%d %H:%M")
            except Exception:
                dt = ""
        if dt and dt[:10] < cutoff:
            continue

        items.append({
            "date": dt,
            "group": "Market News",
            "category": "Market News",
            "tag": "Market News",
            "signal": "high",
            "isNoise": False,
            "sourceType": "news",
            "publisher": src or "Financial Press",
            "headline": clean_title[:150],
            "summary": clean_title[:240],
            "url": link,
        })
        if len(items) >= limit:
            break
    return items


def cached_company_news(symbol: str) -> list[dict]:
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _PRESS_CACHE.get(sym)
        if hit and now < hit[0]:
            return hit[1]
    return []


def fetch_company_news(symbol: str, company_name: str, timeout: int = 3) -> list[dict]:
    """Fetch curated ticker-tagged business press headlines (6h in-memory TTL cache)."""
    if os.environ.get("ARTHA_DISABLE_LIVE_MARKET") == "1":
        return []
    sym = (symbol or "").upper()
    now = time.monotonic()
    with _LOCK:
        hit = _PRESS_CACHE.get(sym)
        if hit and now < hit[0]:
            return hit[1]

    short_name = short_company_name(sym, company_name)
    q = f'intitle:"{short_name}" (stock OR shares OR earnings OR results OR order OR deal OR NSE) when:45d'
    url = "https://news.google.com/rss/search?q=" + urllib.parse.quote(q) + "&hl=en-IN&gl=IN&ceid=IN:en"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            items = parse_company_news_rss(resp.read(), sym, short_name)
        ttl = TTL_SECONDS if items else FAIL_TTL_SECONDS
    except Exception:
        items = []
        ttl = FAIL_TTL_SECONDS
    with _LOCK:
        _PRESS_CACHE[sym] = (now + ttl, items)
    return items
