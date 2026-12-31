"""경쟁사 새 공시 확인: 최근 90일 공시 목록을 data/disclosures.json 에 저장한다.

- 국내: DART 공시검색 API (DART_API_KEY). 상장사는 종목코드, 비상장사는 정확한 회사명으로 찾는다.
- 미국: SEC submissions API (SEC_USER_AGENT).
- 홍콩: 홍콩거래소 공시 사이트(HKEXnews) 제목 검색. 회사 사이트 위젯 대신 거래소 원본 목록을 쓴다.
- 처음 본 공시에는 first_seen(처음 확인한 시각)을 기록해, 화면에서 최근 3일 안에 새로 뜬 것을 NEW로 보여준다.
표준 라이브러리만 쓴다. 한 회사가 실패하면 그 회사의 직전 목록을 유지한다.
"""
import datetime as dt
import time
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

import disclosure_detail

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONFIG = os.path.join(ROOT, "config", "disclosures.json")
OUT = os.path.join(ROOT, "data", "disclosures.json")
KST = dt.timezone(dt.timedelta(hours=9))
DAYS = 90
SEC_FORMS_KO = {"8-K": "수시보고", "10-Q": "분기보고서", "10-K": "연간보고서", "4": "임원·주요주주 지분 변동",
                "3": "임원·주요주주 최초 지분 보고", "144": "주식 매도 예정 신고", "DEF 14A": "주총 위임장 설명서",
                "S-8": "임직원 주식보상 등록", "SC 13G": "대량보유 보고", "SC 13G/A": "대량보유 보고(정정)",
                "11-K": "임직원 저축제도 연간보고", "8-K/A": "수시보고(정정)"}

