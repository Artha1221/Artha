"""Website export checks. Run from repo root: $PY -m unittest discover -s ecc/data_export -v"""

import unittest

from export_research import IT, views

V = views()


class ExportTest(unittest.TestCase):
    def test_every_research_view_has_observations(self):
        for symbol, secs in V.items():
            self.assertIn("Observations", [s["name"] for s in secs], symbol)

    def test_it_pages_hold_only_their_own_company(self):
        for symbol, short in IT.items():
            for s in V[symbol]:
                for other in set(IT.values()) - {short}:
                    self.assertNotIn(other, s["title"], symbol)
                    self.assertNotIn(f"### {other}", s["markdown"], symbol)
                    self.assertNotIn(f"— {other}:**", s["markdown"], symbol)

    def test_observations_open_with_company_context(self):
        for symbol, name in {"HDFCBANK": "HDFC Bank", "BSOFT": "Birlasoft", "ZENSARTECH": "Zensar Technologies",
                             "ECLERX": "eClerx"}.items():
            text = next(s["markdown"] for s in V[symbol] if s["name"] == "Observations")
            self.assertIn(f"{name} ", text.split("| Point |", 1)[0], symbol)
            self.assertNotIn("Each point is explained in plain language", text, symbol)

    def test_no_internal_progress_notes_on_public_site(self):
        for symbol, secs in V.items():
            self.assertNotIn("Gate", [s["name"] for s in secs], symbol)
            for s in secs:
                self.assertNotRegex(s["title"] + s["markdown"], r"(?i)pilot|NOT COMPLETE", f"{symbol} {s['name']}")

    def test_metals_pages_carry_the_full_analysis(self):
        import csv
        from export_research import ROOT

        with (ROOT / "companies" / "registry.csv").open(encoding="utf-8") as f:
            metals = {r["ticker"].removesuffix(".NS") for r in csv.DictReader(f) if r["sector"] == "Metals & Mining"}
        self.assertEqual(len(metals), 20)
        self.assertTrue(metals <= V.keys())
        core = {"Summary", "Profile and quote", "Observations", "Peer screen", "Quarterly", "Annual", "Balance sheet", "Cash flow",
                "Ratios", "Forecast", "Valuation", "Scenarios", "Reconciliation", "Research", "Prospects and risks", "Policy and trade", "Sources"}
        for symbol in metals:
            names = [s["name"] for s in V[symbol]]
            self.assertTrue(core <= set(names), symbol)
            self.assertTrue(set(names) - core, f"{symbol} has no subsector analysis")
            self.assertEqual(names[-2:], ["Policy and trade", "Sources"], symbol)
            rec = next(s for s in V[symbol] if s["name"] == "Reconciliation")["markdown"]
            self.assertNotIn("| OPEN |", rec, symbol)
            research = next(s for s in V[symbol] if s["name"] == "Research")["markdown"]
            self.assertIn("### Credit rating actions filed with NSE", research, symbol)
            self.assertIn("| Document | Original source |", research, symbol)
            if "#### NSE filing" in research:
                self.assertIn("| Field | Detail |", research, symbol)
                self.assertIn("| Summary | Detail |", research, symbol)
                self.assertIn("| Original source | [Open filing]", research, symbol)
        self.assertIn("Mines and leases", [s["name"] for s in V["HINDCOPPER"]])
        self.assertIn("Stainless spread and mix", [s["name"] for s in V["JSL"]])
        self.assertIn("Segment mix", [s["name"] for s in V["ADANIENT"]])
        for symbol in ("NSLNISP", "VISL", "ADANIENT"):
            valuation = next(s for s in V[symbol] if s["name"] == "Valuation")["markdown"]
            self.assertNotIn("Value per share (base case)", valuation, symbol)
        profile = next(s for s in V["NSLNISP"] if s["name"] == "Profile and quote")["markdown"]
        self.assertIn("Figures are standalone", profile)
        for symbol in ("VAML", "VISL"):
            annual = next(s for s in V[symbol] if s["name"] == "Annual")["markdown"]
            self.assertIn("2Q available sums only 2 reported quarters", annual, symbol)

    def test_bank_pages_carry_the_full_analysis(self):
        """Every bank page has the HDFC Bank view's sections plus the bank-wide ones, and no reconciliation left OPEN."""
        from export_research import BANKS
        banks = [p.stem for p in BANKS.glob("[A-Z]*.md")]
        self.assertEqual(len(banks), 25)
        for symbol in banks + ["HDFCBANK"]:
            names = [s["name"] for s in V[symbol]]
            for name in ("Summary", "Profile and quote", "Observations", "Peer screen", "Deposits and funding", "Asset quality", "Capital",
                         "Quarterly", "Annual", "Ratios", "Forecast", "Valuation", "Scenarios", "Reconciliation", "Research",
                         "Prospects and risks", "Regulation and policy", "Sources"):
                self.assertIn(name, names, symbol)
            rec = next(s for s in V[symbol] if s["name"] == "Reconciliation")["markdown"]
            self.assertNotIn("| OPEN |", rec, symbol)

    def test_bank_research_tabs_follow_the_hdfc_format(self):
        """Every bank's Research tab holds at least two third-party views, each with its source card, summary and thesis."""
        from export_research import BANKS
        for symbol in [p.stem for p in BANKS.glob("[A-Z]*.md")] + ["HDFCBANK"]:
            md = next(s for s in V[symbol] if s["name"] == "Research")["markdown"]
            self.assertGreaterEqual(md.count("### Third-Party View: "), 2, symbol)
            for row in ("| Original source | [Open original](http", "| Summary | Detail |", "| Thesis |", "| Stale after |"):
                self.assertEqual(md.count(row), md.count("### Third-Party View: "), f"{symbol} {row}")
            self.assertNotIn("Credit rating actions filed with NSE", md, symbol)

    def test_bank_deck_links_are_real_nse_filings(self):
        """Each bank's source deck is a filing in that bank's own NSE announcement feed, not a typed-in URL."""
        import json
        from export_research import BANKS, HERE
        for p in (BANKS / "data").glob("*.json"):
            url = json.loads(p.read_text(encoding="utf-8"))["deck"]["url"]
            if p.stem == "HDFCBANK":  # HDFC's NSE filing (17 Oct 2026) is a cover letter pointing to the deck on its own site
                self.assertTrue(url.startswith("https://www.hdfc.bank.in/"), url)
                continue
            filed = {x["pdf"] for x in json.loads((HERE.parent / "web" / "data" / "news" / p.name).read_text(encoding="utf-8"))}
            self.assertIn(url, filed, p.stem)

    def test_no_blank_explanations(self):
        """Every row of a 'What it means' or 'Read it as' column carries text, in every tab of every research view."""
        blanks = []
        for symbol, secs in V.items():
            for sec in secs:
                lines = sec["markdown"].split("\n")
                for i, line in enumerate(lines):
                    if not (line.startswith("|") and i + 1 < len(lines) and set(lines[i + 1].replace("|", "").strip()) <= set("-: ")
                            and lines[i + 1].startswith("|")):
                        continue
                    head = [c.strip().lower() for c in line.strip("|").split("|")]
                    cols = [k for k, h in enumerate(head) if h in ("what it means", "read it as")]
                    for row in lines[i + 2:]:
                        if not row.startswith("|"):
                            break
                        cells = [c.strip() for c in row.strip("|").split("|")]
                        blanks += [f"{symbol} / {sec['name']} / {cells[0]}" for k in cols if k < len(cells) and not cells[k]]
        self.assertEqual(blanks, [])

    def test_rupees_written_one_way(self):
        import re
        for symbol, secs in V.items():
            for s in secs:
                self.assertIsNone(re.search(r"\bRs\.? ?\d", re.sub(r"\]\([^)]*\)", "", s["markdown"])), f"{symbol} {s['name']}")

    def test_ratio_tables_explain_each_ratio(self):
        ratios = next(s for s in V["HDFCBANK"] if s["name"] == "Ratios")["markdown"]
        self.assertIn("| Ratio | What it means |", ratios)
        self.assertIn("| CASA ratio | Share of deposits in current and savings accounts.", ratios)

    def test_hdfc_keeps_every_workbook_sheet(self):
        names = [s["name"] for s in V["HDFCBANK"]]
        for sheet in ("Summary", "Loan mix", "Asset quality", "Valuation", "Scenarios", "Reconciliation", "Sources"):
            self.assertIn(sheet, names)


if __name__ == "__main__":
    unittest.main()
