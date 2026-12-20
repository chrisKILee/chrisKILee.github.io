# 부산 출발 일본 배편 가격 달력 (후쿠오카·시모노세키·오사카)

화면: https://page.chrisnolja.dev/travel-watch/ferry/ — 노선 탭 3개(`#fukuoka`·`#shimonoseki`·`#osaka`). `index.html` + `render.js`가 JSON 두 개를 읽어 그린다.

| 노선 | 배 | 부산 출발 | 현지 출발 | 가격 데이터 |
|---|---|---|---|---|
| 후쿠오카 | 뉴카멜리아 | 22:30 → 07:30 | 하카타 12:30 → 18:30 | 판매처(나의여행 544·309) + 공식 달력 |
| 시모노세키 | 부관훼리 | 21:00 → 07:45 (매일) | 19:45 → 08:00 (매일) | 판매처(나의여행 254·997) |
| 오사카 | 팬스타 미라클 | 일 15:00 / 화·목 16:00 | 월·수·금 17:00 → 다음 날 10:00 | 판매처 승선권 없음 → 운항 요일·공식 고정 운임만(`render.js`의 `OSAKA`) |

| 데이터 | 만드는 곳 | 주기 | 내용 |
|---|---|---|---|
| `data.json` | `ferry_watch.py` · Claude 클라우드 예약 작업(trig_01H1qAbM1VAMKedrvTZrkCJD) | 09·21시 | 카멜리아라인 공식 최저가 달력(어른 1인 편도, 엔) 7개월치 + 싼 왕복 조합 |
| `agency.json` | `agency_watch.py` · 로컬 PC cron(`run_local.sh`) | 08:30·20:30 | 판매처(나의여행) 노선별 날짜·일정별 판매가·품절. `products[idx].route`, `routes[노선].round_min·specials` |

- **알림은 판매처 기준, 노선별로**: 날짜별 왕복 최저가가 그 노선 중앙값의 75% 이하로 새로 생기거나 더 내려가면 Google Chat 웹훅(`GCHAT_FERRY_WEBHOOK_URL`). 공식 운임 알림은 `ferry_watch.py --notify`일 때만(기본 꺼짐).
- 나의여행은 해외 IP를 막아 클라우드에서 못 읽는다 → 판매처는 로컬 PC에서만. 네이버 스마트스토어는 자동 접속을 차단해 대상에서 뺐다.
- 두 쪽이 서로 다른 파일만 커밋하므로 push가 충돌하지 않는다.
- 테스트: `python3 -m pytest -q travel-watch/ferry/tests`
- 조회 실패면 기존 JSON을 덮어쓰지 않고 종료 코드 1. 로컬 로그는 `agency.log`(커밋 안 함).
