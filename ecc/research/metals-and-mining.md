# Metals & Mining: what each subsector's research view should add

Proof run for the sector-and-subsector research method (31 Oct 2026). One NSE sector, every subsector, three companies each where NSE lists three. Goal: find the sections that a generic research view misses, so each archetype gets its own tabs, the way banks got **Loan mix** and **Asset quality**.

**Method.** For each subsector: (1) industry and regulatory sources for boundaries, rules and terminology; (2) the latest NSE-filed investor presentation or results release of each company; (3) analyst and industry research for cycle and competition, checked against filings. Figures below come from the companies' NSE filings unless marked otherwise. Derived figures show their working. Numbers were read from the decks' text layer and must be re-checked against the page before they go on the site.

**NSE's official structure for this sector** (NSE Indices Industry Classification Structure, March 2022) has 5 industries and 13 basic industries. Coverage after both research passes:

| NSE industry | NSE basic industry | Researched with |
|---|---|---|
| Ferrous Metals | Iron & Steel | Tata Steel, JSW Steel, SAIL (section 1) |
| | Ferro & Silica Manganese | IMFA, Sandur Manganese, Maithan Alloys (section 6) |
| | Sponge Iron | Lloyds Metals, Jai Balaji, Sarda Energy (section 7) |
| | Pig Iron | no company in NSE's Metals & Mining among its ~1,000 largest (Total Market + Microcap 250 lists) |
| Non-Ferrous Metals | Aluminium | Hindalco, NALCO, Vedanta Aluminium (section 2) |
| | Copper | Hindustan Copper (section 4) |
| | Zinc | Hindustan Zinc (section 4) |
| | Precious Metals | no listed company found in those lists |
| Diversified Metals | Diversified Metals | Vedanta (section 4) |
| Minerals & Mining | Industrial Minerals | NMDC, GMDC (section 3); MOIL, Sandur Manganese (section 8) |
| Metals & Minerals Trading | Trading - Metals / Minerals | SG Mart, Adani Enterprises (section 9); Lloyds Enterprises and Ashapura Minechem had no investor deck |

Each company's exact NSE basic industry is shown on NSE's quote page, which is not reachable from Artha's server, so the mapping above is from each company's business as described in its own filings. Confirm before publishing.

Seven of these companies are not yet in Artha's 527: IMFA, Sandur Manganese, Jai Balaji, MOIL, Ashapura Minechem, SG Mart, Lloyds Enterprises (Maithan Alloys is outside NSE's Total Market list as well).

**First pass scope.** NSE's Metals & Mining sector has 20 companies in Artha's registry. Five subsectors were researched first:

