import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import json

from fetch_disclosures import add_details, describe, find_corp, merge, parse_hkex  # noqa: E402
from disclosure_detail import extract, parse_rows, won  # noqa: E402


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

    def test_parse_rows_html(self):
        doc = "<table><tr><td>1. 기준일</td><td>2026-12-31</td></tr><tr><td> </td></tr></table>"
        self.assertEqual(parse_rows(doc), [["1. 기준일", "2026-12-31"]])

    def test_extract_lawsuit_result(self):
        rows = [["1. 사건의 명칭", "회계장부등열람및등사 가처분", "사건번호", "2026카합10487"],
                ["2. 원고ㆍ신청인", "얼라인파트너스자산운용 주식회사 외 1명"],
                ["3. 판결ㆍ결정내용", "[주문] 1. 이 사건 신청을 모두 기각한다. 2. 소송비용은 각자 부담한다."],
                ["4. 판결ㆍ결정사유", "[이유] 길다"], ["5. 관할법원", "수원지방법원"]]
        self.assertEqual(extract("소송등의판결ㆍ결정", rows),
                         "결정: 1. 이 사건 신청을 모두 기각한다. 2. 소송비용은 각자 부담한다., "
                         "사건: 회계장부등열람및등사 가처분, 신청인: 얼라인파트너스자산운용 주식회사 외 1명, 수원지방법원")

    def test_extract_cancel_and_supply(self):
        rows = [["1. 소각할 주식의 종류와 수", "보통주식(주)", "635,000"], ["4. 소각예정금액(원)", "9,228,856,961"],
                ["6. 소각할 주식의 취득방법", "기취득 자기주식"], ["7. 소각 예정일", "2027-01-12"]]
        self.assertEqual(extract("주식소각결정", rows), "보통주 635,000주 소각, 금액 92.3억원, 예정일 2027-01-12, 기취득 자기주식")
        rows = [["1. 판매ㆍ공급계약 내용", "제품 공급 계약"], ["계약금액 총액(원)", "15,000,000,000"], ["매출액 대비(%)", "73.05"],
                ["3. 계약상대방", "주식회사 메가젠임플란트"], ["5. 계약기간", "시작일", "2026-11-30"], ["종료일", "2029-11-30"]]
        self.assertEqual(extract("단일판매ㆍ공급계약체결", rows),
                         "제품 공급 계약, 상대 주식회사 메가젠임플란트, 150억원(매출액 대비 73.05%), 2026-11-30~2029-11-30")

    def test_extract_prelim_and_correction(self):
        rows = [["구분(단위 : 백만원, %)", "당기실적"], ["(2026.3Q)", "(2026.2Q)"],
                ["매출액", "당해실적", "110,897", "121,363", "-8.6", "-", "100,113", "10.8", "-"],
                ["당기순이익", "당해실적", "-3,870", "22,190", "-", "적자전환", "13,662", "-", "적자전환"],
                ["영업이익", "당해실적", "15,566", "24,473", "-36.4", "-", "12,404", "-5.5", "-"]]
        self.assertEqual(extract("연결재무제표기준영업(잠정)실적(공정공시)", rows),
                         "2026.3Q 매출 1,109억원(전년 동기 대비 +10.8%), 영업이익 155.7억원(전년 동기 대비 -5.5%)")
        rows = [["3. 정정사유", "대출 만기연장"], ["- 명칭(성명, 법인명)", "심기봉"], ["지분율(%)", "27.64"], ["지분율(%)", "9.27"]]
        self.assertEqual(extract("[기재정정]최대주주변경을수반하는주식담보제공계약체결", rows),
                         "정정사유: 대출 만기연장, 담보 제공자 심기봉, 지분 27.64% → 담보 전부 실행 시 9.27%")

    def test_extract_guidance(self):
        rows = [["3. 정정사유", "매출 예측치 하향 조정"], ["4. 정정사항"], ["정정항목", "정정전", "정정후"],
                ["1. 연결 영업실적 전망 내용 - 매출액", "2,000", "1,708"], ["-"],
                ["구분(단위 : 억원)", "2026", "사업연도", "2027", "사업연도"],
                ["매출액", "1,708", "-"], ["영업이익", "-", "-"]]
        self.assertEqual(extract("[기재정정]연결재무제표기준영업실적등에대한전망(공정공시)", rows),
                         "정정사유: 매출 예측치 하향 조정, 전망 2026년 매출 1,708억원, 바뀐 값: 매출액 2,000억원 → 1,708억원")
        self.assertEqual(describe({"source": "DART", "title": "영업실적등에대한전망(공정공시)"}),
                         "회사가 내놓은 향후 매출·이익 전망치(가이던스) 공개")

    def test_extract_unknown_type_and_won(self):
        self.assertEqual(extract("분기보고서 (2026.09)", [["a", "b"]]), "")
        self.assertEqual(won("1,300,000,000"), "13억원")
        self.assertEqual(won("0"), "0원")

    def test_add_details_only_new_dart_with_rule(self):
        items = [{"id": "1", "source": "DART", "title": "주주명부폐쇄기간또는기준일설정", "url": "u1", "company": "디오"},
                 {"id": "2", "source": "DART", "title": "분기보고서 (2026.09)", "url": "u2", "company": "디오"},
                 {"id": "3", "source": "DART", "title": "기업설명회(IR)개최", "url": "u3", "company": "디오", "detail": "기존"},
                 {"id": "4", "source": "DART", "title": "주식소각결정", "url": "bad", "company": "디오"}]
        calls = []

        def fake(url):
            calls.append(url)
            if url == "bad":
                raise OSError("접속 실패")
            return [["1. 기준일", "2026-12-31"], ["3. 설정사유", "정기주주총회"]]
        add_details(items, fetch=fake, pause=0)
        self.assertEqual(calls, ["u1", "bad"])
        self.assertEqual(items[0]["detail"], "기준일 2026-12-31, 사유: 정기주주총회")
        self.assertEqual(items[2]["detail"], "기존")
        self.assertNotIn("detail", items[3])

    def test_merge_keeps_detail(self):
        prev = [{"id": "a", "date": "2026-12-01", "first_seen": "2026-12-01", "detail": "원문 요약"}]
        items = merge(prev, [("디오", "국내경쟁사", [{"id": "a", "date": "2026-12-01"}])], "2026-12-08T07:00+09:00", False)
        self.assertEqual(items[0]["detail"], "원문 요약")


if __name__ == "__main__":
    unittest.main()
