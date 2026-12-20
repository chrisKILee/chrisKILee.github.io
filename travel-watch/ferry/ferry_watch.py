"""부산 ↔ 하카타 뉴카멜리아 최저가 달력 감시.

카멜리아라인 공식 예약 사이트의 「最安値カレンダー」(어른 1인 최저 운임, 엔)를 읽어
- index.html 달력 페이지를 매번 새로 만들고 (가격 변동과 무관하게 현행화)
- 방향별 중앙값의 절반 이하인 날(특가)이 새로 생기면 Google Chat 웹훅으로 알린다.

실행:
  python3 ferry_watch.py            # 조회 + 페이지 갱신 + 새 특가 알림
  python3 ferry_watch.py --dry-run  # 조회 + 페이지 갱신, 알림은 출력만
웹훅: 환경변수 GCHAT_FERRY_WEBHOOK_URL (없으면 알림 생략, 코드·로그에 값을 쓰지 않는다)
표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import html as h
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
PAGE_FILE = HERE / "index.html"
PAGE_URL = "https://page.chrisnolja.dev/travel-watch/ferry/"
BOOKING_URL = "https://www.camellia-line.co.jp/rs/"
NAVER_URL = "https://search.naver.com/search.naver?query=%EB%B6%80%EC%82%B0+%ED%9B%84%EC%BF%A0%EC%98%A4%EC%B9%B4+%EB%B0%B0"
CAL_URL = BOOKING_URL + "idv/reservation/calendar/2/{leg}/{year}/{month:02d}"
KST = timezone(timedelta(hours=9))
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"
MONTHS_AHEAD = 7  # 예약은 6개월 전 같은 날부터 열린다
SPECIAL_RATIO = 0.75  # 방향별 중앙값(이미 할인가)의 75% 이하 = 특가
CHEAP_RATIO = 1.0    # 중앙값 이하 = 평소보다 쌈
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


# ── 화면 ──────────────────────────────────────────────────
def _won(n: int) -> str:
    return f"{n:,}"


def _cell(leg_label: str, price, special: bool, cheap: bool) -> str:
    if price is None:
        return ""
    cls = "special" if special else ("cheap" if cheap else "normal")
    short = f"{price / 1000:.1f}"
    return (f'<span class="fare"><span class="{cls}">{leg_label} '
            f'<span class="full">{_won(price)}</span><span class="short">{short}</span></span></span>')


def render_month(y: int, m: int, fares: dict, specials: dict, medians: dict) -> str:
    first = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    rows, cells = [], ['<td class="blank"></td>'] * first.weekday()
    d = first
    while d < nxt:
        key = d.isoformat()
        parts = []
        for leg, short in (("busan_hakata", "부"), ("hakata_busan", "하")):
            p = fares[leg].get(key)
            sp = key in specials.get(leg, {})
            cheap = p is not None and medians.get(leg) and p <= medians[leg] * CHEAP_RATIO
            parts.append(_cell(short, p, sp, bool(cheap)))
        has = any(fares[leg].get(key) for leg in LEGS)
        wk = " sat" if d.weekday() == 5 else (" sun" if d.weekday() == 6 else "")
        inner = f'<div class="day">{d.day}</div>' + "".join(parts)
        if has:
            inner = f'<a href="{BOOKING_URL}" target="_blank" rel="noopener" title="{key} 공식 예약">{inner}</a>'
        else:
            inner = f'<div class="off">{inner}</div>'
        cells.append(f'<td class="d{wk}{"" if has else " empty"}">{inner}</td>')
        if len(cells) == 7:
            rows.append("<tr>" + "".join(cells) + "</tr>")
            cells = []
        d += timedelta(days=1)
    if cells:
        rows.append("<tr>" + "".join(cells + ['<td class="blank"></td>'] * (7 - len(cells))) + "</tr>")
    head = "".join(f"<th>{w}</th>" for w in WEEKDAYS)
    return f'<section class="month"><h2>{y}년 {m}월</h2><table class="cal"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></section>'


def render_html(fares: dict, specials: dict, trips: list, updated: str) -> str:
    medians = {leg: statistics.median(v.values()) for leg, v in fares.items() if v}
    months = sorted({(int(k[:4]), int(k[5:7])) for v in fares.values() for k in v})
    cal = "".join(render_month(y, m, fares, specials, medians) for y, m in months)
    sp_rows = "".join(
        f'<tr><td>{LEGS[leg][1]}</td><td>{k} ({WEEKDAYS[date.fromisoformat(k).weekday()]})</td><td class="num special">{_won(p)}엔</td></tr>'
        for leg in LEGS for k, p in sorted(specials.get(leg, {}).items())
    ) or '<tr><td colspan="3">지금은 특가 날짜가 없습니다.</td></tr>'
    trip_rows = "".join(
        f"<tr><td>{a:%m/%d}({WEEKDAYS[a.weekday()]}) 밤 출항</td><td>{b:%m/%d}({WEEKDAYS[b.weekday()]}) 낮 출항</td>"
        f'<td class="num">{(b - a).days}박</td><td class="num">{_won(t)}엔</td></tr>'
        for a, b, t in trips
    ) or '<tr><td colspan="4">조합 없음</td></tr>'
    med = " · ".join(f"{LEGS[l][1]} {_won(int(v))}엔" for l, v in medians.items())
    page = (HERE / "template.html").read_text(encoding="utf-8")
    values = {
        "updated": h.escape(updated), "med": med, "sp_rows": sp_rows, "trip_rows": trip_rows, "cal": cal,
        "booking": BOOKING_URL, "naver": NAVER_URL, "ratio": str(int(SPECIAL_RATIO * 100)),
    }
    for k, v in values.items():
        page = page.replace(f"%%{k}%%", v)
    return page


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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    now = datetime.now(KST)
    try:
        raw = fetch_all(now.date())
    except Exception as e:  # 네트워크·차단: 기존 페이지를 지우지 않는다
        print(f"{now:%Y-%m-%dT%H:%M} 조회 실패: {type(e).__name__}")
        return 1
    if not any(raw.values()):
        print(f"{now:%Y-%m-%dT%H:%M} 조회 실패: 달력이 비어 있음(차단 가능성)")
        return 1
    fares = {leg: {d.isoformat(): p for d, p in sorted(v.items())} for leg, v in raw.items()}
    specials = {leg: {d.isoformat(): p for d, p in find_specials(v).items()} for leg, v in raw.items()}
    trips = best_round_trips(raw["busan_hakata"], raw["hakata_busan"])
    updated = f"{now:%Y-%m-%d %H:%M} KST"
    PAGE_FILE.write_text(render_html(fares, specials, trips, updated), encoding="utf-8")
    DATA_FILE.write_text(json.dumps({"updated": updated, "fares": fares, "specials": specials}, ensure_ascii=False, indent=1), encoding="utf-8")

    notified = _load(NOTIFIED_FILE)
    alerts = new_alerts(specials, notified)
    counts = " ".join(f"{leg}={len(v)}일" for leg, v in fares.items())
    print(f"{now:%Y-%m-%dT%H:%M} {counts}, 특가 {sum(map(len, specials.values()))}일, 새 알림 {len(alerts)}건")
    if not alerts:
        return 0
    text = alert_text(alerts)
    url = os.environ.get("GCHAT_FERRY_WEBHOOK_URL", "")
    if args.dry_run or not url:
        print(text if args.dry_run else "웹훅 없음 — 알림 생략:\n" + text)
        return 0
    post_webhook(url, text)
    # 지난 날짜는 정리하고, 알린 값으로 기록
    keep = {leg: {d: p for d, p in v.items() if d >= now.date().isoformat()} for leg, v in notified.items()}
    for leg, d, p in alerts:
        keep.setdefault(leg, {})[d] = p
    NOTIFIED_FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