# 공시 종류별 한 줄 설명(제목·양식만 보고 붙임, 원문 숫자는 쓰지 않음). 앞에서부터 처음 맞는 것을 쓴다.
DART_KINDS = [
    (r"최대주주변경을수반하는주식담보제공", "최대주주가 주식을 담보로 맡김 — 담보가 처분되면 최대주주가 바뀔 수 있음"),
    (r"주식담보제공", "주요주주가 보유 주식을 담보로 맡김"),
    (r"최대주주등소유주식변동", "최대주주·특수관계인의 보유 주식 수 변동"),
    (r"최대주주변경", "최대주주가 바뀜"),
    (r"대량보유상황보고", "5% 이상 주주의 지분 보유·변동 보고"),
    (r"임원ㆍ?주요주주특정증권등소유상황", "임원·10% 이상 주주의 주식 보유 변동 보고"),
    (r"자기주식취득결과", "자기주식 매입을 마치고 결과 보고"),
    (r"자기주식취득.*결정|자기주식취득신탁계약체결", "회사가 자기 주식을 사들이기로 결정"),
    (r"자기주식처분", "회사가 가진 자기주식을 팔거나 나눠주기로 결정"),
    (r"주식소각", "주식을 없애 발행주식 수를 줄이기로 결정(주주가치 제고)"),
    (r"전환사채.*만기전사채취득", "발행한 전환사채를 만기 전에 회사가 되사들임"),
    (r"전환사채권발행결정", "전환사채(주식으로 바꿀 수 있는 채권) 발행 결정"),
    (r"전환가액의조정", "전환사채를 주식으로 바꿀 때의 가격 조정"),
    (r"유상증자", "새 주식을 팔아 자금을 모으는 유상증자 결정"),
    (r"무상증자", "주주에게 새 주식을 무상으로 나눠주는 결정"),
    (r"현금ㆍ?현물배당|배당결정", "배당 지급 결정"),
    (r"영업실적등에대한전망", "회사가 내놓은 향후 매출·이익 전망치(가이던스) 공개"),
    (r"영업\(잠정\)실적|잠정실적", "외부감사 전 잠정 매출·영업이익 발표"),
    (r"매출액또는손익구조.*변경", "매출·손익이 전년보다 크게(30% 이상 등) 바뀐 내용 보고"),
    (r"결산실적공시예고", "연간 실적 발표 예정일 안내"),
    (r"기업설명회", "투자자 대상 기업설명회(IR) 개최 안내"),
    (r"주주명부폐쇄|기준일설정", "배당·주주총회 권리를 받을 주주를 정하는 기준일 설정"),
    (r"주주총회소집", "주주총회 소집 결정(일시·안건)"),
    (r"주주총회결과", "주주총회 안건 통과 결과"),
    (r"소송등의판결", "진행 중인 소송의 판결·결정 결과"),
    (r"경영권분쟁소송", "경영권 분쟁 관련 소송 제기·신청"),
    (r"소송등의제기", "회사 관련 소송 제기·신청"),
    (r"불성실공시법인미지정", "불성실공시법인 지정 심사 결과: 지정 안 됨"),
    (r"불성실공시법인지정", "공시 의무 위반으로 불성실공시법인 지정"),
    (r"채무보증", "다른 회사(주로 자회사) 빚에 보증을 서기로 결정"),
    (r"단일판매ㆍ?공급계약", "매출액 대비 일정 규모 이상의 판매·공급 계약 체결"),
    (r"타법인주식및출자증권취득", "다른 회사 지분 취득 결정"),
    (r"타법인주식및출자증권처분", "보유한 다른 회사 지분 처분 결정"),
    (r"신규시설투자", "새 공장·설비 투자 결정"),
    (r"대표이사변경", "대표이사 변경"),
    (r"합병", "회사 합병 관련 결정"),
    (r"분할", "회사 분할 관련 결정"),
    (r"감사보고서제출", "외부감사인의 감사보고서 제출"),
    (r"사업보고서", "연간 재무제표·사업 현황 정기 보고"),
    (r"반기보고서", "상반기 재무제표·사업 현황 정기 보고"),
    (r"분기보고서", "분기 재무제표·사업 현황 정기 보고"),
    (r"조회공시", "거래소 요구에 따른 사실 여부 답변(풍문·주가 급변 등)"),
    (r"특허권취득", "특허권 취득"),
]
SEC_KINDS = {
    "8-K": "수시보고(주요 사건 발생 시 제출)", "8-K/A": "수시보고 정정",
    "10-Q": "분기 재무제표·경영 현황 정기 보고", "10-K": "연간 재무제표·사업 현황 정기 보고",
    "4": "임원·10% 이상 주주가 주식을 사고판 내역 보고", "3": "새 임원·주요주주의 첫 보유 주식 보고",
    "144": "임원 등 내부자의 주식 매도 예정 신고", "DEF 14A": "주주총회 안건·임원 보수 설명서",
    "S-8": "임직원 주식보상용 주식 등록", "11-K": "임직원 저축제도 연간보고",
    "SCHEDULE 13G": "5% 이상 보유 투자자(단순 투자 목적)의 지분 보고",
    "SCHEDULE 13G/A": "5% 이상 보유 투자자(단순 투자 목적)의 지분 변동 보고",
    "SC 13G": "5% 이상 보유 투자자(단순 투자 목적)의 지분 보고",
    "SC 13G/A": "5% 이상 보유 투자자(단순 투자 목적)의 지분 변동 보고",
    "SCHEDULE 13D": "5% 이상 보유 투자자(경영 참여 가능)의 지분 보고",
    "SCHEDULE 13D/A": "5% 이상 보유 투자자(경영 참여 가능)의 지분 변동 보고",
    "424B2": "채권 등 증권 발행 조건을 담은 최종 투자설명서",
    "424B5": "증권 발행 조건을 담은 최종 투자설명서",
    "FWP": "증권 발행 조건 요약 자료(발행 전 투자자 안내)",
    "S-3ASR": "필요할 때 증권을 바로 발행할 수 있게 미리 하는 일괄 등록",
    "S-3": "증권을 나눠 발행하기 위한 일괄 등록", "SD": "분쟁 광물 사용 보고",
    "CORRESP": "SEC 질의에 대한 회사 답변", "UPLOAD": "SEC가 회사에 보낸 질의",
}
SEC_8K_ITEMS = {
    "1.01": "중요 계약 체결", "1.02": "중요 계약 종료", "1.05": "사이버 보안 사고",
    "2.01": "인수·자산 처분 완료", "2.02": "실적 발표", "2.03": "차입·채무 발생",
    "2.05": "구조조정 비용", "2.06": "자산 손상", "3.01": "상장 유지 요건 관련 통지",
    "3.02": "미등록 주식 발행", "3.03": "주주 권리 변경", "4.01": "회계감사인 변경",
    "5.01": "경영권 변동", "5.02": "임원·이사 선임·퇴임 또는 보수", "5.03": "정관·회계연도 변경",
    "5.07": "주주총회 투표 결과", "7.01": "투자자 대상 자료 공개(Reg FD)", "8.01": "기타 주요 사항",
}
HKEX_KINDS = [
    (r"Monthly Return", "월간 발행주식 수 변동 보고"),
    (r"Next Day Disclosure", "주식 발행·자사주 매입 등 다음날 의무 보고"),
    (r"POLL RESULTS", "주주총회 투표 결과"),
    (r"CONNECTED TRANSACTION.*FINANCIAL ASSISTANCE", "특수관계인(대주주 측 등)에게 자금 지원·대여"),
    (r"CONTINUING CONNECTED TRANSACTION", "특수관계인과 계속 거래하는 기본 계약(체결·갱신·종료)"),
    (r"CONNECTED TRANSACTION", "특수관계인과의 거래"),
    (r"(INTERIM|ANNUAL) RESULTS", "실적 발표"),
    (r"PROFIT (WARNING|ALERT)|POSITIVE PROFIT", "실적 크게 변동 예고"),
    (r"INSIDE INFORMATION", "주가에 영향을 줄 수 있는 내부정보 공개"),
    (r"REPURCHASE|BUY-?BACK", "자사주 매입"),
    (r"SHARE AWARD|SHARE OPTION|GRANT OF", "임직원 주식보상 부여"),
    (r"DIVIDEND", "배당 관련 안내"),
    (r"NOTICE OF .*GENERAL MEETING|NOTICE OF (EGM|AGM)", "주주총회 소집 통지"),
    (r"Corporate Personnel|CHANGE OF (DIRECTOR|CHIEF|COMPANY SECRETARY)", "임원·이사 등 인사 변동"),
    (r"Corporate Information", "회사 정보(이사회 구성 등) 안내"),
    (r"CIRCULAR", "주주 안내문(주총 안건 상세)"),
]


