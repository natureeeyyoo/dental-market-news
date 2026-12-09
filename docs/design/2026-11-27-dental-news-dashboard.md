# 덴탈 시장·경쟁사 뉴스 대시보드 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 매일 07:30 KST 클라우드 예약 작업이 덴탈·경쟁사 주요 기사 약 5건을 골라 요약·누적하고, GitHub Pages 웹페이지에서 최신순으로 보여준다.

**Architecture:** 별도 공개 저장소 `dental-market-news`. `data/articles.json`(누적 데이터) + 정적 `index.html/app.js/style.css`(빌드 없음, main 브랜치 루트를 Pages로 배포). 예약 작업은 `routine/PROMPT.md` 지시를 따라 기사를 추가하고, 커밋 전에 `scripts/validate.py`로 스키마·중복·기존 항목 불변을 검사한다.

**Tech Stack:** HTML/CSS/바닐라 JS, Python 3 표준 라이브러리(검증 스크립트, unittest), GitHub Pages, Claude Code 클라우드 routine(`/schedule`), `gh` CLI.

**Spec:** `docs/superpowers/specs/2026-11-27-dental-news-dashboard-design.md`

## Global Constraints

- 대시보드는 **새 공개 저장소** `natureeeyyoo/dental-market-news` 에만 둔다. 기존 `claude-workspace` 저장소·폴더의 어떤 파일도 복사·푸시 금지.
- 로컬 경로: `C:\Users\Osstem\Documents\★Claude\dental-market-news\` (자체 git 저장소). 상위 워크스페이스 `.gitignore`에 `dental-market-news/` 추가.
- 요약: 원문에 있는 내용만, 숫자는 원문에 나온 것만. 원문을 못 읽으면 `summary` = `"원문 확인 필요"`.
- 하루 약 5건, 중요도 순. `AI·기타 > AI 업계 전반`, `AI·기타 > 주요 거시 뉴스`는 각각 하루 최대 1건, 없으면 0건.
- 예약 작업은 기존 항목을 수정·삭제하지 않는다(수정·`hidden`은 사용자 요청 시에만 사람/세션이 수동으로).
- 실행 시각: 평일(월~금) 07:30 KST = cron `30 22 * * 0-4` (UTC 일~목 22:30). 모델: Sonnet. 첫 실행은 당일 기사만.
- 정렬: `date` 내림차순, 같은 날짜는 `collected_at` 내림차순.
- 페이지 UI 문구는 한국어.

## Data Contract (`data/articles.json`)

```json
{
  "last_updated": "2026-11-28T07:52:00+09:00",
  "articles": [
    {
      "id": "sha1(정규화 URL) 앞 12자",
      "title": "한국어 제목",
      "title_original": "원문 제목 (해외 기사만, 선택)",
      "date": "2026-11-27",
      "source": "치의신보",
      "url": "https://...",
      "summary": "2~3문장",
      "categories": [{"category": "국내경쟁사", "subcategory": "덴티움"}],
      "collected_at": "2026-11-28T07:50:00+09:00",
      "hidden": false
    }
  ]
}
```

허용 `category` 값(정확히 이 문자열): `해외경쟁사`, `국내경쟁사`, `덴탈사업`, `당사`, `AI·기타`. `subcategory` 허용값은 `config/categories.json`이 정본.

URL 정규화: 소문자 scheme/host, `utm_*`·`fbclid`·`gclid` 쿼리 제거, 끝 `/` 제거, fragment 제거.

## Review Focus

1. 같은 사건을 다룬 다른 매체 기사(URL 다름) — 1건만 남아야 함 → Task 4 PROMPT 규칙 + 수동 확인 단계.
2. 예약 작업이 실수로 기존 기사 문장을 바꿈 — 검증이 실패하고 커밋되지 않아야 함 → Task 1 `test_modified_existing_rejected`.
3. 기사가 0건인 날(주말·뉴스 없음) — 페이지가 깨지지 않고 "마지막 업데이트"만 갱신 → Task 1 `test_zero_new_ok`, Task 2 빈 목록 표시 확인.
4. 요약·제목에 `<script>` 등 HTML이 섞임 — 페이지에서 텍스트로만 보여야 함 → Task 2 `textContent` 사용 + 확인 단계.
5. 모바일 좁은 화면(375px)에서 탭·칩이 넘침 — 가로 스크롤/줄바꿈으로 읽을 수 있어야 함 → Task 2 모바일 확인 단계.

---

### Task 1: 저장소 골격 + 데이터 검증 스크립트

**Files:**
- Create: `dental-market-news/data/articles.json` (`{"last_updated": null, "articles": []}`)
- Create: `dental-market-news/config/categories.json`
- Create: `dental-market-news/scripts/validate.py`
- Create: `dental-market-news/tests/test_validate.py`
- Create: `dental-market-news/README.md` (한 문단: 무엇인지, 데이터 위치, 수동 수정 방법)
- Modify: `★Claude/.gitignore` (`dental-market-news/` 추가)

**Interfaces:**
- Produces:
  - `normalize_url(url: str) -> str`
  - `make_id(url: str) -> str` — `sha1(normalize_url(url))` hex 앞 12자
  - `validate(new: dict, old: dict | None, categories: dict) -> list[str]` — 오류 메시지 목록(빈 목록 = 통과)
  - CLI: `python scripts/validate.py [--base <git-ref>]` — `--base` 지정 시 `git show <ref>:data/articles.json`을 old로 사용. 오류 시 출력 후 exit 1.
- `config/categories.json` 형태: `{"해외경쟁사": ["Straumann", ...], ...}` — 값은 spec 5장의 하위 분류 그대로(각 대분류에 `기타` 포함; AI·기타는 `["AI 업계 전반", "덴탈·의료 AI", "주요 거시 뉴스"]`; 당사는 `["당사 직접 언급", "MBK", "거시경제"]`).

- [ ] **Step 1: 폴더 생성, `git init`, 상위 `.gitignore` 수정**

Run: `cd "/c/Users/Osstem/Documents/★Claude" && git status --short` → `dental-market-news/` 가 목록에 **없어야** 함.

- [ ] **Step 2: 실패하는 테스트 작성 (`tests/test_validate.py`, unittest)**

```python
def test_normalize_url_strips_tracking():
    assert normalize_url("HTTPS://News.Example.com/a/?utm_source=x&id=3#top") == "https://news.example.com/a?id=3"

