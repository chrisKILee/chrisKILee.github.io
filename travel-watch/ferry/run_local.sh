#!/usr/bin/env bash
# 로컬 cron 진입점(한국 IP 필요): 판매처 가격(agency.json)·팬스타 잔여(panstar.json)를 갱신하고 사이트 저장소에 push한다.
# 웹훅 URL은 ~/.secrets의 GCHAT_FERRY_WEBHOOK_URL(없으면 GCHAT_FLIGHT_WEBHOOK_URL)에서 읽는다. 값은 로그에 쓰지 않는다.
set -uo pipefail
cd "$(dirname "$0")"
REPO="$(git rev-parse --show-toplevel)"
LOG="$PWD/agency.log"

GCHAT_FERRY_WEBHOOK_URL="$(bash -c 'source ~/.secrets >/dev/null 2>&1; printf %s "${GCHAT_FERRY_WEBHOOK_URL:-${GCHAT_FLIGHT_WEBHOOK_URL:-}}"')"
export GCHAT_FERRY_WEBHOOK_URL

{
  git -C "$REPO" pull -q --rebase --autostash || { echo "$(date +%FT%R) pull 실패"; exit 1; }
  /usr/bin/python3 agency_watch.py || exit 1
  /usr/bin/python3 panstar_watch.py   # 실패해도 판매처 갱신은 올린다(화면은 마지막 panstar.json 유지)
  git -C "$REPO" add travel-watch/ferry/agency.json
  [ -f panstar.json ] && git -C "$REPO" add travel-watch/ferry/panstar.json
  [ -f notified_agency.json ] && git -C "$REPO" add travel-watch/ferry/notified_agency.json
  if git -C "$REPO" diff --cached --quiet; then
    echo "$(date +%FT%R) 변경 없음"
  else
    git -C "$REPO" commit -q -m "[chore] 배편 가격 갱신(후쿠오카·시모노세키·오사카) $(date '+%F %R') KST"
    git -C "$REPO" push -q origin master || { git -C "$REPO" pull -q --rebase && git -C "$REPO" push -q origin master; } \
      && echo "$(date +%FT%R) push 완료" || echo "$(date +%FT%R) push 실패"
  fi
} >> "$LOG" 2>&1
