"""재무 수집: 매출, 매출원가, 영업이익을 분기·연간으로 모아 data/financials.json에 저장한다.

- 국내 상장사: DART 오픈API (환경변수 DART_API_KEY). 연결(CFS) 우선, 없으면 별도(OFS).
- 미국 상장사: SEC XBRL companyfacts (환경변수 SEC_USER_AGENT = "이름 이메일").
- 그 밖(Straumann, Angelalign): data/financials_manual.json 을 그대로 합친다(보고서에서 옮겨 적은 값, 출처 포함).
숫자는 원문 값만 쓰고, 4분기만 '연간 - 1~3분기 누적'으로 계산한다(computed 표시).
표준 라이브러리만 쓴다. 한 회사가 실패하면 그 회사는 직전 데이터를 유지한다.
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
CONFIG = os.path.join(ROOT, "config", "financials.json")
MANUAL = os.path.join(ROOT, "data", "financials_manual.json")
OUT = os.path.join(ROOT, "data", "financials.json")
KST = dt.timezone(dt.timedelta(hours=9))
YEARS_BACK = 3  # 올해 포함 최근 3개 사업연도


def http_get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "dental-market-news/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def num(v):
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    if s in ("", "-"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = float(s)
    except ValueError:
        return None
    return -x if neg else x


# ---------------------------------------------------------------- DART
DART = "https://opendart.fss.or.kr/api"
REPORTS = [("11013", "Q1"), ("11012", "Q2"), ("11014", "Q3"), ("11011", "FY")]
ACCOUNT_IDS = {
    "revenue": {"ifrs-full_Revenue", "ifrs_Revenue"},
    "cost_of_revenue": {"ifrs-full_CostOfSales", "ifrs_CostOfSales"},
    "operating_income": {"dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities"},
}
ACCOUNT_NAMES = {
    "revenue": re.compile(r"^(매출액|수익\(매출액\)|영업수익|매출)$"),
    "cost_of_revenue": re.compile(r"^(매출원가|영업비용)$"),
    "operating_income": re.compile(r"^영업이익(\(손실\))?$"),
}


def dart_corp_codes(key):
    raw = http_get(f"{DART}/corpCode.xml?" + urllib.parse.urlencode({"crtfc_key": key}))
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        root = ET.fromstring(z.read(z.namelist()[0]))
    return {(e.findtext("stock_code") or "").strip(): e.findtext("corp_code")
            for e in root.iter("list") if (e.findtext("stock_code") or "").strip()}


def pick_accounts(items):
    """손익계산서 항목에서 매출·매출원가·영업이익 행을 고른다. account_id 우선, 없으면 계정명."""
    rows = [i for i in items if i.get("sj_div") in ("IS", "CIS")]
    out = {}
    for field in ACCOUNT_IDS:
        hit = next((i for i in rows if i.get("account_id") in ACCOUNT_IDS[field]), None)
        if hit is None:
            hit = next((i for i in rows if ACCOUNT_NAMES[field].match((i.get("account_nm") or "").replace(" ", ""))), None)
        if hit is not None:
            out[field] = hit
    return out


def dart_report(key, corp, year, reprt):
    for fs in ("CFS", "OFS"):
        q = urllib.parse.urlencode({"crtfc_key": key, "corp_code": corp, "bsns_year": year,
                                    "reprt_code": reprt, "fs_div": fs})
        data = json.loads(http_get(f"{DART}/fnlttSinglAcntAll.json?{q}"))
        if data.get("status") == "000" and data.get("list"):
            return fs, data["list"]
        if data.get("status") not in ("013",):  # 013 = 데이터 없음
            raise RuntimeError(f"DART {data.get('status')} {data.get('message')}")
    return None, []


def dart_company(key, corp, today):
    """반환: (기준(연결/별도), 분기 목록, 연간 목록)"""
    quarters, annual, basis = [], [], None
    for year in range(today.year - YEARS_BACK + 1, today.year + 1):
        got = {}
        for reprt, tag in REPORTS:
            fs, items = dart_report(key, corp, year, reprt)
            if not items:
                continue
            basis = basis or fs
            acc = pick_accounts(items)
            rcept = items[0].get("rcept_no")
            got[tag] = {"acc": acc, "url": f"https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept}" if rcept else None}
        for tag in ("Q1", "Q2", "Q3"):
            if tag in got:
                a = got[tag]["acc"]
                quarters.append({"period": f"{year} {tag}", **{f: num(a[f].get("thstrm_amount")) if f in a else None
                                 for f in ACCOUNT_IDS}, "source_url": got[tag]["url"]})
        if "FY" in got:
            a = got["FY"]["acc"]
            fy = {f: num(a[f].get("thstrm_amount")) if f in a else None for f in ACCOUNT_IDS}
            annual.append({"period": str(year), **fy, "source_url": got["FY"]["url"]})
            if "Q3" in got:  # 4분기 = 연간 - 3분기 누적
                a3 = got["Q3"]["acc"]
                q4 = {}
                for f in ACCOUNT_IDS:
                    cum = num(a3[f].get("thstrm_add_amount")) if f in a3 else None
                    q4[f] = fy[f] - cum if fy[f] is not None and cum is not None else None
                quarters.append({"period": f"{year} Q4", **q4, "source_url": got["FY"]["url"], "computed": True})
    quarters.sort(key=lambda p: p["period"])
    return ("연결" if basis == "CFS" else "별도"), quarters, annual


# ---------------------------------------------------------------- SEC
SEC_CONCEPTS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax"],
    "cost_of_revenue": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"],
    "operating_income": ["OperatingIncomeLoss"],
}
FRAME_Q = re.compile(r"^CY(\d{4})Q([1-4])$")
FRAME_Y = re.compile(r"^CY(\d{4})$")


def sec_series(facts, names):
    """후보 개념 중 가장 최근 값이 있는 것을 고르고, frame 별 값 {frame: fact} 를 돌려준다."""
    best, best_end = {}, ""
    for n in names:
        units = facts.get(n, {}).get("units", {}).get("USD", [])
        by_frame = {f["frame"]: f for f in units if f.get("frame") and (FRAME_Q.match(f["frame"]) or FRAME_Y.match(f["frame"]))}
        end = max((f["end"] for f in by_frame.values()), default="")
        if end > best_end:
            best, best_end = by_frame, end
    return best


def sec_company(ua, cik, today):
    facts = json.loads(http_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json",
                                {"User-Agent": ua}))["facts"].get("us-gaap", {})
    series = {f: sec_series(facts, names) for f, names in SEC_CONCEPTS.items()}

    def link(fact):
        accn = fact.get("accn", "")
        return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{accn}-index.htm" if accn else None

    quarters, annual = [], []
    first = today.year - YEARS_BACK + 1
    for year in range(first, today.year + 1):
        fy = {f: series[f].get(f"CY{year}") for f in series}
        if any(fy.values()):
            src = next(v for v in fy.values() if v)
            annual.append({"period": str(year), **{f: (v["val"] if v else None) for f, v in fy.items()},
                           "source_url": link(src)})
        for q in (1, 2, 3, 4):
            qs = {f: series[f].get(f"CY{year}Q{q}") for f in series}
            computed = False
            if q == 4 and not any(qs.values()) and any(fy.values()):
                # 10-K는 4분기를 따로 내지 않는 경우가 많아 연간 - 1~3분기로 계산
                vals = {}
                for f in series:
                    parts = [series[f].get(f"CY{year}Q{i}") for i in (1, 2, 3)]
                    vals[f] = (fy[f]["val"] - sum(p["val"] for p in parts)) if fy[f] and all(parts) else None
                if any(v is not None for v in vals.values()):
                    quarters.append({"period": f"{year} Q4", **vals, "source_url": link(next(v for v in fy.values() if v)),
                                     "computed": True})
                continue
            if any(qs.values()):
                src = next(v for v in qs.values() if v)
                quarters.append({"period": f"{year} Q{q}", **{f: (v["val"] if v else None) for f, v in qs.items()},
                                 "source_url": link(src), **({"computed": True} if computed else {})})
    return quarters, annual


def sec_ciks(ua):
    t = json.loads(http_get("https://www.sec.gov/files/company_tickers.json", {"User-Agent": ua}))
    return {v["ticker"]: int(v["cik_str"]) for v in t.values()}


# ---------------------------------------------------------------- 공통
def scale(periods, div):
    out = []
    for p in periods:
        q = dict(p)
        for f in ("revenue", "cost_of_revenue", "operating_income"):
            if isinstance(q.get(f), (int, float)):
                q[f] = round(q[f] / div, 1)
        out.append(q)
    return out


def main():
    today = dt.datetime.now(KST).date()
    config = json.load(open(CONFIG, encoding="utf-8"))
    previous = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {"companies": []}
    prev = {c["code"]: c for c in previous.get("companies", [])}
    manual = json.load(open(MANUAL, encoding="utf-8")) if os.path.exists(MANUAL) else {"companies": []}
    dart_key, sec_ua = os.environ.get("DART_API_KEY", ""), os.environ.get("SEC_USER_AGENT", "")

    corp_codes, ciks, failures, out = None, None, [], []
    for c in config["companies"]:
        entry = {k: c[k] for k in ("name", "code", "group")}
        try:
            if c["source"] == "dart":
                if not dart_key:
                    raise RuntimeError("DART_API_KEY 없음")
                corp_codes = corp_codes or dart_corp_codes(dart_key)
                basis, qs, ys = dart_company(dart_key, corp_codes[c["code"]], today)
                entry.update(unit="억원", basis=basis, source_name="DART",
                             quarters=scale(qs, 1e8), annual=scale(ys, 1e8))
            elif c["source"] == "sec":
                if not sec_ua:
                    raise RuntimeError("SEC_USER_AGENT 없음")
                ciks = ciks or sec_ciks(sec_ua)
                qs, ys = sec_company(sec_ua, ciks[c["code"]], today)
                entry.update(unit="백만 USD", basis="연결", source_name="SEC",
                             quarters=scale(qs, 1e6), annual=scale(ys, 1e6))
            else:
                m = next((x for x in manual["companies"] if x["code"] == c["code"]), None)
                if not m:
                    raise RuntimeError("수기 입력 데이터 없음")
                entry.update({k: m[k] for k in m if k not in entry})
            if not entry.get("quarters") and not entry.get("annual"):
                raise RuntimeError("값 없음")
        except Exception as e:
            failures.append(f"{c['name']}: {e}")
            if c["code"] in prev:
                entry = prev[c["code"]]
            else:
                continue
        out.append(entry)

    for f in failures:
        print("실패:", f, file=sys.stderr)
    if not out:
        print("저장할 재무 데이터 없음 - 파일을 바꾸지 않음", file=sys.stderr)
        return 1
    data = {"updated_at": dt.datetime.now(KST).isoformat(timespec="minutes"), "companies": out}
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(f"저장: {len(out)}곳, 실패 {len(failures)}곳")
    for e in out:
        last = (e.get("quarters") or e.get("annual") or [{}])[-1]
        print(" ", e["name"], e.get("unit"), last.get("period"), last.get("revenue"), last.get("cost_of_revenue"), last.get("operating_income"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
