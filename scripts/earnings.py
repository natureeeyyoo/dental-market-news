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
MAP = os.path.join(ROOT, "assets", "map-base.json")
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
        for f, lim in (("lat", 90), ("lon", 180)):
            v = c.get(f)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not -lim <= v <= lim:
                errs.append(f"[{n}] {f}(본사 좌표)는 -{lim}~{lim} 숫자")
        if c.get("short") is not None and not (isinstance(c["short"], str) and 0 < len(c["short"]) <= 12):
            errs.append(f"[{n}] short(달력용 짧은 이름)는 12자 이내 문자열")
        if c.get("map_label") not in (None, "left", "right", "below"):
            errs.append(f"[{n}] map_label은 left/right/below 또는 없음")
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


STATUS_COLOR = {"확정": "#1d8a4a", "예정": "#d49a00", "미발표": "#7b8794", "비상장": "#b8c0c8"}


def load_map():
    with open(MAP, encoding="utf-8") as f:
        return json.load(f)


def frame_for(lon):
    """본사 경도로 지도 틀 고르기: 서반구는 북미(na), 그 밖은 유럽(eu)."""
    return "na" if lon < -30 else "eu"


def project(fr, lon, lat):
    """assets/map-base.json 과 같은 등장방형 투영(scripts/build_map_base.py)."""
    lon0, _, _, lat1 = fr["bbox"]
    return (lon - lon0) * fr["k"] * fr["s"], (lat1 - lat) * fr["s"]


def calendar_events(d):
    """{날짜: [(회사, 상태)]}. 한국시간이 있으면 한국 날짜, 없으면 현지 발표일."""
    ev = {}
    for c in d["companies"]:
        if c["status"] not in ("확정", "예정") or not c.get("date_local"):
            continue
        day = (c.get("kst") or c["date_local"])[:10]
        ev.setdefault(day, []).append((c.get("short") or c["name"], c["status"]))
    return ev


def calendar_months(ev):
    return sorted({(int(k[:4]), int(k[5:7])) for k in ev})


def _map_drawing(fr, pins, width_mm, font):
    from reportlab.graphics.shapes import Circle, Drawing, Path, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.units import mm

    sc = width_mm * mm / fr["w"]
    W, H = fr["w"] * sc, fr["h"] * sc
    dr = Drawing(W, H)
    dr.add(Rect(0, 0, W, H, fillColor=colors.HexColor("#eaf2f8"), strokeColor=colors.HexColor("#c9d6e2"), strokeWidth=0.5))
    for d in fr["paths"]:
        p = Path(fillColor=colors.HexColor("#ffffff"), strokeColor=colors.HexColor("#a9b8c6"), strokeWidth=0.35)
        for seg in d.split("Z"):
            if not seg:
                continue
            pts = [tuple(map(float, xy.split(","))) for xy in seg.lstrip("M").split("L")]
            p.moveTo(pts[0][0] * sc, H - pts[0][1] * sc)
            for x, y in pts[1:]:
                p.lineTo(x * sc, H - y * sc)
            p.closePath()
        dr.add(p)
    dr.add(Rect(0, 0, W, H, fillColor=None, strokeColor=colors.HexColor("#c9d6e2"), strokeWidth=0.5))
    for c in pins:
        x, y = project(fr, c["lon"], c["lat"])
        x, y = x * sc, H - y * sc
        dr.add(Circle(x, y, 3.2, fillColor=colors.HexColor(STATUS_COLOR[c["status"]]), strokeColor=colors.white, strokeWidth=0.8))
        below = c.get("map_label") == "below"
        left = not below and (c.get("map_label") == "left" or x > W * 0.75)
        tx = max(x, len(c["name"]) * 6.8 * 0.3) if below else x - 5 if left else x + 5
        dr.add(String(tx, y - 10 if below else y - 2.4, c["name"], fontName=font, fontSize=6.8,
                      fillColor=colors.HexColor("#1f2d3d"), textAnchor="middle" if below else "end" if left else "start"))
    return dr


