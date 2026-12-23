import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from send_alerts import build_message, new_alerts  # noqa: E402


def a(i, date="2026-12-20", **kw):
    d = {"id": i, "title": f"제목{i}", "date": date, "source": "매체", "url": f"https://x.com/{i}",
         "summary": "요약", "categories": [{"category": "해외경쟁사", "subcategory": "Straumann"}]}
    d.update(kw)
    return d


class TestAlerts(unittest.TestCase):
    def test_only_new_flagged_articles_newest_first(self):
        old = {"articles": [a("old", alert=True)]}
        new = {"articles": [a("old", alert=True), a("n1", "2026-12-19", alert=True), a("n2"),
                            a("n3", "2026-12-21", alert=True)]}
        self.assertEqual([x["id"] for x in new_alerts(new, old)], ["n3", "n1"])

    def test_no_base_means_everything_new(self):
        self.assertEqual(len(new_alerts({"articles": [a("n1", alert=True)]}, None)), 1)

    def test_message_lists_title_url_and_count(self):
        m = build_message([a("n1", alert=True)], "from@x.com", "to@y.com", "2026-12-23")
        self.assertIn("1건", m["Subject"])
        body = m.get_content()
        self.assertIn("제목n1", body)
        self.assertIn("https://x.com/n1", body)
        self.assertIn("해외경쟁사 > Straumann", body)


if __name__ == "__main__":
    unittest.main()
