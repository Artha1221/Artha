"""Build dated price and operating-history charts for the three-company pilot."""

import json
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import yfinance as yf


HERE = Path(__file__).parent
AS_OF = "2026-10-26"


def row(table, label):
    return next(values for values in table if values[0].startswith(label))


def main():
    snapshot = json.loads((HERE / "it_services_research_snapshot.json").read_text(encoding="utf-8"))
    fig, axes = plt.subplots(3, 2, figsize=(15, 12), layout="constrained")
    for (symbol, company), (price_ax, operating_ax) in zip(snapshot["companies"].items(), axes):
        prices = yf.Ticker(symbol + ".NS").history(start="2024-10-01", end="2026-10-27", auto_adjust=True)
        if prices.empty or prices.index[-1].date().isoformat() < AS_OF:
            raise ValueError(f"Missing 26 October adjusted price history for {symbol}")
        print(f"{symbol} 26 Oct adjusted close {prices['Close'].iloc[-1]:.2f}; "
              f"move {(prices['Close'].iloc[-1] / prices['Close'].iloc[-2] - 1):+.2%}")
        close = prices["Close"]
        recent = prices.loc[prices.index.date >= date(2025, 10, 26)]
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
    output = HERE / "it_services_charts.png"
    fig.savefig(output, dpi=140)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
