"""panstar_watch 순수 로직 테스트 — 실제 팬스타 응답을 줄인 픽스처 사용."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
import panstar_watch as pw  # noqa: E402

SAMPLE = json.loads((HERE / "fixtures" / "panstar_sample.json").read_text(encoding="utf-8"))


def test_parse_action_reads_line_one():
    text = '0:{"a":"$@1"}\n1:{"code":1,"data":[1,2]}\n'
    assert pw.parse_action(text) == {"code": 1, "data": [1, 2]}
    assert pw.parse_action("garbage") is None


def test_cheapest_fare_skips_fare_types_without_cabins():
    it = {"passTypes": [
        {"name": "일반", "availableCabinCount": 1, "pricesByAge": [{"division": "성인", "price": 200000}, {"division": "소아", "price": 100000}]},
        {"name": "할인", "availableCabinCount": 0, "pricesByAge": [{"division": "성인", "price": 149000}, {"division": "소아", "price": 74500}]},
    ]}
    assert pw.cheapest_fare(it) == {"fare": "일반", "adult": 200000, "child": 100000, "left": 1}
    it["passTypes"][1]["availableCabinCount"] = 2
    assert pw.cheapest_fare(it)["fare"] == "할인"
    it["passTypes"][0]["availableCabinCount"] = it["passTypes"][1]["availableCabinCount"] = 0
    assert pw.cheapest_fare(it) is None


def test_day_record_inside_available():
    row = next(x for x in SAMPLE["busan"] if x["sched"]["departureSchedule"]["etd"].startswith("2026-12-22"))
    d, rec = pw.day_record(row)
    assert d == "2026-12-22"
    assert rec["time"] == "16:00" and rec["closed"] is False
    assert rec["inside"] == {"fare": "일반", "adult": 200000, "child": 100000, "left": 1}


def test_day_record_sold_out_and_ocean_only():
    rows = {x["sched"]["departureSchedule"]["etd"][:10]: x for x in SAMPLE["busan"]}
    _, all_gone = pw.day_record(rows["2026-12-24"])
    assert all_gone["inside"] is None and all_gone["ocean"] is None
    _, ocean = pw.day_record(rows["2026-12-27"])
    assert ocean["inside"] is None and ocean["ocean"]["adult"] == 250000


def test_day_record_discount_fare():
    _, rec = pw.day_record(SAMPLE["osaka"][0])
    assert rec["inside"]["fare"] == "할인" and rec["inside"]["adult"] == 149000


def test_build_keys_by_direction_and_date():
    out = pw.build(SAMPLE)
    assert set(out) == {"busan", "osaka"}
    assert list(out["busan"]) == ["2026-12-22", "2026-12-24", "2026-12-27"]
