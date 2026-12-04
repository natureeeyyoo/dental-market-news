# 덴탈 시장·경쟁사 뉴스

덴탈 시장과 경쟁사 주요 기사를 매일 아침 모아 요약하는 대시보드입니다. 평일(월~금) 07:30(KST)에 클라우드 예약 작업이 새 기사 약 5건을 추가하고, 기사는 지워지지 않고 계속 쌓입니다.

- 기사 데이터: `data/articles.json`
- 분류 목록: `config/categories.json`, 검색어: `config/keywords.md`
- 예약 작업 지시서: `routine/PROMPT.md`
- 검증: `python scripts/validate.py --base HEAD` (테스트: `python -m unittest discover -s tests`)

**배포:** main에 올라오면 GitHub Actions(`.github/workflows/pages.yml`)가 테스트와 데이터 검증을 통과한 경우에만 사이트에 배포합니다. 실패하면 사이트는 직전 버전을 유지합니다.

**수동 수정:** 요약이 잘못된 기사는 해당 항목의 `summary`를 고치거나 `"hidden": true`를 넣어 숨깁니다. 기존 기사를 바꾸는 커밋은 메시지에 `[수동수정]`을 넣어야 배포 검증의 '기존 기사 불변' 비교를 건너뜁니다(나머지 검사는 그대로 적용).
