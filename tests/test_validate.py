import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from validate import make_id, normalize_url, validate  # noqa: E402

CATS = {
    "해외경쟁사": ["Straumann", "기타"],
    "국내경쟁사": ["덴티움", "기타"],
    "덴탈사업": ["중국 VBP", "정책", "학회·전시회", "기타"],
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

    def test_run_status_fields(self):
        new = copy.deepcopy(self.old)
        new["last_run"] = "2026-11-28T07:52:00+09:00"
        new["source_status"] = {"덴탈아리랑": {"failing_since": "2026-11-28", "fails": 2, "url": "https://x.com"}}
        self.assertEqual(validate(new, self.old, CATS), [])
        new["source_status"] = {"덴탈아리랑": {"fails": 0}}
        self.assertEqual(len(validate(new, self.old, CATS)), 1)
        new["source_status"] = {"덴탈아리랑": {"failing_since": "2026-12-09", "fails": 2, "url": "https://x.com",
                                          "known_blocked": True, "checked": "2026-12-09"}}
        self.assertEqual(validate(new, self.old, CATS), [])
        new["source_status"]["덴탈아리랑"]["checked"] = "지난주"
        self.assertEqual(len(validate(new, self.old, CATS)), 1)
        new["source_status"]["덴탈아리랑"] = {"failing_since": "2026-12-09", "fails": 2, "known_blocked": "yes", "checked": "2026-12-09"}
        self.assertEqual(len(validate(new, self.old, CATS)), 1)
        new["source_status"] = {}
        new["last_run"] = "어제"
        self.assertEqual(len(validate(new, self.old, CATS)), 1)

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

    def test_fill_unread_summary_allowed(self):
        old = doc(art("https://a.com/1", summary="원문 확인 필요"))
        filled = art("https://a.com/1", summary="채운 요약")
        self.assertEqual(validate(doc(filled), old, CATS), [])
        # 요약 말고 다른 칸까지 바꾸면 여전히 거부
        other = art("https://a.com/1", summary="채운 요약", title="바뀐 제목")
        self.assertNotEqual(validate(doc(other), old, CATS), [])

    def test_deleted_existing_rejected(self):
        self.assertNotEqual(validate(doc(art("https://a.com/2")), self.old, CATS), [])

    def test_more_than_one_ai_general_per_run(self):
        ai = ("AI·기타", "AI 업계 전반")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=ai), art("https://a.com/3", sub=ai))
        self.assertNotEqual(validate(new, self.old, CATS), [])

    def test_policy_primary_capped_one_per_run(self):
        pol = ("덴탈사업", "정책")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=pol), art("https://a.com/3", sub=pol))
        errs = validate(new, self.old, CATS)
        self.assertEqual(len(errs), 1)
        self.assertIn("정책", errs[0])
        # 대표 분류가 경쟁사이고 정책이 둘째 분류인 기사는 상한에 세지 않는다
        b = art("https://a.com/3")
        b["categories"].append({"category": "덴탈사업", "subcategory": "정책"})
        self.assertEqual(validate(doc(art("https://a.com/1"), art("https://a.com/2", sub=pol), b), self.old, CATS), [])
        # 직접 추가(manual)는 제외
        m = art("https://a.com/3", sub=pol, manual=True)
        self.assertEqual(validate(doc(art("https://a.com/1"), art("https://a.com/2", sub=pol), m), self.old, CATS), [])

    def test_event_articles_capped_one_per_run(self):
        # 학회·전시회 분류가 어느 자리에 있든(경쟁사 대표 + 학회·전시회 둘째 포함) 1회 1건
        ev = {"category": "덴탈사업", "subcategory": "학회·전시회"}
        a, b = art("https://a.com/2"), art("https://a.com/3")
        a["categories"].append(ev); b["categories"].append(ev)
        errs = validate(doc(art("https://a.com/1"), a, b), self.old, CATS)
        self.assertEqual(len(errs), 1)
        self.assertIn("학회·전시회", errs[0])
        self.assertEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_more_than_one_macro_per_run(self):
        m = ("AI·기타", "주요 거시 뉴스")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=m), art("https://a.com/3", sub=m))
        errs = validate(new, self.old, CATS)
        self.assertTrue(any("주요 거시 뉴스" in e for e in errs))

    def test_one_ai_and_one_macro_ok(self):
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=("AI·기타", "AI 업계 전반")),
                  art("https://a.com/3", sub=("AI·기타", "주요 거시 뉴스")))
        self.assertEqual(validate(new, self.old, CATS), [])


