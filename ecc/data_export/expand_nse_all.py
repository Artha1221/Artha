"""Append missing NSE EQ listings to Artha and rebuild the screener."""

import argparse
import csv
import io
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from urllib.request import Request, urlopen

if __package__:
    from . import expand_nifty_total_market as ntm
else:
    import expand_nifty_total_market as ntm

EQUITY_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"


def parse_equities(text):
    rows = csv.DictReader(io.StringIO(text.lstrip("\ufeff")), skipinitialspace=True)
    rows.fieldnames = [key.strip().upper() for key in rows.fieldnames or []]
    if not {"SYMBOL", "NAME OF COMPANY", "SERIES"}.issubset(rows.fieldnames):
        raise ValueError("Unexpected NSE equity master columns")
    equities = {}
    for row in rows:
        symbol = (row["SYMBOL"] or "").strip().upper()
        name = (row["NAME OF COMPANY"] or "").strip()
        if (row["SERIES"] or "").strip().upper() != "EQ" or not name:
            continue
        if symbol.startswith("DUMMY") or not re.fullmatch(r"[A-Z0-9][A-Z0-9&.-]*", symbol):
            continue
        sector = (row.get("INDUSTRY") or "").strip() or "Unclassified"
        equities.setdefault(symbol, (name, sector))
    return equities


def fetch_equities():
    # nse.get writes a disk cache, even when only previewing a batch.
    with urlopen(Request(EQUITY_URL, headers=ntm.nse.HEADERS), timeout=20) as response:
        return parse_equities(response.read().decode("utf-8"))


def backfill(symbols, workers):
    prices = ntm.DATA / "prices"
    prices.mkdir(exist_ok=True)
    snapshot = ntm.DATA / "live_market.json"
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = pool.map(partial(ntm._fetch_price_one, prices_dir=prices), symbols)
        priced = [symbol for symbol, count in results if count >= 2]
        bundles = {sym: data for sym, data in pool.map(ntm._fetch_fund_one, priced) if data}
    if bundles:
        market = json.loads(snapshot.read_bytes()) if snapshot.exists() else {}
        companies = market.setdefault("companies", {})
        for symbol, bundle in bundles.items():
            companies.setdefault(symbol, {}).update(bundle)
        ntm._atomic_json(snapshot, market)
    return priced


def append_listings(registry, csv_path, equities, symbols):
    # Append to the original CSV bytes to preserve quoting and line endings.
    original = csv_path.read_bytes()
    extra = io.StringIO()
    if not original.endswith((b"\r", b"\n")):
        extra.write("\r\n")
    writer = csv.writer(extra)
    for symbol in symbols:
        name, sector = equities[symbol]
        subtype = ntm.infer_subtype(sector, name)
        registry.append([symbol, name, sector, subtype, False])
        writer.writerow([f"{symbol}.NS", name, sector, subtype, "", "NSE EQ"])

    tmp = csv_path.with_suffix(".csv.tmp")
    tmp.write_bytes(original + extra.getvalue().encode("utf-8"))
    ntm._atomic_json(ntm.DATA / "registry.json", registry)
    tmp.replace(csv_path)
    subprocess.run(["node", ntm.DATA.parent / "build_screener_index.mjs"], check=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Preview the batch without writing files.")
    parser.add_argument("--offset", type=int, default=0, help="Skip this many missing symbols in NSE order.")
    parser.add_argument("--limit", "--max-new", type=int, help="Cap the number of candidates to process.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--skip-prices", action="store_true", help="Update only the registries and screener.")
    args = parser.parse_args(argv)
    if args.offset < 0 or (args.limit is not None and args.limit < 0) or args.workers < 1:
        parser.error("offset and limit must be nonnegative and workers must be positive")

    registry = json.loads((ntm.DATA / "registry.json").read_bytes())
    existing = {row[0].upper() for row in registry}
    csv_path = ntm.ROOT / "companies" / "registry.csv"
    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        tickers = {row["ticker"].upper().removesuffix(".NS") for row in csv.DictReader(stream)}
    if tickers != existing:
        raise ValueError("Registry CSV and JSON symbols disagree")

    equities = fetch_equities()
    missing = [symbol for symbol in equities if symbol not in existing]
    batch = missing[args.offset:][:args.limit]
    print(f"eq={len(equities)} existing={len(existing)} candidates={len(missing)} selected={len(batch)}", flush=True)
    added = [] if args.dry_run else batch
    prices_ok = prices_failed = 0
    if added and not args.skip_prices:
        added = backfill(batch, args.workers)
        prices_ok = len(added)
        prices_failed = len(batch) - prices_ok
    if added:
        append_listings(registry, csv_path, equities, added)
    print(f"added={len(added)} prices_ok={prices_ok} prices_failed={prices_failed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
