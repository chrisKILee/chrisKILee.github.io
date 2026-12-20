"""뉴카멜리아 판매처(나의여행) 날짜·일정별 판매가 감시.

나의여행 상품 페이지에서 출발날짜 옵션을 하나씩 골라 일정 옵션(왕복 n박·편도)의
가격·품절 여부를 읽어 agency.json에 쓴다. 달력 페이지(index.html)가 이 파일을 읽어 보여 준다.
판매처 왕복가가 평소(중앙값)보다 크게 싼 날이 새로 생기면 Google Chat 웹훅으로 알린다.

- 나의여행은 해외 IP를 막는다 → 한국 IP인 로컬 PC에서만 실행(run_local.sh, cron).
- 네이버 스마트스토어는 자동 접속을 차단하므로 대상에서 뺐다.
실행:
  python3 agency_watch.py            # 조회 + agency.json 갱신 + 새 특가 알림
  python3 agency_watch.py --dry-run  # 알림은 출력만
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
OUT_FILE = HERE / "agency.json"
NOTIFIED_FILE = HERE / "notified_agency.json"
PAGE_URL = "https://page.chrisnolja.dev/travel-watch/ferry/"
KST = timezone(timedelta(hours=9))
SPECIAL_RATIO = 0.75
ALERT_MAX = 15
WEEKDAYS = "월화수목금토일"
PRODUCTS = {
    "544": "나의여행 · 편도/왕복승선권",
    "309": "나의여행 · 특별운항 왕복(선내 2박)",
}
SHOP_URL = "https://www.natour.co.kr/shop_view/?idx={idx}"
DATE_RE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
PRICE_RE = re.compile(r"^([\d,]+)원")


# ── 순수 로직 ──────────────────────────────────────────────
def parse_date_label(label: str, today: date) -> date | None:
    """'2027-01-02\\t(토)' → date. 판매처 연도 오타(지난 날짜)는 다음 해로 고친다."""
    m = DATE_RE.search(label)
    if not m:
        return None
    y, mo, d = map(int, m.groups())
    try:
        dt = date(y, mo, d)
    except ValueError:
        return None
    while dt < today - timedelta(days=1):
        dt = date(dt.year + 1, dt.month, dt.day)
    return dt


def is_soldout(label: str) -> bool:
    return "품절" in label


def parse_options(text: str) -> list[dict]:
    """일정 드롭다운 텍스트(이름 줄 다음에 가격 줄)를 옵션 목록으로."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out, name = [], None
    for line in lines:
        m = PRICE_RE.match(line)
        if m and name:
            out.append({"name": name, "price": int(m.group(1).replace(",", "")),
                        "soldout": is_soldout(line), "round": "왕복" in name})
            name = None
        elif not line.startswith("◎"):
            name = line
    return out


def cheapest_round(opts: list[dict]) -> int | None:
    prices = [o["price"] for o in opts if o["round"] and not o["soldout"]]
    return min(prices) if prices else None


def find_specials(mins: dict, ratio: float = SPECIAL_RATIO) -> dict:
    if not mins:
        return {}
    limit = statistics.median(mins.values()) * ratio
    return {d: p for d, p in mins.items() if p <= limit}


def new_alerts(specials: dict, notified: dict) -> list[tuple[str, int]]:
    return [(d, p) for d, p in sorted(specials.items()) if d not in notified or p < notified[d]]


# ── 조회 (Playwright) ─────────────────────────────────────
def _menu(page, i):
    return page.locator("#prod_options .dropdown-menu").nth(i)


def _toggle(page, i):
    page.locator("#prod_options .dropdown-toggle, #prod_options [data-toggle='dropdown']").nth(i).click()
    page.wait_for_timeout(500)


