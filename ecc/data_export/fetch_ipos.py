"""Refresh the public IPO snapshot from NSE public issue APIs."""
import argparse
import http.client
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

OUTPUT = Path(__file__).resolve().parents[1] / "web/data/ipos.json"
API = "https://www.nseindia.com/api/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/market-data/all-upcoming-issues-ipo",
}

# Curated business research & verified investor books merged with live NSE issue data.
SEED = [
    dict(name="Lalbaba Engineering Limited", symbol="LALBABA", status="open",
         priceBand="₹400–₹422", issueSizeCr=967, lotSize=35,
         openDate="2026-12-10", closeDate="2026-12-14", listingDate="2026-12-17",
         sector="Industrial engineering",
         summary="Makes steel tubes and forged parts for trains, vehicles and factories.",
         whatTheyBuild="Lalbaba draws seamless steel tubes to precise dimensions for parts such as steering columns and railway brake pipes. It also forges components and assembles railway systems.",
         products=["Seamless tubes", "Precision forgings", "Railway systems", "Automotive components"],
         anchorInvestors=["SBI Infrastructure Fund", "HDFC Manufacturing Fund"],
         peerSymbols=["TIINDIA", "RKFORGE"],
         drhpUrl="https://www.sebi.gov.in/filings/public-issues/oct-2025/lalbaba-engineering-limited-drhp_97160.html"),
    dict(name="Atomberg Technologies Limited", symbol="ATOMBERG", status="open",
         priceBand="₹120–₹127", issueSizeCr=1329.57, lotSize=118,
         openDate="2026-12-11", closeDate="2026-12-15", listingDate="2026-12-18",
         sector="Consumer appliances",
         summary="Makes energy-efficient fans, kitchen appliances and smart locks.",
         whatTheyBuild="Atomberg uses brushless motors in ceiling fans to reduce power consumption. Its kitchen range includes mixer grinders, water purifiers and cold-press juicers.",
         products=["Ceiling fans", "Mixer grinders", "Water purifiers", "Smart locks"],
         preIpoInvestors=["A91 Emerging Fund I LLP", "Inflexor Technology Fund"],
         anchorInvestors=["Fidelity Funds – India Focus Fund", "SBI Consumption Opportunities Fund"],
         peerSymbols=["CROMPTON", "HAVELLS"],
         drhpUrl="https://www.sebi.gov.in/filings/public-issues/dec-2026/atomberg-technologies-limited-rhp_91873.html"),
    dict(name="Social Worth Technologies Limited", symbol="FIBE", status="open",
         sector="Digital consumer lending",
         summary="Operates the Fibe consumer lending app for personal and embedded loans.",
         whatTheyBuild="Social Worth Technologies runs Fibe through its RBI-registered NBFC EarlySalary Services, offering short-to-medium-term personal loans and point-of-purchase financing for healthcare, education, solar, and insurance.",
         products=["Personal loans", "Healthcare & education finance", "Point-of-sale credit"],
         peerSymbols=["BAJFINANCE", "POONAWALLA", "SBFC"]),
    dict(name="Oravel Stays Limited", symbol="PRISMOYO", status="open",
         sector="Hospitality & travel tech",
         summary="Operates the OYO and PRISM global hotels, vacation homes, and hospitality software platform.",
         whatTheyBuild="Oravel Stays links independent hotel and vacation-home owners with travelers across India, Europe, and the US under OYO, Townhouse, Sunday, Belvilla, DanCenter, and Motel 6 alongside proprietary revenue and PMS software.",
         products=["Branded hotels", "Vacation homes", "PRISM PMS & pricing software"],
         peerSymbols=["INDHOTEL", "LEMONTREE", "EIHOTEL"]),
    dict(name="Svatantra Microfin Limited", symbol="SVATANTRA", status="upcoming",
         priceBand="₹104–₹110", issueSizeCr=2115, lotSize=136,
         openDate="2026-12-16", closeDate="2026-12-18", listingDate="2026-12-23",
         sector="Microfinance",
         summary="Provides small loans to households and entrepreneurs in rural and semi-urban India.",
         whatTheyBuild="Svatantra lends to women who run small businesses. Its housing finance subsidiary also offers home loans and loans secured against property.",
         products=["Microfinance loans", "Housing finance", "Loans against property"],
         preIpoInvestors=["Multiples Private Equity Fund III", "Multiples Private Equity Fund IV"],
         peerSymbols=["CREDITACC", "UJJIVANSFB"],
         drhpUrl="https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1796980663611.pdf"),
    dict(name="Sillverton Industries Limited", symbol="SILLVERTON", status="upcoming",
         sector="Specialty paper & packaging",
         summary="Manufactures specialty writing, printing, cupstock, and flexible packaging papers.",
         whatTheyBuild="Sillverton operates an integrated mill in Muzaffarnagar supplying eco-friendly specialty papers, kraft grades, and coated packaging paper alongside contract-bottled water and closures.",
         products=["Packaging paper", "Kraft & cupstock paper", "Writing & printing paper"],
         peerSymbols=["JKPAPER"]),
    dict(name="Veritas Finance Limited", symbol="VERITASFIN", status="closed",
         sector="MSME & rural lending",
         summary="Non-banking finance company lending to micro, small enterprises, rural housing, and commercial vehicles.",
         whatTheyBuild="Veritas Finance focuses on secured and working-capital credit for self-employed borrowers and small businesses across semi-urban and rural India, plus home construction and used commercial vehicle loans.",
         products=["MSME business loans", "Rural housing loans", "Used commercial vehicle finance"],
         peerSymbols=["SBFC", "CHOLAFIN", "BAJFINANCE"]),
    dict(name="InCred Holdings Limited", symbol="INCRDFIN", status="closed",
         sector="Diversified lending & wealth",
         summary="Holding company for InCred Finance covering personal, education, MSME, and capital-market lending.",
         whatTheyBuild="InCred combines consumer personal loans, overseas education financing, secured school and business loans, and supply-chain lending with institutional debt syndication and retail wealth distribution.",
         products=["Personal loans", "Overseas student loans", "MSME & escrow lending", "InCred Money"],
         peerSymbols=["POONAWALLA", "BAJFINANCE", "SBFC"]),
    dict(name="TMC Transformers (India) Limited", symbol="TMCINDIA", status="listed",
         priceBand="₹611–₹642", issueSizeCr=550, lotSize=23,
         openDate="2026-12-04", closeDate="2026-12-08", listingDate="2026-12-11",
         sector="Electrical equipment",
         summary="Builds transformers and compact substations for power distribution.",
         whatTheyBuild="TMC designs transformers to match the voltage and capacity each customer needs. It builds both oil-filled and dry-type units, as well as compact substations that combine equipment in a single enclosure.",
         products=["Oil-filled transformers", "Dry-type transformers", "Compact substations"],
         anchorInvestors=["Carnelian Small Cap Fund", "Mirae Asset Infrastructure Fund"],
         peerSymbols=["VOLTAMP", "TARIL"],
         drhpUrl="https://www.sebi.gov.in/filings/public-issues/nov-2026/tmc-transformers-india-limited-rhp_103902.html"),
]


