"""articles.json 검증: 스키마, 분류, 중복, 기존 항목 불변.

사용법:
    python scripts/validate.py              # 현재 파일만 검사
    python scripts/validate.py --base HEAD  # HEAD 버전과 비교해 기존 항목 변경/삭제도 검사
"""
import argparse
import datetime
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent
DATA = "data/articles.json"
CATEGORIES = "config/categories.json"
REQUIRED = ["id", "title", "date", "source", "url", "summary", "categories", "collected_at"]
TRACKING = {"fbclid", "gclid"}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# 1회 실행에 각각 최대 1건만 허용하는 분류
CAPPED_ONE_PER_RUN = [("AI·기타", "AI 업계 전반"), ("AI·기타", "주요 거시 뉴스"), ("덴탈사업", "학회·전시회")]
# 대표(첫 번째) 분류 기준 1회 상한 — 경쟁사 기사 비중을 늘리려고 정책 기사는 하루 1건까지
PRIMARY_CAPPED_ONE_PER_RUN = [("덴탈사업", "정책")]


def normalize_url(url: str) -> str:
    p = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
    path = p.path.rstrip("/")
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, urlencode(query), ""))


def dedup_key(url: str) -> str:
    """같은 기사인지 판단하는 키: http/https, www., 쿼리 순서 차이를 무시한다.
    (id는 기존 기사와의 호환을 위해 make_id 그대로 두고, 중복 판단에만 쓴다.)"""
    p = urlsplit(normalize_url(url))
    host = p.netloc[4:] if p.netloc.startswith("www.") else p.netloc
    query = urlencode(sorted(parse_qsl(p.query, keep_blank_values=True)))
    return urlunsplit(("", host, p.path, query, "")).lstrip("/")


def make_id(url: str) -> str:
    return hashlib.sha1(normalize_url(url).encode("utf-8")).hexdigest()[:12]


def _valid_date(v) -> bool:
    if not isinstance(v, str) or not DATE_RE.match(v):
        return False
    try:
        datetime.date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _valid_timestamp(v) -> bool:
    """ISO 8601 시각 + 시간대 오프셋 필수 (예: 2026-12-04T07:50:00+09:00)."""
    if not isinstance(v, str):
        return False
    try:
        return datetime.datetime.fromisoformat(v).tzinfo is not None
    except ValueError:
        return False


def _valid_url(v) -> bool:
    p = urlsplit(v) if isinstance(v, str) else None
    return bool(p and p.scheme in ("http", "https") and p.netloc)


def _check_article(a: dict, categories: dict) -> list:
    errs = []
    aid = a.get("id", "?")
    for f in REQUIRED:
        if f not in a or a[f] in (None, "", []):
            errs.append(f"[{aid}] 필수 필드 누락: {f}")
    if errs:
        return errs
    if "manual" in a and not isinstance(a["manual"], bool):
        errs.append(f"[{aid}] manual은 true/false만 허용")
    if "alert" in a and a["alert"] is not True:
        errs.append(f"[{aid}] alert는 true만 허용(해당 없으면 칸을 넣지 않음)")
    if not _valid_url(a["url"]):
        errs.append(f"[{aid}] url은 http(s) 주소만 허용: {a['url'][:60]}")
    elif urlsplit(a["url"]).netloc.lower() == "news.google.com":
        errs.append(f"[{aid}] 구글 뉴스 중계 주소가 아닌 원문 주소를 써야 함: {a['url'][:60]}")
    if not _valid_timestamp(a["collected_at"]):
        errs.append(f"[{aid}] collected_at은 시간대가 있는 ISO 시각이어야 함: {a['collected_at']}")
    if a["id"] != make_id(a["url"]):
        errs.append(f"[{aid}] id가 URL과 맞지 않음 (기대값 {make_id(a['url'])})")
    if not _valid_date(a["date"]):
        errs.append(f"[{aid}] date 형식은 YYYY-MM-DD: {a['date']}")
    for c in a["categories"]:
        cat, sub = c.get("category"), c.get("subcategory")
        if cat not in categories:
            errs.append(f"[{aid}] 허용되지 않은 category: {cat}")
        elif sub not in categories[cat]:
            errs.append(f"[{aid}] 허용되지 않은 subcategory: {cat} > {sub}")
    return errs


UNREAD = "원문 확인 필요"


def _fills_unread_summary(old_a: dict, new_a: dict) -> bool:
    """요약이 "원문 확인 필요"였던 기사에 요약만 채운 경우는 허용(다른 칸은 그대로여야 함)."""
    if old_a.get("summary") != UNREAD:
        return False
    rest = lambda x: {k: v for k, v in x.items() if k != "summary"}
    return rest(old_a) == rest(new_a)


RELATED_MAX = 3
RELATED_NOTE_MAX = 120


def _check_related(articles: list, ids: set) -> list:
    """related: 이미 있는 다른 기사와의 연관. [{"id": 기존 기사 id, "note": 어떤 관계인지 한 줄}] 1~3개."""
    errs = []
    for a in articles:
        if "related" not in a:
            continue
        aid, rel = a.get("id"), a["related"]
        if not isinstance(rel, list) or not 1 <= len(rel) <= RELATED_MAX:
            errs.append(f"[{aid}] related는 1~{RELATED_MAX}개 목록이어야 함(없으면 칸을 넣지 않음)")
            continue
        for r in rel:
            if not isinstance(r, dict) or not isinstance(r.get("note"), str) \
                    or not 0 < len(r["note"].strip()) <= RELATED_NOTE_MAX:
                errs.append(f"[{aid}] related 항목은 id와 note(1~{RELATED_NOTE_MAX}자)가 있어야 함")
            elif r.get("id") == aid or r.get("id") not in ids:
                errs.append(f"[{aid}] related id가 다른 기존 기사가 아님: {r.get('id')}")
    return errs