def test_make_id_same_for_equivalent_urls():
    assert make_id("https://a.com/x/") == make_id("https://a.com/x?utm_medium=y")
    assert len(make_id("https://a.com/x")) == 12

def test_valid_new_article_ok():            # old 1건 + 새 1건, 모든 필드 정상 → []
def test_zero_new_ok():                      # old == new (last_updated만 다름) → []
def test_missing_field_rejected():           # summary 없음 → 오류 1개 이상, 메시지에 "summary"
def test_bad_category_rejected():            # category "경쟁사" → 오류
def test_bad_subcategory_rejected():         # 국내경쟁사/"삼성" → 오류
def test_bad_date_format_rejected():         # "2026/11/27" → 오류
def test_duplicate_id_rejected():            # 같은 id 2건 → 오류
def test_id_mismatch_rejected():             # id != make_id(url) → 오류
def test_modified_existing_rejected():       # old에 있던 항목의 summary 변경 → 오류, 메시지에 해당 id
def test_deleted_existing_rejected():        # old 항목이 new에서 사라짐 → 오류
def test_more_than_one_ai_general_per_run(): # 새 항목 중 AI 업계 전반 2건 → 오류
```

- [ ] **Step 3: 실패 확인**

Run: `cd dental-market-news && python -m unittest discover -s tests -v`
Expected: FAIL / ImportError (`validate` 없음)

- [ ] **Step 4: `scripts/validate.py` 구현** (표준 라이브러리만. 필수 필드: `id,title,date,source,url,summary,categories,collected_at`. "새 항목" = old에 없는 id.)

- [ ] **Step 5: 통과 확인**

Run: `python -m unittest discover -s tests -v` → 13 tests OK
Run: `python scripts/validate.py` → exit 0 (빈 데이터)

- [ ] **Step 6: Commit**

```bash
git add -A && git commit -m "feat: data schema, categories, validator"
```

---

### Task 2: 대시보드 페이지

**Files:**
- Create: `dental-market-news/index.html`, `app.js`, `style.css`
- Create (임시, 커밋 안 함): `dental-market-news/data/sample.json` — 분류별 1~2건씩 8건, `<b>태그</b>`가 든 요약 1건, `hidden: true` 1건, 여러 분류 기사 1건 포함
- Create: `dental-market-news/.claude/launch.json` (로컬 미리보기: `python -m http.server 8000`)

**Interfaces:**
- Consumes: Data Contract, `config/categories.json`
- Produces (app.js, 전역 함수로 노출해 브라우저 콘솔 확인 가능):
  - `sortArticles(list) -> list` — 정렬 규칙(Global Constraints)
  - `filterArticles(list, {category, subcategory, query}) -> list` — `hidden` 제외; category/subcategory는 `categories` 배열 중 하나라도 일치; query는 title·title_original·summary·source 대소문자 무시 부분일치
  - 데이터 파일 경로: 기본 `data/articles.json`, URL에 `?data=sample` 이면 `data/sample.json`

- [ ] **Step 1: 페이지 구현** — spec 6장 화면: 제목 "덴탈 시장·경쟁사 뉴스", "마지막 업데이트" 시각, 대분류 탭(`전체` + 5개), 선택 탭의 하위 분류 칩, 검색창, 기사 카드(날짜·출처·분류 배지·NEW·제목 링크 `target="_blank" rel="noopener"`·원문 제목(있으면)·요약). NEW = `collected_at` 날짜가 KST 오늘. 0건이면 "표시할 기사가 없습니다". 모든 텍스트는 `textContent`로 삽입. `artifact-design`/`frontend-design` 지침으로 깔끔한 정보형 디자인, 375px 반응형(탭·칩 가로 스크롤).

- [ ] **Step 2: 미리보기로 확인** — `preview_start` 후 `?data=sample`:
  - 최신 날짜가 맨 위
  - `국내경쟁사` 탭 → 해당 기사만, 여러 분류 기사는 두 탭 모두에 표시
  - 검색 "덴티움" → 일치 기사만
  - `hidden` 기사 안 보임, `<b>` 가 글자 그대로 보임
  - 콘솔 오류 0
  - `resize_window` mobile → 넘침 없음, 이후 desktop 복귀
  - `?data` 없이(빈 데이터) → "표시할 기사가 없습니다"

- [ ] **Step 3: Commit** (`sample.json`은 `.gitignore`에 추가해 제외)

```bash
git add -A && git commit -m "feat: dashboard page"
```

---

### Task 3: GitHub 공개 저장소 + Pages 배포

**Files:** 없음 (원격 설정)

- [ ] **Step 1: 사용자 확인 후 공개 저장소 생성·푸시** (외부 공개 동작이므로 실행 직전 한 번 확인)

Run: `gh repo create natureeeyyoo/dental-market-news --public --source . --push`

- [ ] **Step 2: Pages 켜기 (main, 루트)**

Run: `gh api -X POST repos/natureeeyyoo/dental-market-news/pages -f "source[branch]=main" -f "source[path]=/"`

- [ ] **Step 3: 확인** — `https://natureeeyyoo.github.io/dental-market-news/` 를 브라우저 pane으로 열어 빈 목록 화면이 보이면 통과(배포까지 몇 분 걸릴 수 있음).

