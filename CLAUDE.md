# 덴탈 시장·경쟁사 뉴스 — 작업 규칙

어느 컴퓨터에서 작업하든 Claude는 이 파일을 먼저 읽고 따른다.

## 규칙
- 조사 자료·기사 요약에는 **출처가 있는 숫자만** 쓴다. 출처 없는 가정이 많이 들어간 자체 추정치는 만들지 않는다. 공개된 수치가 없으면 "공개 자료 없음"으로 적는다.
- 변경은 테스트(`python -m unittest discover -s tests`) 통과 후 **main에 바로 push**한다(이 저장소의 정해진 방식). push 후 Actions의 `pages.yml` 실행이 성공했는지, 사이트에 반영됐는지 확인한다.
- 비밀값(API 키 등)은 GitHub Secrets에만 둔다. 채팅에 받지 않고 사용자가 직접 넣는다.
- 사이트가 자동 접속을 막으면 우회하지 않는다(가짜 브라우저 정보, Referer 조작 등 금지). 막히면 웹 검색으로 대신하거나 "공개 자료 없음"으로 둔다.
- 이슈 본문은 셸 명령에 끼워 넣지 않는다. 저장소 주인(`natureeeyyoo`)이 올린 이슈만 처리한다.
- 페이지는 textContent로만 그린다(CSP `script-src 'self'`, eval 금지). 파일을 바꾸면 HTML의 `?v=N`을 올린다.

## 무엇이 어디서 도는가
| 기능 | 실행 위치 | 설정 |
|---|---|---|
| 평일 07:30(KST) 기사 수집 | Claude 클라우드 예약 작업 `trig_01AGhGCwWv6sLski5WezoaKE` | 지시서 `routine/PROMPT.md` |
| 기사 직접 추가 즉시 처리 | Claude 클라우드 예약 작업 `trig_01UahUKbeJ93nhFHxtm1j3jy` | 지시서 `routine/MANUAL.md` (정기 수집 9단계에서도 처리) |
| 평일 07:00(KST) 국가별 뉴스 | Claude 클라우드 예약 작업 `trig_01Avfa7NReix9RbSBs6G4eau` | 지시서 `routine/WORLD.md`, 데이터 `data/world.json`, 나라·주제 `config/countries.json` |
| 분기 지역별·사업부별 매출 (4·5·8·11월 20일 07:00 KST) | Claude 클라우드 예약 작업 `trig_01UkkLta8HuwqNeWcRJkwQbN` | 지시서 `routine/SEGMENTS.md`, 데이터 `data/segments.json` |
| 매주 월요일 08:00(KST) 실적 발표 일정 확인 | Claude 클라우드 예약 작업 `trig_01PbKqSRzLNZkYwcMczEWeid` | 지시서 `routine/EARNINGS.md`, 데이터 `data/earnings.json` |
| 주가·재무·공시 갱신, 조사·메모·기사 숨김 양식 처리, 검증, 배포 | GitHub Actions `.github/workflows/pages.yml` | `scripts/` |

- 예약 작업 관리: https://claude.ai/code/routines (사용자 개인 Claude 계정)
- 알림: 매체 2회 연속 접속 실패, 기사 저장 실패 시 Claude 앱 푸시 알림.
- `data/articles.json`의 `source_status`에서 `known_blocked: true`는 사람이 정한 "알려진 차단 매체"(현재 덴탈아리랑 — 해외 접속 차단, Dental Tribune — 클라우드 접속 시 봇 확인 화면). 7일마다 자동 재확인.

- 관심 주제 메일 알림: 주제 목록은 기사 수집 예약 작업의 지시문(claude.ai, 비공개)에만 둔다. 수집 때 관련 기사에 `alert: true` → push 후 `pages.yml`의 alert 작업이 새 표시 기사를 메일 1통으로 보냄(`scripts/send_alerts.py`). 받는 주소·발송 Gmail 계정·앱 비밀번호는 Secrets `ALERT_TO`, `ALERT_SMTP_USER`, `ALERT_SMTP_PASSWORD`에만 둔다. 주제 내용·주소를 저장소에 쓰지 않는다.
- 실적 발표 일정(공시·IR 링크 → '실적 발표 일정' 탭): `data/earnings.json`을 매주 예약 작업(`routine/EARNINGS.md`)이 각 회사 IR 공지로 갱신한다(사람이 직접 고쳐도 됨, 본사 좌표 `lat`·`lon`은 지도 핀용, `short`는 달력용 짧은 이름)(출처 없는 날짜·시간 금지, 미공지면 `미발표`). 한국시간 `kst`는 `python scripts/earnings.py`가 계산값과 맞는지 검증한다. 한 장 PDF `earnings.pdf`는 배포 때 Actions가 만든다(저장소에는 없음).
- 실적 발표 일정 지도 바탕 `assets/map-base.json`은 Natural Earth(공공 영역) 나라 경계로 `scripts/build_map_base.py`가 한 번 만든 파일이다. 회사 본사가 새 지역(북미·유럽 밖)에 생기면 틀을 추가해 다시 만든다.
- 공시 한 줄 설명(`summary`): `scripts/fetch_disclosures.py`의 `describe()`가 공시 제목·양식(미국 8-K는 SEC 항목 번호)만 보고 종류별 설명을 붙인다(원문 숫자는 넣지 않음). 모르는 종류는 빈칸 — 자주 보이면 `DART_KINDS`·`SEC_KINDS`·`HKEX_KINDS`에 추가. 국내 공시 원문 요약(`detail`)은 `scripts/disclosure_detail.py`가 DART 공시 뷰어(공개 페이지) 원문 표에서 종류별 핵심 항목을 그대로 옮긴다(새 공시만 한 번, 실패하면 다음 실행 때 재시도). 새 종류는 `RULES`에 추가.
- 기사 숨김: 카드의 "숨기기" → GitHub '기사 숨기기' 양식(라벨 `기사숨김`) → Actions가 `data/hidden.json`에 반영(저장소 주인 것만). 이슈를 닫아도 숨김 유지, 해제는 양식의 "숨김 해제" 체크. 기사 원본은 지우지 않는다.

## 고장 확인 순서
1. 사이트 상단 "마지막 업데이트"가 며칠째 그대로 → 기사 수집 예약 작업의 실행 기록 확인.
2. 주가·공시가 안 바뀜 → GitHub Actions `pages.yml` 실패 로그 확인. 배포 단계는 "artifact" 일시 오류가 나면 60초 뒤 자동으로 한 번 더 시도한다. 그래도 실패하면 `gh workflow run pages.yml`로 새로 실행(재실행 `rerun`은 중복 artifact로 또 실패함).
3. 설계 배경은 `docs/design/` 참고.
