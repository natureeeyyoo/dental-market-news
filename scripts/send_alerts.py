"""관심 주제 기사 메일 알림.

이번 push로 새로 들어온 기사 중 `alert: true` 표시가 붙은 것을 모아 메일 1통으로 보낸다.
관심 주제 목록은 저장소에 두지 않는다(수집 예약 작업 지시문에만 있음). 받는 주소와
발송 계정은 GitHub Secrets(ALERT_SMTP_USER, ALERT_SMTP_PASSWORD, ALERT_TO)에서만 읽는다.

사용: python scripts/send_alerts.py --base <이전 커밋>
"""
import argparse
import json
import os
import smtplib
import subprocess
import sys
from email.message import EmailMessage

SITE = "https://natureeeyyoo.github.io/dental-market-news/"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


def new_alerts(new: dict, old) -> list:
    """old에 없던 기사 중 alert가 true인 것(날짜 최신순)."""
    old_ids = {a.get("id") for a in (old or {}).get("articles", [])}
    items = [a for a in new.get("articles", []) if a.get("alert") is True and a.get("id") not in old_ids]
    return sorted(items, key=lambda a: a.get("date", ""), reverse=True)


def build_message(items: list, sender: str, to: str, today: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"[덴탈 뉴스] 관심 주제 기사 {len(items)}건 ({today})"
    msg["From"] = sender
    msg["To"] = to
    lines = [f"관심 주제와 관련된 새 기사 {len(items)}건입니다.", ""]
    for i, a in enumerate(items, 1):
        cats = ", ".join(f"{c['category']} > {c['subcategory']}" for c in a.get("categories", []))
        lines += [
            f"{i}. {a['title']}",
            f"   {a.get('date', '')} · {a.get('source', '')} · {cats}",
            f"   {a.get('summary', '')}",
            f"   원문: {a['url']}",
            "",
        ]
    lines += [f"대시보드: {SITE}"]
    msg.set_content("\n".join(lines))
    return msg


def load_base(rev: str):
    try:
        out = subprocess.run(["git", "show", f"{rev}:data/articles.json"],
                             capture_output=True, check=True).stdout
        return json.loads(out.decode("utf-8"))
    except (subprocess.CalledProcessError, ValueError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--today", default="")
    ap.add_argument("--test", action="store_true", help="최근 기사 2건으로 시험 메일 발송")
    args = ap.parse_args()

    with open("data/articles.json", encoding="utf-8") as f:
        new = json.load(f)
    if args.test:
        items = sorted(new.get("articles", []), key=lambda a: a.get("collected_at", ""), reverse=True)[:2]
    else:
        old = load_base(args.base)
        if old is None:
            print("이전 기사 목록을 읽지 못해 알림을 건너뜀")
            return 0
        items = new_alerts(new, old)
    if not items:
        print("새 알림 기사 없음")
        return 0

    user, pw, to = (os.environ.get(k, "") for k in ("ALERT_SMTP_USER", "ALERT_SMTP_PASSWORD", "ALERT_TO"))
    if not (user and pw and to):
        print(f"::warning::알림 기사 {len(items)}건이 있지만 메일 설정(Secrets)이 없어 보내지 않음")
        return 0
    pw = pw.replace(" ", "")  # 앱 비밀번호를 띄어쓰기 포함해 붙여 넣어도 되게
    msg = build_message(items, user, to, args.today)
    if args.test:
        msg.replace_header("Subject", "[시험] " + msg["Subject"])
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=30) as s:
        s.login(user, pw)
        s.send_message(msg)
    print(f"알림 메일 발송: {len(items)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
