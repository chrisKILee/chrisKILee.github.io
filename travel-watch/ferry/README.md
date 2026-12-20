# 뉴카멜리아(부산↔하카타) 특가 달력 감시

- 화면: https://page.chrisnolja.dev/travel-watch/ferry/ (실행할 때마다 `index.html` 재생성)
- 데이터: 카멜리아라인 공식 예약 사이트 최저가 달력 `rs/idv/reservation/calendar/2/{ow/2|rt/1}/{YYYY}/{MM}` — 어른 1인 2등실 최저 운임(엔). 앞으로 7개월치.
- 특가: 방향별 중앙값의 75% 이하. 새로 생기거나 더 내려간 날만 `GCHAT_FERRY_WEBHOOK_URL` 웹훅으로 알림(`notified.json`에 기록). 웹훅이 없으면 알림 내용만 출력하고 기록하지 않는다.
- 실행: Claude 클라우드 예약 작업이 하루 몇 번 `python3 travel-watch/ferry/ferry_watch.py` 실행 → `index.html`·`data.json`·`notified.json` 커밋·push.
- 테스트: `python3 -m pytest -q travel-watch/ferry/tests` (표준 라이브러리만 사용)
- 조회 실패(차단·빈 달력)면 기존 페이지를 덮어쓰지 않고 종료 코드 1.
