"""미국 상장 경쟁사의 10-K·10-Q에서 부문별·지역별 매출 주석 표만 내려받아 저장한다.

클라우드 예약 작업(routine/SEGMENTS.md)은 sec.gov에 직접 접속할 수 없어서(연락처 없는 자동 접속 차단),
연락처를 등록한 GitHub Actions(SEC_USER_AGENT)가 대신 받아 두고 작업은 이 파일을 읽는다.

저장: data/sec_segments/<TICKER>/<보고기준일>_<양식>_<R번호>.txt  (첫 줄들에 원문 주소·양식·기준일)
      data/sec_segments/index.json  (받아 둔 공시 목록 — 이미 받은 공시는 다시 받지 않음)
사용: SEC_USER_AGENT="이름 이메일" python scripts/fetch_sec_segments.py
"""
import datetime
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sec_segments"
WANT = re.compile(r"segment|geograph|disaggregat|by region|net sales by|revenue by", re.I)
YEARS_BACK = 3  # 최근 3개 연도 연간 + 최근 2년 분기를 덮도록


def http_get(url, ua):
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", errors="replace")


def pick_filings(recent, since):
    out = []
    for form, accn, rd in zip(recent["form"], recent["accessionNumber"], recent["reportDate"]):
        if form in ("10-K", "10-Q") and rd and rd >= since:
            out.append({"form": form, "accn": accn, "report_date": rd})
    return out


def pick_reports(summary_xml):
    out = []
    for block in re.findall(r"<Report\b.*?</Report>", summary_xml, re.S):
        f = re.search(r"<HtmlFileName>(.*?)</HtmlFileName>", block)
        n = re.search(r"<ShortName>(.*?)</ShortName>", block)
        c = re.search(r"<MenuCategory>(.*?)</MenuCategory>", block)
        if f and n and c and c.group(1) == "Details" and WANT.search(n.group(1)):
            out.append({"file": f.group(1), "name": html.unescape(n.group(1))})
    return out


def table_text(page):
    page = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S | re.I)
    rows = []
    for tr in re.findall(r"<tr\b.*?</tr>", page, re.S | re.I):
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", c))).strip()
                 for c in re.findall(r"<t[hd]\b.*?</t[hd]>", tr, re.S | re.I)]
        cells = [c for c in cells if c]
        if cells:
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def main():
    ua = os.environ.get("SEC_USER_AGENT", "")
    if not ua:
        sys.exit("SEC_USER_AGENT 없음")
    companies = [c for c in json.loads((ROOT / "config/financials.json").read_text(encoding="utf-8"))["companies"]
                 if c["source"] == "sec"]
    tickers = json.loads(http_get("https://www.sec.gov/files/company_tickers.json", ua))
    ciks = {v["ticker"]: int(v["cik_str"]) for v in tickers.values()}
    idx_path = OUT / "index.json"
    index = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {"filings": []}
    have = {f["accn"] for f in index["filings"]}
    since = f"{datetime.date.today().year - YEARS_BACK}-01-01"
    for c in companies:
        tk, cik = c["code"], ciks.get(c["code"])
        if not cik:
            print(f"::warning::{tk} CIK 없음")
            continue
        try:
            sub = json.loads(http_get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", ua))
            for f in pick_filings(sub["filings"]["recent"], since):
                if f["accn"] in have:
                    continue
                base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['accn'].replace('-', '')}"
                time.sleep(0.3)
                reports = pick_reports(http_get(f"{base}/FilingSummary.xml", ua))
                files = []
                for r in reports:
                    time.sleep(0.3)
                    url = f"{base}/{r['file']}"
                    text = table_text(http_get(url, ua))
                    name = f"{f['report_date']}_{f['form']}_{r['file'].replace('.htm', '')}.txt"
                    (OUT / tk).mkdir(parents=True, exist_ok=True)
                    (OUT / tk / name).write_text(
                        f"source_url: {url}\nform: {f['form']}\nreport_date: {f['report_date']}\ntitle: {r['name']}\n\n{text}\n",
                        encoding="utf-8")
                    files.append(f"{tk}/{name}")
                index["filings"].append({"ticker": tk, **f, "filing_index": f"{base}/{f['accn']}-index.htm", "files": files})
                have.add(f["accn"])
                print(f"{tk} {f['form']} {f['report_date']}: {len(files)}개 표")
        except Exception as e:  # 한 회사 실패가 다른 회사를 막지 않게
            print(f"::warning::{tk} SEC 부문 주석 수집 실패: {e}")
    index["filings"].sort(key=lambda f: (f["ticker"], f["report_date"]))
    OUT.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
