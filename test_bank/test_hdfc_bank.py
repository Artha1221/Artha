"""HDFC Bank pilot checks. Run from repo root: python -m unittest discover -s test_bank -v

After an intended output change, re-lock with: python test_bank/test_hdfc_bank.py --lock
"""

import copy
import json
import math
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from bank_core import apply_scenario, forecast, npa_roll_forward_gap, value  # noqa: E402
from bank_fields import METRICS, errors, load  # noqa: E402
from build_hdfc_bank_view import DATA, TOPICS, run, sheets  # noqa: E402

M = run()
GOLDEN = HERE / "hdfc_bank_golden.json"
RAW = json.loads((HERE / "hdfc_bank.json").read_text(encoding="utf-8"))


def outputs():
    """Everything the workbook shows except the Gate sheet, whose test count changes as tests are added."""
    return json.loads(json.dumps({"model": M, "sheets": {name: lines for name, _, lines in sheets(M, (0, 0))
                                                         if name != "Gate"}}))
MATERIAL = ("nii", "other_income", "opex", "provisions", "pbt", "pat", "deposits", "ca", "sa", "borrowings",
            "net_advances", "total_assets", "equity", "gnpa_pct", "nnpa_pct", "car", "tier1")


class DataTest(unittest.TestCase):
    def test_periods(self):
        self.assertEqual([a["period"] for a in DATA["annual"]], ["FY22", "FY23", "FY24", "FY25", "FY26"])
        ends = [date.fromisoformat(q["end"]) for q in DATA["quarters"]]
        self.assertEqual(len(ends), 8)
        for prev, end in zip(ends, ends[1:]):
            self.assertIn((end - prev).days, range(89, 93))
        self.assertEqual(len(DATA["forecast"]["years"]), 3)

    def test_inputs_dated_and_sourced(self):
        for row in DATA["annual"] + DATA["quarters"] + [DATA["opening"]]:
            with self.subTest(period=row["period"]):
                self.assertTrue(row["sources"])
                for key in row["sources"]:
                    self.assertTrue(DATA["sources"][key]["url"] and date.fromisoformat(DATA["sources"][key]["date"]))
                for field in MATERIAL if row is not DATA["opening"] else ():
                    self.assertIsNotNone(row[field], field)
                    self.assertEqual(row["status"][field], "reported", field)