def describe(i):
    """공시 한 건의 내용을 한 줄로. 모르는 종류면 빈 문자열."""
    t = i.get("title", "")
    if i.get("source") == "DART":
        body = t.replace("[기재정정]", "").replace("[첨부정정]", "")
        ko = next((v for k, v in DART_KINDS if re.search(k, body.replace(" ", ""))), "")
        if ko and "[기재정정]" in t:
            ko += " (앞서 낸 공시의 내용 정정)"
        return ko
    if i.get("source") == "SEC":
        form = i.get("form") or max((k for k in SEC_KINDS if t == k or t.startswith(k + " ")), key=len, default="")
        if form.startswith("8-K"):
            codes = [c.strip() for c in (i.get("items") or "").split(",") if c.strip()]
            names = [SEC_8K_ITEMS[c] for c in codes if c in SEC_8K_ITEMS]
            if names:
                return "수시보고: " + ", ".join(names)
        return SEC_KINDS.get(form, "")
    if i.get("source") == "HKEX":
        return next((v for k, v in HKEX_KINDS if re.search(k, t, re.I)), "")
    return ""


def http_get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "dental-market-news/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def dart_corps(key):
    raw = http_get("https://opendart.fss.or.kr/api/corpCode.xml?" + urllib.parse.urlencode({"crtfc_key": key}))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(z.read(z.namelist()[0]))
    return [{"corp_code": e.findtext("corp_code"), "name": (e.findtext("corp_name") or "").strip(),
             "stock": (e.findtext("stock_code") or "").strip()} for e in root.iter("list")]


def find_corp(corps, c):
    if c.get("stock_code"):
        hits = [x for x in corps if x["stock"] == c["stock_code"]]
    else:
        hits = [x for x in corps if x["name"] == c["corp_name"]]
    if len(hits) != 1:
        raise RuntimeError(f"DART 회사 코드 {len(hits)}건 일치")
    return hits[0]["corp_code"]