def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def field(row, *keys):
    for key in keys:
        value = row.get(key)
        if type(value) in (str, int, float) and str(value).strip() not in ("", "-", "NA", "N/A"):
            return str(value).strip()
    return ""


def number(value):
    if value is None:
        return None
    clean = str(value).replace(",", "").rstrip("xX×").strip()
    if re.fullmatch(r"\d{1,18}(?:\.\d+)?", clean):
        val = float(clean) if "." in clean else int(clean)
        return val


def iso_date(value):
    text = value.strip()
    if not text:
        return ""
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(text.title() if "-" in text or " " in text else text, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def format_price_band(text):
    raw = text.strip()
    if not raw:
        return ""
    nums = re.findall(r"\d+(?:,\d+)*(?:\.\d+)?", raw)
    if len(nums) >= 2:
        low, high = nums[0].replace(",", ""), nums[1].replace(",", "")
        return f"₹{low}" if low == high else f"₹{low}–₹{high}"
    if len(nums) == 1:
        return f"₹{nums[0].replace(',', '')}"
    return raw


def _upper_price(band):
    nums = re.findall(r"\d+(?:\.\d+)?", band or "")
    return float(nums[-1]) if nums else None


def normalize(row, status):
    if (row.get("securityType") or "").strip().upper() == "DEBT":
        return None
    name = row.get("companyName") or row.get("company") or row.get("name") or row.get("issuerName")
    symbol = field(row, "symbol", "nseSymbol").upper()
    if not isinstance(name, str) or not slugify(name):
        return None
    if not symbol and not field(row, "companyName", "company", "issuerName", "openDate", "issueStartDate", "ipoStartDate"):
        return None

    band = format_price_band(field(row, "priceBand", "priceRange", "issuePrice"))
    if not band:
        low, high = field(row, "minPrice", "floorPrice"), field(row, "maxPrice", "capPrice")
        if low and high:
            band = format_price_band(f"{low}–{high}")

    # NSE can express issueSize in shares (current/upcoming) or in crores; convert shares cleanly when price is known.
    size = field(row, "issueSizeCr", "issueSizeInCr", "issueSizeInCrores")
    derived_size_cr = None
    if not size:
        raw_size = field(row, "issueSize")
        match = re.fullmatch(r"₹?\s*([\d.,]+)\s*cr(?:ores?)?\.?", raw_size, re.I)
        if match:
            size = match[1]
        elif status in ("open", "upcoming"):
            shares = number(raw_size)
            hi = _upper_price(band)
            if shares and hi and shares >= 10000:
                est = round(shares * hi / 1e7, 2)
                if est >= 0.5:
                    derived_size_cr = int(est) if est == int(est) else est

    sub_raw = field(row, "noOfTotalMeantcons", "noOfTime", "subscriptionTimes", "timesSubscribed")
    sub_num = number(sub_raw)
    if isinstance(sub_num, float):
        sub_num = round(sub_num, 2)

    open_dt = iso_date(field(row, "issueStartDate", "ipoStartDate", "openDate", "issueOpenDate"))
    close_dt = iso_date(field(row, "issueEndDate", "ipoEndDate", "closeDate", "issueCloseDate"))
    list_dt = iso_date(field(row, "listingDate", "dateOfListing"))

    actual_status = status
    if status == "past":
        actual_status = "listed" if list_dt else "closed"

    series = (row.get("series") or row.get("securityType") or "").strip().upper()
    is_sme = series == "SME"
    exchange = "NSE SME" if is_sme else (field(row, "exchange") or "NSE / BSE")
    issue_type = "SME IPO" if is_sme else (field(row, "issueType", "issueCategory") or "Book-built IPO")

    return dict(
        name=name.strip(),
        symbol=symbol,
        status=actual_status,
        series=series or "EQ",
        exchange=exchange,
        issueType=issue_type,
        priceBand=band,
        issueSizeCr=number(size) if size else derived_size_cr,
        lotSize=number(field(row, "lotSize", "marketLot", "bidLot")),
        openDate=open_dt,
        closeDate=close_dt,
        listingDate=list_dt,
        subscriptionTimes=sub_num,
        drhpUrl=field(row, "drhpUrl", "drhpLink"),
    )


def fetch(endpoint):
    with urlopen(Request(API + endpoint, headers=HEADERS), timeout=15) as response:
        return json.load(response)


def fetch_detail(symbol, series="EQ"):
    if not symbol:
        return None
    return fetch(f"ipo-detail?symbol={quote(symbol)}&series={quote(series or 'EQ')}")


def _enrich_detail(item):
    try:
        detail = fetch_detail(item.get("symbol"), item.get("series", "EQ"))
    except (OSError, http.client.HTTPException, ValueError):
        return
    if not isinstance(detail, dict):
        return
    rows = (detail.get("issueInfo") or {}).get("dataList") or []
    for entry in rows:
        if not isinstance(entry, dict):
            continue
        title = (entry.get("title") or "").strip().lower()
        val = str(entry.get("value") or "").strip()
        if not val:
            continue
        if title in ("bid lot", "lot size") and item.get("lotSize") is None:
            m = re.search(r"(\d[\d,]*)", val)
            if m:
                item["lotSize"] = int(m.group(1).replace(",", ""))
        elif title == "red herring prospectus" and not item.get("drhpUrl") and val.startswith(("http://", "https://")):
            item["drhpUrl"] = val


def merge(previous, fresh):
    rows = {r["slug"]: r.copy() for r in previous}
    symbols = {r["symbol"]: key for key, r in rows.items() if r.get("symbol")}
    curated = {r["symbol"] or slugify(r["name"]): r for r in SEED}
    seen = set()
    for item in fresh:
        item = dict(item)
        item.pop("series", None)
        symbol = item["symbol"]
        base = slugify(item["name"])
        key = symbols.get(symbol, base)
        if key in rows and symbol and rows[key].get("symbol") not in ("", None, symbol):
            suffix = slugify(symbol) or "ipo"
            key = f"{base}-{suffix}"
            i = 2
            while key in rows:
                key = f"{base}-{suffix}-{i}"
                i += 1
        if key in seen:
            continue
        seen.add(key)
        if symbol:
            symbols[symbol] = key
        research = curated.get(symbol) or curated.get(base)
        if key not in rows:
            row = dict(slug=key, exchange="NSE", issueType="IPO", sector="", summary="",
                       whatTheyBuild="", products=[], preIpoInvestors=[], anchorInvestors=[],
                       peerSymbols=[], drhpUrl="", subscriptionTimes=None)
            if research:
                row.update(research)
            rows[key] = row
        elif research:
            for k in ("sector", "summary", "whatTheyBuild", "products", "preIpoInvestors", "anchorInvestors", "peerSymbols", "drhpUrl", "lotSize"):
                if not rows[key].get(k) and research.get(k):
                    rows[key][k] = research[k]
        row = rows[key]
        for k, v in item.items():
            # Preserve curated total RHP issueSizeCr when present on SEED entries.
            if k == "issueSizeCr" and research and research.get("issueSizeCr"):
                row[k] = research["issueSizeCr"]
                continue
            if k not in row or v not in ("", None):
                row[k] = v

    rank = {"open": 0, "upcoming": 1, "closed": 2, "listed": 3}

    def order(r):
        st = r.get("status", "listed")
        grp = rank.get(st, 3)
        if st == "listed":
            day = r.get("listingDate") or r.get("closeDate") or "0001-01-01"
            return grp, -date.fromisoformat(day).toordinal(), r["name"]
        if st == "closed":
            day = r.get("closeDate") or r.get("openDate") or "0001-01-01"
            return grp, -date.fromisoformat(day).toordinal(), r["name"]
        return grp, r.get("openDate") or "9999-12-31", r["name"]

    return sorted(rows.values(), key=order)


def refresh(previous, seed_if_blocked=False, today=None):
    today = today or date.today()
    from_dt = (today - timedelta(days=90)).strftime("%d-%m-%Y")
    to_dt = today.strftime("%d-%m-%Y")
    feeds = (
        ("open", "ipo-current-issue"),
        ("upcoming", "all-upcoming-issues?category=ipo"),
        ("past", f"public-past-issues?from_date={from_dt}&to_date={to_dt}"),
    )
    fresh, failed = [], []
    for status, endpoint in feeds:
        try:
            payload = fetch(endpoint)
            records = payload.get("data") if isinstance(payload, dict) else payload
            if not isinstance(records, list):
                raise ValueError("unexpected response")
            batch = [normalize(r, status) for r in records if isinstance(r, dict)]
            items = [r for r in batch if r]
            if status in ("open", "upcoming"):
                for item in items:
                    _enrich_detail(item)
            fresh.extend(items)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            print(f"{endpoint}: {exc}", file=sys.stderr)
            failed.append(status)

    if not fresh:
        if previous.get("ipos"):
            return {**previous, "dataNote": "NSE refresh unavailable. Showing the saved snapshot as of the date above."}
        if not seed_if_blocked:
            return None
        return dict(updatedAt=today.isoformat(), source="SEBI filings, issuer disclosures, NSE circulars",
                    ipos=merge([], SEED))

    result = dict(updatedAt=today.isoformat(), source="NSE public issues and curated research",
                  ipos=merge(previous.get("ipos", []), fresh))
    if failed:
        result["dataNote"] = "NSE feeds unavailable for " + ", ".join(failed) + ". Saved entries may be out of date."
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-if-blocked", action="store_true", help="Use the dated research snapshot if no export exists.")
    args = parser.parse_args()
    existing = json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    result = refresh(existing, args.seed_if_blocked)
    if not result:
        sys.exit("No usable NSE data. Use --seed-if-blocked for the curated snapshot.")
    OUTPUT.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"{len(result['ipos'])} IPOs as of {result['updatedAt']} from {result['source']}")