def validate(new: dict, old, categories: dict) -> list:
    errs = []
    articles = new.get("articles")
    if not isinstance(articles, list):
        return ["articles 목록이 없음"]
    lu = new.get("last_updated")
    if lu is not None and not _valid_timestamp(lu):
        errs.append(f"last_updated는 시간대가 있는 ISO 시각이어야 함: {lu}")
    lr = new.get("last_run")
    if lr is not None and not _valid_timestamp(lr):
        errs.append(f"last_run은 시간대가 있는 ISO 시각이어야 함: {lr}")
    ss = new.get("source_status", {})
    if not isinstance(ss, dict):
        errs.append("source_status는 {매체명: {...}} 형식이어야 함")
    else:
        for name, st in ss.items():
            if not (isinstance(st, dict) and _valid_date(st.get("failing_since"))
                    and isinstance(st.get("fails"), int) and st["fails"] >= 1):
                errs.append(f"source_status[{name}]에는 failing_since(YYYY-MM-DD)와 fails(1 이상)가 있어야 함")
            elif "known_blocked" in st and not (st["known_blocked"] is True and _valid_date(st.get("checked"))):
                errs.append(f"source_status[{name}]의 known_blocked는 true, checked는 YYYY-MM-DD여야 함")
    seen = set()
    seen_keys = {}
    for a in articles:
        errs += _check_article(a, categories)
        aid = a.get("id")
        if aid in seen:
            errs.append(f"[{aid}] 중복 id")
        seen.add(aid)
        if isinstance(a.get("url"), str):
            key = dedup_key(a["url"])
            if key in seen_keys and seen_keys[key] != aid:
                errs.append(f"[{aid}] 같은 기사가 이미 있음 (주소 표기만 다름): {seen_keys[key]}")
            seen_keys.setdefault(key, aid)

    errs += _check_related(articles, seen)

    old_arts = {a["id"]: a for a in (old or {}).get("articles", [])}
    new_arts = {a.get("id"): a for a in articles}
    for aid, a in old_arts.items():
        if aid not in new_arts:
            errs.append(f"[{aid}] 기존 기사가 삭제됨")
        elif new_arts[aid] != a and not _fills_unread_summary(a, new_arts[aid]):
            errs.append(f"[{aid}] 기존 기사가 수정됨")

    if old is None:
        return errs  # 비교 기준이 없으면 1회 상한 검사는 하지 않는다
    # 사용자가 직접 추가 요청한 기사(manual: true)는 1회 상한에서 제외
    added = [a for a in articles if a.get("id") not in old_arts and a.get("manual") is not True]
    for capped in CAPPED_ONE_PER_RUN:
        n = sum(
            1 for a in added
            if any((c.get("category"), c.get("subcategory")) == capped for c in a.get("categories", []))
        )
        if n > 1:
            errs.append(f"{capped[1]} 기사는 1회 최대 1건 (이번 {n}건)")
    for capped in PRIMARY_CAPPED_ONE_PER_RUN:
        n = sum(1 for a in added if a.get("categories")
                and (a["categories"][0].get("category"), a["categories"][0].get("subcategory")) == capped)
        if n > 1:
            errs.append(f"대표 분류가 {capped[1]}인 기사는 1회 최대 1건 (이번 {n}건)")
    return errs


def _load_base(ref: str):
    try:
        out = subprocess.run(["git", "show", f"{ref}:{DATA}"], cwd=ROOT,
                             capture_output=True, check=True)
    except subprocess.CalledProcessError:
        return None  # 이전 버전이 없으면(첫 커밋) 비교 생략
    return json.loads(out.stdout.decode("utf-8"))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔에서도 한글 제목 출력
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="비교할 git ref (예: HEAD)")
    ap.add_argument("--id", metavar="URL", help="URL의 기사 id만 출력")
    ap.add_argument("--recent", type=int, metavar="DAYS", help="최근 N일 기사 날짜·출처·제목만 출력(중복 확인용)")
    args = ap.parse_args()
    new = json.loads((ROOT / DATA).read_text(encoding="utf-8"))
    if args.id:
        print(make_id(args.id))
        key = dedup_key(args.id)
        for a in new["articles"]:
            if dedup_key(a["url"]) == key:
                print(f"DUPLICATE {a['id']} {a['date']} {a['title']}")
        return 0
    if args.recent is not None:
        since = (datetime.date.today() - datetime.timedelta(days=args.recent)).isoformat()
        for a in new["articles"]:
            if a.get("date", "") >= since:
                print(a["date"], a["source"], a["title"], sep=" | ")
        return 0
    cats = json.loads((ROOT / CATEGORIES).read_text(encoding="utf-8"))
    old = _load_base(args.base) if args.base else None
    errs = validate(new, old, cats)
    for e in errs:
        print(e)
    print("OK" if not errs else f"오류 {len(errs)}건")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
