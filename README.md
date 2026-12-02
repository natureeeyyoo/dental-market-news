# 덴탈 시장·경쟁사 뉴스

덴탈 시장과 경쟁사 주요 기사를 매일 아침 모아 요약하는 대시보드입니다. 평일(월~금) 07:30(KST)에 클라우드 예약 작업이 새 기사 약 5건을 추가하고, 기사는 지워지지 않고 계속 쌓입니다.

- 기사 데이터: `data/articles.json`
- 분류 목록: `config/categories.json`, 검색어: `config/keywords.md`
- 예약 작업 지시서: `routine/PROMPT.md`
- 검증: `python scripts/validate.py --base HEAD` (테스트: `python -m unittest discover -s tests`)

**수동 수정:** 요약이 잘못된 기사는 해당 항목의 `summary`를 고치거나 `"hidden": true`를 넣어 숨깁니다. 기존 항목을 바꾸는 것이므로 `--base` 비교 검사는 실패하는 것이 정상이며, `python scripts/validate.py`(비교 없이)만 통과하면 됩니다.