class FieldStructureTest(unittest.TestCase):
    def test_fixture_matches_schema(self):
        self.assertEqual(errors(RAW), [])
        for r in RAW["records"]:
            if r["status"] != "not_captured":
                self.assertRegex(r["source"]["page"], r"^(PDF p\.\d+|Balance sheet|Quarterly results)", r["metric"])

    def test_gaps_are_explicit(self):
        gaps = {(r["metric"], r["period"]) for r in RAW["records"] if r["status"] == "not_captured"}
        self.assertEqual({p for _, p in gaps}, {"Q3FY25", "Q4FY25", "Q1FY26"})
        for q in DATA["quarters"]:
            for m in ("slippages", "gnpa_open"):
                self.assertEqual(q[m] is None, (m, q["period"]) in gaps)

    def test_restatements_keep_original(self):
        restated = {(r["metric"], r["period"]): r for r in RAW["records"] if r.get("restatement")}
        self.assertEqual(len(restated), 13)  # EPS, DPS, BVPS FY22-FY25 for the bonus; Q3 FY26 opex reclass
        for p in ("FY22", "FY23", "FY24", "FY25"):
            r = restated[("eps", p)]
            self.assertAlmostEqual(r["value"], r["restatement"]["original_value"] / 2, delta=0.01)
        self.assertEqual(restated[("opex", "Q3FY26")]["value"] - restated[("opex", "Q3FY26")]["restatement"]["original_value"], 800)

    def test_schema_rejects_bad_records(self):
        good = RAW["records"][0]
        bad = [dict(good, metric="made_up"), dict(good, unit="percent"), dict(good, value=None),
               dict(good, status="guessed"), dict(good, source={"key": "AR26", "page": "", "table": "x"}),
               dict(good, override={"value": 1}), dict(good, scope="group")]
        for record in bad:
            with self.subTest(record=record):
                self.assertTrue(errors(dict(RAW, records=[record])))
        self.assertTrue(errors(dict(RAW, schema_version="0.9")))
        self.assertTrue(errors(dict(RAW, records=[good, good])))

    def test_override_flows_through_and_keeps_original(self):
        data = copy.deepcopy(RAW)
        record = next(r for r in data["records"] if r["metric"] == "pat" and r["period"] == "FY26")
        record["override"] = {"value": 70000.0, "reason": "test", "version": data["data_version"]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bank.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            loaded = load(path)
        self.assertEqual(loaded["annual"][-1]["pat"], 70000.0)
        self.assertEqual(record["value"], 74671.30)

    def test_every_metric_defined_once_with_unit(self):
        self.assertTrue(all(defn and unit for defn, unit in METRICS.values()))


class DataQualityTest(unittest.TestCase):
    def test_research_entries_complete(self):
        for e in DATA["research"]:
            with self.subTest(publisher=e["publisher"]):
                self.assertEqual(e["label"], "Third-Party View")
                self.assertTrue(e["url"].startswith("https://") and e["access"] and e["changed"] and e["registration"])
                self.assertLessEqual(set(e["summary"]), set(TOPICS))
                self.assertIn(sum(len(t.split()) for t in e["summary"].values()), range(100, 151))
                self.assertLess(date.fromisoformat(e["reviewed"]), date.fromisoformat(e["stale_after"]))
        analysts = [e for e in DATA["research"] if "Research Analyst" in e["registration"]]
        self.assertTrue(analysts)
        for e in analysts:
            self.assertRegex(e["registration"], r"INH\d{9}$")

    def test_npa_roll_forward(self):
        for a in DATA["annual"]:
            self.assertAlmostEqual(npa_roll_forward_gap(a), 0, places=1, msg=a["period"])
        for q in DATA["quarters"]:
            if q["slippages"] is not None:
                self.assertLess(abs(npa_roll_forward_gap(q)), 150, q["period"])  # deck figures are rounded to Rs 1 bn

    def test_reconciliation_has_no_unexplained_gap(self):
        bad = [r for r in M["recon"] if not r["ok"]]
        self.assertEqual(bad, [])
        self.assertGreater(len(M["recon"]), 100)


class RatioTest(unittest.TestCase):
    def test_fy26_ratios_by_hand(self):
        fy25, fy26 = DATA["annual"][-2:]
        r = M["annual_ratios"][-1]
        self.assertAlmostEqual(r["nim"], fy26["nii"] / ((fy25["total_assets"] + fy26["total_assets"]) / 2))
        self.assertAlmostEqual(r["casa_ratio"], 0.3415, delta=0.0001)  # bank reports 34.1%
        self.assertAlmostEqual(r["roe"], 0.1403, delta=0.0001)  # bank reports 14.29% on a daily-average basis
        self.assertAlmostEqual(r["cost_of_funds"], 0.052, delta=0.0005)  # Crisil: 5.2%

    def test_fy24_merger_shows_in_growth(self):
        self.assertGreater(M["annual_ratios"][2]["loan_growth"], 0.5)


class ValuationTest(unittest.TestCase):
    def test_ddm_equals_residual_income_in_every_case(self):
        self.assertEqual(list(M["cases"]), ["Base", "Bull", "Bear", "Rate stress", "Credit stress"])
        for name, case in M["cases"].items():
            with self.subTest(case=name):
                self.assertAlmostEqual(case["value"]["ddm"], case["value"]["residual_income"], places=6)

    def test_forecast_and_value_by_hand(self):
        base = M["cases"]["Base"]
        fy26, a, y1 = DATA["annual"][-1], base["assumptions"], base["rows"][0]
        assets1 = fy26["total_assets"] * (1 + a["loan_growth"][0])
        nii = a["nim"][0] * (fy26["total_assets"] + assets1) / 2
        self.assertAlmostEqual(y1["nii"], nii)
        self.assertAlmostEqual(y1["equity"], M["book0"] + y1["pat"] - y1["dividends"])
        s = base["value"]["steps"][0]
        self.assertAlmostEqual(s["residual_income"], y1["pat"] / M["shares"] - M["ke"] * M["book0"] / M["shares"])
        self.assertGreater(y1["pat"], 2 * (DATA["quarters"][-1]["pat"] + DATA["quarters"][-2]["pat"]) * 0.9)

    def test_scenarios_move_value_the_right_way(self):
        v = {name: case["today"] for name, case in M["cases"].items()}
        self.assertGreater(v["Bull"], v["Base"])
        for stress in ("Bear", "Rate stress", "Credit stress"):
            self.assertLess(v[stress], v["Base"], stress)
        credit = M["cases"]["Credit stress"]
        self.assertEqual(credit["assumptions"]["credit_cost"], [0.02, 0.0125, 0.0075])
        self.assertLess(credit["rows"][0]["pat"], M["cases"]["Base"]["rows"][0]["pat"])

    def test_implied_roe_reprices_to_market(self):
        base, vi = M["cases"]["Base"], DATA["valuation_inputs"]
        v = value(base["rows"], M["book0"], M["shares"], M["ke"], vi["terminal_growth"], M["implied_roe"])
        years = (date.fromisoformat(M["price_date"]) - date.fromisoformat(DATA["annual"][-1]["end"])).days / 365
        self.assertAlmostEqual(v["residual_income"] * (1 + M["ke"]) ** years, M["price"], places=6)

    def test_rejects_cost_of_equity_below_growth(self):
        rows = forecast({"net_advances": 100, "total_assets": 150, "equity": 15, "tier1": 0.15},
                        apply_scenario(DATA["forecast"]["base"], {}), DATA["forecast"]["years"])
        with self.assertRaises(ValueError):
            value(rows, 15, 1, 0.05, 0.06, 0.15)


class RegressionTest(unittest.TestCase):
    """Locks the outputs as of data version 2026-10-29.1; any change must be deliberate and re-locked."""

    def test_outputs_match_lock(self):
        golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
        self.assertEqual(golden["data_version"], RAW["data_version"])
        now = outputs()
        self.assertEqual(now["sheets"], golden["sheets"])
        self._same(now["model"], golden["model"], "model")

    def _same(self, a, b, path):
        if isinstance(a, dict):
            self.assertEqual(set(a), set(b), path)
            for k in a:
                self._same(a[k], b[k], f"{path}.{k}")
        elif isinstance(a, list):
            self.assertEqual(len(a), len(b), path)
            for i, (x, y) in enumerate(zip(a, b)):
                self._same(x, y, f"{path}[{i}]")
        elif isinstance(a, float) or isinstance(b, float):
            self.assertTrue(math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-9), f"{path}: {a} != {b}")
        else:
            self.assertEqual(a, b, path)


if __name__ == "__main__":
    if "--lock" in sys.argv:
        GOLDEN.write_text(json.dumps({"data_version": RAW["data_version"], **outputs()}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
        print(f"Locked outputs to {GOLDEN}")
    else:
        unittest.main()
