import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from process_issue import (  # noqa: E402
    add_topics_to_form, apply_hide, apply_note, apply_research, handle, parse_hide, parse_note, parse_research,
    parse_sections,
)

RESEARCH_BODY = """### 조사일

2026-12-01

### 회사

- [X] 덴티움
- [ ] 디오

### 회사 직접 입력

Osstem China, 덴티움

### 주제

- [X] 실적·재무
- [ ] 제품·기술

### 새 주제

中 시장 ,  가격 전략

### 메모

첫 줄
둘째 줄

### 첨부 파일

[비교.xlsx](https://github.com/user-attachments/files/1/비교.xlsx)

### 링크

https://drive.google.com/x
javascript:alert(1)

### 삭제

- [ ] 체크하면 아카이브에서 삭제"""


def issue(body=RESEARCH_BODY, number=7, title="Straumann 실적 비교", label="조사추가", login="owner", state="open"):
    return {"number": number, "title": title, "body": body, "state": state,
            "html_url": f"https://github.com/o/r/issues/{number}", "created_at": "2026-12-09T00:30:00Z",
            "user": {"login": login}, "labels": [{"name": label}]}


class TestParse(unittest.TestCase):
    def test_parse_research_full(self):
        it = parse_research(issue())
        self.assertEqual(it["id"], 7)
        self.assertEqual(it["title"], "Straumann 실적 비교")
        self.assertEqual(it["date"], "2026-12-01")
        self.assertEqual(it["companies"], ["덴티움", "Osstem China"])
        self.assertEqual(it["topics"], ["실적·재무", "中 시장", "가격 전략"])
        self.assertEqual(it["memo"], "첫 줄\n둘째 줄")
        self.assertEqual(it["files"], [{"name": "비교.xlsx", "url": "https://github.com/user-attachments/files/1/비교.xlsx"}])
        self.assertEqual(it["links"], ["https://drive.google.com/x"])
        self.assertIs(it["deleted"], False)
        self.assertEqual(it["issue_url"], "https://github.com/o/r/issues/7")

    def test_no_response_is_empty_and_date_defaults_to_created_kst(self):
        body = "### 조사일\n\n_No response_\n\n### 회사\n\n- [ ] 디오\n\n### 메모\n\n_No response_\n\n### 삭제\n\n- [X] 체크하면 아카이브에서 삭제"
        it = parse_research(issue(body=body))
        self.assertEqual(parse_sections(body)["메모"], "")
        self.assertEqual(it["date"], "2026-12-09")
        self.assertEqual(it["companies"], [])
        self.assertEqual(it["files"], [])
        self.assertIs(it["deleted"], True)

    def test_plain_body_without_form_sections(self):
        body = ('<img width="1282" alt="image" src="https://github.com/user-attachments/assets/9691-abc" />\n'
                '매출 구조 정리\n![표](https://github.com/user-attachments/assets/77-x)')
        it = parse_research(issue(body=body, title="코웰메디 기업개요"))
        self.assertEqual(it["files"], [{"name": "image", "url": "https://github.com/user-attachments/assets/9691-abc"},
                                       {"name": "표", "url": "https://github.com/user-attachments/assets/77-x"}])
        self.assertEqual(it["memo"], "매출 구조 정리")
        self.assertIs(it["deleted"], False)

    def test_parse_note(self):
        body = "### 기사 ID\n\nabc123def456\n\n### 기사 제목\n\n제목\n\n### 메모\n\n중요\n\n### 삭제\n\n- [X] 체크하면 메모 삭제"
        self.assertEqual(parse_note(issue(body=body, label="기사메모")),
                         {"article_id": "abc123def456", "text": "중요", "deleted": True,
                          "date": "2026-12-09", "issue": 7, "issue_url": "https://github.com/o/r/issues/7"})


class TestApply(unittest.TestCase):
    def test_edit_replaces_same_issue_and_delete_restore(self):
        doc = {"updated_at": None, "topics": [], "items": []}
        a = parse_research(issue())
        doc = apply_research(doc, a, removed=False)
        b = dict(a, title="새 제목")
        doc = apply_research(doc, b, removed=False)
        self.assertEqual([i["title"] for i in doc["items"]], ["새 제목"])
        doc = apply_research(doc, b, removed=True)
        self.assertEqual(doc["items"], [])
        doc = apply_research(doc, b, removed=False)
        self.assertEqual(len(doc["items"]), 1)
        self.assertNotIn("deleted", doc["items"][0])

    def test_note_apply_and_delete(self):
        doc = {"updated_at": None, "notes": {}}
        n = parse_note(issue(body="### 기사 ID\n\nabc\n\n### 메모\n\n가\n\n### 삭제\n\n- [ ] x", label="기사메모"))
        doc = apply_note(doc, n, removed=False)
        doc = apply_note(doc, dict(n, text="나"), removed=False)
        self.assertEqual([x["text"] for x in doc["notes"]["abc"]], ["나"])
        doc = apply_note(doc, n, removed=True)
        self.assertEqual(doc["notes"], {})

    def test_add_topics_dedup(self):
        yml = "body:\n  - type: checkboxes\n    id: topics\n    attributes:\n      label: 주제\n      options:\n        - label: 실적·재무\n  - type: textarea\n    id: new_topics\n"
        out = add_topics_to_form(yml, [" 실적·재무 ", "中 시장"])
        self.assertIn('        - label: 실적·재무\n        - label: "中 시장"\n  - type: textarea', out)
        self.assertEqual(out.count("실적·재무"), 1)


