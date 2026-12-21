"""팬스타 미라클호(부산↔오사카) 운항일·잔여 객실·운임 감시.

팬스타 공식 예약 화면(로그인 전 단계)이 쓰는 조회 두 가지를 그대로 부른다.
  1) 운항 일정 — 방향별 출발 편 목록(마감 여부 포함)
  2) 편별 객실 — 4인 1실로 조회했을 때 남은 등급과 운임 종류(일반·할인·특가)별 남은 객실 수·나이별 가격
4인 1실로 조회하므로 인사이드 등급이 목록에 없으면 그 편은 인사이드 품절이다.
결과는 panstar.json에 쓰고, 달력 페이지(render.js)가 읽는다.

조회 주소(Next.js server action id)는 사이트를 배포할 때마다 바뀐다 → 실행할 때마다
첫 화면에서 부산→오사카를 골라 id를 새로 알아낸 뒤, 같은 페이지 안에서 조회한다.
실행: python3 panstar_watch.py   (run_local.sh가 하루 두 번 부른다)
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).parent
OUT_FILE = HERE / "panstar.json"
KST = timezone(timedelta(hours=9))
HOME = "https://www.panstarcruise.com/"
BUSAN, OSAKA = 1777, 1693
TRANSPORTER, ROUTE = 240, 1
PARTY = {"adult": 4, "child": 0, "infant": 0}  # 4인 가족 한 방 기준
GRADES = {"IC": "inside", "OC": "ocean"}        # 인사이드 4인실 · 오션뷰 4인실
FETCH_JS = """async ([aid, tree, body]) => {
  const r = await fetch("/", {method: "POST", headers: {"next-action": aid, "next-router-state-tree": tree,
    "accept": "text/x-component", "content-type": "text/plain;charset=UTF-8"}, body: JSON.stringify(body)});
  return await r.text();
}"""


# ── 순수 로직 ──────────────────────────────────────────────
def parse_action(text: str):
    """server action 응답(줄마다 'n:JSON')에서 1번 줄의 JSON."""
    for line in text.splitlines():
        if line.startswith("1:"):
            try:
                return json.loads(line[2:])
            except json.JSONDecodeError:
                return None
    return None


def _price(prices: list, division: str) -> int | None:
    return next((p["price"] for p in prices if p.get("division") == division), None)


def cheapest_fare(item: dict) -> dict | None:
    """객실이 남은 운임 종류 중 성인가가 가장 싼 것."""
    best = None
    for pt in item.get("passTypes", []):
        left = pt.get("availableCabinCount") or 0
        adult = _price(pt.get("pricesByAge", []), "성인")
        if left <= 0 or adult is None:
            continue
        if best is None or adult < best["adult"]:
            best = {"fare": pt["name"], "adult": adult, "child": _price(pt["pricesByAge"], "소아"), "left": left}
    return best


def day_record(row: dict) -> tuple[str, dict]:
    sch = row["sched"]
    etd = sch["departureSchedule"]["etd"]
    rec = {"time": etd[11:16], "arrive": sch["arrivalSchedule"]["eta"][:16].replace("T", " "),
           "closed": bool(sch.get("isClosed"))}
    items = ((row.get("grades") or {}).get("data") or {}).get("0") or []
    for code, key in GRADES.items():
        it = next((x for x in items if x["grade"]["code"] == code), None)
        rec[key] = cheapest_fare(it) if it else None
    return etd[:10], rec


def build(raw: dict) -> dict:
    return {side: dict(sorted(day_record(r) for r in rows)) for side, rows in raw.items()}


# ── 조회 ──────────────────────────────────────────────────
def _discover_ids(pg) -> dict:
    ids = {}

    def on_req(r):
        if r.method == "POST" and "next-action" in r.headers:
            body = r.post_data or ""
            kind = "grades" if "journeyInformations" in body else "schedules" if "startDate" in body else None
            if kind:
                ids.setdefault(kind, [r.headers["next-action"], r.headers.get("next-router-state-tree", "")])
    pg.on("request", on_req)
    pg.goto(HOME, wait_until="networkidle", timeout=60000)
    pg.get_by_text("출발지 선택").first.click(); pg.wait_for_timeout(700)
    pg.get_by_text("부산", exact=True).first.click(); pg.wait_for_timeout(700)
    pg.locator("text=오사카 >> visible=true").first.click(); pg.wait_for_timeout(1500)
    pg.locator("text=가는날 >> visible=true").first.click(); pg.wait_for_timeout(1000)
    # 운항일(동그라미)을 하나 누르면 객실 조회가 한 번 나간다 → 그 id를 얻는다
    pg.locator("button[class*='highlight-cabin']:visible").first.click(timeout=5000)
    pg.wait_for_timeout(2000)
    if set(ids) != {"grades", "schedules"}:
        raise RuntimeError(f"조회 id를 찾지 못함: {sorted(ids)}")
    return ids


def scrape(now: datetime) -> dict:
    from playwright.sync_api import sync_playwright
    start = now.strftime("%Y-%m-%dT00:00:00+09:00")
    raw = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1400, "height": 1300}, locale="ko-KR")
        ids = _discover_ids(pg)
        call = lambda kind, body: parse_action(pg.evaluate(FETCH_JS, [*ids[kind], [body, "ko"]]))  # noqa: E731
        for side, dep, arr in (("busan", BUSAN, OSAKA), ("osaka", OSAKA, BUSAN)):
            leg = {"transporterId": TRANSPORTER, "routeId": ROUTE,
                   "departureTransportNodeId": dep, "arrivalTransportNodeId": arr}
            sched = call("schedules", {**leg, "startDate": start})
            if not sched or sched.get("code") != 1:
                raise RuntimeError(f"{side} 운항 일정 조회 실패")
            rows = []
            for s in sched["data"]:
                d = s["departureSchedule"]
                grades = call("grades", {"journeyInformations": [{**leg, "departureSchedule": {"id": d["id"], "etd": d["etd"]}}],
                                         "passengerCountsPerCabin": [PARTY]})
                rows.append({"sched": s, "grades": grades})
                time.sleep(0.3)
            raw[side] = rows
        b.close()
    return raw


def main() -> int:
    now = datetime.now(KST)
    try:
        days = build(scrape(now))
    except Exception as e:  # 사이트 구조가 바뀌면 여기로 — 화면은 마지막 panstar.json을 유지
        print(f"{now:%Y-%m-%dT%H:%M} 팬스타 조회 실패: {e}")
        return 1
    data = {"updated": f"{now:%Y-%m-%d %H:%M} KST", "party": PARTY, **days}
    OUT_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    inside = sum(1 for side in days.values() for r in side.values() if r["inside"])
    total = sum(len(v) for v in days.values())
    print(f"{now:%Y-%m-%dT%H:%M} 팬스타 {total}편, 인사이드 예약 가능 {inside}편")
    return 0


if __name__ == "__main__":
    sys.exit(main())
