import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import json

from fetch_disclosures import describe, find_corp, merge, parse_hkex  # noqa: E402


class TestDisclosures(unittest.TestCase):
    def test_merge_keeps_first_seen_and_marks_new(self):
        prev = [{"id": "a", "date": "2026-12-01", "first_seen": "2026-12-01T07:00+09:00"}]
        fresh = [("디오", "국내경쟁사", [{"id": "a", "date": "2026-12-01"}, {"id": "b", "date": "2026-12-07"}])]
        items = merge(prev, fresh, "2026-12-08T07:00+09:00", bootstrap=False)
        by = {i["id"]: i for i in items}
        self.assertEqual(by["a"]["first_seen"], "2026-12-01T07:00+09:00")
        self.assertEqual(by["b"]["first_seen"], "2026-12-08T07:00+09:00")
        self.assertEqual(items[0]["id"], "b")

    def test_bootstrap_uses_filing_date(self):
        items = merge([], [("디오", "국내경쟁사", [{"id": "a", "date": "2026-10-01"}])], "2026-12-08T07:00+09:00", True)
        self.assertEqual(items[0]["first_seen"], "2026-10-01")

    def test_bootstrap_only_for_newly_added_company(self):
        fresh = [("디오", "국내경쟁사", [{"id": "a", "date": "2026-10-01"}]),
                 ("Angelalign", "해외경쟁사", [{"id": "h", "date": "2026-10-02"}])]
        by = {i["id"]: i for i in merge([], fresh, "2026-12-08T07:00+09:00", {"Angelalign"})}
        self.assertEqual(by["a"]["first_seen"], "2026-12-08T07:00+09:00")
        self.assertEqual(by["h"]["first_seen"], "2026-10-02")

    def test_parse_hkex(self):
        rows = [{"NEWS_ID": "1", "DATE_TIME": "03/12/2026 18:38", "TITLE": "Monthly Return<br/>",
                 "LONG_TEXT": "Monthly Returns", "FILE_LINK": "/listedco/a.pdf"},
                {"NEWS_ID": "2", "DATE_TIME": "01/08/2026 09:00", "TITLE": "Old", "LONG_TEXT": "", "FILE_LINK": "/b.pdf"}]
        out = parse_hkex(json.dumps({"result": json.dumps(rows)}), "2026-09-09")
        self.assertEqual(out, [{"id": "hkex-1", "date": "2026-12-03", "title": "[Monthly Returns] Monthly Return",
                                "url": "https://www1.hkexnews.hk/listedco/a.pdf", "source": "HKEX"}])
        self.assertEqual(parse_hkex('{"result":"null"}', "2026-01-01"), [])

    def test_find_corp_requires_single_exact_match(self):
        corps = [{"corp_code": "1", "name": "메디트", "stock": ""}, {"corp_code": "2", "name": "메디트랩", "stock": ""}]
        self.assertEqual(find_corp(corps, {"corp_name": "메디트"}), "1")
        with self.assertRaises(RuntimeError):
            find_corp(corps, {"corp_name": "없는회사"})

    def test_describe_dart_with_correction(self):
        self.assertEqual(describe({"source": "DART", "title": "주식소각결정"}), "주식을 없애 발행주식 수를 줄이기로 결정(주주가치 제고)")
        self.assertTrue(describe({"source": "DART", "title": "[기재정정]분기보고서 (2025.09)"}).endswith("(앞서 낸 공시의 내용 정정)"))
        self.assertEqual(describe({"source": "DART", "title": "알수없는공시"}), "")

    def test_describe_sec_8k_items_and_forms(self):
        self.assertEqual(describe({"source": "SEC", "title": "8-K 수시보고", "form": "8-K", "items": "2.02,9.01"}),
                         "수시보고: 실적 발표")
        self.assertEqual(describe({"source": "SEC", "title": "8-K 수시보고"}), "수시보고(주요 사건 발생 시 제출)")
        self.assertIn("5% 이상", describe({"source": "SEC", "title": "SCHEDULE 13G/A"}))

    def test_describe_hkex(self):
        self.assertEqual(describe({"source": "HKEX", "title": "[Announcements and Notices] POLL RESULTS OF THE AGM"}),
                         "주주총회 투표 결과")

    def test_merge_adds_summary(self):
        items = merge([], [("디오", "국내경쟁사", [{"id": "a", "date": "2026-12-01", "source": "DART",
                                                  "title": "기업설명회(IR)개최"}])], "2026-12-08T07:00+09:00", False)
        self.assertEqual(items[0]["summary"], "투자자 대상 기업설명회(IR) 개최 안내")


if __name__ == "__main__":
    unittest.main()
