"""조사 추가·기사 메모·기사 숨김 양식(이슈)을 data/research.json, notes.json, hidden.json 에 반영한다.

GitHub Actions 의 issues 이벤트에서 실행한다. 이슈 본문은 셸에 넣지 않고 이벤트 JSON 파일에서 직접 읽는다.
저장소 주인이 올린 이슈만 처리한다. 삭제 = 본문 "삭제" 체크 또는 이슈 닫힘, 복구 = 체크 해제 또는 다시 열기.
기사 숨김은 이슈를 닫아도 유지되고, "숨김 해제" 체크로만 다시 보이게 한다.
표준 라이브러리만 쓴다.
"""
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))
RESEARCH_LABEL, NOTE_LABEL, HIDE_LABEL = "조사추가", "기사메모", "기사숨김"
ARTICLE_ID = re.compile(r"^[0-9a-f]{12}$")
FORM = Path(".github") / "ISSUE_TEMPLATE" / "add-research.yml"
ATTACH_PREFIX = "https://github.com/user-attachments/"


# --- 본문 읽기 -------------------------------------------------------------
def parse_sections(body):
    """'### 제목' 단위로 나눈다. 빈 칸(_No response_)은 빈 문자열."""
    out, key, buf = {}, None, []
    for line in (body or "").replace("\r\n", "\n").split("\n"):
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            if key is not None:
                out[key] = "\n".join(buf).strip()
            key, buf = m.group(1), []
        elif key is not None:
            buf.append(line)
    if key is not None:
        out[key] = "\n".join(buf).strip()
    return {k: ("" if v == "_No response_" else v) for k, v in out.items()}


def checked(text):
    return [m.group(1).strip() for m in re.finditer(r"^- \[[xX]\]\s+(.+)$", text or "", re.M)]


def split_list(text):
    seen, out = set(), []
    for part in re.split(r"[,\n]", text or ""):
        v = " ".join(part.split())
        if v and v.casefold() not in seen:
            seen.add(v.casefold())
            out.append(v)
    return out


ATTACH_RE = re.compile(
    r'<img\b[^>]*>'                                             # 붙여 넣은 이미지 태그
    r'|!?\[([^\]]*)\]\((https://github\.com/user-attachments/[^)\s]+)\)'  # [이름](주소), ![이름](주소)
    r'|(https://github\.com/user-attachments/[^\s"\'<>)]+)')    # 주소만


def extract_files(text):
    """첨부(GitHub user-attachments) 목록. 태그·마크다운·맨 주소 모두 순서대로 인식한다."""
    out = []
    for m in ATTACH_RE.finditer(text or ""):
        if m.group(0).startswith("<img"):
            src = re.search(r'src="(https://github\.com/user-attachments/[^"]+)"', m.group(0))
            alt = re.search(r'alt="([^"]*)"', m.group(0))
            if not src:
                continue
            name, url = (alt.group(1) if alt else "") or "이미지", src.group(1)
        elif m.group(2):
            name, url = m.group(1).strip() or "이미지", m.group(2)
        else:
            url = m.group(3)
            name = url.rsplit("/", 1)[-1]
        if not any(f["url"] == url for f in out):
            out.append({"name": name, "url": url})
    return out


def strip_attachments(text):
    return "\n".join(l for l in ATTACH_RE.sub("", text or "").split("\n") if l.strip()).strip()


def extract_links(text):
    out = []
    for line in (text or "").split("\n"):
        m = re.search(r"https?://[^\s<>()\[\]]+", line)
        if m and m.group(0) not in out:
            out.append(m.group(0))
    return out


def _kst_date(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).date().isoformat()


def _date_or(text, fallback):
    try:
        return dt.date.fromisoformat((text or "").strip()).isoformat()
    except ValueError:
        return fallback


def parse_research(issue):
    s = parse_sections(issue.get("body"))
    if not s:  # 양식 없이 빈 이슈로 올린 경우: 본문 전체를 메모·첨부로 본다
        body = issue.get("body") or ""
        s = {"메모": strip_attachments(body), "첨부 파일": body, "링크": strip_attachments(body)}
    companies = split_list("\n".join(checked(s.get("회사", "")) + [s.get("회사 직접 입력", "")]))
    topics = split_list("\n".join(checked(s.get("주제", "")) + [s.get("새 주제", "")]))
    return {
        "id": issue["number"], "title": " ".join(issue.get("title", "").split()),
        "date": _date_or(s.get("조사일"), _kst_date(issue["created_at"])),
        "companies": companies, "topics": topics, "memo": s.get("메모", ""),
        "files": extract_files(s.get("첨부 파일", "")),
        "links": [u for u in extract_links(s.get("링크", "")) if not u.startswith(ATTACH_PREFIX)],
        "deleted": bool(checked(s.get("삭제", ""))), "issue_url": issue["html_url"],
    }


def parse_note(issue):
    s = parse_sections(issue.get("body"))
    return {"article_id": s.get("기사 ID", "").strip(), "text": s.get("메모", ""),
            "deleted": bool(checked(s.get("삭제", ""))), "date": _kst_date(issue["created_at"]),
            "issue": issue["number"], "issue_url": issue["html_url"]}


def parse_hide(issue):
    s = parse_sections(issue.get("body"))
    return {"article_id": s.get("기사 ID", "").strip(), "title": s.get("기사 제목", "").strip(),
            "reason": s.get("숨기는 이유", "").strip(), "unhide": bool(checked(s.get("숨김 해제", ""))),
            "date": _kst_date(issue["created_at"]), "issue": issue["number"], "issue_url": issue["html_url"]}


