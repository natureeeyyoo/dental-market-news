"""data/segments.json(지역별·사업부별 매출) 검증.

사용:
    python scripts/validate_segments.py   # 문제 없으면 OK, 있으면 오류 목록과 exit 1

형식:
{"updated_at": "ISO 시각" | null,
 "companies": [{"code": config/financials.json의 code, "name": "...", "unit": "억원",
                "notes": {"region": "선택", "business": "선택. 예: 사업부별 구분 공시 없음"},
                "region":   [{"period": "2025" | "2025 Q3" | "2025 H1" | "2025 1~3Q",
                              "items": [{"name": "국내", "revenue": 123.4}, ...],
                              "source_url": "https://원문 보고서",
                              "computed": true  # 선택: 누적끼리 뺀 분기값(예: 연간 - 1~3Q)}],
                "business": [ ...같은 형식... ]}]}
"""
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
PERIOD = re.compile(r"^\d{4}( Q[1-4]| H[12]| 1~[234]Q)?$")
TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?([+-]\d{2}:\d{2}|Z)$")


def _url_ok(u):
    if not isinstance(u, str) or not re.match(r"^https?://", u, re.I):
        return False
    return urlsplit(u).netloc.lower() != "news.google.com"


def validate_segments(doc, codes):
    errs = []
    if not isinstance(doc, dict) or not isinstance(doc.get("companies"), list):
        return ["companies 목록이 없음"]
    ua = doc.get("updated_at")
    if ua is not None and not (isinstance(ua, str) and TS.match(ua)):
        errs.append("updated_at은 시간대가 있는 ISO 시각이어야 함")
    seen_codes = set()
    for c in doc["companies"]:
        code = c.get("code") if isinstance(c, dict) else None
        tag = f"[{code}]"
        if code not in codes:
            errs.append(f"{tag} config/financials.json에 없는 회사")
            continue
        if code in seen_codes:
            errs.append(f"{tag} 회사가 두 번 나옴")
        seen_codes.add(code)
        notes = c.get("notes", {})
        if not (isinstance(notes, dict) and set(notes) <= {"region", "business"}
                and all(isinstance(v, str) for v in notes.values())):
            errs.append(f"{tag} notes는 {{region: 글, business: 글}} 형식이어야 함")
        if not isinstance(c.get("unit"), str) or not c["unit"]:
            errs.append(f"{tag} unit(단위)이 필요함")
        for kind in ("region", "business"):
            periods = c.get(kind, [])
            if not isinstance(periods, list):
                errs.append(f"{tag} {kind}는 목록이어야 함")
                continue
            seen_p = set()
            for p in periods:
                pl = p.get("period") if isinstance(p, dict) else None
                where = f"{tag} {kind} {pl}"
                if not (isinstance(pl, str) and PERIOD.match(pl)):
                    errs.append(f"{where}: period 형식은 2025 / 2025 Q3 / 2025 H1 / 2025 1~3Q")
                    continue
                if pl in seen_p:
                    errs.append(f"{where}: 같은 기간이 두 번 나옴")
                seen_p.add(pl)
                if "computed" in p and not isinstance(p["computed"], bool):
                    errs.append(f"{where}: computed는 true/false만 허용")
                if not _url_ok(p.get("source_url")):
                    errs.append(f"{where}: source_url은 원문 보고서의 http(s) 주소여야 함")
                items = p.get("items")
                if not isinstance(items, list) or not items:
                    errs.append(f"{where}: items가 비어 있음")
                    continue
                names = set()
                for it in items:
                    name = it.get("name") if isinstance(it, dict) else None
                    if not isinstance(name, str) or not name.strip():
                        errs.append(f"{where}: 항목 이름이 비어 있음")
                        continue
                    if name in names:
                        errs.append(f"{where}: 항목 '{name}'이 두 번 나옴")
                    names.add(name)
                    v = it.get("revenue")
                    if isinstance(v, bool) or not isinstance(v, (int, float)):
                        errs.append(f"{where}: '{name}' 매출은 숫자여야 함")
    return errs


def main():
    data = json.loads((ROOT / "data/segments.json").read_text(encoding="utf-8"))
    codes = {c["code"] for c in json.loads((ROOT / "config/financials.json").read_text(encoding="utf-8"))["companies"]}
    errs = validate_segments(data, codes)
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    print("OK")


if __name__ == "__main__":
    main()