| Subsector | Archetype(s) in registry | Companies researched | Not researched |
|---|---|---|---|
| Integrated steel | STEEL_INTEGRATED | Tata Steel, JSW Steel, SAIL | Jindal Steel, Jindal Stainless, Lloyds Metals, NMDC Steel, Vedanta Iron & Steel |
| Aluminium | ALUMINIUM | Hindalco, NALCO, Vedanta Aluminium | none |
| Iron ore and mineral mining | COAL_ORE_MINING | NMDC, GMDC, Sarda Energy | none (Coal India and Bharat Coking Coal sit in NSE's Oil Gas sector) |
| Non-ferrous mining | ZINC_SILVER_MINING, COPPER_MINING, DIVERSIFIED_RESOURCES | Hindustan Zinc, Hindustan Copper, Vedanta | none (one company per archetype, grouped because all three are valued on reserves) |
| Metal recycling | METAL_PRODUCTS | Gravita, Jain Resource Recycling | only two listed in this sector |

Adani Enterprises (CONGLOMERATE) is in NSE's Metals & Mining sector but is a business incubator, so it was left out.

---

## What every Metals & Mining view needs (sector level)

Generic ratios (margin %, ROE, P/E) mislead for metals: revenue swings with commodity prices, so a margin % can fall while profit per tonne rises. Every company in this sector reports in physical units. These sections apply to all five subsectors:

| Section | What it shows | What it means (plain English) |
|---|---|---|
| Unit economics | Volume sold, realisation, cost and EBITDA **per tonne**, by quarter | How much the company earns on each tonne it sells. The single number that compares producers of different sizes. |
| Commodity price deck | The benchmark prices that drive the business (steel HRC, iron ore, coking coal, LME aluminium/zinc/copper/lead, silver) against the company's own realisation | Shows whether profit changes came from the market or from the company. |
| Raw-material security | Share of key inputs from the company's own mines (iron ore, coal, bauxite) | Captive inputs protect margins when raw-material prices spike. |
| Capacity and expansion | Capacity, utilisation, projects in progress, **capex per tonne of new capacity** | Growth is bought in tonnes; capex per tonne shows whether expansion is cheap or expensive. |
| Cycle check | Net debt / EBITDA and EBITDA per tonne across the last full cycle; mid-cycle EBITDA | Metals are cyclical: a low P/E at the top of the cycle is a warning, not a bargain. |
| Policy and trade | Import duties, royalties and levies, EU carbon border tax (CBAM) exposure | Government decisions move these companies' profits as much as demand does. |

**Policy facts that affect the whole sector:**
- **Steel safeguard duty:** a three-year definitive duty on hot-rolled, cold-rolled, coated and colour-coated flat steel imports, notified 30 Dec 2025: 12% (to 20 Apr 2026), **11.5% now** (to 20 Apr 2027), 11% (to 20 Apr 2028). Stainless, electrical steel and tinplate are excluded. (Secondary reporting of Notification 02/2025-Customs (SG); confirm against the gazette.)
- **EU CBAM:** definitive (paying) phase began 1 Jan 2026. Importers of steel and aluminium into the EU buy certificates for embedded carbon. Estimates of the price hit on Indian exporters range from about 7% to over 20%. This matters most for Tata Steel (European plants) and for exporters of primary aluminium.
- **Mining royalty:** iron ore royalty is 15% of the average sale price; auctioned leases add a bid premium; extended government leases pay an additional amount (see NMDC below).

---

## 1. Integrated steel (Tata Steel, JSW Steel, SAIL)

**Proposed tabs:** Unit economics · Steel spread · Plant efficiency · Product mix · Geography (Tata Steel) · Capacity and expansion · Decarbonisation and CBAM

### Unit economics

| Metric | What it means | Tata Steel | JSW Steel | SAIL |
|---|---|---|---|---|
| EBITDA per tonne (₹) | Profit before interest, tax and depreciation on each tonne sold | 19,162 (India, Q1 FY27) | ≈15,000 (consolidated, Q1 FY27; 9,373 cr ÷ 6.25 mt, derived) | 9,561 (H1 FY27) |
| Deliveries / sales (mt) | Tonnes actually sold in the period | 5.17 (India, Q1 FY27) | 6.25 (Q1 FY27) | from deck chart, to capture |
| Capacity utilisation | Production as a share of capacity | hit by Meramandali and Kalinganagar shutdowns in Q1 | 94% India (Q1 FY27, excl. BF-3 shutdown) | to capture |
| Net debt / EBITDA | Years of EBITDA needed to repay net debt | ≈2x (net debt ₹84,173 cr, Q1 FY27) | 1.46x (Q1 FY27) | to capture |

**Why it matters:** Tata Steel's India business earns about twice SAIL's profit per tonne on similar steel. SAIL's EBITDA per tonne swung from ₹5,791 (FY23) to ₹9,561 (H1 FY27); the deck's EBITDA bridge splits the change into volume, raw-material use, input prices and selling price (NSR).

### Steel spread

Tata Steel's deck defines the spread it tracks: **HRC price − 1.6 × iron ore (62% Fe) − 0.8 × premium hard coking coal** (per tonne of steel). Artha can compute this daily from public benchmark prices and plot it with each company's EBITDA per tonne, so a reader sees margins move before results are out. (Benchmark price source must be licensed or official.)

### Plant efficiency (SAIL, H1 FY27; JSW, Q1 FY27)

| Metric | What it means | SAIL | JSW Steel |
|---|---|---|---|
| Coke rate (kg per tonne of hot metal) | Coke burnt to make a tonne of iron; coke is the costliest input | 424 (FY23: 444) | to capture |
| Coal dust injection (kg/thm) | Cheaper coal blown in to replace coke | 110 (FY23: 97) | to capture |
| Specific energy (Gcal per tonne of crude steel) | Energy used per tonne; lower is cheaper and cleaner | 6.22 | 5.71 |
| CO₂ (t per tonne of crude steel) | Carbon intensity; drives CBAM cost on EU sales | to capture | 2.37 |

### Product mix and geography
- **Value-added and branded share:** Tata Steel's branded products (Tata Tiscon, Tata Steelium) grew over 30% YoY; JSW's value-added and special products (VASP) sales grew 8% YoY. A higher share means steadier prices.
- **Geography (Tata Steel only):** India EBITDA ₹9,908 cr vs Netherlands €4 mn and UK loss of £27 mn in Q1 FY27. The view needs EBITDA per tonne **by region**, because the consolidated figure hides that Europe earns little.

### Capacity and expansion
- Tata Steel: 4.8 MTPA NINL expansion approved at ₹33,873 cr, about **₹7,060 cr per million tonnes** (derived).
- JSW Steel: Vijayanagar BF-3 upgraded to 4.5 mtpa (June 2026); 1 mtpa electric arc furnace at Kadapa started.

**Valuation fit:** mid-cycle EV/EBITDA and EV per tonne of capacity (current model is DCF with a cyclical caution).

---

## 2. Aluminium (Hindalco, NALCO, Vedanta Aluminium)

**Proposed tabs:** Unit economics · Cost curve · Integration · Downstream (Hindalco's Novelis) · Capacity and expansion

### Unit economics and cost curve

| Metric | What it means | Hindalco | NALCO | Vedanta Aluminium |
|---|---|---|---|---|
| Hot-metal cost of production ($/t) | Cost to make a tonne of molten aluminium; compare with the LME price | to capture | to capture (deck calls it the world's lowest-cost bauxite and alumina producer, citing Wood Mackenzie) | 1,722 (Q2 FY27); 1,711 (H1 FY27, TTM) |
| Upstream EBITDA per tonne | Profit per tonne of primary aluminium | ≈₹2.2 lakh (Q1 FY27; 7,390 cr ÷ 335 kt, derived) | to capture | to capture |
| Metal production (kt) | Tonnes of aluminium made | 335 shipped (upstream, Q1 FY27) | to capture | 649 (Q2 FY27, record) |
| Net debt / EBITDA | | 1.95x (consolidated, Jun 2026) | net cash (to confirm) | 0.7x (Q2 FY27) |

**Why it matters:** an aluminium smelter's margin is roughly **LME price + regional premium − hot-metal cost**. Showing the company's cost against the LME price tells a reader how much a price fall it can absorb.

### Integration
Captive bauxite, alumina, coal and power decide where a smelter sits on the global cost curve. Vedanta Aluminium reported record alumina output (895 kt, Q2 FY27), new bauxite blocks (Karlapat preferred bidder, Sijimali approval) and a coal block (Kuraloi A North). The tab should show the share of each input that is captive.

### Downstream (Hindalco)
Novelis (rolled products, US GAAP): shipments 916 kt, **EBITDA $563 per tonne** (Q1 FY27, up from $432). Rolling earns a conversion margin rather than the metal price, so it needs its own per-tonne line.

**Valuation fit:** mid-cycle EV/EBITDA for smelting; Novelis valued separately as a converter in a sum of the parts.

---

## 3. Iron ore and mineral mining (NMDC, GMDC, Sarda Energy)

**Proposed tabs:** Unit economics · Government take · Lease life · Payout (PSUs) · Segment mix (Sarda, GMDC)

### Unit economics and government take (NMDC, FY26)

| Metric | What it means | NMDC |
|---|---|---|
| Iron ore sales | Tonnes sold | 50.24 mt (502.39 lakh t) |
| Average domestic realisation | Price received per tonne | ₹4,921 (FY25: ₹5,135) |
| EBITDA per tonne | | ≈₹2,137 (10,737 cr ÷ 50.24 mt, derived) |
| Royalty and other levies | Paid to the state | ₹5,207 cr |
| Additional amount (150% of royalty) | Extra levy paid on NMDC's extended leases | ₹5,875 cr |
| **Government take** | Levies as a share of iron ore sales | **≈45%** ((5,207 + 5,875) ÷ 24,723, derived) |

**Why it matters:** almost half of every rupee of NMDC's iron ore sales goes to the state before costs, so a change in royalty rules moves profit more than a change in ore prices. No generic research page shows this.

### Lease life
Mining value is the value of the leases. The tab should list each major mine, its lease expiry, and any extension terms (NMDC's extended leases carry the additional amount above; NMDC's Donimalai lease dispute in Karnataka is an example of lease risk).

### Segment mix
- **Sarda Energy:** energy (thermal and hydro power) gave about **70% of consolidated EBITDA** in Q1 FY27; mining mainly supplies its own steel and pellet plants. It is classified as a miner but behaves like a power and steel company. **Classification to review.**
- **GMDC:** government of Gujarat holds 74%; FY26 standalone PAT ₹990.81 cr included a ₹522.65 cr exceptional gain. The view needs profit with and without one-off items, and the dividend paid to the state.

**Valuation fit:** reserve-based NAV; dividend discount model for high-payout PSUs (NMDC, GMDC).

---

## 4. Non-ferrous mining (Hindustan Zinc, Hindustan Copper, Vedanta)

**Proposed tabs:** Unit economics · Reserves and mine life · By-product credits · Holding structure (Vedanta)

| Metric | What it means | Hindustan Zinc | Hindustan Copper | Vedanta |
|---|---|---|---|---|
| Cost of production ($/t, excl. royalty) | Cost to produce a tonne of refined metal; compare with LME | Zinc: $703 (Q2 FY27, 29% lower YoY) | not disclosed; operating cost ≈₹5.9 lakh per tonne of metal in concentrate (FY26: 1,615.84 cr ÷ 27,421 t, derived) | via Hindustan Zinc and other units |
| Mined / refined metal | Ore dug vs metal produced | 271 kt mined / 264 kt refined (Q2 FY27) | Ore 36.72 lakh t; metal in concentrate 27,421 t (FY26, up 9%); own cathode and wire rod output suspended, concentrate sold directly for better realisation | consolidated |
| EBITDA per tonne of metal | | to capture | ≈₹5.6 lakh (FY26: 1,533.83 cr ÷ 27,421 t, derived) | |
| By-product contribution | Profit from secondary metals | **Silver ≈45% of profitability** (H1 FY27); silver 173 t in Q2 | not disclosed (gold, silver, sulphuric acid) | |
| Reserves and resources, mine life | How many years the mines can run | 2nd largest zinc-lead reserves globally, 25+ years (company claim) | 767.37 mt of ore at 0.94% copper (1 Apr 2025); reserves 2.05 mt and resources 6.75 mt of contained copper; plan to raise mining capacity from ~4 to 12.2 mtpa | |
| Net debt / EBITDA | | to capture | to capture | 0.1x (net debt ₹3,675 cr, Q2 FY27) |

**Hindustan Copper, extra detail from the company's own website** (hindustancopper.com, Production Report, Sales Volume and 10 Years at a Glance pages, read 31 Oct 2026):

| Metal in concentrate (t) | Q1 | Q2 | Q3 | Q4 | Year |
|---|---|---|---|---|---|
| Production FY25 | — | — | 6,340 | 6,278 | 25,241 (annual report) |
| Production FY26 | 5,208 | 6,838 | 6,962 | 8,413 | 27,421 |
| Production FY27 | 6,075 (+16.6% YoY) | not yet published | | | |
| Sales FY26 | 5,449 | 7,043 | 6,021 | 8,856 | |
| Sales FY27 | 6,619 (+21.5% YoY) | not yet published | | | |

The website shows a single Q2 figure; the four FY26 quarters add up exactly to the annual report's 27,421 t, so 6,838 t is Q2 **FY26**, not FY27. Continuous-cast copper rod output has restarted on a tolling basis (2,602 t and 5,031 t shown for Q1 and Q2; the page does not label the year).

**Cycle check:** EBITDA was negative in FY20 (−₹189 cr) and ₹816 cr in FY25, then ₹1,534 cr in FY26 (annual report). Employees fell from 3,252 (FY16) to 1,274 (FY25), so output per employee has more than doubled. Both belong in the view: copper miners swing from loss to record profit with the copper price.

**From the investor meet of 18 Sep 2025 (transcript and corporate presentation, both filed on NSE):**
- Concentrate price = **LME minus TC/RC**; management said treatment and refining charges were running negative, so HCL was receiving more than the LME price.
- Cost of production about **$5,000 per tonne at Malanjkhand** and **$6,000 per tonne at Khetri** (CMD).
- Lease validity and reserves by mine: Malanjkhand to 27 Aug 2043 (299.12 mt at 0.91%), Rakha to 28 Aug 2041 (229.26 mt at 0.85%), Kendadih to 2 Jun 2043 (116.97 mt at 1.04%), Khetri to 31 Mar 2040 (46.47 mt at 1.42%), Surda to 31 Mar 2040 (34.77 mt at 1.00%), Kolihan to 31 Mar 2040 (15.47 mt at 1.21%), Chandmari to 26 Dec 2042 (13.27 mt at 0.99%); total 755.32 mt at 0.95% (1 Apr 2024).
- Mine capacity roadmap (million tonnes of ore a year): 3.47 (FY25), 4.35 (FY26), 6.21 (FY27), 8.24 (FY28), 9.6 (FY29), 12.2 (FY31).

**Still not published:** by-product income (gold, silver, sulphuric acid) and recovery rates by mine.

**Why it matters:**
- Hindustan Zinc is now as much a **silver** company as a zinc company, so a silver price move matters nearly as much as zinc. A generic page would call it a zinc miner.
- After its demergers, Vedanta's value sits largely in its stake in Hindustan Zinc and other units, so its view needs a **holding structure** tab: stake values, holding-company debt, and cash flowing up as dividends and brand fees.

**Valuation fit:** reserve-based NAV and DCF over mine life; Vedanta as a sum of the parts.

---

## 5. Metal recycling (Gravita, Jain Resource Recycling)

**Proposed tabs:** Unit economics by metal · Hedging · Scrap sourcing and EPR · Geography · Capacity and expansion

### Unit economics by metal (Jain Resource Recycling, Q1 FY27)

| Metal | EBITDA per tonne (₹) | EBITDA margin |
|---|---|---|
| Copper and copper ingots | 18,660 (Q1 FY26: 14,998) | 2.5%–3.6% range shown |
| Lead and lead alloy ingots | 21,197 (Q1 FY26: 7,814) | |
| Aluminium and alloys | 31,027 (Q1 FY26: 38,487) | |

**Why it matters:** recyclers earn a fee-like margin per tonne. Margins of 3%–10% look thin, but revenue mostly passes metal prices through.

### Hedging
Gravita runs **back-to-back hedging** ("locking the margins") and has 9%–10% EBITDA margins over five years. The view should state each company's hedging policy, because it decides whether metal price swings reach profit at all.

### Scrap sourcing, EPR and geography
- India's **Battery Waste Management Rules, 2022** make battery producers buy metal-wise EPR certificates and, from FY28, use minimum recycled content, which favours registered recyclers. The tab should show domestic vs imported scrap and EPR-linked volumes.
- **Geography:** Gravita earned 61%–70% of revenue overseas (Africa, Sri Lanka, Europe) over FY22–FY26, so country risk belongs in the view.

**Valuation fit (finding for the sector + archetype rule):** recyclers are tagged METAL_PRODUCTS, which defaults to *cyclical commodity*. Their hedged per-tonne margin makes them closer to **operating** businesses (FCFF DCF, EV/EBITDA). **Proposed rule:** ("Metals & Mining", "METAL_PRODUCTS") → OPERATING. METAL_PRODUCTS companies in Capital Goods (APL Apollo, Jindal Saw, Welspun Corp, graphite electrodes) stay cyclical.

---

## 6. Ferro alloys (IMFA, Sandur Manganese, Maithan Alloys)

**Proposed tabs:** Unit economics · Power · Captive ore · Capacity and expansion · Export markets

| Metric | What it means | IMFA (Q1 FY27) | Sandur Manganese | Maithan Alloys |
|---|---|---|---|---|
| Production / sales (t) | Tonnes of alloy made and sold | Ferro chrome 80,690 made / 79,268 sold (FY26: 270,124 sold) | ferroalloy capacity 95,000–1,25,000 TPA (silico- and ferro-manganese) | latest NSE deck is from June 2022; to refresh |
| EBITDA per tonne (₹) | | ≈35,500 (281.27 cr ÷ 79,268 t, derived) | to capture | to capture |
| Captive ore | Own mines supplying the main raw material | Chrome ore 272,555 t raised in Q1 | Manganese ore 0.599 MTPA capacity; 15 mt manganese and 137 mt iron ore reserves, leases to 2033 | buys ore (no mines) |
| Captive power | Electricity is the biggest cost in making ferro alloys | 289 million units generated in Q1, plus 65 MWp hybrid renewable contract | 32 MW waste-heat power plus 42.9 MW hybrid renewable | power purchase agreements |

**Why it matters:** ferro alloys are made by melting ore in electric furnaces, so **power cost and captive ore** decide who makes money when alloy prices fall. A generic view shows neither. Maithan describes itself as lowest on the cost curve with zero debt; IMFA's record quarter came from higher volume after an acquisition plus firm prices.

## 7. Sponge iron (Lloyds Metals, Jai Balaji, Sarda Energy)

**Proposed tabs:** Unit economics · Raw-material security (iron ore and coal) · Logistics · Segment mix

- **Lloyds Metals:** iron ore mining, beneficiation, pellets and sponge iron (DRI) in one chain in Gadchiroli and Chandrapur. Its slurry pipeline saved about ₹329 cr in logistics (company estimate, Q1 FY27 deck). For an inland miner-processor, **transport cost per tonne** is a key line.
- **Jai Balaji:** sponge iron feeds its ductile-iron pipes and specialised ferro alloys. Q1 FY27: revenue +24%, adjusted EBITDA +46% YoY; pipe demand weak on slower government orders; DI pipe capacity 5.5 lakh TPA. The view needs a **segment mix** with utilisation per segment.
- **Sarda Energy:** sponge iron, ferro alloys, pellets and power, with power giving about 70% of EBITDA. NSE's basic industry for Sarda is likely sponge iron or ferro alloys, which is why it sits in Metals & Mining; Artha's archetype (iron ore mining) should change to match.

**Why it matters:** sponge iron is made with non-coking coal and iron ore, so margin depends on how much of each the company mines itself and how far it must move them.

## 8. Industrial minerals: manganese (MOIL, Sandur Manganese)

**Proposed tabs:** Unit economics · Market share and imports · Reserves and lease life · Payout (PSU)

| Metric | What it means | MOIL | Sandur Manganese |
|---|---|---|---|
| Share of India's manganese ore output | | 49% (FY25); about 18% of total supply including imports | 2nd largest manganese miner in India (company claim) |
| India import dependence | Imports vs domestic output | India imported 5.5 mt a year on average vs 3.1 mt domestic production (five-year averages, MOIL deck) | |
| Reserves and lease life | | to capture from annual report | 15 mt manganese, 137 mt iron ore; leases to 2033 |

**Why it matters:** India imports more manganese ore than it mines, so domestic prices track import parity. MOIL's realisation moves with global prices and freight even though it sells locally.

## 9. Metals and minerals trading (SG Mart, Adani Enterprises)

**Proposed tabs:** Unit economics · Working capital · Customer base · Segment mix (Adani Enterprises)

| Metric | What it means | SG Mart (Q2 FY27) |
|---|---|---|
| EBITDA margin | Traders earn thin margins on high turnover | 4.6% (up 297 bps YoY) |
| Net working capital days | Cash tied up in stock and credit; the key risk for a trader | 18 days (FY26: 20) |
| ROCE | Return on capital employed | 25.3% annualised (FY26: 15%) |
| Net cash | | ₹7.0 bn |
| Registered customers | | 2,550 (H1 FY27) |

**Adani Enterprises** is classified by NSE in this sector, but its EBITDA comes from airports, roads, new energy, mining services, coal trading (IRM), copper and metals. Its view needs a **segment mix** (H1 FY27 EBITDA ₹11,958 cr: incubating infrastructure vs established businesses) and a sum-of-the-parts valuation, not a trading-company template.

---

## Gaps and next steps
1. **Data still to capture:** NALCO cost and volumes, Hindustan Copper concentrate pricing terms, unit cost and by-products (not published), SAIL deliveries and net debt, JSW and Tata plant-efficiency metrics, reserves and mine life (annual reports), a current Maithan Alloys deck.
2. **New archetypes to consider:** Artha has no archetypes for ferro alloys, sponge iron, manganese ore or metals trading. They are lumped into METAL_PRODUCTS, STEEL_INTEGRATED or COAL_ORE_MINING today.
3. **Companies to add to Artha:** IMFA, Sandur Manganese, Jai Balaji, MOIL, Ashapura Minechem, SG Mart, Lloyds Enterprises.
4. **Licensed price data** is needed for the steel spread and commodity price deck (HRC, iron ore, coking coal, LME metals, silver).
5. **Classification to review:** Sarda Energy (power earns ~70% of EBITDA); the five steel companies not researched; NSE puts Coal India in Oil Gas, so coal mining research belongs with that sector.
6. **Build:** add the common Metals & Mining tabs plus each subsector's tabs to the research views for these 14 companies, in the same format as HDFC Bank's Loan mix and Asset quality.

## Sources
- Company filings on NSE: Tata Steel results presentation (30 Jul 2026); JSW Steel Q1 FY27 results presentation (17 Jul 2026); SAIL investor presentation (27 Oct 2026); Hindalco Q1 FY27 results (7 Aug 2026); NALCO investor meet presentation (14 Sep 2026); Vedanta Aluminium Q2 FY27 presentation (28 Oct 2026); NMDC investor presentation (30 May 2026); GMDC media release (21 Oct 2026); Sarda Energy Q1 FY27 presentation (3 Aug 2026); Hindustan Zinc Q2 FY27 presentation (19 Oct 2026); Hindustan Copper press release (20 Apr 2026); Vedanta Q2 FY27 results (28 Oct 2026); Gravita investor presentation (27 Oct 2026); Jain Resource Recycling Q1 FY27 presentation (3 Aug 2026); Hindustan Copper Annual Report 2025-26 (Board's report p.42, 47–48; MD&A p.62, 64); IMFA Q1 FY27 earnings release (4 Aug 2026); Sandur Manganese Q1 FY27 presentation (6 Aug 2026); Maithan Alloys presentation (16 Jun 2022); Jai Balaji Q1 FY27 presentation (14 Aug 2026); Lloyds Metals presentation (10 Aug 2026); MOIL presentation (17 Mar 2026); SG Mart Q2 FY27 presentation (27 Oct 2026); Adani Enterprises H1 FY27 presentation (28 Oct 2026).
- NSE classification: [NSE Indices Industry Classification Structure, March 2022](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE%20Indices_Industry%20Classification%20Structure-2022-03.pdf); NSE Nifty Total Market and Microcap 250 constituent lists.
- Steel safeguard duty: [Outlook Business](https://www.outlookbusiness.com/economy-and-policy/india-imposes-safeguard-duty-for-3-years-on-certain-steel-products), [World Trade Scanner (notification text)](https://worldtradescanner.com/02-Cus(SG)-30.12.2025.htm), [SteelOrbis](https://www.steelorbis.com/steel-news/latest-news/india-imposes-phased-three-year-safeguard-duty-on-steel-imports-from-china-vietnam-nepal-1427200.htm).
- Mining royalty and premiums: [CAG audit report, chapter 2](https://cag.gov.in/uploads/download_audit_report/2022/chapter-2-066e1a12e550ff7.99388218.pdf); NMDC Donimalai: [Deccan Herald](https://www.deccanherald.com/business/nmdc-gets-state-approval-to-resume-mining-at-donimalai-922622.html).
- EU CBAM: [Business Standard (GTRI)](https://www.business-standard.com/industry/news/cbam-may-force-steel-aluminium-firms-cut-prices-gtri-125123101012_1.html), [Policy Circle](https://www.policycircle.org/opinion/cbam-india-eu-carbon-border-tax/amp/).
- Battery Waste Management Rules: [IEA policy database](https://www.iea.org/policies/25166-battery-waste-management-rules-2022), [Mondaq](https://www.mondaq.com/india/waste-management/1547088/navigating-indias-battery-waste-regulation).