def dart_items(key, corp_code, today):
    q = urllib.parse.urlencode({"crtfc_key": key, "corp_code": corp_code, "page_count": 100,
                                "bgn_de": (today - dt.timedelta(days=DAYS)).strftime("%Y%m%d"),
                                "end_de": today.strftime("%Y%m%d")})
    data = json.loads(http_get(f"https://opendart.fss.or.kr/api/list.json?{q}"))
    if data.get("status") == "013":
        return []
    if data.get("status") != "000":
        raise RuntimeError(f"DART {data.get('status')} {data.get('message')}")
    out = []
    for i in data.get("list", []):
        d = i["rcept_dt"]
        out.append({"id": "dart-" + i["rcept_no"], "date": f"{d[:4]}-{d[4:6]}-{d[6:]}",
                    "title": " ".join(i["report_nm"].split()),
                    "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={i['rcept_no']}", "source": "DART"})
    return out


def sec_items(ua, cik, today):
    data = json.loads(http_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", {"User-Agent": ua}))
    r = data["filings"]["recent"]
    since = (today - dt.timedelta(days=DAYS)).isoformat()
    out = []
    items = r.get("items") or [""] * len(r["form"])
    for form, date, accn, doc, desc, its in zip(r["form"], r["filingDate"], r["accessionNumber"],
                                                r["primaryDocument"], r["primaryDocDescription"], items):
        if date < since:
            continue
        ko = SEC_FORMS_KO.get(form)
        title = f"{form}" + (f" {ko}" if ko else "") + (f" — {desc}" if desc and desc.upper() != form.upper() else "")
        path = f"{accn.replace('-', '')}/{doc}" if doc else f"{accn.replace('-', '')}/{accn}-index.htm"
        out.append({"id": "sec-" + accn, "date": date, "title": title, "form": form, "items": its or "",
                    "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{path}", "source": "SEC"})
    return out


def parse_hkex(raw, since):
    """HKEXnews 제목 검색 응답(JSON 안에 JSON 문자열) -> 공시 목록. since: 'YYYY-MM-DD'"""
    data = json.loads(raw)
    rows = json.loads(data["result"]) if data.get("result") not in (None, "null") else []
    out = []
    for r in rows:
        d, m, y = r["DATE_TIME"][:10].split("/")
        date = f"{y}-{m}-{d}"
        if date < since:
            continue
        kind = re.sub(r"<[^>]+>", " ", r.get("LONG_TEXT") or "").split(" - ")[0].strip()
        title = " ".join(re.sub(r"<[^>]+>", " ", r["TITLE"]).split())
        out.append({"id": "hkex-" + r["NEWS_ID"], "date": date,
                    "title": (f"[{kind}] " if kind else "") + title,
                    "url": "https://www1.hkexnews.hk" + r["FILE_LINK"], "source": "HKEX"})
    return out


def hkex_items(stock_id, today):
    q = urllib.parse.urlencode({"sortDir": 0, "sortByOptions": "DateTime", "category": 0, "market": "SEHK",
                                "stockId": stock_id, "documentType": -1,
                                "fromDate": (today - dt.timedelta(days=DAYS)).strftime("%Y%m%d"),
                                "toDate": today.strftime("%Y%m%d"), "title": "", "searchType": 0,
                                "t1code": -2, "t2Gcode": -2, "t2code": -2, "rowRange": 200, "lang": "E"})
    raw = http_get(f"https://www1.hkexnews.hk/search/titleSearchServlet.do?{q}")
    return parse_hkex(raw, (today - dt.timedelta(days=DAYS)).isoformat())


def merge(previous, fresh_by_company, now_iso, bootstrap):
    """새 목록에 first_seen 을 붙인다. 이전에 본 공시는 기존 값 유지.
    처음 확인하는 회사(bootstrap 이 True 이거나 bootstrap 집합에 든 회사)는 공시일로 채워 NEW 로 몰리지 않게 한다."""
    seen = {i["id"]: i.get("first_seen") for i in previous}
    details = {i["id"]: i["detail"] for i in previous if "detail" in i}
    items = []
    for company, group, lst in fresh_by_company:
        for i in lst:
            first = bootstrap is True or (not isinstance(bootstrap, bool) and company in bootstrap)
            fs = seen.get(i["id"]) or (i["date"] if first else now_iso)
            row = {**i, "company": company, "group": group, "first_seen": fs, "summary": describe(i)}
            if i["id"] in details:
                row["detail"] = details[i["id"]]
            items.append(row)
    items.sort(key=lambda i: (i["date"], i["first_seen"]), reverse=True)
    return items


DETAIL_MAX_PER_RUN = 80


def add_details(items, fetch=disclosure_detail.fetch_rows, pause=0.5):
    """DART 공시 중 원문 요약(detail)이 아직 없는 것만 원문을 받아 채운다. 실패하면 다음 실행 때 다시 시도."""
    done = 0
    for i in items:
        if done >= DETAIL_MAX_PER_RUN:
            break
        if i.get("source") != "DART" or "detail" in i or not disclosure_detail.rule_for(i.get("title", "")):
            continue
        done += 1
        try:
            i["detail"] = disclosure_detail.extract(i["title"], fetch(i["url"]))
        except Exception as e:
            print(f"원문 요약 실패: {i['company']} {i['title']}: {e}", file=sys.stderr)
        time.sleep(pause)
    return done


def main():
    today = dt.datetime.now(KST).date()
    now_iso = dt.datetime.now(KST).isoformat(timespec="minutes")
    config = json.load(open(CONFIG, encoding="utf-8"))
    prev_doc = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else None
    previous = (prev_doc or {}).get("items", [])
    key, ua = os.environ.get("DART_API_KEY", ""), os.environ.get("SEC_USER_AGENT", "")
    corps = ciks = None
    fresh, failures = [], []
    for c in config["companies"]:
        try:
            if c["source"] == "dart":
                if not key:
                    raise RuntimeError("DART_API_KEY 없음")
                corps = corps or dart_corps(key)
                lst = dart_items(key, find_corp(corps, c), today)
            elif c["source"] == "hkex":
                lst = hkex_items(c["stock_id"], today)
            else:
                if not ua:
                    raise RuntimeError("SEC_USER_AGENT 없음")
                if ciks is None:
                    t = json.loads(http_get("https://www.sec.gov/files/company_tickers.json", {"User-Agent": ua}))
                    ciks = {v["ticker"]: int(v["cik_str"]) for v in t.values()}
                lst = sec_items(ua, ciks[c["ticker"]], today)
        except Exception as e:
            failures.append(f"{c['name']}: {e}")
            lst = [{k: v for k, v in i.items() if k not in ("company", "group")}
                   for i in previous if i.get("company") == c["name"]]
        fresh.append((c["name"], c["group"], lst))
    for f in failures:
        print("실패:", f, file=sys.stderr)
    if len(failures) == len(config["companies"]):
        print("모든 회사 확인 실패 - 파일을 바꾸지 않음", file=sys.stderr)
        return 1
    # 예전 파일에는 checked 가 없다: 그때 확인하던 회사는 DART·SEC 대상뿐이었다
    checked = set((prev_doc or {}).get("checked") or
                  ([c["name"] for c in config["companies"] if c["source"] in ("dart", "sec")] if prev_doc else []))
    failed = {f.split(":")[0] for f in failures}
    bootstrap = {c["name"] for c in config["companies"]} - checked
    items = merge(previous, fresh, now_iso, bootstrap=bootstrap)
    add_details(items)
    checked |= {c["name"] for c in config["companies"]} - failed
    doc = {"updated_at": now_iso, "items": items, "not_covered": config.get("not_covered", []),
           "checked": sorted(checked)}
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=0)
        fh.write("\n")
    new = sum(1 for i in items if i["first_seen"] == now_iso)
    print(f"저장: 공시 {len(items)}건(새로 확인 {new}건), 실패 {len(failures)}곳")
    return 0


if __name__ == "__main__":
    sys.exit(main())