def scrape_product(page, idx: str, today: date) -> dict:
    page.goto(SHOP_URL.format(idx=idx), timeout=60000, wait_until="domcontentloaded")
    page.wait_for_selector("#prod_options .dropdown-menu", state="attached", timeout=30000)
    labels = [t.strip() for t in _menu(page, 0).locator("a").all_text_contents() if t.strip()]
    dates = {}
    for label in labels:
        d = parse_date_label(label, today)
        if d is None or d < today:
            continue
        key = d.isoformat()
        if is_soldout(label):
            dates[key] = {"soldout": True, "options": []}
            continue
        try:
            _toggle(page, 0)
            _menu(page, 0).locator("a", has_text=label.split("\t")[0].split("(")[0].strip()).first.click()
            page.wait_for_timeout(1200)
            _toggle(page, 1)
            opts = parse_options(_menu(page, 1).inner_text())
            page.keyboard.press("Escape")
        except Exception as e:  # 한 날짜 실패는 건너뛴다
            print(f"  {idx} {key} 읽기 실패: {type(e).__name__}")
            continue
        dates[key] = {"soldout": not any(not o["soldout"] for o in opts), "options": opts}
    return dates


def scrape_all(today: date) -> dict:
    from playwright.sync_api import sync_playwright

    result = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for idx in PRODUCTS:
            page = browser.new_page(locale="ko-KR", viewport={"width": 1280, "height": 1600})
            try:
                result[idx] = scrape_product(page, idx, today)
            except Exception as e:
                print(f"  상품 {idx} 실패: {type(e).__name__}")
            page.close()
        browser.close()
    return result


# ── 알림·저장 ──────────────────────────────────────────────
def round_mins(products: dict) -> dict:
    mins = {}
    for dates in products.values():
        for d, v in dates.items():
            c = cheapest_round(v["options"])
            if c is not None and (d not in mins or c < mins[d]):
                mins[d] = c
    return dict(sorted(mins.items()))


def alert_text(alerts: list) -> str:
    lines = ["🚢 뉴카멜리아 판매처 특가 (나의여행, 1인 왕복 최저가)"]
    for d, p in alerts[:ALERT_MAX]:
        lines.append(f"• {d}({WEEKDAYS[date.fromisoformat(d).weekday()]}) 출발 {p:,}원")
    if len(alerts) > ALERT_MAX:
        lines.append(f"… 외 {len(alerts) - ALERT_MAX}일")
    lines += [f"달력: {PAGE_URL}", "예약: " + SHOP_URL.format(idx="544")]
    return "\n".join(lines)


def post_webhook(url: str, text: str) -> None:
    import urllib.request

    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    now = datetime.now(KST)
    products = scrape_all(now.date())
    if not any(products.values()):
        print(f"{now:%Y-%m-%dT%H:%M} 판매처 조회 실패(빈 결과)")
        return 1
    mins = round_mins(products)
    specials = find_specials(mins)
    data = {
        "updated": f"{now:%Y-%m-%d %H:%M} KST",
        "products": {idx: {"name": PRODUCTS[idx], "url": SHOP_URL.format(idx=idx), "dates": dates}
                     for idx, dates in products.items()},
        "round_min": mins,
        "specials": specials,
    }
    OUT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        notified = json.loads(NOTIFIED_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        notified = {}
    alerts = new_alerts(specials, notified)
    n_dates = sum(len(v) for v in products.values())
    print(f"{now:%Y-%m-%dT%H:%M} 판매처 날짜 {n_dates}개, 왕복 가능 {len(mins)}일, 특가 {len(specials)}일, 새 알림 {len(alerts)}건")
    if not alerts:
        return 0
    text = alert_text(alerts)
    url = os.environ.get("GCHAT_FERRY_WEBHOOK_URL", "")
    if args.dry_run or not url:
        print(text if args.dry_run else "웹훅 없음 — 알림 생략:\n" + text)
        return 0
    post_webhook(url, text)
    keep = {d: p for d, p in notified.items() if d >= now.date().isoformat()}
    keep.update(dict(alerts))
    NOTIFIED_FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
