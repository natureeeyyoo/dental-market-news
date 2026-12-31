"""DART 공시 원문에서 핵심 항목을 뽑아 한 줄(detail)로 만든다.

- 원문: DART 공시 뷰어(공개 페이지)의 첫 문서. 표의 '항목 | 내용' 행을 읽는다.
- 원문에 적힌 값만 쓴다(금액은 억원 단위로 바꿔 적는 것만 함). 계산·추정하지 않는다.
- 규칙이 없는 종류(분기보고서 등)는 원문을 받지 않는다.
표준 라이브러리만 쓴다.
"""
import html
import re
import urllib.request

UA = {"User-Agent": "dental-market-news/1.0"}
MAX_LEN = 220


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        b = r.read()
    for enc in ("utf-8", "cp949"):
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            pass
    return b.decode("cp949", "replace")


def parse_rows(doc):
    """HTML/XML 문서의 표 행 -> [[칸, ...], ...] (빈 행 제외)"""
    out = []
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", doc, re.S | re.I):
        cells = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", c)).split())
                 for c in re.findall(r"<t[dheu][^>]*>(.*?)</t[dheu]>", r, re.S | re.I)]
        if any(cells):
            out.append(cells)
    return out


def fetch_rows(url):
    """DART 공시 주소(main.do?rcpNo=) -> 첫 문서의 표 행"""
    main = _get(url)
    v = re.search(r'viewDoc\("(\d+)", "(\d+)", "(\d*)", "(\d*)", "(\d*)", "([\w.]*)"', main)
    if not v:
        raise RuntimeError("문서 번호를 찾지 못함")
    return parse_rows(_get("https://dart.fss.or.kr/report/viewer.do?"
                           f"rcpNo={v[1]}&dcmNo={v[2]}&eleId={v[3]}&offset={v[4]}&length={v[5]}&dtd={v[6]}"))


# ---- 값 꺼내기 ----
def _norm(label):
    return re.sub(r"^[\s\-※·ㆍ]*(\d+\.)?\s*", "", label).replace(" ", "").replace("ㆍ", "")


def _find(rows, pat, last=False):
    hits = [r for r in rows if r and re.search(pat, _norm(r[0]))]
    return (hits[-1] if last else hits[0]) if hits else None


def _val(rows, pat, idx=-1, last=False):
    r = _find(rows, pat, last)
    if not r or len(r) < 2:
        return ""
    v = r[idx] if -len(r) <= idx < len(r) else ""
    return "" if v in ("-", "") else v


def _num(s):
    s = (s or "").replace(",", "").strip()
    return float(s) if re.fullmatch(r"-?\d+(\.\d+)?", s) else None


def won(s, unit=1):
    """'9,228,856,961' -> '92.3억원' (unit: 원문 단위가 백만원이면 1_000_000)"""
    n = _num(s)
    if n is None:
        return s or ""
    n *= unit
    if abs(n) >= 1e8:
        t = f"{n / 1e8:,.1f}".rstrip("0").rstrip(".")
        return f"{t}억원"
    return f"{n:,.0f}원"


def _join(*parts):
    return ", ".join(p for p in parts if p)


def _date_range(a, b):
    return f"{a}~{b}" if a and b else (a or b)


def _after(rows, start_pat, pat, idx=-1):
    """start_pat 행 뒤에서 처음 나오는 pat 행의 값"""
    for k, r in enumerate(rows):
        if re.search(start_pat, _norm(r[0])):
            return _val(rows[k + 1:], pat, idx)
    return ""


# ---- 종류별 ----
def _lawsuit_result(rows, last):
    order = re.sub(r"^\[주문\]\s*", "", _val(rows, r"^판결결정내용", 1, last))
    return _join(f"결정: {order}" if order else "", _val(rows, r"^사건의명칭", 1, last) and
                 f"사건: {_val(rows, r'^사건의명칭', 1, last)}", _val(rows, r"^원고", 1, last) and
                 f"신청인: {_val(rows, r'^원고', 1, last)}", _val(rows, r"^관할법원", 1, last))


def _lawsuit_filed(rows, last):
    claim = _val(rows, r"^청구내용", 1, last)
    return _join(_val(rows, r"^사건의명칭", 1, last), _val(rows, r"^원고", 1, last) and
                 f"신청인: {_val(rows, r'^원고', 1, last)}", claim and f"청구: {claim}")


def _cancel(rows, last):
    return _join(f"보통주 {_val(rows, r'^소각할주식의종류와수', -1, last)}주 소각"
                 if _val(rows, r"^소각할주식의종류와수", -1, last) else "",
                 _val(rows, r"^소각예정금액") and f"금액 {won(_val(rows, r'^소각예정금액'))}",
                 _val(rows, r"^소각예정일") and f"예정일 {_val(rows, r'^소각예정일')}",
                 _val(rows, r"^소각할주식의취득방법"))