# --- 데이터 반영 -----------------------------------------------------------
def apply_hide(doc, h):
    hidden = dict(doc.get("hidden", {}))
    if h["unhide"]:
        hidden.pop(h["article_id"], None)
    else:
        hidden[h["article_id"]] = {k: h[k] for k in ("title", "reason", "date", "issue", "issue_url")}
    return {**doc, "hidden": hidden}


def apply_research(doc, item, removed):
    items = [i for i in doc.get("items", []) if i["id"] != item["id"]]
    if not removed:
        items.append({k: v for k, v in item.items() if k != "deleted"})
    items.sort(key=lambda i: (i["date"], i["id"]), reverse=True)
    return {**doc, "items": items}


def apply_note(doc, note, removed):
    notes = {}
    for aid, lst in doc.get("notes", {}).items():
        keep = [n for n in lst if n["issue"] != note["issue"]]
        if keep:
            notes[aid] = keep
    if not removed and note["article_id"] and note["text"]:
        notes.setdefault(note["article_id"], []).append(
            {k: note[k] for k in ("issue", "text", "date", "issue_url")})
    return {**doc, "notes": notes}


def _label_value(raw):
    raw = raw.strip()
    if raw.startswith('"'):
        try:
            return json.loads(raw)
        except ValueError:
            return raw
    return raw.strip("'")


def add_topics_to_form(yml, new):
    """주제 체크박스 선택지 끝에 새 주제를 붙인다(공백·대소문자만 다른 것은 건너뜀).
    새 주제는 항상 큰따옴표 문자열(JSON 표기 = 올바른 YAML)로 써서 [ - : # 같은 글자가 있어도 양식이 깨지지 않게 한다."""
    lines = yml.split("\n")
    prefix = "        - label: "
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "id: topics")
    except StopIteration:
        return yml
    end, existing = start, set()
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("  - type:"):
            break
        if lines[i].startswith(prefix):
            end = i
            existing.add(_label_value(lines[i][len(prefix):]).casefold())
    add = []
    for t in new:
        t = " ".join(t.split())
        if t and t.casefold() not in existing:
            existing.add(t.casefold())
            add.append(prefix + json.dumps(t, ensure_ascii=False))
    return "\n".join(lines[:end + 1] + add + lines[end + 1:]) if add else yml


def _load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _save(p, doc):
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def handle(event, owner, root=ROOT):
    """이벤트 하나를 반영하고 결과 한 줄을 돌려준다. 처리 대상이 아니면 빈 문자열."""
    issue = event.get("issue") or {}
    labels = {l.get("name") for l in issue.get("labels", [])}
    if (issue.get("user") or {}).get("login") != owner or not labels & {RESEARCH_LABEL, NOTE_LABEL, HIDE_LABEL}:
        return ""
    closed = event.get("action") == "closed" or issue.get("state") == "closed"
    now = dt.datetime.now(KST).isoformat(timespec="minutes")
    if HIDE_LABEL in labels:
        h = parse_hide(issue)
        if not ARTICLE_ID.match(h["article_id"]):
            return "반영하지 못했습니다: 기사 ID가 올바르지 않습니다(숨기기 버튼으로 연 양식을 쓰세요)."
        p = root / "data" / "hidden.json"
        doc = apply_hide(_load(p, {"hidden": {}}), h)
        doc["updated_at"] = now
        _save(p, doc)
        if h["unhide"]:
            return "숨김을 풀었습니다. 1~2분 뒤 다시 보입니다."
        return "모든 사람에게서 숨겼습니다(1~2분 뒤 반영). 되돌리려면 이 글을 편집해 '숨김 해제'를 체크하세요."
    if RESEARCH_LABEL in labels:
        item = parse_research(issue)
        removed = item["deleted"] or closed
        p = root / "data" / "research.json"
        doc = apply_research(_load(p, {"topics": [], "items": []}), item, removed)
        new_topics = [] if removed else [t for t in item["topics"]
                                         if t.casefold() not in {x.casefold() for x in doc.get("topics", [])}]
        doc["topics"] = doc.get("topics", []) + new_topics
        doc["updated_at"] = now
        _save(p, doc)
        if new_topics and (root / FORM).exists():
            f = root / FORM
            f.write_text(add_topics_to_form(f.read_text(encoding="utf-8"), new_topics), encoding="utf-8", newline="\n")
        if removed:
            return "조사 아카이브에서 뺐습니다. 되살리려면 '삭제' 체크를 풀거나 이슈를 다시 여세요."
        extra = f" 새 주제 {', '.join(new_topics)}를 양식 선택지에 추가했습니다." if new_topics else ""
        return f"조사 아카이브에 반영했습니다(1~2분 뒤 사이트에 보입니다).{extra}"
    note = parse_note(issue)
    if not note["article_id"]:
        return "반영하지 못했습니다: 기사 ID가 비어 있습니다."
    removed = note["deleted"] or closed
    p = root / "data" / "notes.json"
    doc = apply_note(_load(p, {"notes": {}}), note, removed)
    doc["updated_at"] = now
    _save(p, doc)
    return "공유 메모를 지웠습니다." if removed else "공유 메모를 반영했습니다(1~2분 뒤 사이트에 보입니다)."


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    msg = handle(event, os.environ.get("REPO_OWNER", ""))
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"changed={'true' if msg and not msg.startswith('반영하지') else 'false'}\n")
            fh.write(f"message={msg}\n")
    print(msg or "처리 대상 아님")
    return 0


if __name__ == "__main__":
    sys.exit(main())
