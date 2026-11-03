"""Analysis sections for the Pharma & Healthcare research views, built from NSE filings and the NSE daily price file.

Run from repo root: python3 ecc/data_export/healthcare_view.py
Writes ecc/content/healthcare/generated/{SYMBOL}.md with the same sections as the metals pages (metals_view.run), worded for
drug makers, contract manufacturers, hospitals and diagnostics. export_research.py merges them with the hand-written research.
"""

from metals_view import HERE, md, run

GROUPS = {
    "Branded and generic formulations": {
        "SUNPHARMA": "Sun Pharmaceutical Industries Ltd", "DRREDDY": "Dr. Reddy's Laboratories Ltd", "CIPLA": "Cipla Ltd",
        "ZYDUSLIFE": "Zydus Lifesciences Ltd", "LUPIN": "Lupin Ltd", "TORNTPHARM": "Torrent Pharmaceuticals Ltd",
        "MANKIND": "Mankind Pharma Ltd", "AUROPHARMA": "Aurobindo Pharma Ltd", "ALKEM": "Alkem Laboratories Ltd",
        "GLENMARK": "Glenmark Pharmaceuticals Ltd", "IPCALAB": "Ipca Laboratories Ltd", "AJANTPHARM": "Ajanta Pharma Ltd",
        "NATCOPHARM": "NATCO Pharma Ltd", "EMCURE": "Emcure Pharmaceuticals Ltd", "GLAXO": "GlaxoSmithKline Pharmaceuticals Ltd",
        "CAPLIPOINT": "Caplin Point Laboratories Ltd", "WOCKPHARMA": "Wockhardt Ltd", "RUBICON": "Rubicon Research Ltd"},
    "Bulk drugs (API)": {"DIVISLAB": "Divi's Laboratories Ltd", "LAURUSLABS": "Laurus Labs Ltd", "GRANULES": "Granules India Ltd",
                         "PPLPHARMA": "Piramal Pharma Ltd"},
    "Contract research and manufacturing": {
        "SYNGENE": "Syngene International Ltd", "GLAND": "Gland Pharma Ltd", "SAILIFE": "Sai Life Sciences Ltd",
        "ANTHEM": "Anthem Biosciences Ltd", "COHANCE": "Cohance Lifesciences Ltd", "CONCORDBIO": "Concord Biotech Ltd",
        "NEULANDLAB": "Neuland Laboratories Ltd", "ONESOURCE": "Onesource Specialty Pharma Ltd", "ACUTAAS": "Acutaas Chemicals Ltd"},
    "Biosimilars and drug discovery": {"BIOCON": "Biocon Ltd", "SPARC": "Sun Pharma Advanced Research Company Ltd"},
    "Hospitals": {"APOLLOHOSP": "Apollo Hospitals Enterprise Ltd", "MAXHEALTH": "Max Healthcare Institute Ltd",
                  "FORTIS": "Fortis Healthcare Ltd", "MEDANTA": "Global Health Ltd (Medanta)", "NH": "Narayana Hrudayalaya Ltd",
                  "ASTERDM": "Aster DM Healthcare Ltd", "KIMS": "Krishna Institute of Medical Sciences Ltd",
                  "RAINBOW": "Rainbow Children's Medicare Ltd"},
    "Diagnostics": {"LALPATHLAB": "Dr. Lal PathLabs Ltd", "METROPOLIS": "Metropolis Healthcare Ltd", "VIJAYA": "Vijaya Diagnostic Centre Ltd"},
    "Medical devices": {"POLYMED": "Poly Medicure Ltd"},
}
# Not covered: ABBOTINDIA returns no announcements or XBRL results from NSE; SUVENPHAR stopped trading in May 2025 and merged into COHANCE.

# SPARC's value is its pipeline: a cash-flow model of a loss-making research company would only discount its losses.
SPARC = ["## Forecast", "SPARC earns little product revenue; its value rests on trial results and licensing deals for its pipeline. "
         "A cash-flow forecast from its filings would only project today's research losses, so none is shown.",
         "## Valuation", "Value a drug-discovery company asset by asset: each molecule's market size, its chance of approval at its trial phase, "
         "the share of sales SPARC keeps under any licence, and the cash it has to fund the trials. A group cash-flow model would be misleading.",
         "## Scenarios", md([["Driver", "Bear case", "Bull case"],
                             ["Clinical trials", "A lead molecule fails or is delayed", "Positive trial results move a molecule to the next phase"],
                             ["Licensing", "No new partner", "A partner pays upfront and milestone fees"],
                             ["Funding", "Losses need fresh equity, diluting shareholders", "Licence income funds the pipeline"]])]

HEALTHCARE = {"out": HERE.parent / "content" / "healthcare" / "generated", "groups": GROUPS, "anchor": "SUNPHARMA", "normal": "normal-year",
              "ratio_note": "The gap between the two shows whether today's profit sits above or below the company's own recent normal. "
                            "New launches, US price erosion, new hospitals ramping up and a changing business mix all move it.",
              "ev_note": "",
              "upside_reason": "margins to keep rising, from new launches, specialty products or maturing hospitals, "
                               "or is paying for growth the model only partly captures",
              "scenario_note": "For drug makers the margin moves mostly with new launches and US price erosion; for hospitals and "
                               "diagnostics, with occupancy and how fast new capacity fills.",
              "no_model": {"SPARC", "COHANCE", "ASTERDM", "ONESOURCE"},
              "standalone": {"SPARC"},  # SPARC's consolidated filings start only in FY24
              "custom": {
                  "SPARC": SPARC,
                  "COHANCE": ["## Forecast", "The Suven combination changed the business perimeter and restated comparatives. "
                              "A forecast needs the combined businesses' revenue mix, capacity utilisation and integration costs; "
                              "the older group's average margin is not a comparable normal year.",
                              "## Valuation", "No numeric group DCF is shown until a comparable combined operating history is available.",
                              "## Scenarios", "Recovery depends on customer deliveries, utilisation and integration. Delays or further exceptional costs would weaken cash generation."],
                  "ASTERDM": ["## Forecast", "The Quality Care merger took effect on 1 July 2026, after the June quarter. "
                              "The older Aster history also spans the separation of the Gulf business. A combined forecast needs comparable hospital-level activity and merger financing.",
                              "## Valuation", "No numeric group DCF is shown: averaging margins across these different business perimeters would give a misleading baseline.",
                              "## Scenarios", "Higher occupancy and integration benefits would improve returns; slower bed ramp-up and integration costs would reduce them. "
                              "Compare combined pro-forma figures with combined figures, rather than mixing them with the former group's reported history."],
                  "ONESOURCE": ["## Forecast", "The newly combined and demerged platform has a limited comparable group history. "
                                "Forecast biologics, drug-device combinations and soft-gel operations from their own capacity and customer milestones.",
                                "## Valuation", "No numeric group DCF is shown until comparable margins and capital requirements support it.",
                                "## Scenarios", "Customer product approvals and capacity utilisation can lift cash generation; delayed launches and expansion spending can defer it."]},
              "figures": {}, "explained": {}}


if __name__ == "__main__":
    run(HEALTHCARE)
