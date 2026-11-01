# Artha: Public Research API and Website

## Problem
Indian investors can now trade with a few taps on apps like Zerodha and Groww, and more of them are moving to algorithmic trading as AI tools improve. The information behind those decisions is still hard to get. Relevant fundamentals, filings, news and research are scattered across many sites. Comparing figures means switching between applications. Most platforms either have a poor interface or show numbers an average investor cannot interpret.

If this stays unsolved, retail investors keep deciding on numbers they don't understand. Algo traders and firms keep building their own pipelines to collect, clean and reconcile the same public data.

## Evidence
- Founder conversations with prospective users confirm the problem.
- Founder survey (Google Forms, ~15 responses): respondents report difficulty finding relevant data and comparing figures across sites.
- Reddit threads: respondents said no Indian platform combines all of the following:
  - a good, user-friendly interface
  - explanations of numbers, news and important research papers that an average investor can understand
  - news on the same platform
- Founder prototypes (HDFC Bank workbook, IT services three-company workbook) show the intended output: a reconciled research view in which every figure is traced to a dated source. These are test runs that define *what* to provide. They are not finished deliverables.
- **Assumption, small and self-selected sample:** problem severity and willingness to pay need validation through structured user interviews with both segments and a usage test of the prototype.

## Users
- **Primary: retail investors.** Use the **website**. The need arises when researching or comparing NSE-listed companies before buying, holding or selling. They need numbers, filings, news and research explained in plain English, in one place. They also want charting with indicators comparable to Groww or TradingView, and room to try their own forecasts.
- **Primary: algo traders and financial firms.** Use the **API**. They need structured, reconciled fundamentals and analytics, with the source of every figure, to feed their own models. They want to choose the methods (valuation, forecasting, chart indicators) used to compute what they receive.
- **Not for, in this release:**
  - users who need live market data or order execution
  - users who need spreadsheet-native workflows

## Hypothesis
We believe **one interactive, reconciled research view per NSE-listed company** will cut the time investors spend finding, comparing and understanding company information. The view combines:
- fundamentals
- analytics specific to each business archetype
- valuation and forecasting with methods the user can choose
- charts with indicators
- filings, continuously updated important news, and third-party research
- plain-English observations
- the source of every figure

It is shown on an interactive website and served through a configurable public API, for **retail investors and algo traders/financial firms**.

We'll know we're right when **the website reaches 5,000 weekly active users and 50–100 API keys are issued within one month of launch**.

## Success Metrics
| Metric | Target | How measured |
|---|---|---|
| Weekly active website users | 5,000, one month after launch | Website analytics |
| API keys issued | 50–100, one month after launch | API key registry |
| Data trust: unexplained reconciliation gaps per company | < 1% (the prototype gate) | Reconciliation checks |
| News latency on official announcements (exchange filings, RBI, SEBI, Union Budget) | TBD — needs founder target (minutes after publication) | Publish time vs time shown on Artha |

## Scope

**Research view: common core (every company)**
- Profile and quote
- Financial statements (annual and quarterly)
- Ratios
- Peer screen
- Forecast with the reason for each assumption
- Valuation with sensitivity and scenarios
- Observations: plain-English pros and cons with sector context
- Research: third-party research papers and views
- Prospects and risks
- News
- Filings
- Interactive price charts
- Trust layer: reconciliation, provenance for each field, dated sources, completion gate

**Research view: sections specific to each business archetype**
Each archetype in the taxonomy adds its own categories on top of the core:
- **Banks** (prototype: HDFC Bank): loan mix, asset quality (NPA roll-forward), CASA/NIM/cost-of-funds ratios. Observations still need adding.
- **IT services** (prototype: Birlasoft, Zensar, eClerx): business mix, asset quality for IT, research, plus other IT-specific sections. TBD: list to be defined by the founder.
- **Other archetypes** (pharma R&D, realty, distressed, startup and the rest of the taxonomy): TBD, defined per archetype as they are added.

**Interactivity: website**
- Users interact with Artha's charts directly and overlay technical indicators on the **same chart**. The indicator set is comparable to Groww and TradingView.
- A **separate section** where users apply their own forecasting methods and assumptions to a company and see the results.

**Interactivity: API**
- Callers choose the **valuation method** and **forecasting method**, with their parameters. The API computes and returns results using the chosen method.
- Callers choose the chart and indicator configuration, and the API returns the corresponding series.
- The default response is Artha's own view and method choices.

**Data freshness**
- **News:** updated continuously and shown close to publication. Artha must not lag behind on:
  - official announcements: exchange filings, RBI, SEBI, government
  - sector developments
  - budgets
  - other important Indian news
  - important global news that moves Indian markets, for example a US presidential statement or post that moves US markets
  - **Only verified news.** Shown only when it is confirmed and comes from a clean source. Unofficial, unverified, third-party-rumour and fraudulent sources are excluded, even when that means showing an item later.
- **News filtering (user-facing):** users can narrow news to a company, a sector, or government announcements (Indian or US), and see only what they asked for.
- **Prices, ratios and other values that change daily:** refreshed once a day after the Indian market closes (data available about 4 PM IST).
- **Fundamentals:** refreshed when a company publishes its quarterly or annual results.