def _buyback(rows, last):
    return _join(_val(rows, r"^취득예정주식") and f"보통주 {_val(rows, r'^취득예정주식')}주",
                 _val(rows, r"^취득예정금액") and f"{won(_val(rows, r'^취득예정금액'))}",
                 _date_range(_val(rows, r"^취득예상기간"), _after(rows, r"^취득예상기간", r"^종료일")),
                 _val(rows, r"^취득방법"), _val(rows, r"^취득목적") and f"목적: {_val(rows, r'^취득목적')}")


def _cb_repurchase(rows, last):
    reason = re.sub(r"^1\.\s*취득사유\s*-\s*", "", _val(rows, r"^만기전취득사유", 1)).split(" 2.")[0]
    nth = _val(rows, r"^전환사채", 1)
    amt, rest = _val(rows, r"^사채취득금액", 1), _val(rows, r"^취득후사채", 1)
    return _join(nth and f"제{nth}회차 전환사채", amt and f"{won(amt)} 만기 전 취득",
                 rest and f"취득 후 잔액 {won(rest)}", reason and f"사유: {reason}")


def _major_holder(rows, last):
    before, after = _find(rows, r"^직전보고서제출일"), _find(rows, r"^이번보고서제출일")
    changes, who = [], ""
    for r in rows:
        if r[0] == "성명" and len(r) > 1:
            who = r[1]
        elif re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[0]) and len(r) >= 5 and r[1].endswith(")"):
            changes.append(f"{who} {re.sub(r'[(][+-][)]$', '', r[1])} {r[4]}주".strip())
    pct = f"최대주주 측 지분 {before[-1]}% → {after[-1]}%" if before and after else ""
    more = f" 외 {len(changes) - 2}건" if len(changes) > 2 else ""
    return _join(pct, (", ".join(changes[:2]) + more) if changes else "")


def _block_holding(rows, last):
    before, after = _find(rows, r"^직전보고서$"), _find(rows, r"^이번보고서$")
    who = _val(rows, r"^보고자:?$")
    pct = f"보유비율 {before[-1]}% → {after[-1]}%" if before and after and after[-1] != "-" else ""
    return _join(who and f"보고자 {who}", pct, _val(rows, r"^보고사유") and f"사유: {_val(rows, r'^보고사유')}")


def _pledge(rows, last):
    pcts = [r[-1] for r in rows if _norm(r[0]).startswith("지분율")]
    name = _val(rows, r"^명칭")
    return _join(name and f"담보 제공자 {name}",
                 f"지분 {pcts[0]}% → 담보 전부 실행 시 {pcts[1]}%" if len(pcts) >= 2 else "",
                 _val(rows, r"^채무\(차입\)금액총액") and f"차입 {won(_val(rows, r'^채무\(차입\)금액총액'))}")


def _guarantee(rows, last):
    return _join(_val(rows, r"^채무자$", 1) and f"채무자 {_val(rows, r'^채무자$', 1)}"
                 + (f"({_val(rows, r'^회사와의관계')})" if _val(rows, r"^회사와의관계") else ""),
                 _val(rows, r"^채무보증내역") and f"보증 {won(_val(rows, r'^채무보증내역'))}"
                 + (f"(자기자본 대비 {_val(rows, r'^자기자본대비')}%)" if _val(rows, r"^자기자본대비") else ""),
                 _date_range(_val(rows, r"^채무보증기간"), _after(rows, r"^채무보증기간", r"^종료일")))


def _supply(rows, last):
    return _join(_val(rows, r"^판매공급계약내용", 1), _val(rows, r"^계약상대방", 1) and
                 f"상대 {_val(rows, r'^계약상대방', 1)}", _val(rows, r"^계약금액총액") and
                 f"{won(_val(rows, r'^계약금액총액'))}"
                 + (f"(매출액 대비 {_val(rows, r'^매출액대비')}%)" if _val(rows, r"^매출액대비") else ""),
                 _date_range(_val(rows, r"^계약기간"), _after(rows, r"^계약기간", r"^종료일")))


def _record_date(rows, last):
    return _join(_val(rows, r"^기준일$") and f"기준일 {_val(rows, r'^기준일$')}",
                 _val(rows, r"^설정사유") and f"사유: {_val(rows, r'^설정사유')}")


def _ir(rows, last):
    when = next((r for r in rows if re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[0])), None)
    return _join(_date_range(when[0], when[1] if len(when) > 1 and when[1] != when[0] else "") if when else "",
                 _val(rows, r"^실시방법").lstrip("- "), _val(rows, r"^대상자") and f"대상: {_val(rows, r'^대상자')}")


