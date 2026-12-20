"""부산 ↔ 하카타 뉴카멜리아 최저가 달력 감시.

카멜리아라인 공식 예약 사이트의 「最安値カレンダー」(어른 1인 최저 운임, 엔)를 읽어
- data.json(날짜별 운임·특가·싼 왕복 조합)을 매번 새로 쓴다. 달력 화면(index.html)이 이 파일을 읽는다.
- --notify 를 줄 때만, 방향별 중앙값의 75% 이하(특가)가 새로 생기면 Google Chat 웹훅으로 알린다.
  (실제 구매가는 판매처 가격이라 알림은 agency_watch.py가 맡는다. 2026-12-20 결정)

실행:
  python3 ferry_watch.py            # 조회 + data.json 갱신 (알림 없음)
  python3 ferry_watch.py --notify   # + 새 특가 웹훅 알림
웹훅: 환경변수 GCHAT_FERRY_WEBHOOK_URL (없으면 알림 생략, 코드·로그에 값을 쓰지 않는다)
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from http.cookiejar import CookieJar
from pathlib import Path

HERE = Path(__file__).parent
DATA_FILE = HERE / "data.json"
NOTIFIED_FILE = HERE / "notified.json"
PAGE_URL = "https://page.chrisnolja.dev/travel-watch/ferry/"
BOOKING_URL = "https://www.camellia-line.co.jp/rs/"
NAVER_URL = "https://search.naver.com/search.naver?query=%EB%B6%80%EC%82%B0+%ED%9B%84%EC%BF%A0%EC%98%A4%EC%B9%B4+%EB%B0%B0"
CAL_URL = BOOKING_URL + "idv/reservation/calendar/2/{leg}/{year}/{month:02d}"
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"
MONTHS_AHEAD = 7  # 예약은 6개월 전 같은 날부터 열린다
SPECIAL_RATIO = 0.75  # 방향별 중앙값(이미 할인가)의 75% 이하 = 특가
ALERT_MAX = 15
# 키 → (공식 달력 경로, 표시명)
LEGS = {"busan_hakata": ("ow/2", "부산→하카타"), "hakata_busan": ("rt/1", "하카타→부산")}
CELL_RE = re.compile(r'data-date="(\d{4})-(\d\d)-(\d\d)">([\d,]+)<')
WEEKDAYS = "월화수목금토일"


# ── 순수 로직 ──────────────────────────────────────────────
def parse_calendar(html: str) -> dict[date, int]:
    """달력 HTML 조각에서 {날짜: 엔} 을 뽑는다. 운항 없는 날은 data-date가 없어 빠진다."""
    return {date(int(y), int(m), int(d)): int(p.replace(",", "")) for y, m, d, p in CELL_RE.findall(html)}


def find_specials(fares: dict, ratio: float = SPECIAL_RATIO) -> dict:
    """중앙값 × ratio 이하인 날만 남긴다."""
    if not fares:
        return {}
    limit = statistics.median(fares.values()) * ratio
    return {d: p for d, p in fares.items() if p <= limit}


def new_alerts(specials: dict, notified: dict) -> list[tuple[str, str, int]]:
    """이미 같은 값 이하로 알린 날은 빼고, 처음이거나 더 내려간 날만 돌려준다."""
    out = []
    for leg, days in specials.items():
        seen = notified.get(leg, {})
        for d, p in sorted(days.items()):
            if d not in seen or p < seen[d]:
                out.append((leg, d, p))
    return out


def trips_json(trips) -> list:
    return [[a.isoformat(), b.isoformat(), t] for a, b, t in trips]


def best_round_trips(out_f: dict, back_f: dict, nights=(1, 2, 3, 4), limit: int = 10):
    """(부산 출발일, 하카타 출발일, 왕복 합계) 를 합계·출발일 순으로."""
    trips = [
        (a, a + timedelta(days=n), pa + back_f[a + timedelta(days=n)])
        for a, pa in out_f.items()
        for n in nights
        if a + timedelta(days=n) in back_f
    ]
    return sorted(trips, key=lambda t: (t[2], t[0]))[:limit]


# ── 조회 ──────────────────────────────────────────────────
def month_iter(start: date, count: int):
    y, m = start.year, start.month
    for _ in range(count):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def fetch_all(today: date) -> dict[str, dict[date, int]]:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    opener.addheaders = [("User-Agent", UA), ("X-Requested-With", "XMLHttpRequest"), ("Referer", BOOKING_URL)]
    opener.open(BOOKING_URL, timeout=30).read()  # 세션 쿠키
    result = {}
    for key, (leg, _) in LEGS.items():
        fares = {}
        for y, m in month_iter(today, MONTHS_AHEAD):
            body = opener.open(CAL_URL.format(leg=leg, year=y, month=m), timeout=30).read().decode("utf-8", "ignore")
            fares.update(parse_calendar(body))
            time.sleep(1)
        result[key] = {d: p for d, p in fares.items() if d >= today}
    return result


def _won(n: int) -> str:
    return f"{n:,}"


# ── 알림 ──────────────────────────────────────────────────
def alert_text(alerts: list) -> str:
    lines = ["🚢 뉴카멜리아 특가 (어른 1인 2등실, 공식 최저가 달력)"]
    for leg, d, p in alerts[:ALERT_MAX]:
        wd = WEEKDAYS[date.fromisoformat(d).weekday()]
        lines.append(f"• {LEGS[leg][1]} {d}({wd}) {_won(p)}엔")
    if len(alerts) > ALERT_MAX:
        lines.append(f"… 외 {len(alerts) - ALERT_MAX}일")
    lines += [f"달력: {PAGE_URL}", f"예약: {BOOKING_URL}"]
    return "\n".join(lines)


def post_webhook(url: str, text: str) -> None:
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def maybe_alert(alerts: list, notify: bool, dry_run: bool) -> bool:
    """알림을 보냈으면 True. --notify 없으면 아무것도 하지 않는다."""
    if not alerts or not notify:
        return False
    text = alert_text(alerts)
    url = os.environ.get("GCHAT_FERRY_WEBHOOK_URL", "")
    if dry_run or not url:
        print(text if dry_run else "웹훅 없음 — 알림 생략:\n" + text)
        return False
    post_webhook(url, text)
    return True


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--notify", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    now = datetime.now(KST)
    try:
        raw = fetch_all(now.date())
    except Exception as e:  # 네트워크·차단: 기존 데이터를 지우지 않는다
        print(f"{now:%Y-%m-%dT%H:%M} 조회 실패: {type(e).__name__}")
        return 1
    if not any(raw.values()):
        print(f"{now:%Y-%m-%dT%H:%M} 조회 실패: 달력이 비어 있음(차단 가능성)")
        return 1
    fares = {leg: {d.isoformat(): p for d, p in sorted(v.items())} for leg, v in raw.items()}
    specials = {leg: {d.isoformat(): p for d, p in find_specials(v).items()} for leg, v in raw.items()}
    trips = best_round_trips(raw["busan_hakata"], raw["hakata_busan"])
    data = {"updated": f"{now:%Y-%m-%d %H:%M} KST", "fares": fares, "specials": specials, "trips": trips_json(trips)}
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    notified = _load(NOTIFIED_FILE)
    alerts = new_alerts(specials, notified)
    counts = " ".join(f"{leg}={len(v)}일" for leg, v in fares.items())
    print(f"{now:%Y-%m-%dT%H:%M} {counts}, 특가 {sum(map(len, specials.values()))}일, 새 특가 {len(alerts)}건")
    if maybe_alert(alerts, args.notify, args.dry_run):
        keep = {leg: {d: p for d, p in v.items() if d >= now.date().isoformat()} for leg, v in notified.items()}
        for leg, d, p in alerts:
            keep.setdefault(leg, {})[d] = p
        NOTIFIED_FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
