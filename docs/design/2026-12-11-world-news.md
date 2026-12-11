# 국가별 뉴스 탭 구현 계획

**목표:** 설계서(`2026-12-11-world-news-design.md`)의 국가별 뉴스 탭, 검증, 예약 작업 만들기.
**실행:** 사용자가 "만들어줘"로 바로 진행을 요청함 → 이 세션에서 직접 구현(inline).

## 공통 제약
- 그룹·나라 이름은 설계서 그대로. 중동은 나라 하나처럼 취급.
- 주제 6개: 무역·관세, 환율·금융, 의료·인허가, 정치·안보, 경제 전반, 주요 일반 뉴스.
- 1회 실행 새 항목 ≤5, `주요 일반 뉴스` ≤1. 기존 항목 불변. URL은 http(s), news.google.com 금지.
- 페이지는 textContent만, CSP `script-src 'self'`, 파일을 바꾸면 `?v=N` 올림.

## 검토 초점
1. 같은 기사 주소가 http/https·www 차이로 두 번 들어옴 → 중복으로 막아야 함(`dedup_key` 재사용).
2. 나라는 맞는데 그룹이 틀림(예: 일본을 A로) → 오류.
3. `world.json`이 처음 만들어지는 커밋(이전 버전 없음) → 비교 생략하고 통과.
4. 항목 0건일 때 화면 → "아직 기사가 없습니다" 안내.
5. 예약 작업이 `last_run`만 바꾸고 항목 0건 → 통과.

## 작업 1: 국가 목록과 검증
- 만들 파일: `config/countries.json` `{"groups": {"A": [...], "B": [...], "C": [...]}, "topics": [...]}`, `scripts/validate_world.py`, `tests/test_world.py`, `data/world.json` `{"last_updated": null, "last_run": null, "items": []}`
- `validate_world(new: dict, old: dict|None, cfg: dict) -> list[str]`
  - 필수 칸: id, date, collected_at, country, group, topic, title, source, url, summary.
  - id == `make_id(url)` (validate.py의 것을 가져다 씀).
- CLI: `python scripts/validate_world.py [--base REF]`. 통과하면 OK, 아니면 오류를 출력하고 종료 코드 1.
- 테스트(먼저 실패 확인):
  - 정상 통과
  - 모르는 나라
  - 그룹 불일치
  - 모르는 주제
  - 구글 뉴스 주소
  - 중복(dedup_key)
  - 새 항목 6건 → 오류
  - 주요 일반 뉴스 2건 → 오류
  - 기존 항목 수정·삭제 → 오류
  - old=None 통과
- `pages.yml`의 검증 단계에 `--base "$BEFORE"`로 같은 방식의 호출을 추가한다.

## 작업 2: 화면
- `world.html`, `world.js` 만들기. 필터는 그룹 칩(A/B/C), 나라 칩(선택된 그룹의 나라만 표시, 기사 있는 나라만), 주제 칩. 목록은 날짜 내림차순.
- 카드 구성: 그룹 배지, 나라, 주제, 제목 링크, 출처·날짜, 요약.
- 모든 페이지 상단 메뉴에 "국가별 뉴스"를 추가하고, `style.css`에 `.wn-*` 스타일을 추가한다. 버전은 style v=20.
- 확인: 로컬 미리보기에 임시 데이터를 넣어 필터와 0건 안내를 확인한 뒤 원래대로 되돌린다.

## 작업 3: 지시서와 예약 작업
- `routine/WORLD.md`:
  - 시작 시각 기록 → 기존 항목 확인 → 후보 찾기 → 고르기 → 원문 읽고 요약 → 저장 → 검증 → 커밋·push → 실패 알림.
  - 후보는 그룹별 검색 묶음과 구글 뉴스 RSS에서 찾는다.
  - 커밋 메시지: `data: 국가별 뉴스 갱신 YYYY-MM-DD`.
- `CLAUDE.md`의 "무엇이 어디서 도는가" 표에 한 줄 추가한다.
- 예약 작업: cron `0 22 * * 0-4`, Sonnet, 저장소 natureeeyyoo/dental-market-news, MCP 연결 없음. 만든 뒤 한 번 실행해 결과를 확인한다.