def _prelim(rows, last):
    head = next((c for r in rows for c in r if "단위" in c), "")
    unit = 1_000_000 if "백만원" in head else 1000 if "천원" in head else 1
    period = next((re.sub(r"[()]", "", r[0]) for r in rows if re.fullmatch(r"\(\d{4}\.\w+\)", r[0])), "")

    def one(label, name):
        r = _find(rows, label)
        if not r or len(r) < 9:
            return ""
        if r[8] not in ("-", ""):
            note = f"전년 동기 대비 {r[8]}"
        elif r[7] not in ("-", ""):
            note = f"전년 동기 대비 {'' if r[7].startswith('-') else '+'}{r[7]}%"
        else:
            note = ""
        return f"{name} {won(r[2], unit)}" + (f"({note})" if note else "")
    body = _join(one(r"^매출액$", "매출"), one(r"^영업이익$", "영업이익"))
    return f"{period} {body}".strip() if body else ""


def _guidance(rows, last):
    """영업실적 등에 대한 전망(공정공시): 연도별 전망치, 정정이면 바뀐 값."""
    head = next((r for r in rows if r and r[0].startswith("구분") and "단위" in r[0]), None)
    if not head:
        return ""
    unit = 1e8 if "억원" in head[0] else 1_000_000 if "백만원" in head[0] else 1000 if "천원" in head[0] else 1
    years = [c for c in head[1:] if re.fullmatch(r"\d{4}", c)]
    parts = []
    for label, name in ((r"^매출액$", "매출"), (r"^영업이익$", "영업이익"), (r"^당기순이익$", "순이익")):
        r = _find(rows, label, last)
        if not r:
            continue
        for y, v in zip(years, r[1:]):
            if v not in ("-", ""):
                parts.append(f"{y}년 {name} {won(v, unit)}")
    text = "전망 " + ", ".join(parts) if parts else ""
    changes, on = [], False
    for r in rows:
        if r and r[0] == "정정항목":
            on = True
            continue
        if on:
            if len(r) != 3:
                break
            item = re.sub(r"^.*-\s*", "", r[0])
            changes.append(f"{item} {won(r[1], unit)} → {won(r[2], unit)}")
    if changes:
        text = _join(text, "바뀐 값: " + ", ".join(changes))
    return text


def _earnings_notice(rows, last):
    return _join(_val(rows, r"^결산실적공시예정일") and f"발표 예정일 {_val(rows, r'^결산실적공시예정일')}",
                 _date_range(_val(rows, r"^결산대상기간"), _after(rows, r"^결산대상기간", r"^종료일"))
                 and f"대상 기간 {_date_range(_val(rows, r'^결산대상기간'), _after(rows, r'^결산대상기간', r'^종료일'))}")


def _unfaithful(rows, last):
    return _join(_val(rows, r"^미지정사유") and f"결과: {_val(rows, r'^미지정사유')}",
                 _val(rows, r"^내용", 1) and f"사유: {_val(rows, r'^내용', 1).lstrip('ㅇ ').strip()}")


RULES = [
    (r"소송등의판결", _lawsuit_result),
    (r"소송등의제기", _lawsuit_filed),
    (r"주식소각", _cancel),
    (r"자기주식취득결정", _buyback),
    (r"전환사채.*만기전사채취득", _cb_repurchase),
    (r"최대주주등소유주식변동", _major_holder),
    (r"대량보유상황보고", _block_holding),
    (r"주식담보제공", _pledge),
    (r"채무보증", _guarantee),
    (r"단일판매ㆍ?공급계약", _supply),
    (r"주주명부폐쇄|기준일설정", _record_date),
    (r"기업설명회", _ir),
    (r"영업\(잠정\)실적", _prelim),
    (r"영업실적등에대한전망", _guidance),
    (r"결산실적공시예고", _earnings_notice),
    (r"불성실공시법인", _unfaithful),
]


def rule_for(title):
    t = title.replace(" ", "")
    return next((f for k, f in RULES if re.search(k, t)), None)


def extract(title, rows):
    """공시 제목과 원문 표 행 -> 한 줄 요약. 규칙이 없거나 값이 없으면 빈 문자열."""
    f = rule_for(title)
    if not f:
        return ""
    corrected = "[기재정정]" in title
    text = f(rows, corrected) or ""
    if corrected and _val(rows, r"^정정사유"):
        text = _join(f"정정사유: {_val(rows, r'^정정사유')}", text)
    text = " ".join(text.split())
    return text if len(text) <= MAX_LEN else text[:MAX_LEN - 1].rstrip() + "…"
