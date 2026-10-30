# IT services: three-company test, 27 October 2026

**Scope.** Birlasoft (`BSOFT.NS`), Zensar (`ZENSARTECH.NS`), and eClerx (`ECLERX.NS`) are registered as `IT_SERVICES` in this repo. These are smaller listed operators than the Indian IT majors. Historical figures below use **audited consolidated FY26 (year ended 31 March 2026)** and FY25 comparatives. Rupees are crore unless stated. Closing prices are the **26 October 2026 NSE close**, so the price and financial-statement dates differ. The exact inputs and links are in [`it_services_fy26.json`](it_services_fy26.json).

## 1. Historical comparison

| Measure | Birlasoft | Zensar | eClerx |
|---|---:|---:|---:|
| FY25 → FY26 operating revenue | 5,375 → 5,310 | 5,281 → 5,687 | 3,366 → 4,117 |
| INR revenue growth | **−1.2%** | **7.7%** | **22.3%** |
| Reported USD growth | −6.0% | 3.1% | 17.9% |
| FY26 EBIT margin, excluding other income¹ | 14.8% | 14.5% | 21.3% |
| FY26 operating cash flow / attributable PAT | 92.8% | 99.5% | 123.7% |
| FY26 PAT / average FY25–FY26 book equity² | 13.7% | 17.6% | 29.0% |
| FY26 borrowings; lease liabilities | 8; 132 | 0; 79 | 0; 385 |
| FY26 share-count change³ | +0.59% | −0.17% | −2.01% |

¹ EBIT is operating EBITDA less depreciation, with other income excluded. For eClerx, the published EBITDA includes other income, which is removed here. ² Calculated on consolidated book equity; not cash-adjusted ROIC and not identical to each company's published ROE. ³ eClerx FY25 shares are doubled for the FY26 bonus issue before comparing. Its reported share count almost doubled because of the bonus, while buybacks and trust activity reduced bonus-adjusted shares. Zensar issued 385,042 ESOP/award shares but trust purchases more than offset them in the consolidated outstanding count. Future awards remain a dilution question.

