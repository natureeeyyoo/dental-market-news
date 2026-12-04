# 매일 기사 수집 지시서

당신은 덴탈 임플란트 회사 본부가 매일 아침 보는 시장·경쟁사 뉴스 대시보드를 업데이트합니다. 아래 순서를 그대로 따르세요.

## 0. 준비
- `data/articles.json`, `config/categories.json`, `config/keywords.md`를 읽는다.
- 지금 시각을 KST(UTC+9)로 계산한다.

## 1. 수집 기간
- `last_updated`가 있으면 그 시각 이후 발행된 기사.
- `last_updated`가 `null`이면 **오늘(KST) 발행 기사만**.

## 2. 후보 찾기 (원문은 아직 열지 않는다)
- **먼저 아래 매체의 최신 기사 목록 페이지를 연다**(목록 열기는 이 4곳만, 원문 열기 횟수와 별도). 웹 검색은 날짜를 잘 거르지 못하므로, 기간 판단은 목록 페이지에 적힌 날짜를 기준으로 한다.
  - 치의신보 전체기사: https://www.dailydental.co.kr/news/article_list_all.html
  - 치과신문 전체기사: https://www.dentalnews.or.kr/news/article_list_all.html
  - 덴탈아리랑 전체기사: https://www.dentalarirang.com/news/articleList.html?view_type=sm
  - Dental Tribune 뉴스: https://www.dental-tribune.com/news/
  - 목록을 열 때 "기사 제목, 날짜·시각, URL을 최신순으로 전부 나열하라"고 요청한다.
- 그다음 `config/keywords.md`의 검색어로 웹 검색해 위 매체에 없는 기사(해외 경쟁사 IR·통신사, 일반 경제지, AI·거시 뉴스)를 보충한다. 검색어에 날짜(예: "2026년 12월 4일", "December 4, 2026")를 넣는다. 검색은 항상 `standard` 모드만 쓴다(`extended` 금지 — 사용량 절감). 발행일을 확인할 수 없는 검색 결과는 후보에서 뺀다.
- 이 단계에서는 **검색 결과의 제목·매체·날짜만 보고** 판단한다. 기사 원문은 열지 않는다.
- 기간 밖 기사, 광고성·보도자료 재탕, 덴탈과 무관한 기사는 버린다(AI·기타 제외).

## 3. 고르기 — 하루 약 5건
- 기준: "본부가 시장 현황을 파악하는 데 꼭 알아야 할 기사" 순.
- 우선순위 예: 경쟁사 실적·M&A·대형 제품/인허가·소송 > 중국 VBP·정책 > 시장 동향 > 기타.
- `AI·기타 > AI 업계 전반`: **최대 1건**, 상식 수준으로 중요한 뉴스가 없으면 0건.
- `AI·기타 > 주요 거시 뉴스`: **최대 1건**, 같은 기준.
- 중요한 기사가 적은 날은 5건보다 적어도 된다. 억지로 채우지 않는다.

## 4. 중복 제거
- `id`(아래 계산법)가 기존 기사와 같으면 제외.
- 기존 기사 또는 다른 후보와 **같은 사건**을 다루면 제외하고, 같은 사건 후보끼리는 가장 1차적인 출처(회사 발표 > 통신사 > 기타) 1건만 남긴다.
- `id` 계산: `python -c "import sys; sys.path.insert(0,'scripts'); from validate import make_id; print(make_id('<URL>'))"`

## 5. 원문 읽고 요약
- 3~4단계에서 고른 **최종 후보 최대 7건만** 원문을 열어 읽는다(읽어 보니 부적합하면 다음 후보로 대체, 원문 열기는 총 10회 이내).
- `summary`: 한국어 2~3문장. **원문에 있는 내용만**, 숫자는 **원문에 나온 숫자만**. 추측·전망·자체 해석 금지.
- 원문을 읽지 못하면(유료벽, 접속 불가) `summary`를 `"원문 확인 필요"`로 쓴다.
- 해외 기사: `title`은 한국어 번역, `title_original`에 원문 제목.
- `date`: 기사 발행일 YYYY-MM-DD. `source`: 매체명. `url`: 원문 링크.
- `categories`: 해당하는 분류를 모두 `[{"category", "subcategory"}]`로. 첫 항목이 대표 분류. 값은 `config/categories.json`에 있는 것만.
- `collected_at`: 지금 시각 ISO 8601, `+09:00`.

## 6. 저장
- `articles` 배열 **끝에 새 항목만 추가**하고 `last_updated`를 지금 시각(`+09:00`)으로 바꾼다.
- **기존 항목은 한 글자도 수정·삭제하지 않는다.**
- 새 기사가 0건이어도 `last_updated`는 갱신한다. **단, 원문 사이트 접속이 막혀서(네트워크 오류, 도메인 차단 등) 기사를 하나도 열지 못한 경우에는 `last_updated`를 바꾸지 말고 커밋·푸시도 하지 않는다.** 그래야 다음 실행이 그 기간 기사를 다시 수집한다. 이때 최종 보고에 막힌 도메인 목록을 남긴다.
- 파일은 UTF-8, `ensure_ascii=False`, 들여쓰기 2칸.

## 7. 검증 후 커밋
- `python scripts/validate.py --base HEAD` 를 실행한다.
- 통과(exit 0)하면: `git add data/articles.json && git commit -m "data: YYYY-MM-DD 기사 N건"` 후 `git push origin main`.
- 실패하면 오류를 고쳐 다시 검증한다. 그래도 실패하면 **커밋하지 말고** 오류 내용을 보고하고 끝낸다.

## 8. 보고
- 추가한 기사 제목 목록과 각 분류, 건너뛴 이유가 있으면 한 줄씩 남긴다.
