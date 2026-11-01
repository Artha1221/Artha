"""Export weekly NSE index closes and near-month NSE IX GIFT Nifty futures closes."""

import csv
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import nse

OUT = Path(__file__).parents[1] / "web" / "data" / "indices.json"
INDICES = {
    "NIFTY50": "Nifty 50",
    "BANKNIFTY": "Nifty Bank",
    "SMALLCAP": "Nifty Smallcap 100",
    "MIDCAP": "Nifty Midcap 100",
    "LARGECAP": "Nifty 100",
}


def stamp(day):
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


def index_rows(day):
    url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{day:%d%m%Y}.csv"
    rows = csv.DictReader(io.StringIO(nse.get(url).decode("utf-8-sig")))
    wanted = {name.casefold() for name in INDICES.values()}
    return {r["Index Name"].casefold(): [stamp(day), *[float(r[k]) for k in
            ("Open Index Value", "High Index Value", "Low Index Value", "Closing Index Value")]]
            for r in rows if r["Index Name"].casefold() in wanted}


def gift_row(day):
    url = f"https://www.nseix.com/api/content/daily_report/G_T_Bhavcopy_FO_{day:%d%m%y}.CSV"
    rows = csv.DictReader(io.StringIO(nse.get(url).decode("utf-8-sig")))
    contracts = []
    for r in rows:
        code = r["CONTRACT_D"]
        if not code.startswith("FUTIDXNIFTY") or code.startswith("FUTIDXNIFTYFPI") or not r["CLOSE_PRIC"]:
            continue
        expiry = datetime.strptime(code.removeprefix("FUTIDXNIFTY"), "%d-%b-%Y").date()
        if expiry >= day:
            contracts.append((expiry, [stamp(day), *[float(r[k]) for k in
                             ("OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRIC")]]))
    return min(contracts)[1] if contracts else None


def build(today=date.today()):
    series = {key: [] for key in (*INDICES, "GIFTNIFTY")}
    # shortcut: weekly closes keep the static payload small; use daily history if users need intraday or daily charts.
    friday = today - timedelta(days=(today.weekday() - 4) % 7)
    for week in range(53):
        for offset in range(4):
            day = friday - timedelta(days=week * 7 + offset)
            try:
                rows = index_rows(day)
                for key, name in INDICES.items():
                    series[key].append(rows[name.casefold()])
                break
            except OSError as e:
                if getattr(e, "code", None) != 404:
                    raise
        for offset in range(4):
            day = friday - timedelta(days=week * 7 + offset)
            try:
                bar = gift_row(day)
                if bar:
                    series["GIFTNIFTY"].append(bar)
                    break
            except OSError as e:
                if getattr(e, "code", None) != 404:
                    raise
    for key, bars in series.items():
        bars.sort(key=lambda b: b[0])
        if len(bars) < 45 or bars[-1][0] < stamp(today - timedelta(days=7)):
            raise ValueError(f"incomplete index series: {key}, {len(bars)} weeks")
    OUT.write_text(json.dumps({"as_of": datetime.fromtimestamp(series["NIFTY50"][-1][0], timezone.utc).date().isoformat(),
                               "series": series}, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT}: " + ", ".join(f"{key} {len(bars)} weeks" for key, bars in series.items()))


if __name__ == "__main__":
    build()