**MVP**
- **Coverage (founder decision, 2026-10-30): core for every company, archetype sections added over time.** Every company in the registry (527 companies, 66 subtypes) launches with the common core. A company gains its archetype-specific sections once that subtype's sections are built, starting with banks and IT services. Search never comes up empty, and depth grows each release.
- Everything above under the research view, interactivity and data freshness, for the launch coverage.

**Out of scope (this release)**
- Real-time trading, live market data and intraday price feeds. Deferred: part of the long-term workstation vision. Prices refresh at end of day.
- Excel integration. Deferred: future workstation feature.
- Pricing and monetisation. To be decided later.

**Long-term vision (context only, not a requirement)**
A complete workstation for the Indian investor: research, news, Excel integration and real-time trading in one place.

## Delivery Milestones
<!-- Business outcomes, not engineering tasks. /plan turns each into a plan. -->
<!-- Status: pending | in-progress | complete -->

| # | Milestone | Outcome | Status | Plan |
|---|---|---|---|---|
| 0 | YC demo website (deadline **2026-11-02**) | A live website on Vercel for the Y Combinator application. Includes:<br>• a landing page<br>• search across all 527 registry companies<br>• the full research view for HDFC Bank, Birlasoft, Zensar and eClerx, with their archetype sections<br>• interactive price charts with indicators (SMA, EMA, RSI, MACD, Bollinger)<br>• basic or "coming soon" pages for the other companies<br>Website only: the API comes after this milestone. | in-progress | `ecc/plans/yc-demo-website.plan.md` |
| 1 | Research view defined | The common core and the bank and IT services sections are specified, the known prototype gaps closed, and both prototypes regenerate cleanly | pending | — |
| 2 | Public API v1 | An algo trader/firm can fetch a company's research view as structured data with its sources, choosing the valuation and forecasting methods | pending | — |
| 3 | Website v1 | A retail investor can open a company, read the research view in plain English, compare peers, and use interactive charts with indicators | pending | — |
| 4 | Custom forecasting section | A website user can run their own forecasting method on a company and compare it with Artha's | pending | — |
| 5 | Live news and data refresh | Important Indian and global market-moving news appears close to publication; prices and ratios refresh after close; fundamentals refresh on results | pending | — |
| 6 | Archetype expansion | Further archetypes go live with their own sections, one milestone each | pending | — |

## Open Questions
- [ ] IT services archetype-specific sections: full list, including what "asset quality" means for IT.
- [ ] Which indicators are required at launch (minimum set vs full parity with Groww/TradingView)?
- [ ] Which valuation and forecasting methods API callers can choose at launch, and how far parameters can be customised.
- [ ] Target news latency for official announcements.
- [ ] What counts as a "verified / clean" source: the allowlist of primary sources and outlets.
- [ ] Order of archetypes after banks and IT services.
- [ ] Market-size framing: the formal brief (algo-trading TAM $23.5B) and the pitch decks (13 crore NSE investors) disagree. Which is current?

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Plain-English pros/cons and valuations could be treated as investment advice under SEBI Research Analyst regulations | Medium | High | Legal review before public launch; framing and disclaimers per counsel's advice |
| Licensing limits on redistributing exchange prices, filings content, third-party research, news and social-media posts through a public API | Medium | High | Confirm licence terms for each source before exposing it; attribute and link to sources |
| **Launch blocker:** the YC demo uses Yahoo Finance prices (also used by `yfinance` for beta) and Screener captures, and neither is licensed for public or commercial redistribution | Certain | High | Acceptable only for the demo. Before public launch, replace both with licensed sources: an NSE/BSE-authorised data vendor for end-of-day prices, and a licensed fundamentals provider or own extraction from exchange filings. Pricing and terms TBD, needs vendor quotes. |
| Unverified or fraudulent news reaches users, or the feed is too noisy | Medium | High | Show only confirmed news from clean sources; users filter by company, sector or government. Edge cases are **accepted for now and handled as they arise** (founder decision, 2026-10-30) |
| Caller-chosen methods let API users produce misleading outputs that are attributed to Artha | Low | Medium | **Accepted** (founder decision, 2026-10-30): most callers will use the defaults, and those who choose methods are expected to understand them. A note on method choice is shown in the API docs and responses; the method and parameters used are echoed in the response. |
| Small evidence base (~15 survey responses, Reddit, and founder conversations) overstates demand | Medium | Medium | **Accepted** (founder decision, 2026-10-30): the launch targets (5,000 weekly users, 50–100 API keys) are the test. If they are not met, development stops. |
| Each archetype needs custom sections, which slows coverage growth | High | Medium | **Mitigated by coverage decision:** every company launches with the common core; archetype sections ship one subtype at a time |
| 5,000 weekly users in month one needs an acquisition plan this PRD does not cover | Medium | High | TBD — needs a go-to-market plan alongside Website v1 |

---
*Status: DRAFT — requirements only. Implementation planning pending via /plan.*
