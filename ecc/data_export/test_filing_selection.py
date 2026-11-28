import unittest
from datetime import date
from unittest.mock import patch

import nse


class FilingSelectionTests(unittest.TestCase):
    def setUp(self):
        self.end = date(2026, 3, 31)
        self.original = {"consolidated": "Consolidated", "qe_Date": "31-Mar-2026",
                         "xbrl": "original.xml", "broadcast_Date": "19-May-2026 21:18:16"}
        self.revised = {**self.original, "xbrl": "revised.xml", "broadcast_Date": None,
                        "revised_Date": "13-JUL-2026 15:21:22"}

    def select(self, rows):
        legacy = [{"consolidated": "Consolidated", "toDate": "31-Mar-2026", "xbrl": "legacy.xml"},
                  {"consolidated": "Consolidated", "toDate": "31-Dec-2024", "xbrl": "prior.xml"}]
        with patch.object(nse, "api", side_effect=[legacy, [], {"data": rows}]):
            return nse.filings("TEST", True)

    def test_latest_revision_wins_in_either_order(self):
        standalone = {**self.revised, "consolidated": "Standalone", "xbrl": "standalone.xml"}
        for rows in ([self.original, self.revised], [self.revised, self.original]):
            result = self.select([*rows, standalone])
            self.assertEqual(result, {date(2024, 12, 31): "prior.xml", self.end: "revised.xml"})

    def test_competing_undated_or_tied_attachments_need_review(self):
        for rival in ({**self.original, "xbrl": "other.xml"},
                      {**self.original, "xbrl": "other.xml", "broadcast_Date": None}):
            with self.subTest(rival=rival), self.assertRaisesRegex(ValueError, "competing integrated filings"):
                self.select([self.original, rival])

    def test_duplicate_url_and_single_undated_submission(self):
        undated = {**self.original, "broadcast_Date": None}
        self.assertEqual(self.select([undated, undated])[self.end], "original.xml")

    def test_creation_timestamp_fallback_for_revision(self):
        row = {**self.revised, "creation_Date": self.revised["revised_Date"], "revised_Date": None}
        self.assertEqual(self.select([row, self.original])[self.end], "revised.xml")