Sources: [Birlasoft FY26 snapshot](https://www.birlasoft.com/company/investors/yearly-snapshot) and [audited consolidated filing](https://financialfilings.com/filings/birlasoft-limited/earnings-release/2026/42170270/); [Zensar FY26 annual report](https://financialfilings.com/filings/zensar-technologies-ltd/annual-report/2026/49195775/); [eClerx FY26 annual report](https://financialfilings.com/filings/eclerx-services-limited/annual-report/2026/56441912/). The filings are issuer-authored documents reproduced by FinancialFilings; the linked pages expose the cash-flow, balance-sheet, and share-capital notes.

### Investment case and a falsifier for each

| Company | Specific expansion driver and strongest evidence | Fact that weakens the case |
|---|---|---|
| **Birlasoft** | Convert AI-led and enterprise transformation deal wins into revenue, while higher utilization sustains margins. The company reported an uptick in second-half FY26 deal wins and a Q4 EBITDA margin of 18.5%. [FY26 press release](https://www.birlasoft.com/sites/default/files/resources/downloads/investors/birlasoft-q4-fy-2025-26-results-press-release.pdf) | FY26 USD revenue **fell 6%** and operating cash flow fell from ₹588 crore to ₹481 crore despite higher INR EBITDA. [Snapshot](https://www.birlasoft.com/company/investors/yearly-snapshot), [audited filing](https://financialfilings.com/filings/birlasoft-limited/earnings-release/2026/42170270/) |
| **Zensar** | Larger account wins and cloud infrastructure/security conversion. Cloud segment revenue grew **19.7%**, and the FY26 order book rose **17.8%** to $912.7 million. [Annual report](https://financialfilings.com/filings/zensar-technologies-ltd/annual-report/2026/49195775/) | Constant-currency FY26 growth was only **1.7%**, against 7.7% INR growth; much of the order book includes renewals. Order book is not recognized revenue. [FY26 results](https://www.zensar.com/newsroom/press-releases/zensar-fy26-results-q4-revenue-growth-ai-wins), [annual report](https://financialfilings.com/filings/zensar-technologies-ltd/annual-report/2026/49195775/) |
| **eClerx** | Cross-sell in cable/media/telecom, new marketing/data operations clients, and AI-enabled services. FY26 operating revenue rose **22.3%**, cash from operations reached ₹873 crore, and free cash flow reached ₹754 crore. [Annual report](https://financialfilings.com/filings/eclerx-services-limited/annual-report/2026/56441912/), [Investor Day](https://eclerx.com/insights/eclerx-highlights-ai-led-strategy-for-its-next-phase-of-growth-at-investor-day-2026/) | Trade receivables rose by ₹237 crore in FY26, and the business has a materially larger lease base than these peers. Cash conversion was strong, but receivable growth and the investment needed to sustain expansion need checking. [Annual report](https://financialfilings.com/filings/eclerx-services-limited/annual-report/2026/56441912/) |

### Are they genuinely comparable?

**Yes for a first screen:** each uses a March year-end, consolidated Ind AS reporting, global services revenue, and a low conventional-borrowing balance sheet. Operating revenue (excluding other income), cash from operations, and bonus-adjusted shares are compared on the same basis.

**Only partly for forecasting:** Birlasoft concentrates on enterprise IT/ERP and manufacturing accounts; Zensar mixes application work with faster-growing cloud infrastructure; eClerx is analytics and digital/business operations, with a much higher labor-service margin and more leases. INR growth also overstates underlying client-currency growth in all three. Their EBIT margins and reinvestment rates should therefore be forecast separately. Published EBITDA and published ROE cannot be ranked without adjustment because eClerx includes other income in EBITDA and the balance sheets hold different amounts of cash. Acquisitions, ESOPs, treasury shares, and eClerx's bonus issue add further noise to historical per-share trends.

**Decision test:** this small comparison does help an investor select the *next research target*. Birlasoft earns the immediate review because its 28 October Q2 FY27 result can test whether new wins reverse the USD revenue decline and whether cash conversion recovers. Zensar follows for a cleaner check of order-book conversion and net new versus renewed work: it has growth, near-100% cash/PAT conversion, and low borrowings. eClerx has the strongest FY26 operating record, but its price calls for substantially more durable growth or margin than the common scenario captures. This is a research priority, **not a buy recommendation**.

## 2. Checked IT-services forecast

[`forecasts/operating/it_services.py`](../forecasts/operating/it_services.py) forecasts INR revenue from client-currency growth × INR/USD movement, fades that growth over five years, applies an explicit operating margin, taxes EBIT, subtracts net fixed-capital and working-capital reinvestment, and discounts FCFF. Terminal reinvestment uses terminal growth / terminal ROIC. Liquid cash and current investments less borrowings, lease liabilities, and minority interest form the equity bridge. The same engine solves for first-year USD growth that would reproduce the dated close while holding the other assumptions fixed.

The [`test_it_services.py`](test_it_services.py) checks registry subtype, common fiscal date, positive source-backed inputs, the historical USD-to-INR growth bridge, the bonus-adjusted eClerx share count, year-one revenue and FCFF arithmetic, reverse-price consistency for all three cases, and rejection of an invalid discount/terminal-growth spread. Run `python -m unittest discover -s test -v` from the repo root. It passed on 27 October 2026. The financial inputs are manually transcribed from the linked reports; the test checks their consistency, not the external filings themselves.

## 3. Forecast comparison

**Illustrative common frame, not management guidance:** 5 years; 25% tax; 11.5% discount rate; 4% terminal growth; 20% terminal ROIC; 2% first-year INR depreciation against USD. Growth fades to 4% INR by year five. The company-specific starting growth, margin, and reinvestment assumptions below are analyst scenarios. Reinvestment means net capex plus working-capital investment per rupee of *incremental* revenue; it is a normalized assumption, not last year's cash-flow ratio. All values use the FY26 balance sheet and 26 October price without rolling cash forward to October.

| Assumption or outcome | Birlasoft | Zensar | eClerx |
|---|---:|---:|---:|
| Growth driver to verify | AI/ERP deal conversion | Cloud + large deal conversion | Cross-sell + AI operations |
| Assumed first-year client-currency growth | 5% | 5% | 11% |
| First-year INR revenue growth after FX | 7.1% | 7.1% | 13.2% |
| Forecast EBIT margin | 15.5% | 16.0% | 22.0% |
| Reinvestment / incremental revenue | 10% | 10% | 12% |
| FY27 forecast FCFF, ₹ crore | 623 | 691 | 704 |
| Five-year revenue endpoint, ₹ crore | 6,955 | 7,449 | 6,208 |
| Scenario value/share, ₹ | 360 | 489 | 1,122 |
| 26 Oct 2026 NSE close, ₹ | 306.60 | 505.30 | 1,876.60 |
| First-year **USD growth implied by price**, all else fixed | −5.0% | 7.1% | 39.5% |
| Share of operating value from terminal value | 67% | 67% | 68% |

Price sources: [Birlasoft](https://trackliveprice.com/stocks/bsoft/), [Zensar](https://upstox.com/stocks/zensar-technologies-ltd-share-price/), [eClerx](https://stockanalysis.com/quote/nse/ECLERX/history/).

### Annual forecast path

The values below are the actual outputs of the forecast function, rounded to the nearest ₹ crore. Each pair is **revenue / FCFF**; FY27 is the year ending 31 March 2027. Cash flow is FCFF before the equity cash/debt bridge.

| Fiscal year | Birlasoft | Zensar | eClerx |
|---|---:|---:|---:|
| FY27 | 5,687 / 623 | 6,091 / 691 | 4,661 / 704 |
| FY28 | 6,047 / 667 | 6,476 / 739 | 5,170 / 792 |
| FY29 | 6,382 / 708 | 6,836 / 784 | 5,615 / 873 |
| FY30 | 6,687 / 747 | 7,162 / 827 | 5,969 / 942 |
| FY31 | 6,955 / 782 | 7,449 / 865 | 6,208 / 996 |

The reverse-growth number is a **stress indicator**, not a growth forecast: it forces one assumption to absorb every gap between the price and this simplified model. In particular, eClerx's 39.5% requirement means the stated margin, terminal return, and discount assumptions do not explain its close; investors should test a stronger durable margin, longer growth period, or lower discount rate before inferring mispricing. Roughly two-thirds of all three operating values sit in the terminal value, so the ranking is sensitive to those assumptions. The model does not yet include acquisitions, annual share issuance, segment-level margins, or the intervening FY27 quarters.
