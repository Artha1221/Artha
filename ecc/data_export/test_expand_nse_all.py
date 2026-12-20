import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from ecc.data_export import expand_nse_all as exp


MASTER = """\ufeffSYMBOL, NAME OF COMPANY, SERIES, DATE OF LISTING
OLD,New name,EQ,01-Jan-2000
BECO,Trade only,BE,
SMCO,Small company,SM,
FIRST,First Limited,EQ,
 " m&m ", " Motors, Ltd. ", " EQ ",
M&M,Duplicate,EQ,
LAST,Last Limited,EQ,
BAD/NAME,Bad symbol,EQ,
DUMMY1,Placeholder,EQ,
EMPTY, ,EQ,
,No symbol,EQ,
"""


class ExpandNseTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.root / "data"
        self.data.mkdir()
        self.registry = self.data / "registry.json"
        self.old = ["OLD", "Original", "Healthcare", "HOSPITALS", True]
        self.registry.write_text(json.dumps([self.old]), encoding="utf-8")
        self.csv = self.root / "companies" / "registry.csv"
        self.csv.parent.mkdir()
        self.csv.write_bytes(
            b"ticker,name,sector,subtype,valuation_type_override,notes\n"
            b'OLD.NS,"Original",Healthcare,HOSPITALS,DCF,"reviewed, keep"\n'
        )
        self.enterContext(patch.multiple(exp.ntm, DATA=self.data, ROOT=self.root))
        self.enterContext(patch.object(exp, "urlopen", return_value=io.BytesIO(MASTER.encode())))
        self.rebuild = self.enterContext(patch.object(exp.subprocess, "run"))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def test_equity_master(self):
        equities = exp.parse_equities(MASTER)
        self.assertEqual(list(equities), ["OLD", "FIRST", "M&M", "LAST"])
        self.assertEqual(equities["M&M"], ("Motors, Ltd.", "Unclassified"))

    @patch.object(exp, "backfill")
    def test_batch_preserves_both_registries(self, backfill):
        original = self.csv.read_bytes()
        exp.main(["--offset", "1", "--limit", "1", "--skip-prices"])
        old, new = json.loads(self.registry.read_bytes())
        self.assertEqual(old, self.old)
        self.assertEqual(new, ["M&M", "Motors, Ltd.", "Unclassified", "CONGLOMERATE", False])
        self.assertTrue(self.csv.read_bytes().startswith(original))
        with self.csv.open(encoding="utf-8", newline="") as stream:
            _, added = csv.DictReader(stream)
        self.assertEqual(added["ticker"], "M&M.NS")
        self.assertEqual(added["name"], new[1])
        backfill.assert_not_called()
        self.rebuild.assert_called_once_with(["node", self.root / "build_screener_index.mjs"], check=True)

    @patch.object(exp, "backfill")
    def test_dry_run_writes_nothing(self, backfill):
        def files():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

        before = files()
        exp.main(["--dry-run", "--max-new", "2"])
        self.assertEqual(files(), before)
        self.assertIn("existing=1 candidates=3 selected=2", self.output.getvalue())
        self.assertIn("added=0", self.output.getvalue())
        backfill.assert_not_called()
        self.rebuild.assert_not_called()

    @patch.object(exp.ntm, "_fetch_fund_one", return_value=("FIRST", {"fundamentals": {"pe": 10}}))
    @patch.object(exp.ntm, "fetch_yahoo_bars_2y")
    def test_only_priced_symbols_are_added_by_default(self, yahoo, funds):
        bars = [[1, 10, 11, 9, 10, 100], [2, 10, 12, 9, 11, 120]]
        yahoo.side_effect = lambda symbol, timeout: bars if symbol == "FIRST" else []
        exp.main(["--max-new", "2", "--workers", "1"])
        self.assertEqual([r[0] for r in json.loads(self.registry.read_bytes())], ["OLD", "FIRST"])
        self.assertEqual(json.loads((self.data / "prices/FIRST.json").read_bytes()), bars)
        funds.assert_called_once_with("FIRST")
        self.assertIn("added=1 prices_ok=1 prices_failed=1", self.output.getvalue())
