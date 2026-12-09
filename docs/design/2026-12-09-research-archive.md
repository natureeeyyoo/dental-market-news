# 조사 아카이브 · 기사 메모 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 조사 자료를 GitHub 양식으로 올려 회사·주제별로 찾는 아카이브 페이지와, 기사별 메모(기본 브라우저 저장, 선택 시 사이트 공유)를 추가한다.

**Architecture:** 양식(이슈) → `pages.yml`의 `issues` 이벤트 잡이 `scripts/process_issue.py`로 `data/research.json`·`data/notes.json`을 갱신·커밋 → 같은 실행에서 검증·배포. 화면은 정적 JS(`research.js`, `app.js`)가 JSON을 읽어 그린다.

**Tech Stack:** Python 3.12 표준 라이브러리, unittest, 바닐라 JS(CSP `script-src 'self'`), GitHub Actions, GitHub issue forms.

**Spec:** `docs/superpowers/specs/2026-12-09-research-archive-design.md`

## Global Constraints
- 저장소: `dental-market-news` (repo root 기준 경로). 화면은 `textContent`만, 외부 스크립트 없음, 자산 링크 `?v=N` 올림.
- 처리 대상: 라벨 `조사추가`(조사) / `기사메모`(공유 메모), **이슈 작성자 = 저장소 주인(`github.repository_owner`)** 일 때만.
- 이슈 본문은 셸에 넣지 않는다. 파이썬이 `$GITHUB_EVENT_PATH` JSON을 읽는다.
- 삭제 = 본문 "삭제" 체크박스 체크 또는 이슈 닫힘. 복구 = 체크 해제/다시 열기.
- Claude 사용량을 쓰지 않는다(Actions 스크립트만).
- 첨부 파일은 공개된다 — 양식·페이지에 안내 문구.

## Review Focus
1. 양식 빈 칸은 GitHub이 `_No response_`로 채운다 → 빈 값으로 처리 (Task 1 테스트).
2. 저장소 주인이 아닌 사람이 `조사추가` 라벨을 단 이슈 → 아무것도 바꾸지 않음 (Task 2 테스트).
3. 같은 이슈를 여러 번 편집 → 항목 1개만 유지·덮어쓰기 (Task 2 테스트).
4. 첨부 링크가 아닌 일반 http 링크·`javascript:` 주소 → 링크는 http(s)만 허용, 나머지 버림 (Task 1 테스트).
5. 새 주제가 기존 주제와 공백·대소문자만 다름 → 중복 추가하지 않음 (Task 2 테스트).

---

### Task 1: 양식 2개 + 본문 파서

**Files:**
- Create: `.github/ISSUE_TEMPLATE/add-research.yml`, `.github/ISSUE_TEMPLATE/add-note.yml`, `scripts/process_issue.py`
- Test: `tests/test_process_issue.py`

**Interfaces:**
- Produces: `parse_sections(body: str) -> dict[str, str]` (키 = `### ` 제목, `_No response_` → `""`); `checked(text: str) -> list[str]` (`- [X] 이름` 항목); `split_list(text: str) -> list[str]` (쉼표·줄바꿈 구분, 공백 정리, 중복 제거); `extract_files(text: str) -> list[dict{name,url}]` (`https://github.com/user-attachments/` 로 시작하는 마크다운 링크); `extract_links(text: str) -> list[str]` (http(s)만); `parse_research(issue: dict) -> dict`; `parse_note(issue: dict) -> dict`.

양식 섹션 제목(파서와 반드시 일치):
- 조사: `조사일` (input, YYYY-MM-DD 선택) · `회사` (checkboxes: 오스템임플란트(당사), 메가젠임플란트, 덴티움, 디오, 덴티스, 네오바이오텍, 바텍, 레이, 메디트, 그래피, Straumann, Envista, Dentsply Sirona, Henry Schein, Align Technology, Angelalign, ZimVie, 3Shape, 업계 전반) · `회사 직접 입력` · `주제` (checkboxes: 실적·재무, 제품·기술, 가격·영업, 중국 VBP, 해외시장, 규제·인허가, M&A·투자, 디지털 덴티스트리, 당사 비교, 학회·전시회) · `새 주제` · `메모` · `첨부 파일` (설명: 끌어다 놓기, 공개됨 경고) · `링크` · `삭제` (checkbox "체크하면 아카이브에서 삭제").
- 메모: `기사 ID` (input) · `기사 제목` (input) · `메모` · `삭제`. 라벨 `기사메모`, 제목 "기사 메모".

