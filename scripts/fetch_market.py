"""주가 수집: 국내는 네이버증권, 해외는 Yahoo Finance에서 최근 1년 일별 종가를 받아 data/market.json에 저장한다.

표준 라이브러리만 쓴다. 한 회사가 실패하면 그 회사는 직전 데이터를 그대로 두고 계속 진행한다.
모든 회사가 실패하면 파일을 바꾸지 않고 오류로 끝낸다.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONFIG = os.path.join(ROOT, "config", "market.json")
OUT = os.path.join(ROOT, "data", "market.json")
UA = {"User-Agent": "dental-market-news/1.0 (+https://github.com/natureeeyyoo/dental-market-news)"}
KST = dt.timezone(dt.timedelta(hours=9))
YEARS = 5  # 수익률 비교 최대 기간. 최근 1년은 매일, 그 전은 주마다 마지막 거래일만 남긴다


def http_get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def page_url(c):
    if c["source"] == "naver":
        return f"https://finance.naver.com/item/main.naver?code={c['code']}"
    return f"https://finance.yahoo.com/quote/{urllib.parse.quote(c['code'])}"


# --- 네이버증권: siseJson 응답(따옴표가 섞인 배열 텍스트)에서 [날짜, 시가, 고가, 저가, 종가, ...] 행만 읽는다
NAVER_ROW = re.compile(r'\[\s*"(\d{8})"\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)')


def parse_naver(text):
    out = []
    for d, _o, _h, _l, close in NAVER_ROW.findall(text):
        out.append([f"{d[:4]}-{d[4:6]}-{d[6:]}", float(close)])
    return out


def fetch_naver(code, today):
    start = (today - dt.timedelta(days=YEARS * 366 + 5)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")
    url = ("https://api.finance.naver.com/siseJson.naver?"
           + urllib.parse.urlencode({"symbol": code, "requestType": 1, "startTime": start,
                                     "endTime": end, "timeframe": "day"}))
    return parse_naver(http_get(url).decode("ascii", "ignore"))


# --- Yahoo Finance: chart API. 날짜는 거래소 시간대(gmtoffset) 기준으로 바꾼다. 비어 있는 종가는 버린다.
def parse_yahoo(obj):
    res = obj["chart"]["result"][0]
    off = dt.timedelta(seconds=res["meta"].get("gmtoffset", 0))
    closes = res["indicators"]["quote"][0]["close"]
    out = []
    for ts, close in zip(res.get("timestamp", []), closes):
        if close is None:
            continue
        day = (dt.datetime.fromtimestamp(ts, dt.timezone.utc) + off).date().isoformat()
        out.append([day, round(float(close), 4)])
    return out


def fetch_yahoo(symbol, _today):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?"
           + urllib.parse.urlencode({"range": f"{YEARS}y", "interval": "1d"}))
    return parse_yahoo(json.loads(http_get(url)))


def clean_history(rows, today):
    """날짜 오름차순, 같은 날짜는 마지막 값, 오늘(KST) 이후·0 이하 값 제외."""
    by_day = {}
    for day, close in rows:
        if close > 0 and day < today.isoformat():
            by_day[day] = close
    return [[d, by_day[d]] for d in sorted(by_day)]


def thin_history(rows, today):
    """1년보다 오래된 구간은 주(월~일)마다 마지막 거래일 종가만 남겨 파일 크기를 줄인다."""
    cut = (today - dt.timedelta(days=366)).isoformat()
    weekly = {}
    for day, close in rows:
        if day < cut:
            weekly[dt.date.fromisoformat(day).isocalendar()[:2]] = [day, close]
    return sorted(weekly.values()) + [r for r in rows if r[0] >= cut]


def summarize(history):
    if not history:
        return None
    close_date, close = history[-1]
    change = None
    if len(history) >= 2 and history[-2][1]:
        change = round((close / history[-2][1] - 1) * 100, 2)
    return {"close": close, "close_date": close_date, "change_pct": change}


FETCHERS = {"naver": fetch_naver, "yahoo": fetch_yahoo}


def build(config, previous, today, fetchers=FETCHERS):
    prev_by_code = {c["code"]: c for c in (previous or {}).get("companies", [])}
    companies, failures = [], []
    for c in config["companies"]:
        entry = {k: c[k] for k in ("name", "group", "exchange", "source", "code", "currency")}
        entry["source_name"] = "네이버증권" if c["source"] == "naver" else "Yahoo Finance"
        entry["source_url"] = page_url(c)
        try:
            hist = thin_history(clean_history(fetchers[c["source"]](c["code"], today), today), today)
            if len(hist) < 2:
                raise ValueError("종가 데이터가 2일치 미만")
            entry.update(summarize(hist))
            entry["history"] = hist
        except Exception as e:  # 한 회사 실패가 전체를 막지 않게
            failures.append(f"{c['name']}: {e}")
            old = prev_by_code.get(c["code"])
            if old:
                entry.update({k: old[k] for k in ("close", "close_date", "change_pct", "history") if k in old})
        companies.append(entry)
    return {"companies": companies}, failures


def main():
    today = dt.datetime.now(KST).date()
    config = json.load(open(CONFIG, encoding="utf-8"))
    previous = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else None
    data, failures = build(config, previous, today)
    for f in failures:
        print("실패:", f, file=sys.stderr)
    if len(failures) == len(config["companies"]):
        print("모든 회사 수집 실패 - 파일을 바꾸지 않음", file=sys.stderr)
        return 1
    data["updated_at"] = dt.datetime.now(KST).isoformat(timespec="minutes")
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    print(f"저장: {len(config['companies']) - len(failures)}곳 성공, {len(failures)}곳 실패")
    return 0


if __name__ == "__main__":
    sys.exit(main())
