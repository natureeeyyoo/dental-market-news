"""world.json(국가별 뉴스) 검증: 스키마, 나라·그룹·주제, 중복, 1회 상한, 기존 항목 불변.

사용법:
    python scripts/validate_world.py              # 현재 파일만 검사
    python scripts/validate_world.py --base HEAD  # 이전 버전과 비교(새 항목 상한, 기존 항목 변경·삭제 금지)
    python scripts/validate_world.py --id URL     # id 계산 + 중복 확인
    python scripts/validate_world.py --recent 14  # 최근 항목 목록
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import _valid_date, _valid_timestamp, _valid_url, dedup_key, make_id  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = "data/world.json"
CONFIG = "config/countries.json"
REQUIRED = ["id", "date", "collected_at", "country", "group", "topic", "title", "source", "url", "summary"]
MAX_NEW = 5
MAX_IMPLICATION = 200  # 당사 시사점(선택): 짧은 한두 문장
GENERAL = "주요 일반 뉴스"


def validate_world(new: dict, old, cfg: dict) -> list:
    errs = []
    group_of = {c: g for g, cs in cfg["groups"].items() for c in cs}
    for k in ("last_updated", "last_run"):
        if new.get(k) is not None and not _valid_timestamp(new[k]):
            errs.append(f"{k}: 시간대가 있는 ISO 시각이어야 함")
    items = new.get("items")
    if not isinstance(items, list):
        return errs + ["items 목록이 없음"]
    seen_id, seen_key = set(), set()
    for i, a in enumerate(items):
        where = f"items[{i}]"
        miss = [k for k in REQUIRED if not a.get(k)]
        if miss:
            errs.append(f"{where}: 빈 칸 {miss}")
            continue
        url = a["url"]
        if not _valid_url(url):
            errs.append(f"{where}: url은 http(s) 주소여야 함")
            continue
        if urlsplit(url).netloc.lower().endswith("news.google.com"):
            errs.append(f"{where}: 구글 뉴스 중계 주소가 아닌 원문 주소를 써야 함")
        if a["id"] != make_id(url):
            errs.append(f"{where}: id가 url과 맞지 않음(make_id)")
        if a["country"] not in group_of:
            errs.append(f"{where}: 목록에 없는 나라 '{a['country']}'")
        elif a["group"] != group_of[a["country"]]:
            errs.append(f"{where}: {a['country']}는 {group_of[a['country']]}그룹")
        if a["topic"] not in cfg["topics"]:
            errs.append(f"{where}: 모르는 주제 '{a['topic']}'")
        if not _valid_date(a["date"]):
            errs.append(f"{where}: date는 YYYY-MM-DD")
        if not _valid_timestamp(a["collected_at"]):
            errs.append(f"{where}: collected_at은 시간대가 있는 ISO 시각")
        imp = a.get("implication")
        if imp is not None and (not isinstance(imp, str) or not imp.strip() or len(imp) > MAX_IMPLICATION):
            errs.append(f"{where}: implication은 {MAX_IMPLICATION}자 이하 문자열")
        key = dedup_key(url)
        if a["id"] in seen_id or key in seen_key:
            errs.append(f"{where}: 중복 기사 {url}")
        seen_id.add(a["id"]); seen_key.add(key)

    if old is not None:
        new_by_id = {a.get("id"): a for a in items}
        old_ids = set()
        for a in old.get("items", []):
            old_ids.add(a["id"])
            if a["id"] not in new_by_id:
                errs.append(f"기존 항목 삭제됨: {a['id']} {a.get('title')}")
            elif new_by_id[a["id"]] != a and not _adds_implication(a, new_by_id[a["id"]]):
                errs.append(f"기존 항목 변경됨: {a['id']} {a.get('title')}")
        added = [a for a in items if a.get("id") not in old_ids]
        if len(added) > MAX_NEW:
            errs.append(f"새 항목 {len(added)}건 — 1회 최대 {MAX_NEW}건")
        if sum(a.get("topic") == GENERAL for a in added) > 1:
            errs.append(f"'{GENERAL}'는 1회 최대 1건")
    return errs


def _adds_implication(old_a: dict, new_a: dict) -> bool:
    """기존 항목에 없던 implication을 한 번 채우는 변경만 허용한다."""
    return "implication" not in old_a and {k: v for k, v in new_a.items() if k != "implication"} == old_a


def _load_base(ref: str):
    try:
        out = subprocess.run(["git", "show", f"{ref}:{DATA}"], cwd=ROOT, capture_output=True, check=True)
    except subprocess.CalledProcessError:
        return None  # 이전 버전에 파일이 없으면 비교 생략
    return json.loads(out.stdout.decode("utf-8"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="비교할 git ref (예: HEAD)")
    ap.add_argument("--id", metavar="URL", help="URL의 id 출력, 이미 있으면 DUPLICATE 줄도 출력")
    ap.add_argument("--recent", type=int, metavar="DAYS", help="최근 N일 항목의 날짜·나라·제목 출력(같은 사건 확인용)")
    args = ap.parse_args()
    new = json.loads((ROOT / DATA).read_text(encoding="utf-8"))
    if args.id:
        print(make_id(args.id))
        key = dedup_key(args.id)
        for a in new["items"]:
            if dedup_key(a["url"]) == key:
                print(f"DUPLICATE {a['id']} {a['date']} {a['title']}")
        return 0
    if args.recent is not None:
        import datetime
        since = (datetime.date.today() - datetime.timedelta(days=args.recent)).isoformat()
        for a in new["items"]:
            if a.get("date", "") >= since:
                print(a["date"], a["country"], a["topic"], a["title"], sep=" | ")
        return 0
    cfg = json.loads((ROOT / CONFIG).read_text(encoding="utf-8"))
    errs = validate_world(new, _load_base(args.base) if args.base else None, cfg)
    for e in errs:
        print(e)
    print("OK" if not errs else f"오류 {len(errs)}건")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
