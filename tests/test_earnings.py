import copy
import json
import os
import re
import sys
import tempfile
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))

from earnings import kst_of, validate  # noqa: E402


def company(**kw):
    c = {
        "name": "A", "city": "X", "address": "Y", "report": "4분기·연간",
        "status": "확정", "date_local": "2027-02-03", "time_local": "16:00",
        "tz": "America/New_York", "kst": "2027-02-04 06:00", "note": "",
        "last_year": "2026-02-04", "source_url": "https://a.com/x", "ir_url": "https://a.com/",
    }
    c.update(kw)
    return c


def doc(*cs):
    return {"title": "t", "checked": "2026-12-30", "companies": list(cs)}


class TestKst(unittest.TestCase):
    def test_new_york_winter(self):
        self.assertEqual(kst_of("2027-02-03", "16:00", "America/New_York"), "2027-02-04 06:00")

    def test_zurich_morning(self):
        self.assertEqual(kst_of("2027-02-24", "07:00", "Europe/Zurich"), "2027-02-24 15:00")

    def test_no_time(self):
        self.assertIsNone(kst_of("2027-02-24", None, "Europe/Zurich"))


class TestValidate(unittest.TestCase):
    def test_repo_file_ok(self):
        with open(os.path.join(HERE, "..", "data", "earnings.json"), encoding="utf-8") as f:
            self.assertEqual(validate(json.load(f)), [])

    def test_ok(self):
        self.assertEqual(validate(doc(company())), [])

    def test_kst_must_match(self):
        errs = validate(doc(company(kst="2027-02-04 05:00")))
        self.assertTrue(any("kst" in e for e in errs))

    def test_status_values(self):
        self.assertTrue(validate(doc(company(status="곧"))))

    def test_confirmed_needs_date(self):
        self.assertTrue(validate(doc(company(date_local=None, time_local=None, kst=None))))

    def test_unannounced_has_no_date(self):
        self.assertTrue(validate(doc(company(status="미발표"))))

    def test_urls_must_be_http(self):
        self.assertTrue(validate(doc(company(source_url="javascript:alert(1)"))))

    def test_bad_timezone(self):
        self.assertTrue(validate(doc(company(tz="Mars/Base"))))


class TestPdf(unittest.TestCase):
    def test_builds_one_page_pdf(self):
        try:
            import reportlab  # noqa: F401
        except ImportError:
            self.skipTest("reportlab 없음")
        from earnings import build_pdf, find_font
        font = find_font()
        if not font:
            self.skipTest("한글 글꼴 없음")
        with open(os.path.join(HERE, "..", "data", "earnings.json"), encoding="utf-8") as f:
            d = json.load(f)
        with tempfile.TemporaryDirectory() as t:
            out = os.path.join(t, "e.pdf")
            build_pdf(copy.deepcopy(d), out, font)
            with open(out, "rb") as f:
                data = f.read()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertEqual(len(re.findall(rb"/Type /Page[^s]", data)), 1)


if __name__ == "__main__":
    unittest.main()
