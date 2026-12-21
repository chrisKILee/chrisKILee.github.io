"""ferry_watch 순수 로직 테스트 (네트워크 없이)."""
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))

import ferry_watch as fw  # noqa: E402


def test_parse_calendar_reads_date_and_yen_price():
    html = (HERE / "fixture_calendar.html").read_text(encoding="utf-8")
    fares = fw.parse_calendar(html)
    assert fares[date(2026, 12, 24)] == 13500
    assert fares[date(2026, 12, 26)] == 6000
    assert date(2026, 12, 28) not in fares  # 운항 없음(disabled)
    assert len(fares) == 5


def test_parse_calendar_empty_month_returns_empty():
    assert fw.parse_calendar("<table></table>") == {}


def test_specials_are_dates_at_or_below_half_of_median():
    fares = {date(2027, 3, d): p for d, p in [(1, 13500), (2, 13500), (3, 13500), (4, 6000), (5, 8000)]}
    # 중앙값 13,500 → 기준 10,125(75%) 이하만 특가
    assert fw.find_specials(fares) == {date(2027, 3, 4): 6000, date(2027, 3, 5): 8000}


def test_alert_text_caps_long_lists():
    alerts = [("hakata_busan", f"2027-06-{d:02d}", 3500) for d in range(1, 26)]
    text = fw.alert_text(alerts)
    assert "외 10일" in text and text.count("•") == 15


def test_specials_empty_when_no_fares():
    assert fw.find_specials({}) == {}


def test_new_alerts_skip_already_notified_same_or_lower_price():
    specials = {"busan_hakata": {"2027-03-04": 6000, "2027-03-09": 6000}}
    notified = {"busan_hakata": {"2027-03-04": 6000}}
    assert fw.new_alerts(specials, notified) == [("busan_hakata", "2027-03-09", 6000)]


def test_new_alerts_fire_again_when_price_drops_further():
    specials = {"hakata_busan": {"2027-04-06": 3500}}
    notified = {"hakata_busan": {"2027-04-06": 6000}}
    assert fw.new_alerts(specials, notified) == [("hakata_busan", "2027-04-06", 3500)]


def test_best_round_trips_sorted_by_total_within_nights():
    out_f = {date(2027, 3, 2): 6000, date(2027, 3, 9): 6000, date(2027, 3, 10): 13500}
    back_f = {date(2027, 3, 4): 6000, date(2027, 3, 10): 3500, date(2027, 3, 20): 3500}
    trips = fw.best_round_trips(out_f, back_f, nights=(1, 2, 3, 4), limit=3)
    # 부산 출발 → 다음 날 아침 하카타 도착이므로 박수는 '하카타 출발일 - 부산 출발일'
    assert trips[0] == (date(2027, 3, 9), date(2027, 3, 10), 9500)
    assert trips[1] == (date(2027, 3, 2), date(2027, 3, 4), 12000)
    assert all(1 <= (b - a).days <= 4 for a, b, _ in trips)


def test_page_reads_both_json_files():
    page = (HERE.parent / "index.html").read_text(encoding="utf-8")
    script = (HERE.parent / "render.js").read_text(encoding="utf-8")
    assert 'src="render.js?v=' in page
    assert "data.json" in script and "agency.json" in script
    assert fw.BOOKING_URL in page


def test_page_has_three_route_tabs_with_times():
    page = (HERE.parent / "index.html").read_text(encoding="utf-8")
    for route in ("all", "fukuoka", "shimonoseki", "osaka"):
        assert f'id="r-{route}"' in page and f'href="#{route}"' in page
    for t in ("22:30", "12:30", "21:00", "19:45", "15:00", "16:00", "17:00"):
        assert t in page


def test_trips_serialize_to_iso_lists():
    trips = [(date(2027, 3, 9), date(2027, 3, 10), 9500)]
    assert fw.trips_json(trips) == [["2027-03-09", "2027-03-10", 9500]]


def test_official_alert_needs_notify_flag(monkeypatch):
    sent = []
    monkeypatch.setattr(fw, "post_webhook", lambda url, text: sent.append(text))
    monkeypatch.setenv("GCHAT_FERRY_WEBHOOK_URL", "https://example.invalid/hook")
    fw.maybe_alert([("busan_hakata", "2027-03-09", 6000)], notify=False, dry_run=False)
    assert sent == []


def test_official_fares_only_in_their_own_tab():
    page = (HERE.parent / "index.html").read_text(encoding="utf-8")
    script = (HERE.parent / "render.js").read_text(encoding="utf-8")
    assert 'id="r-official"' in page and 'href="#official"' in page
    assert '"후"' in script and '"시"' in script and '"오"' in script
    # 부·하(공식 편도) 표시는 drawOfficial 안에서만 쓴다
    official = script[script.index("function drawOfficial"):script.index("function drawOsaka")]
    rest = script.replace(official, "")
    assert '"부"' in official and '"부"' not in rest and '"하"' not in rest


def test_render_nights_filter_js():
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("node 없음")
    r = subprocess.run([node, str(HERE / "test_render_nights.cjs")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_render_js_is_cache_busted_with_its_hash():
    # render.js는 4시간 캐시된다 — 내용이 바뀌면 주소(?v=)도 바뀌어야 옛 스크립트와 섞이지 않는다
    import hashlib
    import re
    v = hashlib.md5((HERE.parent / "render.js").read_bytes()).hexdigest()[:8]
    html = (HERE.parent / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<script src="render\.js\?v=' + v + '"></script>', html), f"render.js?v={v} 로 바꿀 것"


def test_osaka_shows_fixed_fare_and_readable_labels():
    js = (HERE.parent / "render.js").read_text(encoding="utf-8")
    html = (HERE.parent / "index.html").read_text(encoding="utf-8")
    assert "OSAKA_FARE = 200000" in js            # 인사이드 4인실 1인 편도 고정 운임
    assert '"귀"' not in js and ">귀<" not in html  # 「귀」 대신 오사카행·부산행
    assert "오사카행" in js and "부산행" in js
