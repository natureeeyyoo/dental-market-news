import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from validate_segments import validate_segments  # noqa: E402

CODES = {"145720", "NVST"}


def period(p="2025", items=None, url="https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1"):
    return {"period": p, "items": items or [{"name": "국내", "revenue": 100.0}, {"name": "해외", "revenue": 50.5}],
            "source_url": url}


def doc(**company):
    c = {"code": "145720", "name": "덴티움", "unit": "억원", "region": [period()], "business": []}
    c.update(company)
    return {"updated_at": "2026-12-10T09:00:00+09:00", "companies": [c]}


class TestSegments(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_segments(doc(), CODES), [])
        self.assertEqual(validate_segments({"updated_at": None, "companies": []}, CODES), [])

    def test_period_labels(self):
        for p in ["2025", "2025 Q3", "2025 H1", "2025 1~3Q"]:
            self.assertEqual(validate_segments(doc(region=[period(p)]), CODES), [], p)
        self.assertEqual(len(validate_segments(doc(region=[period("25년")]), CODES)), 1)

    def test_quarter_periods_and_computed_flag(self):
        q4 = period("2025 Q4")
        q4["computed"] = True  # 연간 - 1~3Q 누적 같은 차감 계산값 표시
        self.assertEqual(validate_segments(doc(region=[period("2025 Q3"), q4]), CODES), [])
        q4["computed"] = "yes"
        self.assertEqual(len(validate_segments(doc(region=[q4]), CODES)), 1)

    def test_unknown_company_rejected(self):
        self.assertEqual(len(validate_segments(doc(code="999999"), CODES)), 1)

    def test_source_url_must_be_original(self):
        self.assertEqual(len(validate_segments(doc(region=[period(url="javascript:x")]), CODES)), 1)
        self.assertEqual(len(validate_segments(doc(region=[period(url="https://news.google.com/rss/articles/x")]), CODES)), 1)

    def test_items_need_name_and_number(self):
        bad = [{"name": "", "revenue": 1}, {"name": "해외", "revenue": "많음"}]
        self.assertEqual(len(validate_segments(doc(region=[period(items=bad)]), CODES)), 2)
        dup = [{"name": "국내", "revenue": 1}, {"name": "국내", "revenue": 2}]
        self.assertEqual(len(validate_segments(doc(region=[period(items=dup)]), CODES)), 1)
        # 내부거래 제거처럼 음수는 허용
        neg = [{"name": "임플란트", "revenue": 10}, {"name": "내부거래 제거", "revenue": -2}]
        self.assertEqual(validate_segments(doc(business=[period(items=neg)]), CODES), [])

    def test_duplicate_period_rejected(self):
        self.assertEqual(len(validate_segments(doc(region=[period(), period()]), CODES)), 1)

    def test_empty_note_ok_and_no_data_note(self):
        self.assertEqual(validate_segments(doc(region=[], business=[], notes={"business": "사업부별 구분 공시 없음"}), CODES), [])
        self.assertEqual(len(validate_segments(doc(notes={"기타": "x"}), CODES)), 1)

    def test_repo_file_valid(self):
        import json
        root = Path(__file__).resolve().parent.parent
        data = json.loads((root / "data/segments.json").read_text(encoding="utf-8"))
        codes = {c["code"] for c in json.loads((root / "config/financials.json").read_text(encoding="utf-8"))["companies"]}
        self.assertEqual(validate_segments(data, codes), [])


if __name__ == "__main__":
    unittest.main()
