"""Refresh the public IPO snapshot. Edit research in ipos.json between runs."""
import argparse
import http.client
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.request import Request, urlopen

if __package__:
    from . import nse
else:
    import nse

OUTPUT = Path(__file__).resolve().parents[1] / "web/data/ipos.json"
FEEDS = {"open": "ipo-current-issue", "upcoming": "ipo-upcoming-issue", "listed": "ipo-past-issue"}

# Terms checked against https://www.moneycontrol.com/ipo/open-ipos/ and the linked filings.
# Investor names are selections, not the full allocation books.
SEED = [
    # https://ipomaster.net/storage/2274/lalbaba-engineering-ipo-anchor-book_compressed.pdf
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
    # https://assets.ipopremium.in/images/ipo/atomberg_technologies_ltd_mainboard_anchor_1796919261.pdf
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
    # https://www.moneycontrol.com/ipo/svatantra-microfin-ltd-sml11-ipodetail
    dict(name="Svatantra Microfin Limited", symbol="", status="upcoming",
         priceBand="₹104–₹110", issueSizeCr=2115, lotSize=136,
         openDate="2026-12-16", closeDate="2026-12-18", listingDate="2026-12-23",
         sector="Microfinance",
         summary="Provides small loans to households and entrepreneurs in rural and semi-urban India.",
         whatTheyBuild="Svatantra lends to women who run small businesses. Its housing finance subsidiary also offers home loans and loans secured against property.",
         products=["Microfinance loans", "Housing finance", "Loans against property"],
         preIpoInvestors=["Multiples Private Equity Fund III", "Multiples Private Equity Fund IV"],
         peerSymbols=["CREDITACC", "UJJIVANSFB"],
         drhpUrl="https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1796980663611.pdf"),
    # https://nsearchives.nseindia.com/content/circulars/CML77880.pdf
    # https://www.plenitude.co.in/pages/tmcindia-ipo
    # https://assets.ipopremium.in/images/ipo/tmc_transformers_india_ltd_mainboard_anchor_1796304107.pdf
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
    clean = value.replace(",", "").rstrip("xX×").strip()
    if re.fullmatch(r"\d{1,18}(?:\.\d+)?", clean):
        return float(clean) if "." in clean else int(clean)


def iso_date(value):
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%m-%Y", "%d/%m/%Y", "%d %b %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            continue


def normalize(row, status):
    name = row.get("companyName") or row.get("name") or row.get("issuerName")
    symbol = field(row, "symbol", "nseSymbol").upper()
    if not isinstance(name, str) or not slugify(name):
        return None
    if not symbol and not field(row, "companyName", "issuerName", "openDate", "issueStartDate"):
        return None
    band = field(row, "priceBand", "issuePrice", "priceRange")
    if not band:
        low, high = field(row, "minPrice", "floorPrice"), field(row, "maxPrice", "capPrice")
        if low and high:
            band = low if low == high else f"{low}–{high}"
    if band and band[0].isdigit():
        band = "₹" + band
    # NSE can express issueSize in shares. Only import explicitly denominated crore amounts.
    size = field(row, "issueSizeCr", "issueSizeInCr", "issueSizeInCrores")
    if not size:
        match = re.fullmatch(r"₹?\s*([\d.,]+)\s*cr(?:ores?)?\.?", field(row, "issueSize"), re.I)
        size = match[1] if match else ""
    return dict(name=name.strip(), symbol=symbol, status=status, exchange=field(row, "exchange"),
                issueType=field(row, "issueType", "issueCategory"), priceBand=band,
                issueSizeCr=number(size),
                lotSize=number(field(row, "lotSize", "marketLot", "bidLot")),
                openDate=iso_date(field(row, "issueStartDate", "openDate", "issueOpenDate")),
                closeDate=iso_date(field(row, "issueEndDate", "closeDate", "issueCloseDate")),
                listingDate=iso_date(field(row, "listingDate", "dateOfListing")),
                subscriptionTimes=number(field(row, "noOfTime", "subscriptionTimes", "timesSubscribed")),
                drhpUrl=field(row, "drhpUrl", "drhpLink"))


def fetch(endpoint):
    # Use NSE's shared headers without writing a second, potentially stale cache.
    with urlopen(Request(nse.API + endpoint, headers=nse.HEADERS), timeout=12) as response:
        return json.load(response)


def merge(previous, fresh):
    rows = {r["slug"]: r.copy() for r in previous}
    symbols = {r["symbol"]: key for key, r in rows.items() if r.get("symbol")}
    curated = {r["symbol"] or slugify(r["name"]): r for r in SEED}
    seen = set()
    for item in fresh:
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
        if key in seen:  # Current wins if an issue appears in multiple feeds.
            continue
        seen.add(key)
        if symbol:
            symbols[symbol] = key
        if key not in rows:
            row = dict(slug=key, exchange="NSE", issueType="IPO", sector="", summary="",
                       whatTheyBuild="", products=[], preIpoInvestors=[], anchorInvestors=[],
                       peerSymbols=[], drhpUrl="", subscriptionTimes=None)
            research = curated.get(symbol) or curated.get(base)
            if research:
                row.update(research, exchange="NSE / BSE", issueType="Book-built IPO")
            rows[key] = row
        row = rows[key]
        for k, v in item.items():
            if k not in row or v not in ("", None):
                row[k] = v

    def order(r):
        if r["status"] == "listed":
            day = r.get("listingDate") or r.get("closeDate") or "0001-01-01"
            return 2, -date.fromisoformat(day).toordinal(), r["name"]
        return (0 if r["status"] == "open" else 1), r.get("openDate") or "9999", r["name"]

    return sorted(rows.values(), key=order)


def refresh(previous, seed_if_blocked=False):
    fresh, failed = [], []
    for status, endpoint in FEEDS.items():
        try:
            payload = fetch(endpoint)
            records = payload.get("data") if isinstance(payload, dict) else payload
            if not isinstance(records, list):
                raise ValueError("unexpected response")
            batch = [normalize(r, status) for r in records if isinstance(r, dict)]
            if records and not any(batch):
                raise ValueError("no recognizable IPOs")
            fresh.extend(r for r in batch if r)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            print(f"{endpoint}: {exc}", file=sys.stderr)
            failed.append(status)

    if not fresh:
        if previous.get("ipos"):
            return {**previous, "dataNote": "NSE refresh unavailable. Showing the saved snapshot as of the date above."}
        if not seed_if_blocked:
            return None
        return dict(updatedAt="2026-12-14", source="SEBI filings, issuer disclosures, NSE circulars and Moneycontrol",
                    dataNote="NSE live data unavailable. Selected offers as of 14 Dec 2026. Listing dates for open and upcoming offers are tentative.",
                    ipos=merge([], SEED))

    result = dict(updatedAt=date.today().isoformat(), source="NSE public issues and curated research",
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
