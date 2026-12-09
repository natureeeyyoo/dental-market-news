# 덴탈 시장·경쟁사 뉴스

덴탈 시장과 경쟁사 주요 기사를 매일 아침 모아 요약하는 대시보드입니다. 평일(월~금) 07:30(KST)에 클라우드 예약 작업이 새 기사 약 5건을 추가하고, 기사는 지워지지 않고 계속 쌓입니다.

- 기사 데이터: `data/articles.json`
- 분류 목록: `config/categories.json`, 검색어: `config/keywords.md`
- 예약 작업 지시서: `routine/PROMPT.md`
- 검증: `python scripts/validate.py --base HEAD` (테스트: `python -m unittest discover -s tests`)

**배포:** main에 올라오면 GitHub Actions(`.github/workflows/pages.yml`)가 테스트와 데이터 검증을 통과한 경우에만 사이트에 배포합니다. 실패하면 사이트는 직전 버전을 유지합니다.

**수동 수정:** 요약이 잘못된 기사는 해당 항목의 `summary`를 고치거나 `"hidden": true`를 넣어 숨깁니다. 기존 기사를 바꾸는 커밋은 메시지에 `[수동수정]`을 넣어야 배포 검증의 '기존 기사 불변' 비교를 건너뜁니다(나머지 검사는 그대로 적용).

## 주가·재무 페이지 (`finance.html`)
- 주가: `scripts/fetch_market.py`가 국내 상장사는 네이버증권, 해외 상장사는 Yahoo Finance에서 최근 1년 일별 종가를 받아 `data/market.json`에 저장한다. 대상 회사는 `config/market.json`.
- 평일 07:00 KST에 `Validate and deploy` 워크플로가 주가를 갱신·커밋한 뒤 배포한다(Actions 탭에서 수동 실행도 가능). Claude 사용량은 들지 않는다.
- 한 회사가 실패하면 그 회사는 직전 데이터를 유지한다. 모두 실패하면 파일을 바꾸지 않는다.
- 재무(매출·매출원가율·영업이익·영업이익률): `scripts/fetch_financials.py`가 국내 6곳은 DART(비밀값 DART_API_KEY), 미국 4곳은 SEC(비밀값 SEC_USER_AGENT)에서 받는다. Straumann·Angelalign은 반기 보고만 해서 `data/financials_manual.json`에 보고서 값을 출처와 함께 직접 적는다(새 보고서가 나오면 추가). 4분기는 연간 − 1~3분기 누적 계산값(* 표시).

## 조사 아카이브 (`research.html`)
- 올리기: 페이지의 "+ 조사 추가" → GitHub 양식(회사·주제 체크, 새 주제 직접 입력, 메모, 파일 끌어다 놓기, 링크). 저장소 주인이 올린 글만 `pages.yml`의 `issue_data` 잡이 `scripts/process_issue.py`로 `data/research.json`에 반영하고 배포한다(1~2분). 새 주제는 양식 선택지에 자동 추가.
- 고치기: 그 이슈를 편집. 삭제: 이슈 본문의 "삭제" 체크(해제하면 복구). 이슈를 닫아도 삭제, 다시 열면 복구.
- 첨부 파일은 공개된다. 민감 자료는 드라이브 링크로.

## 기사 메모
- 기본: 기사 카드의 "메모" → 이 브라우저(localStorage `dmn-notes`)에만 저장. 검색에 포함. 화면 아래 "메모 내보내기/불러오기"로 기기 간 이동.
- 공유: 메모 편집 중 "사이트에 공유 저장" → `add-note.yml` 양식 → `data/notes.json`(공개). 삭제는 "삭제" 체크.
- 검사: `tests/memo_check.js`를 대시보드 미리보기에서 `<script>`로 불러오면 `window.memoCheck`가 빈 배열이어야 한다.
