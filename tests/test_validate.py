import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from validate import make_id, normalize_url, validate  # noqa: E402

CATS = {
    "해외경쟁사": ["Straumann", "기타"],
    "국내경쟁사": ["덴티움", "기타"],
    "덴탈사업": ["중국 VBP", "기타"],
    "당사": ["당사 직접 언급", "MBK", "거시경제"],
    "AI·기타": ["AI 업계 전반", "덴탈·의료 AI", "주요 거시 뉴스"],
}


def art(url, sub=("국내경쟁사", "덴티움"), **kw):
    a = {
        "id": make_id(url),
        "title": "제목",
        "date": "2026-11-27",
        "source": "치의신보",
        "url": url,
        "summary": "요약입니다.",
        "categories": [{"category": sub[0], "subcategory": sub[1]}],
        "collected_at": "2026-11-28T07:50:00+09:00",
    }
    a.update(kw)
    return a


def doc(*arts, last="2026-11-28T07:52:00+09:00"):
    return {"last_updated": last, "articles": list(arts)}


class TestUrl(unittest.TestCase):
    def test_normalize_url_strips_tracking(self):
        self.assertEqual(
            normalize_url("HTTPS://News.Example.com/a/?utm_source=x&id=3#top"),
            "https://news.example.com/a?id=3",
        )

    def test_make_id_same_for_equivalent_urls(self):
        self.assertEqual(make_id("https://a.com/x/"), make_id("https://a.com/x?utm_medium=y"))
        self.assertEqual(len(make_id("https://a.com/x")), 12)


class TestValidate(unittest.TestCase):
    def setUp(self):
        self.old = doc(art("https://a.com/1"), last="2026-11-27T07:50:00+09:00")

    def test_valid_new_article_ok(self):
        new = doc(art("https://a.com/1"), art("https://a.com/2"))
        self.assertEqual(validate(new, self.old, CATS), [])

    def test_zero_new_ok(self):
        new = copy.deepcopy(self.old)
        new["last_updated"] = "2026-11-28T07:52:00+09:00"
        self.assertEqual(validate(new, self.old, CATS), [])

    def test_missing_field_rejected(self):
        a = art("https://a.com/2")
        del a["summary"]
        errs = validate(doc(art("https://a.com/1"), a), self.old, CATS)
        self.assertTrue(any("summary" in e for e in errs))

    def test_bad_category_rejected(self):
        a = art("https://a.com/2", sub=("경쟁사", "덴티움"))
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_bad_subcategory_rejected(self):
        a = art("https://a.com/2", sub=("국내경쟁사", "삼성"))
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_bad_date_format_rejected(self):
        a = art("https://a.com/2", date="2026/11/27")
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_duplicate_id_rejected(self):
        new = doc(art("https://a.com/1"), art("https://a.com/2"), art("https://a.com/2/"))
        self.assertNotEqual(validate(new, self.old, CATS), [])

    def test_id_mismatch_rejected(self):
        a = art("https://a.com/2", id="000000000000")
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_modified_existing_rejected(self):
        changed = art("https://a.com/1", summary="바뀐 요약")
        errs = validate(doc(changed), self.old, CATS)
        self.assertTrue(any(make_id("https://a.com/1") in e for e in errs))

    def test_deleted_existing_rejected(self):
        self.assertNotEqual(validate(doc(art("https://a.com/2")), self.old, CATS), [])

    def test_more_than_one_ai_general_per_run(self):
        ai = ("AI·기타", "AI 업계 전반")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=ai), art("https://a.com/3", sub=ai))
        self.assertNotEqual(validate(new, self.old, CATS), [])

    def test_more_than_one_macro_per_run(self):
        m = ("AI·기타", "주요 거시 뉴스")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=m), art("https://a.com/3", sub=m))
        errs = validate(new, self.old, CATS)
        self.assertTrue(any("주요 거시 뉴스" in e for e in errs))

    def test_one_ai_and_one_macro_ok(self):
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=("AI·기타", "AI 업계 전반")),
                  art("https://a.com/3", sub=("AI·기타", "주요 거시 뉴스")))
        self.assertEqual(validate(new, self.old, CATS), [])


if __name__ == "__main__":
    unittest.main()