---

### Task 4: 수집 지시서 + 첫 수동 실행

**Files:**
- Create: `dental-market-news/config/keywords.md` — 분류별 검색어(국문/영문), 하위 브랜드 목록(각 사 공식 IR·홈페이지로 확인), 참고 매체 목록
- Create: `dental-market-news/routine/PROMPT.md` — 예약 작업이 매번 따르는 지시서

**Interfaces:**
- Consumes: Data Contract, `scripts/validate.py --base HEAD`, `config/keywords.md`, `config/categories.json`

`routine/PROMPT.md` 가 반드시 담을 규칙:
1. 수집 기간: `last_updated` 이후 발행 기사 (`last_updated`가 null이면 오늘 KST 날짜 기사만).
2. `keywords.md` 전체 분류를 넓게 검색 → 후보 중 "본부가 시장 현황 파악에 꼭 알아야 할" 순으로 **약 5건** 선택. AI 업계 전반·주요 거시 뉴스 각각 최대 1건.
3. 같은 URL(`make_id` 동일) 또는 같은 사건의 기존/후보 기사는 제외, 같은 사건 후보끼리는 가장 1차적인 출처 1건만.
4. 원문을 열어 읽고 요약(한국어 2~3문장). 원문 외 내용·원문에 없는 숫자 금지. 못 읽으면 `"원문 확인 필요"`.
5. 해외 기사: `title` 한국어 번역, `title_original` 원문.
6. 기존 항목 절대 수정·삭제 금지. 새 항목 추가 + `last_updated` 갱신만.
7. `python scripts/validate.py --base HEAD` 통과 시에만 `git commit -m "data: YYYY-MM-DD 기사 N건"` 후 `main`에 push. 실패 시 고쳐서 재검증, 그래도 실패면 커밋하지 않고 종료.

- [ ] **Step 1: 하위 브랜드 목록을 사용자에게 보여주고 확인받기** (spec 5-1 요구)

- [ ] **Step 2: 두 파일 작성 후 Commit & push**

- [ ] **Step 3: 첫 실행을 이 세션에서 `routine/PROMPT.md` 그대로 수동 수행** — 사용량 측정 전후로 `get_usage` 확인값 기록

- [ ] **Step 4: 확인**
  - `python scripts/validate.py --base HEAD~1` exit 0
  - 배포 페이지에 당일 기사 ~5건, 각 요약의 숫자를 원문과 대조(사용자와 함께 1~2건 샘플 확인)
  - 사용자에게 사용량 측정 결과 보고

---

### Task 5: 클라우드 예약 작업 등록

- [ ] **Step 1: `/schedule` 스킬로 routine 생성** — 저장소 `natureeeyyoo/dental-market-news`, cron `30 22 * * 0-4`(UTC), 모델 Sonnet, 프롬프트: "`routine/PROMPT.md`를 읽고 그대로 수행하라." main 직접 push 허용 설정. push가 `claude/*` 브랜치로만 제한되면: `.github/workflows/promote.yml`(claude/** 푸시 시 `validate.py` 실행 후 main으로 fast-forward)을 추가하는 것으로 대체.

- [ ] **Step 2: 수동 트리거 1회 실행** → 새 커밋이 main에 반영되고 페이지에 보이면 통과 (기사 0건이어도 `last_updated` 갱신이면 통과).

- [ ] **Step 3: 다음 날 08:30 KST 이후 페이지 확인** (사용자와 함께) 및 공유용 링크 전달.
