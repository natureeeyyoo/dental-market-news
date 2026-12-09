import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from fetch_market import build, clean_history, thin_history, parse_naver, parse_yahoo, summarize  # noqa: E402

TODAY = dt.date(2026, 12, 7)
NAVER_TEXT = """
 [['날짜', '시가', '고가', '저가', '종가', '거래량', '외국인소진율'],
["20261203", 9740, 9770, 9080, 9520, 39060, 13.35],
["20261204", 9590, 9620, 8750, 9080, 51802, 13.14]
]"""


class TestParse(unittest.TestCase):
    def test_parse_naver_reads_close_column(self):
        self.assertEqual(parse_naver(NAVER_TEXT), [["2026-12-03", 9520.0], ["2026-12-04", 9080.0]])

    def test_parse_yahoo_uses_exchange_offset_and_skips_null(self):
        obj = {"chart": {"result": [{"meta": {"gmtoffset": 3600},
               "timestamp": [1796371200, 1796457600, 1796544000],
               "indicators": {"quote": [{"close": [93.5, None, 94.25]}]}}]}}
        rows = parse_yahoo(obj)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][1], 93.5)

    def test_thin_history_keeps_last_day_of_old_weeks(self):
        rows = [["2024-01-08", 1], ["2024-01-10", 2], ["2024-01-12", 3], ["2024-01-15", 4], ["2026-12-01", 5], ["2026-12-02", 6]]
        self.assertEqual(thin_history(rows, TODAY), [["2024-01-12", 3], ["2024-01-15", 4], ["2026-12-01", 5], ["2026-12-02", 6]])

    def test_clean_history_drops_today_and_bad_values(self):
        rows = [["2026-12-04", 10], ["2026-12-03", 9], ["2026-12-07", 11], ["2026-12-02", 0]]
        self.assertEqual(clean_history(rows, TODAY), [["2026-12-03", 9], ["2026-12-04", 10]])

    def test_summarize_change_pct(self):
        s = summarize([["2026-12-03", 100.0], ["2026-12-04", 95.0]])
        self.assertEqual(s, {"close": 95.0, "close_date": "2026-12-04", "change_pct": -5.0})


class TestBuild(unittest.TestCase):
    CONFIG = {"companies": [
        {"name": "A", "group": "국내", "exchange": "코스닥", "source": "naver", "code": "000001", "currency": "KRW"},
        {"name": "B", "group": "해외", "exchange": "Nasdaq", "source": "yahoo", "code": "BBB", "currency": "USD"}]}

    def test_failed_company_keeps_previous_data(self):
        def ok(_c, _t): return [["2026-12-03", 10.0], ["2026-12-04", 11.0]]
        def boom(_c, _t): raise OSError("차단")
        prev = {"companies": [{"code": "BBB", "close": 5, "close_date": "2026-12-01",
                               "change_pct": 1.0, "history": [["2026-12-01", 5]]}]}
        data, failures = build(self.CONFIG, prev, TODAY, {"naver": ok, "yahoo": boom})
        a, b = data["companies"]
        self.assertEqual(a["close"], 11.0)
        self.assertEqual(a["source_url"], "https://finance.naver.com/item/main.naver?code=000001")
        self.assertEqual(b["close_date"], "2026-12-01")
        self.assertEqual(len(failures), 1)


if __name__ == "__main__":
    unittest.main()