def _calendar_table(ev, year, month, st, colors, mm, height_mm, width_mm, title):
    """지도와 같은 높이(height_mm)의 한 달 달력. title=False면 월 제목은 위 캡션에 둔다."""
    import calendar as cal
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, Table, TableStyle

    weeks = cal.Calendar(firstweekday=6).monthdayscalendar(year, month)
    head = [[Paragraph(f"<b>{year}년 {month}월</b>", st(8.4))] + [""] * 6] if title else []
    h0 = len(head)
    rows = head + [[Paragraph(w, st(6.8, alignment=1)) for w in "일월화수목금토"]]
    style = [("GRID", (0, h0), (-1, -1), 0.3, colors.HexColor("#d5dde5")),
             ("VALIGN", (0, h0 + 1), (-1, -1), "TOP"), ("BACKGROUND", (0, h0), (-1, h0), colors.HexColor("#f4f7fa")),
             ("VALIGN", (0, h0), (-1, h0), "MIDDLE"),
             ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
             ("LEFTPADDING", (0, 0), (-1, -1), 2), ("RIGHTPADDING", (0, 0), (-1, -1), 2)]
    if title:
        style.append(("SPAN", (0, 0), (-1, 0)))
    for r, wk in enumerate(weeks, start=h0 + 1):
        row = []
        for ci, dnum in enumerate(wk):
            if not dnum:
                row.append("")
                continue
            items = ev.get(f"{year:04d}-{month:02d}-{dnum:02d}", [])
            txt = f"{dnum}" + "".join(f"<br/><font size=5.6 color='{STATUS_COLOR[s]}'><b>{n}</b></font>" for n, s in items)
            row.append(Paragraph(txt, ParagraphStyle("c", fontName="KR", fontSize=6.4, leading=7.2)))
            if items:
                style.append(("BACKGROUND", (ci, r), (ci, r), colors.HexColor("#fff8e1" if all(s == "예정" for _, s in items) else "#e6f5ec")))
        rows.append(row)
    title_h, wd_h = (5.5 if title else 0), 4.6
    week_h = (height_mm - title_h - wd_h) / len(weeks)
    t = Table(rows, colWidths=[width_mm / 7 * mm] * 7,
              rowHeights=([title_h * mm] if title else []) + [wd_h * mm] + [week_h * mm] * len(weeks))
    t.setStyle(TableStyle(style))
    return t


def find_font():
    return next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)


def build_pdf(d, out, font_path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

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
    # 표 너비 = 본문 너비(아래 지도·달력 줄과 같은 폭)
    # 실제 쓸 수 있는 폭: 본문 폭에서 틀(Frame)의 안쪽 여백 6pt×2를 뺀 값. 표·지도 줄·달력이 모두 이 폭을 쓴다
    avail_w, avail_h = doc.width - 12, doc.height - 12
    tbl = Table(rows, colWidths=[x / sum(w) * avail_w for x in w], repeatRows=1)
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), navy),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f7fa")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#d5dde5")),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
    ]))
    m = load_map()
    na = [c for c in cs if frame_for(c["lon"]) == "na"]
    eu = [c for c in cs if frame_for(c["lon"]) == "eu"]
    ev = calendar_events(d)
    months = calendar_months(ev)[:2]
    cap = lambda t: Paragraph(t, small)
    # 지도·달력 셋 다 같은 높이: 북미 지도 너비 84mm 기준
    na_fr, eu_fr = m["frames"]["na"], m["frames"]["eu"]
    map_h = 84 * na_fr["h"] / na_fr["w"]
    eu_w = map_h * eu_fr["w"] / eu_fr["h"]
    one = len(months) == 1
    gap = 4
    cal_w = (avail_w / mm - 84 - eu_w - gap * (1 + len(months))) / max(len(months), 1)
    cal_cells = [_calendar_table(ev, y, mo, st, colors, mm, map_h, cal_w, not one) for y, mo in months] \
        or [cap("공지된 발표일 없음")]
    cal_title = f"발표일 달력 — {months[0][0]}년 {months[0][1]}월" if one else "발표일 달력"
    legend = " ".join(f"<font color='{STATUS_COLOR[s]}'>●</font> {s}" for s in STATUS_COLOR) + \
        " — 확정=회사가 날짜를 공지 / 예정=회사가 미리 밝힌 예정일(확정 전) / 미발표=아직 공지 없음"
    visuals = Table([
        [cap("본사 위치 — 북미"), cap("유럽"), cap(f"<b>{cal_title}</b> (한국 날짜, 시간 미공시면 현지 날짜)")] + [""] * (len(cal_cells) - 1),
        [_map_drawing(m["frames"]["na"], na, 84, "KR"), _map_drawing(m["frames"]["eu"], eu, eu_w, "KR")] + cal_cells,
        [Paragraph(legend, small)] + [""] * (len(cal_cells) + 1),
    ], hAlign="LEFT")
    visuals.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                 ("RIGHTPADDING", (0, 0), (-1, -1), gap * mm), ("RIGHTPADDING", (-1, 0), (-1, -1), 0),
                                 ("SPAN", (2, 0), (-1, 0)), ("SPAN", (0, 2), (-1, 2))]))
    sources = " · ".join(f"{c['name']}: {c['source_url']}" for c in cs)
    story = [
        Paragraph(d["title"], st(16, textColor=navy)),
        Spacer(1, 2 * mm),
        Paragraph(f"한국시간 기준 · 확인일 {d['checked']} · 각 회사 IR 공시 기준(미발표 회사는 일정 공지 후 갱신)", small),
        Spacer(1, 3 * mm), tbl, Spacer(1, 4 * mm), visuals, Spacer(1, 2 * mm),
        Paragraph("출처 — " + sources, st(6.4, textColor=colors.HexColor("#56606b"))),
    ]
    # 내용이 늘어나도 항상 한 장: 넘치면 전체를 비율대로 줄인다
    doc.build([KeepInFrame(avail_w, avail_h, story, mode="shrink")])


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