class TestFormSafety(unittest.TestCase):
    def test_special_topic_keeps_form_valid_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML 없음")
        yml = Path(__file__).resolve().parent.parent.joinpath(".github/ISSUE_TEMPLATE/add-research.yml").read_text(encoding="utf-8")
        weird = ["[신규] 제품", "- 리스크", "가격: 할인", "'인용'", "*강조*", "#태그"]
        out = add_topics_to_form(yml, weird)
        labels = [o["label"] for b in yaml.safe_load(out)["body"] if b.get("id") == "topics" for o in b["attributes"]["options"]]
        self.assertEqual(labels[-len(weird):], weird)
        self.assertEqual(add_topics_to_form(out, weird), out)  # 두 번째는 이미 있으니 그대로


class TestHandle(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "data").mkdir()
        (self.root / ".github" / "ISSUE_TEMPLATE").mkdir(parents=True)
        (self.root / "data" / "research.json").write_text(json.dumps({"updated_at": None, "topics": ["실적·재무"], "items": []}), encoding="utf-8")
        (self.root / "data" / "notes.json").write_text(json.dumps({"updated_at": None, "notes": {}}), encoding="utf-8")
        (self.root / ".github" / "ISSUE_TEMPLATE" / "add-research.yml").write_text(
            "body:\n  - type: checkboxes\n    id: topics\n    attributes:\n      label: 주제\n      options:\n        - label: 실적·재무\n  - type: textarea\n", encoding="utf-8")

    def research(self):
        return json.loads((self.root / "data" / "research.json").read_text(encoding="utf-8"))

    def test_owner_research_added_with_new_topics(self):
        msg = handle({"action": "opened", "issue": issue()}, "owner", self.root)
        self.assertIn("반영", msg)
        d = self.research()
        self.assertEqual(len(d["items"]), 1)
        self.assertEqual(d["topics"], ["실적·재무", "中 시장", "가격 전략"])
        self.assertIn('- label: "中 시장"', (self.root / ".github/ISSUE_TEMPLATE/add-research.yml").read_text(encoding="utf-8"))

    def test_closed_removes(self):
        handle({"action": "opened", "issue": issue()}, "owner", self.root)
        handle({"action": "closed", "issue": issue(state="closed")}, "owner", self.root)
        self.assertEqual(self.research()["items"], [])

    def test_non_owner_and_other_label_ignored(self):
        self.assertEqual(handle({"action": "opened", "issue": issue(login="stranger")}, "owner", self.root), "")
        self.assertEqual(handle({"action": "opened", "issue": issue(label="기사추가")}, "owner", self.root), "")
        self.assertEqual(self.research()["items"], [])


HIDE_BODY = """### 기사 ID

1192d90ddf1f

### 기사 제목

디오 연체채권 기사

### 숨기는 이유

중복 보도

### 숨김 해제

- [ ] 체크하면 다시 보이게 함"""


class TestHide(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "data").mkdir()

    def hidden(self):
        return json.loads((self.root / "data" / "hidden.json").read_text(encoding="utf-8"))["hidden"]

    def test_parse_hide(self):
        h = parse_hide(issue(HIDE_BODY, number=9, label="기사숨김"))
        self.assertEqual((h["article_id"], h["title"], h["reason"], h["unhide"]),
                         ("1192d90ddf1f", "디오 연체채권 기사", "중복 보도", False))

    def test_hide_then_unhide_by_checkbox(self):
        msg = handle({"action": "opened", "issue": issue(HIDE_BODY, number=9, label="기사숨김")}, "owner", self.root)
        self.assertIn("숨겼", msg)
        h = self.hidden()["1192d90ddf1f"]
        self.assertEqual((h["issue"], h["reason"], h["issue_url"]), (9, "중복 보도", "https://github.com/o/r/issues/9"))
        body = HIDE_BODY.replace("- [ ]", "- [X]")
        msg = handle({"action": "edited", "issue": issue(body, number=9, label="기사숨김")}, "owner", self.root)
        self.assertIn("다시", msg)
        self.assertEqual(self.hidden(), {})

    def test_closing_issue_keeps_hidden(self):
        handle({"action": "opened", "issue": issue(HIDE_BODY, number=9, label="기사숨김")}, "owner", self.root)
        handle({"action": "closed", "issue": issue(HIDE_BODY, number=9, label="기사숨김", state="closed")}, "owner", self.root)
        self.assertIn("1192d90ddf1f", self.hidden())

    def test_non_owner_and_bad_id_ignored(self):
        self.assertEqual(handle({"action": "opened", "issue": issue(HIDE_BODY, label="기사숨김", login="stranger")}, "owner", self.root), "")
        bad = HIDE_BODY.replace("1192d90ddf1f", "x; rm -rf /")
        self.assertTrue(handle({"action": "opened", "issue": issue(bad, label="기사숨김")}, "owner", self.root).startswith("반영하지"))

    def test_apply_hide_other_issue_same_article_replaced(self):
        doc = apply_hide({"hidden": {}}, {"article_id": "a" * 12, "title": "t", "reason": "", "unhide": False,
                                          "date": "2026-12-14", "issue": 1, "issue_url": "u1"})
        doc = apply_hide(doc, {"article_id": "a" * 12, "title": "t", "reason": "r", "unhide": False,
                               "date": "2026-12-14", "issue": 2, "issue_url": "u2"})
        self.assertEqual(doc["hidden"]["a" * 12]["issue"], 2)


if __name__ == "__main__":
    unittest.main()
