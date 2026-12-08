"""경쟁사 새 공시 확인: 최근 90일 공시 목록을 data/disclosures.json 에 저장한다.

- 국내: DART 공시검색 API (DART_API_KEY). 상장사는 종목코드, 비상장사는 정확한 회사명으로 찾는다.
- 미국: SEC submissions API (SEC_USER_AGENT).
- 홍콩: 홍콩거래소 공시 사이트(HKEXnews) 제목 검색. 회사 사이트 위젯 대신 거래소 원본 목록을 쓴다.
- 처음 본 공시에는 first_seen(처음 확인한 시각)을 기록해, 화면에서 최근 3일 안에 새로 뜬 것을 NEW로 보여준다.
표준 라이브러리만 쓴다. 한 회사가 실패하면 그 회사의 직전 목록을 유지한다.
"""
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONFIG = os.path.join(ROOT, "config", "disclosures.json")
OUT = os.path.join(ROOT, "data", "disclosures.json")
KST = dt.timezone(dt.timedelta(hours=9))
DAYS = 90
SEC_FORMS_KO = {"8-K": "수시보고", "10-Q": "분기보고서", "10-K": "연간보고서", "4": "임원·주요주주 지분 변동",
                "3": "임원·주요주주 최초 지분 보고", "144": "주식 매도 예정 신고", "DEF 14A": "주총 위임장 설명서",
                "S-8": "임직원 주식보상 등록", "SC 13G": "대량보유 보고", "SC 13G/A": "대량보유 보고(정정)",
                "11-K": "임직원 저축제도 연간보고", "8-K/A": "수시보고(정정)"}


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
    for form, date, accn, doc, desc in zip(r["form"], r["filingDate"], r["accessionNumber"],
                                           r["primaryDocument"], r["primaryDocDescription"]):
        if date < since:
            continue
        ko = SEC_FORMS_KO.get(form)
        title = f"{form}" + (f" {ko}" if ko else "") + (f" — {desc}" if desc and desc.upper() != form.upper() else "")
        path = f"{accn.replace('-', '')}/{doc}" if doc else f"{accn.replace('-', '')}/{accn}-index.htm"
        out.append({"id": "sec-" + accn, "date": date, "title": title,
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
    items = []
    for company, group, lst in fresh_by_company:
        for i in lst:
            first = bootstrap is True or (not isinstance(bootstrap, bool) and company in bootstrap)
            fs = seen.get(i["id"]) or (i["date"] if first else now_iso)
            items.append({**i, "company": company, "group": group, "first_seen": fs})
    items.sort(key=lambda i: (i["date"], i["first_seen"]), reverse=True)
    return items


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
