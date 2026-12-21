"""agency_watch 순수 로직 테스트 (브라우저 없이)."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import agency_watch as aw  # noqa: E402

TODAY = date(2026, 12, 20)


def test_parse_date_label_variants():
    assert aw.parse_date_label("2027-01-02\t(토)", TODAY) == date(2027, 1, 2)
    assert aw.parse_date_label("2027-02-04(목)★설 연휴★", TODAY) == date(2027, 2, 4)
    assert aw.parse_date_label("2027-02-08 (월)", TODAY) == date(2027, 2, 8)


def test_parse_date_label_fixes_wrong_year_typo():
    # 판매처 오타 '2026-01-08' → 앞뒤 맥락상 2027-01-08
    assert aw.parse_date_label("2026-01-08(금) (품절)", TODAY) == date(2027, 1, 8)


def test_parse_date_label_rejects_non_date():
    assert aw.parse_date_label("◎ 출발날짜 (필수)", TODAY) is None


def test_date_label_soldout_flag():
    assert aw.is_soldout("2027-01-03(일) (품절)") is True
    assert aw.is_soldout("2027-01-05(화)") is False


def test_parse_options_block():
    text = (
        "◎ 일정선택 *\n◎ 일정선택 (필수)\n"
        "A-1. 왕복승선권 2박3일(선내1박/현지1박)\n147,000원 (품절)\n"
        "A-4. 왕복승선권 5박6일(선내1박/현지4박)\n162,000원\n"
        "B. 부산출발 편도\n93,000원 (품절)\n"
    )
    opts = aw.parse_options(text)
    assert opts == [
        {"name": "A-1. 왕복승선권 2박3일(선내1박/현지1박)", "price": 147000, "soldout": True, "round": True},
        {"name": "A-4. 왕복승선권 5박6일(선내1박/현지4박)", "price": 162000, "soldout": False, "round": True},
        {"name": "B. 부산출발 편도", "price": 93000, "soldout": True, "round": False},
    ]


def test_cheapest_round_ignores_soldout_and_oneway():
    opts = [
        {"name": "A-1", "price": 99000, "soldout": True, "round": True},
        {"name": "A-2", "price": 120000, "soldout": False, "round": True},
        {"name": "B", "price": 50000, "soldout": False, "round": False},
    ]
    assert aw.cheapest_round(opts) == 120000
    assert aw.cheapest_round([opts[0], opts[2]]) is None


def test_agency_specials_use_median_of_available_round_trips():
    mins = {"2027-01-05": 150000, "2027-01-06": 150000, "2027-01-07": 150000, "2027-01-12": 100000}
    # 중앙값 150,000 × 0.75 = 112,500 이하
    assert aw.find_specials(mins) == {"2027-01-12": 100000}


def test_products_cover_three_routes_shimonoseki_included():
    routes = {r for r, _ in aw.PRODUCTS.values()}
    assert {"fukuoka", "shimonoseki"} <= routes
    assert aw.PRODUCTS["254"][0] == "shimonoseki" and aw.PRODUCTS["997"][0] == "shimonoseki"


def test_round_mins_by_route_keeps_routes_apart():
    opt = lambda p: {"options": [{"name": "A", "price": p, "soldout": False, "round": True}], "soldout": False}
    products = {"544": {"2027-03-02": opt(150000)}, "997": {"2027-03-02": opt(89000)}, "254": {"2027-01-05": opt(95000)}}
    by = aw.round_mins_by_route(products)
    assert by == {"fukuoka": {"2027-03-02": 150000}, "shimonoseki": {"2027-01-05": 95000, "2027-03-02": 89000}}


def test_specials_are_judged_within_each_route():
    by = {"fukuoka": {"a": 150000, "b": 150000, "c": 100000}, "shimonoseki": {"a": 89000, "b": 89000, "c": 89000}}
    sp = aw.specials_by_route(by)
    assert sp == {"fukuoka": {"c": 100000}, "shimonoseki": {}}


def test_alert_text_names_route():
    assert "시모노세키" in aw.alert_text([("2027-03-02", 66000)], "shimonoseki")


def test_local_nights_parses_option_names():
    assert aw.local_nights("A-2. 왕복승선권 3박4일(선내1박/현지2박)") == 2
    assert aw.local_nights("A-1. 왕복승선권 2박3일(현지무박/선내2박)") == 0
    assert aw.local_nights("B. 부산출발 편도") is None


def test_alert_basis_is_local_two_nights():
    opts = [
        {"name": "A-1. 왕복 2박3일(현지무박/선내2박)", "price": 89000, "soldout": False, "round": True},
        {"name": "A-3. 왕복 4박5일(현지2박/선내2박)", "price": 120000, "soldout": False, "round": True},
    ]
    assert aw.cheapest_round(opts) == 89000                      # 일정 무관(화면 데이터용)
    assert aw.cheapest_round(opts, aw.ALERT_NIGHTS) == 120000    # 알림 기준 = 현지 2박
    products = {"997": {"2027-03-02": {"soldout": False, "options": opts},
                        "2027-03-03": {"soldout": False, "options": opts[:1]}}}
    by = aw.round_mins_by_route(products, aw.ALERT_NIGHTS)
    assert by == {"shimonoseki": {"2027-03-02": 120000}}        # 2박 상품 없는 날은 빠짐