- [ ] **Step 1: 실패하는 테스트 작성** — `test_parse_research_full`: 위 섹션을 가진 본문(회사 `- [X] 덴티움`, `- [ ] 디오`, 직접 입력 `Osstem China, 덴티움`, 주제 `- [X] 실적·재무`, 새 주제 `中 시장 ,  가격 전략`, 첨부 `[비교.xlsx](https://github.com/user-attachments/files/1/비교.xlsx)`, 링크 줄 `https://drive.google.com/x` 와 `javascript:alert(1)`, 삭제 미체크) → `companies == ["덴티움", "Osstem China"]`, `topics == ["실적·재무", "中 시장", "가격 전략"]`, `files == [{"name": "비교.xlsx", "url": ...}]`, `links == ["https://drive.google.com/x"]`, `deleted is False`, `date`는 조사일 또는 이슈 `created_at`의 KST 날짜. `test_no_response_is_empty`: `_No response_` 섹션 → `""`/`[]`. `test_parse_note`: 기사 ID·메모·삭제 체크 → `{"article_id", "text", "deleted": True}`.
- [ ] **Step 2: 실행해 실패 확인** — `python -m unittest tests.test_process_issue -v` → ImportError.
- [ ] **Step 3: 양식 yml 2개와 파서 함수 구현.**
- [ ] **Step 4: 통과 확인** — 같은 명령 → OK.
- [ ] **Step 5: Commit** `feat: 조사 추가·기사 메모 양식과 본문 파서`

### Task 2: 데이터 반영 + 새 주제 양식 추가 + 실행 진입점

**Files:**
- Modify: `scripts/process_issue.py`
- Create: `data/research.json` (`{"updated_at": null, "topics": [시작 10개], "items": []}`), `data/notes.json` (`{"updated_at": null, "notes": {}}`)
- Test: `tests/test_process_issue.py`

**Interfaces:**
- Consumes: Task 1 함수.
- Produces: `apply_research(doc: dict, item: dict, removed: bool) -> dict`; `apply_note(doc: dict, issue_number: int, note: dict, removed: bool) -> dict` (notes[article_id]는 `[{issue, text, date, issue_url}]`, 이슈 번호로 덮어씀/삭제); `add_topics_to_form(yml_text: str, new: list[str]) -> str` (주제 checkboxes 옵션 끝에 `- label: 새주제` 추가, 이미 있는 것은 공백·대소문자 무시하고 건너뜀); `handle(event: dict, owner: str, root: Path) -> str` (반영 결과 한 줄 반환; 대상 아님이면 `""`); `main()` — `GITHUB_EVENT_PATH`, `REPO_OWNER` 환경변수, 결과를 `$GITHUB_OUTPUT`의 `changed=true/false`, `message=...`로.
- 삭제 판정: `item["deleted"] or event["action"] == "closed"`; reopened면 다시 반영.

- [ ] **Step 1: 실패하는 테스트** — `test_edit_replaces_same_issue` (같은 id 두 번 → items 1개, 두 번째 제목), `test_delete_and_restore` (deleted → 제거, 다시 False → 복귀), `test_non_owner_ignored` (`handle`에 user.login ≠ owner → `""`, 파일 불변), `test_other_label_ignored` (`기사추가` 라벨 → `""`), `test_add_topics_dedup` (`" 실적·재무 "`, `"中 시장"` → 中 시장만 추가, 기존 yml 다른 줄 불변), `test_note_apply_and_delete`.
- [ ] **Step 2: 실패 확인.**
- [ ] **Step 3: 구현** (`handle`은 tmp 경로 root를 받아 테스트 가능하게; JSON은 `ensure_ascii=False, indent=1`).
- [ ] **Step 4: 통과 확인** — `python -m unittest discover -s tests` 전체 OK.
- [ ] **Step 5: Commit** `feat: 조사·메모 이슈를 data/research.json·notes.json에 반영`

### Task 3: 워크플로 연결

**Files:** Modify `.github/workflows/pages.yml`

- `on.issues.types: [opened, edited, closed, reopened, labeled]` 추가.
- `market` 잡 조건: `github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'`.
- 새 잡 `issue_data` (if: issues 이벤트 && 라벨에 `조사추가` 또는 `기사메모`; permissions contents·issues write): checkout main → `python scripts/process_issue.py` (env `REPO_OWNER: ${{ github.repository_owner }}`) → changed면 `git add data/research.json data/notes.json .github/ISSUE_TEMPLATE/add-research.yml` 커밋 "data: 조사·메모 반영 #N" + pull-rebase 재시도 push → `gh issue comment` 로 message 게시(본문은 `--body-file`).
- `validate.needs: [market, issue_data]`, if: `always() && !contains(needs.*.result, 'failure') && (github.event_name != 'issues' || needs.issue_data.outputs.changed == 'true')`. issues 이벤트면 main 체크아웃.
- `deploy`는 기존대로 validate 성공 시.

