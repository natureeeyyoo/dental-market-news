import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fetch_sec_segments import pick_filings, pick_reports, table_text  # noqa: E402

SUMMARY = """<?xml version="1.0"?><FilingSummary><MyReports>
<Report instance="x"><HtmlFileName>R2.htm</HtmlFileName><ShortName>Consolidated Balance Sheets</ShortName><MenuCategory>Statements</MenuCategory></Report>
<Report instance="x"><HtmlFileName>R40.htm</HtmlFileName><ShortName>Segment Information (Tables)</ShortName><MenuCategory>Tables</MenuCategory></Report>
<Report instance="x"><HtmlFileName>R71.htm</HtmlFileName><ShortName>Segment Information - Sales by Segment (Details)</ShortName><MenuCategory>Details</MenuCategory></Report>
<Report instance="x"><HtmlFileName>R72.htm</HtmlFileName><ShortName>Revenue - Disaggregation of Revenue by Geographic Area (Details)</ShortName><MenuCategory>Details</MenuCategory></Report>
<Report instance="x"><HtmlFileName>R80.htm</HtmlFileName><ShortName>Income Taxes (Details)</ShortName><MenuCategory>Details</MenuCategory></Report>
</MyReports></FilingSummary>"""

R_PAGE = """<html><body><table class="report">
<tr><th>Segment Information - Sales by Segment (USD $) $ in Millions</th><th>3 Months Ended Sep. 30, 2026</th></tr>
<tr><td class="pl">Net sales</td><td class="nump">$ 1,234</td></tr>
<tr><td class="pl">Specialty Products &amp; Technologies</td><td class="nump">700</td></tr>
<script>bad()</script></table></body></html>"""


class TestSecSegments(unittest.TestCase):
    def test_pick_reports_only_segment_and_geographic_details(self):
        self.assertEqual([r["file"] for r in pick_reports(SUMMARY)], ["R71.htm", "R72.htm"])

    def test_table_text_keeps_rows_as_cells(self):
        t = table_text(R_PAGE)
        self.assertIn("Net sales | $ 1,234", t)
        self.assertIn("Specialty Products & Technologies | 700", t)
        self.assertNotIn("bad()", t)

    def test_pick_filings_recent_10k_10q(self):
        recent = {"form": ["10-Q", "8-K", "10-K", "10-Q", "10-K"],
                  "accessionNumber": ["a1", "a2", "a3", "a4", "a5"],
                  "reportDate": ["2026-09-30", "2026-10-01", "2025-12-31", "2024-03-31", "2022-12-31"]}
        got = pick_filings(recent, since="2023-01-01")
        self.assertEqual([(f["form"], f["accn"]) for f in got], [("10-Q", "a1"), ("10-K", "a3"), ("10-Q", "a4")])


if __name__ == "__main__":
    unittest.main()
