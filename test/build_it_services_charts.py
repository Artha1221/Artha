"""Build dated price and operating-history charts for the three-company pilot."""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


HERE = Path(__file__).parent
AS_OF = "2026-10-26"


def row(table, label):
    return next(values for values in table if values[0].startswith(label))


def main():
    snapshot = json.loads((HERE / "it_services_official.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(3, 2, figsize=(15, 12), layout="constrained")
    for (symbol, company), (price_ax, operating_ax) in zip(snapshot["companies"].items(), axes):
        records = json.loads((HERE.parent / "ecc/web/data/prices" / f"{symbol}.json").read_text(encoding="utf-8"))
        prices = pd.DataFrame(records, columns=["Time", "Open", "High", "Low", "Close", "Volume"])
        prices.index = pd.to_datetime(prices.pop("Time"), unit="s", utc=True)
        prices = prices.loc[:AS_OF]
        if prices.empty or prices.index[-1].date().isoformat() != AS_OF:
            raise ValueError(f"Missing 26 October adjusted price history for {symbol}")
        assert prices.index.is_monotonic_increasing and prices.index.is_unique, symbol
        assert len(prices) >= 200 and (prices["Close"] > 0).all(), symbol
        print(f"{symbol} 26 Oct adjusted close {prices['Close'].iloc[-1]:.2f}; "
              f"move {(prices['Close'].iloc[-1] / prices['Close'].iloc[-2] - 1):+.2%}")
        close = prices["Close"]
        recent = prices.loc["2025-10-26":]
        price_ax.plot(recent.index, recent["Close"], label="Adjusted close", linewidth=1.5)
        price_ax.plot(recent.index, close.rolling(50).mean().loc[recent.index], label="50-day MA", linewidth=1)
        price_ax.plot(recent.index, close.rolling(200).mean().loc[recent.index], label="200-day MA", linewidth=1)
        volume_ax = price_ax.twinx()
        volume_ax.bar(recent.index, recent["Volume"] / 1_000_000, width=1, color="gray", alpha=.15)
        volume_ax.set_ylabel("Volume, million shares", color="gray")
        price_ax.set_title(f"{company['company_name']}: 1Y price to {AS_OF}")
        price_ax.set_ylabel("INR/share, adjusted")
        price_ax.legend(loc="upper left", fontsize=8)
        price_ax.grid(alpha=.2)

        table = company["tables"]["profit-loss"][0]
        headers = table[0]
        years = [i for i, name in enumerate(headers) if name in ("Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026")]
        if len(years) != 5:
            raise ValueError(f"Missing five annual sales/margin points for {symbol}")
        sales = [float(row(table, "Sales")[i].replace(",", "")) for i in years]
        margins = [float(row(table, "OPM")[i].replace("%", "")) for i in years]
        labels = [headers[i][-4:] for i in years]
        operating_ax.bar(labels, sales, color="#4472c4", alpha=.8)
        margin_ax = operating_ax.twinx()
        margin_ax.plot(labels, margins, marker="o", color="#c6533c")
        operating_ax.set_title(f"{company['company_name']}: sales and operating margin")
        operating_ax.set_ylabel("Revenue, INR crore")
        margin_ax.set_ylabel("OPM, %", color="#c6533c")
        operating_ax.grid(axis="y", alpha=.2)
    fig.suptitle("Sources: NSE bhavcopy (split/bonus-adjusted prices) and exchange-filed financial results", fontsize=10)
    output = HERE / "it_services_charts.png"
    fig.savefig(output, dpi=140)
    plt.close(fig)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