- [ ] **Step 1:** 수정 후 `python -c "import yaml"` 없이 확인: `gh workflow view pages.yml` 문법 오류 없음은 push 후 확인 → Task 7.
- [ ] **Step 2: Commit** `ci: 조사·메모 이슈 처리 잡 추가`

### Task 4: 조사 아카이브 페이지

**Files:** Create `research.html`, `research.js`; Modify `style.css`(섹션 `/* 조사 아카이브 */`), 바로가기에 "조사 아카이브" 추가: `index.html`, `finance.html`, `links.html`.

- 상단: 제목 "조사 아카이브", "+ 조사 추가" 링크 = `https://github.com/natureeeyyoo/dental-market-news/issues/new?template=add-research.yml`.
- 거르기 칩: 회사(건수, 여러 개 = OR), 주제(건수, 여러 개 = OR), 회사·주제 사이는 AND, 검색어(제목·메모·회사·주제·파일명, 대소문자 무시).
- 카드: 날짜 · 제목 · 배지 · 메모(`white-space: pre-wrap`, 4줄 넘으면 "펼치기") · 📎 파일 · 🔗 링크(http(s)만 href) · "수정·삭제"(issue_url).
- 하단 안내: 삭제·복구 방법, "첨부 파일은 주소를 알면 누구나 받을 수 있습니다. 민감 자료는 링크로 올리세요."
- 빈 상태: "아직 올린 조사가 없습니다. '+ 조사 추가'로 첫 조사를 올려 보세요."
- [ ] **Step 1:** 테스트용 `data/research.json`에 항목 2개 넣고 미리보기 서버에서 거르기·검색·펼치기 확인(확인 후 빈 파일로 되돌림).
- [ ] **Step 2: Commit** `feat: 조사 아카이브 페이지`

### Task 5: 기사 메모 A (브라우저 저장)

**Files:** Modify `app.js`, `index.html`, `style.css`

- `NOTE_KEY = "dmn-notes"`, `loadNotes() -> {id: {text, updated}}`, `saveNotes()`.
- 카드에 "메모" 버튼(메모 있으면 "📝 메모"), 누르면 카드 안 textarea + 저장/삭제/"사이트에 공유 저장" 버튼; 저장 시 빈 글이면 삭제.
- `filterArticles`의 검색이 메모 텍스트도 본다(`notes` 옵션 추가).
- 피드 아래: "메모 내보내기"(Blob `dental-news-memo-YYYY-MM-DD.json` 다운로드), "메모 불러오기"(file input; `updated`가 더 최근인 쪽 유지; 형식 틀리면 "불러올 수 없는 파일입니다").
- [ ] **Step 1:** 미리보기에서 저장→새로고침 유지, 검색 적중, 내보내기→지우기→불러오기 복원 확인.
- [ ] **Step 2: Commit** `feat: 기사 메모(이 브라우저 저장, 내보내기·불러오기)`

### Task 6: 기사 메모 B (공유) 표시

**Files:** Modify `app.js`, `style.css`

- "사이트에 공유 저장" = `issues/new?template=add-note.yml&title=기사 메모&article_id=<id>&article_title=<제목>&memo=<현재 글>` (각 값 `encodeURIComponent`; 양식 id가 `article_id`, `article_title`, `memo`).
- `data/notes.json` 로드 → 카드에 "공유 메모" 블록(날짜 · 글 · 수정·삭제 링크).
- [ ] **Step 1:** 테스트용 notes.json 항목으로 표시 확인 후 되돌림.
- [ ] **Step 2: Commit** `feat: 공유 기사 메모 표시`

### Task 7: 배포·실제 확인

- [ ] README에 조사 아카이브·메모 사용법 3줄씩. 자산 `?v` 올림. 전체 테스트 OK 확인 후 push.
- [ ] 담당자에게 실제 조사 1건·공유 메모 1건 올려 달라고 요청 → Actions `issue_data` 성공, 댓글, 페이지 반영, "삭제" 체크 → 빠짐 확인.
- [ ] Commit/push `docs: 조사 아카이브·메모 안내`