class TestReviewFixes(unittest.TestCase):
    def setUp(self):
        self.old = doc(art("https://a.com/1"), last="2026-11-27T07:50:00+09:00")

    def test_javascript_url_rejected(self):
        a = art("javascript:alert(1)")
        errs = validate(doc(art("https://a.com/1"), a), self.old, CATS)
        self.assertTrue(any("url" in e for e in errs))

    def test_data_url_rejected(self):
        a = art("data:text/html,<script>x</script>")
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_google_news_redirect_url_rejected(self):
        a = art("https://news.google.com/rss/articles/CBMiV0FVX3lx?oc=5")
        errs = validate(doc(art("https://a.com/1"), a), self.old, CATS)
        self.assertTrue(any("원문 주소" in e for e in errs))

    def test_bad_collected_at_rejected(self):
        a = art("https://a.com/2", collected_at="어제 아침")
        errs = validate(doc(art("https://a.com/1"), a), self.old, CATS)
        self.assertTrue(any("collected_at" in e for e in errs))

    def test_collected_at_without_offset_rejected(self):
        a = art("https://a.com/2", collected_at="2026-11-28T07:50:00")
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_impossible_date_rejected(self):
        a = art("https://a.com/2", date="2026-13-45")
        self.assertNotEqual(validate(doc(art("https://a.com/1"), a), self.old, CATS), [])

    def test_bad_last_updated_rejected(self):
        new = doc(art("https://a.com/1"), last="soon")
        errs = validate(new, self.old, CATS)
        self.assertTrue(any("last_updated" in e for e in errs))

    def test_null_last_updated_ok(self):
        self.assertEqual(validate(doc(last=None), None, CATS), [])

    def test_caps_not_applied_without_base(self):
        ai = ("AI·기타", "AI 업계 전반")
        new = doc(art("https://a.com/2", sub=ai), art("https://a.com/3", sub=ai))
        self.assertEqual(validate(new, None, CATS), [])


class TestDedupKey(unittest.TestCase):
    def test_dedup_key_ignores_scheme_www_and_query_order(self):
        from validate import dedup_key
        self.assertEqual(dedup_key("http://www.a.com/n/article.html?b=2&no=5"),
                         dedup_key("https://a.com/n/article.html?no=5&b=2"))

    def test_dedup_key_keeps_different_articles_apart(self):
        from validate import dedup_key
        self.assertNotEqual(dedup_key("https://a.com/n?no=5"), dedup_key("https://a.com/n?no=6"))

    def test_same_article_written_differently_rejected(self):
        old = doc(art("https://www.a.com/n?no=5"), last="2026-11-27T07:50:00+09:00")
        new = doc(art("https://www.a.com/n?no=5"), art("http://a.com/n?no=5"))
        errs = validate(new, old, CATS)
        self.assertTrue(any("같은 기사" in e for e in errs))


class TestManual(unittest.TestCase):
    def setUp(self):
        self.old = doc(art("https://a.com/1"), last="2026-11-27T07:50:00+09:00")

    def test_manual_article_not_counted_in_cap(self):
        ai = ("AI·기타", "AI 업계 전반")
        new = doc(art("https://a.com/1"), art("https://a.com/2", sub=ai),
                  art("https://a.com/3", sub=ai, manual=True))
        self.assertEqual(validate(new, self.old, CATS), [])

    def test_manual_must_be_boolean(self):
        new = doc(art("https://a.com/1"), art("https://a.com/2", manual="yes"))
        errs = validate(new, self.old, CATS)
        self.assertTrue(any("manual" in e for e in errs))


class TestCli(unittest.TestCase):
    ROOT = os.path.join(os.path.dirname(__file__), "..")

    def run_cli(self, *args):
        import subprocess
        return subprocess.run([sys.executable, "scripts/validate.py", *args], cwd=self.ROOT,
                              capture_output=True, text=True, encoding="utf-8")

    def test_id_option_prints_id_for_quoted_url(self):
        url = "https://a.com/x?q=it's"
        r = self.run_cli("--id", url)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), make_id(url))

    def test_id_option_flags_existing_article_in_other_url_form(self):
        r = self.run_cli("--id", "http://dailydental.co.kr/news/article.html?no=139875")
        self.assertEqual(r.returncode, 0)
        self.assertIn("DUPLICATE", r.stdout)

    def test_id_option_new_article_not_flagged(self):
        r = self.run_cli("--id", "https://example.com/never-seen-before")
        self.assertNotIn("DUPLICATE", r.stdout)

    def test_recent_option_lists_titles(self):
        r = self.run_cli("--recent", "100000")
        self.assertEqual(r.returncode, 0)



class TestAlertField(unittest.TestCase):
    def test_alert_true_allowed_other_values_rejected(self):
        ok = {"last_updated": None, "articles": [art("https://a.com/1", alert=True)]}
        self.assertEqual(validate(ok, None, CATS), [])
        bad = {"last_updated": None, "articles": [art("https://a.com/2", alert="yes")]}
        self.assertTrue(any("alert" in e for e in validate(bad, None, CATS)))

class TestRelatedField(unittest.TestCase):
    def setUp(self):
        self.old = art("https://a.com/old", date="2026-09-22")

    def test_related_to_existing_article_ok(self):
        new = art("https://a.com/new", related=[{"id": self.old["id"], "note": "같은 공장 투자의 후속 소식"}])
        self.assertEqual(validate(doc(self.old, new), None, CATS), [])

    def test_unknown_or_self_id_rejected(self):
        bad = art("https://a.com/new", related=[{"id": "ffffffffffff", "note": "x"}])
        self.assertTrue(any("related" in e for e in validate(doc(self.old, bad), None, CATS)))
        url = "https://a.com/self"
        me = art(url, related=[{"id": make_id(url), "note": "x"}])
        self.assertTrue(any("related" in e for e in validate(doc(self.old, me), None, CATS)))

    def test_shape_rejected(self):
        for rel in ([], "abc", [{"id": self.old["id"]}], [{"id": self.old["id"], "note": ""}],
                    [{"id": self.old["id"], "note": "가" * 121}],
                    [{"id": self.old["id"], "note": "x"}] * 4):
            bad = art("https://a.com/new", related=rel)
            self.assertTrue(any("related" in e for e in validate(doc(self.old, bad), None, CATS)), rel)


if __name__ == "__main__":
    unittest.main()
