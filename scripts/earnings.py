"""경쟁사 실적 발표 일정(data/earnings.json) 검증과 한 장짜리 PDF 만들기.

  python scripts/earnings.py                 # 검증만
  python scripts/earnings.py --pdf earnings.pdf [--font 글꼴.ttf]

한국시간(kst)은 date_local + time_local + tz 로 계산한 값과 같아야 한다(시간이 공시되지 않았으면 null).
"""
import argparse
import datetime
import json
import os
import re
import sys
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data", "earnings.json")
STATUSES = ("확정", "예정", "미발표", "비상장")
KST = ZoneInfo("Asia/Seoul")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")
WEEK = "월화수목금토일"
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "C:/Windows/Fonts/malgun.ttf",
]


def kst_of(date_local, time_local, tz):
    if not date_local or not time_local:
        return None
    t = datetime.datetime.fromisoformat(f"{date_local}T{time_local}").replace(tzinfo=ZoneInfo(tz))
    return t.astimezone(KST).strftime("%Y-%m-%d %H:%M")


def _is_date(v):
    if not isinstance(v, str) or not DATE_RE.match(v):
        return False
    try:
        datetime.date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _is_web(v):
    return isinstance(v, str) and re.match(r"^https?://[^\s]+$", v) is not None


def validate(d):
    errs = []
    if not isinstance(d.get("title"), str) or not d["title"]:
        errs.append("title 필요")
    if not _is_date(d.get("checked")):
        errs.append("checked(확인일)는 YYYY-MM-DD")
    cs = d.get("companies")
    if not isinstance(cs, list) or not cs:
        return errs + ["companies 목록 필요"]
    for c in cs:
        n = c.get("name", "?")
        for f in ("name", "city", "address", "report", "status", "tz"):
            if not isinstance(c.get(f), str) or not c[f]:
                errs.append(f"[{n}] {f} 필요")
        if c.get("status") not in STATUSES:
            errs.append(f"[{n}] status는 {'/'.join(STATUSES)} 중 하나")
        try:
            ZoneInfo(c.get("tz") or "")
        except (ZoneInfoNotFoundError, ValueError):
            errs.append(f"[{n}] tz가 올바른 시간대 이름이 아님: {c.get('tz')}")
            continue
        dl, tl = c.get("date_local"), c.get("time_local")
        if c.get("status") in ("확정", "예정"):
            if not _is_date(dl):
                errs.append(f"[{n}] 확정·예정이면 date_local(YYYY-MM-DD) 필요")
        elif dl is not None or tl is not None:
            errs.append(f"[{n}] 미발표·비상장이면 date_local·time_local은 null")
        if tl is not None and not (isinstance(tl, str) and TIME_RE.match(tl)):
            errs.append(f"[{n}] time_local은 HH:MM 또는 null")
        elif _is_date(dl) and c.get("kst") != kst_of(dl, tl, c["tz"]):
            errs.append(f"[{n}] kst가 계산값과 다름(기대값 {kst_of(dl, tl, c['tz'])})")
        if c.get("last_year") is not None and not _is_date(c["last_year"]):
            errs.append(f"[{n}] last_year는 YYYY-MM-DD 또는 null")
        for f in ("source_url", "ir_url"):
            if not _is_web(c.get(f)):
                errs.append(f"[{n}] {f}는 http(s) 주소")
        if not isinstance(c.get("note", ""), str):
            errs.append(f"[{n}] note는 문자열")
    return errs


def _day(v):
    d = datetime.date.fromisoformat(v)
    return f"{d.month}/{d.day}({WEEK[d.weekday()]})"


def date_text(c):
    """(현지 발표일, 한국시간) 표시 문자열."""
    if c["status"] == "비상장":
        return "-", "실적 미공시"
    if not c.get("date_local"):
        return "미발표", "미발표"
    local = _day(c["date_local"]) + (f" {c['time_local']}" if c.get("time_local") else "")
    if c.get("kst"):
        k = c["kst"]
        kd = datetime.datetime.fromisoformat(k)
        ampm = "오전" if kd.hour < 12 else "오후"
        h = kd.hour if kd.hour <= 12 else kd.hour - 12
        return local, f"{_day(k[:10])} {ampm} {h}시" + (f" {kd.minute}분" if kd.minute else "")
    return local, "시간 미공시"


def find_font():
    return next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)


def build_pdf(d, out, font_path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    pdfmetrics.registerFont(TTFont("KR", font_path))
    navy = colors.HexColor("#1f2d3d")
    st = lambda size, **kw: ParagraphStyle("s", fontName="KR", fontSize=size, leading=size * 1.35, **kw)
    body, small, head = st(8.6), st(7.2, textColor=colors.HexColor("#56606b")), st(8.6, textColor=colors.white)
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=12 * mm, bottomMargin=10 * mm, title=d["title"])
    order = {"확정": 0, "예정": 0, "미발표": 1, "비상장": 2}
    cs = sorted(d["companies"], key=lambda c: (order[c["status"]], c.get("date_local") or "9999", c["name"]))
    rows = [[Paragraph(t, head) for t in ("회사", "본사", "발표 대상", "발표일(현지)", "한국시간", "상태", "비고", "지난해 발표일")]]
    for c in cs:
        local, kst = date_text(c)
        rows.append([
            Paragraph(f"<b>{c['name']}</b>", body),
            Paragraph(f"{c['city']}<br/><font size=7 color='#56606b'>{c['address']}</font>", body),
            Paragraph(c["report"], body), Paragraph(local, body), Paragraph(f"<b>{kst}</b>", body),
            Paragraph(c["status"], body), Paragraph(c.get("note") or "", small),
            Paragraph(_day(c["last_year"]) if c.get("last_year") else "-", body),
        ])
    w = [34, 58, 26, 26, 30, 15, 66, 22]
    tbl = Table(rows, colWidths=[x * mm for x in w], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    sources = "<br/>".join(f"{c['name']}: {c['source_url']}" for c in cs)
    story = [
        Paragraph(d["title"], st(17, textColor=navy)),
        Spacer(1, 2 * mm),
        Paragraph(f"한국시간 기준 · 확인일 {d['checked']} · 각 회사 IR 공시 기준(미발표 회사는 일정 공지 후 갱신)", small),
        Spacer(1, 5 * mm), tbl, Spacer(1, 5 * mm),
        Paragraph("상태: 확정=회사가 날짜를 공지 / 예정=회사가 미리 밝힌 예정일(확정 전) / 미발표=아직 공지 없음", small),
        Spacer(1, 2 * mm),
        Paragraph("출처<br/>" + sources, st(6.4, textColor=colors.HexColor("#56606b"))),
    ]
    doc.build(story)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf")
    ap.add_argument("--font")
    a = ap.parse_args()
    with open(DATA, encoding="utf-8") as f:
        d = json.load(f)
    errs = validate(d)
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    if a.pdf:
        font = a.font or find_font()
        if not font:
            sys.exit("한글 글꼴을 찾지 못함(--font로 지정)")
        build_pdf(d, a.pdf, font)
        print(f"PDF 생성: {a.pdf}")
    else:
        print("OK")


if __name__ == "__main__":
    main()
