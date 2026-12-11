import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from validate import make_id  # noqa: E402
from validate_world import validate_world  # noqa: E402

CFG = json.loads((ROOT / "config/countries.json").read_text(encoding="utf-8"))


def item(url="https://www.reuters.com/a", country="미국", group="A", topic="무역·관세"):
    return {"id": make_id(url), "date": "2026-12-10", "collected_at": "2026-12-11T07:05:00+09:00",
            "country": country, "group": group, "topic": topic, "title": "제목", "source": "Reuters",
            "url": url, "summary": "요약"}


def doc(*items):
    return {"last_updated": "2026-12-11T07:05:00+09:00", "last_run": "2026-12-11T07:05:00+09:00", "items": list(items)}


class TestWorld(unittest.TestCase):
    def test_valid_passes(self):
        self.assertEqual(validate_world(doc(item()), None, CFG), [])

    def test_empty_passes(self):
        self.assertEqual(validate_world({"last_updated": None, "last_run": None, "items": []}, None, CFG), [])

    def test_unknown_country(self):
        self.assertTrue(validate_world(doc(item(country="영국")), None, CFG))

    def test_group_mismatch(self):
        self.assertTrue(validate_world(doc(item(country="일본", group="A")), None, CFG))

    def test_unknown_topic(self):
        self.assertTrue(validate_world(doc(item(topic="스포츠")), None, CFG))

    def test_google_news_url(self):
        self.assertTrue(validate_world(doc(item(url="https://news.google.com/rss/articles/x")), None, CFG))

    def test_missing_field_and_bad_id(self):
        a = item(); del a["summary"]
        self.assertTrue(validate_world(doc(a), None, CFG))
        b = item(); b["id"] = "000000000000"
        self.assertTrue(validate_world(doc(b), None, CFG))

    def test_duplicate_url_variants(self):
        self.assertTrue(validate_world(doc(item("https://www.reuters.com/a"), item("http://reuters.com/a/")), None, CFG))

    def test_max_five_new_per_run(self):
        items = [item(f"https://x.com/{i}") for i in range(6)]
        self.assertTrue(validate_world(doc(*items), doc(), CFG))
        self.assertEqual(validate_world(doc(*items[:5]), doc(), CFG), [])

    def test_general_news_capped(self):
        items = [item(f"https://x.com/{i}", topic="주요 일반 뉴스") for i in range(2)]
        self.assertTrue(validate_world(doc(*items), doc(), CFG))

    def test_existing_items_immutable(self):
        old = doc(item())
        changed = copy.deepcopy(old); changed["items"][0]["title"] = "바뀐 제목"
        self.assertTrue(validate_world(changed, old, CFG))
        self.assertTrue(validate_world(doc(), old, CFG))
        self.assertEqual(validate_world(doc(item(), item("https://x.com/new")), old, CFG), [])

    def test_implication_optional_and_short(self):
        a = item(); a["implication"] = "미국 판매 제품 관세 부담이 커질 수 있다."
        self.assertEqual(validate_world(doc(a), None, CFG), [])
        a["implication"] = "가" * 201
        self.assertTrue(validate_world(doc(a), None, CFG))
        a["implication"] = 3
        self.assertTrue(validate_world(doc(a), None, CFG))

    def test_implication_can_be_added_once_to_existing(self):
        old = doc(item())
        added = copy.deepcopy(old); added["items"][0]["implication"] = "시사점"
        self.assertEqual(validate_world(added, old, CFG), [])
        changed = copy.deepcopy(added); changed["items"][0]["implication"] = "바뀐 시사점"
        self.assertTrue(validate_world(changed, added, CFG))
        both = copy.deepcopy(added); both["items"][0]["title"] = "바뀐 제목"
        self.assertTrue(validate_world(both, old, CFG))


if __name__ == "__main__":
    unittest.main()
