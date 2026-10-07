"""Price lineage, mixed-cadence fills and bounded official confirmations."""
from __future__ import annotations

import json
from calendar import monthrange
from collections import defaultdict
from contextlib import closing

import pytest
from openpyxl import load_workbook

from feedstock import books, export
from test_ppi_history import _seed


def test_monthly_fill_keeps_marker_and_source_without_reordering_sources():
    values = defaultdict(dict, {
        "spine": {"2026-04-01": 110.0},
        "first": {"2026-03-01": 90.0, "2026-04-01": 100.0},
        "second": {"2026-03-01": 80.0, "2026-03-04": 82.0},
    })
    monthly = {("first", "2026-03-01"), ("first", "2026-04-01")}
    origins = {}
    export._merge_fills(values, {"spine": ["first", "second"]}, monthly, origins=origins)
    assert values["spine"]["2026-03-01"] == 90.0
    assert ("spine", "2026-03-01") in monthly
    assert origins["spine"]["2026-03-01"] == "first"
    assert values["spine"]["2026-04-01"] == 110.0
    assert ("spine", "2026-04-01") not in monthly  # real daily spine stays daily
    dates = sorted(values["spine"])
    assert export._cell_value(dates, [values["spine"][d] for d in dates], "2026-03-03", 0,
                              {d for p, d in monthly if p == "spine"}) == (90.0, False)


def test_monthly_fill_does_not_count_as_daily_coverage_or_resurrect_suppressed_board():
    values = defaultdict(dict, {"spine": {"2026-03-01": 100.0},
                                "month": {"2026-03-01": 80.0}})
    monthly = {("spine", "2026-03-01"), ("month", "2026-03-01")}
    export._merge_fills(values, {"spine": ["month"]}, monthly)
    assert values["spine"]["2026-03-01"] == 100.0
    values["daily"] = {"2026-03-02": 91.0}
    export._merge_fills(values, {"spine": ["daily", "month"]}, monthly)
    assert "2026-03-01" not in values["spine"]
    assert ("spine", "2026-03-01") not in monthly


@pytest.mark.parametrize("spine_present", [False, True])
def test_main_overview_uses_same_fill_date_native_fx_previous_and_source(
        tmp_path, conn, monkeypatch, spine_present):
    monkeypatch.setattr(export, "TREE", [("一、測試", ["methanol"])])
    monkeypatch.setattr(export, "HISTORY_FILL", {"methanol": ["methanol_cngold"]})
    _seed(conn, "intl.fx.usdcny", values=[("2026-08-01", "", "7"),
                                        ("2026-08-05", "", "8"),
                                        ("2026-08-10", "", "9")])
    if spine_present:
        _seed(conn, "cn.spot.methanol", values=[("2026-08-03", "", "700")])
    _seed(conn, "cn.spot.methanol_cngold", values=[("2026-08-03", "", "693"),
                                                  ("2026-08-05", "", "880")])
    source_name = "fake_seed_cn_spot_methanol_cngold"
    monkeypatch.setitem(export._SOURCE_LABEL, source_name, "金投")
    path = tmp_path / "merged.xlsx"
    export.build_catalog(conn, path, window_days=0)
    with closing(load_workbook(path)) as wb:
        row = [wb["總覽(當日)"].cell(4, c).value for c in range(1, 17)]
        assert row[5] == "cn.spot.methanol"  # stable catalog identity
        assert row[6:11] == [880, "CNY/MT", 8, 110, "USD/MT"]
        assert row[11] == "2026-08-03"
        assert row[12] == (100 if spine_present else 99)
        assert row[13] == (10 if spine_present else 11.11)
        assert row[14:16] == ["2026-08-05", "金投"]
        assert wb["測試"]["B5"].value == 110


def test_jet_official_backup_beats_estimate_and_estimates_stay_in_approved_gap(
        tmp_path, conn, monkeypatch):
    monkeypatch.setattr(export, "TREE", [("一、航煤", ["jet_kerosene_official"])])
    _seed(conn, "intl.fx.usdcny", values=[("2017-01-01", "", "7"),
                                        ("2026-08-01", "", "8")])
    _seed(conn, "cn.spot.jet_kerosene_official", frequency="M",
          values=[("2026-07-01", "2026-07", "7000")])
    _seed(conn, "cn.spot.jet_kerosene_official_petro", frequency="M",
          values=[("2026-07-01", "", "6900"), ("2026-08-01", "", "8000"),
                  ("2026-09-01", "", "8400")])
    _seed(conn, "cn.spot.jet_kerosene_ndrc", frequency="M",
          values=[("2017-01-01", "", "5600")])
    monkeypatch.setitem(export._SOURCE_LABEL, "fake_seed_cn_spot_jet_kerosene_official_petro", "中石油官方")
    conn.execute("DROP VIEW v_jet_official_est")
    conn.execute("CREATE TABLE v_jet_official_est(ym TEXT, est_cny_mt REAL, actual_cny_mt REAL)")
    conn.executemany("INSERT INTO v_jet_official_est VALUES(?,?,?)", [
        ("2017-11", 9900, None), ("2017-12", 6300, None),
        ("2018-01", 7000, 6900), ("2023-08", 7700, None),
        ("2023-09", 9900, None), ("2026-08", 9900, 8000),
        ("2026-10", 9900, None),
    ])
    captured = {}
    original = export._category_sheet

    def capture(ws, cat, keys, names, series, grid, **kwargs):
        captured.update(dict(zip(*series["jet_kerosene_official"], strict=True)))
        return original(ws, cat, keys, names, series, grid, **kwargs)

    monkeypatch.setattr(export, "_category_sheet", capture)
    path = tmp_path / "jet.xlsx"
    export.build_catalog(conn, path, window_days=0)
    assert captured == {"2017-01-01": 800, "2017-12-01": 900, "2023-08-01": 1100,
                        "2026-07-01": 1000, "2026-08-01": 1000, "2026-09-01": 1050}
    with closing(load_workbook(path)) as wb:
        ov = wb["總覽(當月)"]
        assert [ov.cell(4, c).value for c in range(7, 17)] == [
            8400, "CNY/MT", 8, 1050, "USD/MT", "2026-08-01", 1000, 5, "2026-09-01", "中石油官方"]


def test_industrial_lithium_keeps_its_own_column_and_never_fills_battery_grade(tmp_path, conn):
    _seed(conn, "intl.fx.usdcny", values=[("2026-08-01", "", "7")])
    _seed(conn, "batt.cn.spot.lithium_carbonate", values=[("2026-08-03", "", "150000")])
    _seed(conn, "batt.cn.spot.lithium_carbonate_cngold",
          values=[("2026-08-03", "", "148000"), ("2026-08-04", "", "147000")])
    path = tmp_path / "battery.xlsx"
    export.build_book_catalog(conn, books.battery, path)
    with closing(load_workbook(path)) as wb:
        ws = wb["鋰鈷鎳"]
        assert [ws.cell(3, c).value for c in (2, 3)] == ["碳酸鋰（電池級）", "碳酸鋰（工業級）"]
        assert ws["A5"].value == "2026-08-04"
        assert ws["B5"].value is None and ws["C5"].value == 147000
        assert ws["B6"].value == 150000 and ws["C6"].value == 148000


def test_previous_point_is_relative_to_displayed_date_and_missing_fx_is_not_a_move():
    values = {"2026-08-03": 100.0, "2026-08-05": 120.0, "2026-08-07": 130.0}
    assert export._prev_point(values, "2026-08-05") == ("2026-08-03", 100, 20)
    assert export._prev_point(values, "2026-08-06") == ("2026-08-05", 120, None)


def test_cpc_month_chain_stops_at_missing_month_and_real_price_resets_anchor():
    prices = {"2026-04-02": 20.0, "2026-08-15": 25.0}
    notices = {"2026-05-02": "2026-05-31", "2026-07-02": "2026-07-31",
               "2026-08-02": "2026-08-31", "2026-09-02": "2026-09-30"}
    confirmed, expiry = export._cpc_lpg_confirmed(prices, notices)
    assert confirmed == {**prices, "2026-05-02": 20.0, "2026-09-02": 25.0}
    assert export._cpc_lpg_confirmed({}, notices) == ({}, {})
    dates = sorted(confirmed)
    values = [confirmed[d] for d in dates]
    assert export._cell_value(dates, values, "2026-05-29", 31, valid_through=expiry)[0] == 20
    assert export._cell_value(dates, values, "2026-06-01", 31, valid_through=expiry)[0] is None
    assert export._cell_value(dates, values, "2026-07-02", 31, valid_through=expiry)[0] is None
    assert export._cell_value(dates, values, "2026-09-30", 31, valid_through=expiry)[0] == 25
    assert export._cell_value(dates, values, "2026-10-01", 31, valid_through=expiry)[0] is None
    # A real quote late in a month must keep its pre-existing 31-day validity.
    actual, no_extra_expiry = export._cpc_lpg_confirmed({"2026-07-26": 20}, {})
    assert export._cell_value(list(actual), list(actual.values()), "2026-08-24", 31,
                              valid_through=no_extra_expiry)[0] == 20


def test_cpc_multiyear_butane_chain_and_subsequent_changes():
    # Actual archive shape: butane last changed in 2020-12 before three increases
    # in 2025-11, 2025-12 and 2026-01. Recent notices alone cannot bridge that gap.
    prices = {"2020-12-02": 19.75, "2025-11-02": 20.20,
              "2025-12-02": 21.90, "2026-01-02": 22.90}
    changed_months = {day[:7] for day in prices}
    notices = {f"{y}-{m:02}-02": f"{y}-{m:02}-{monthrange(y, m)[1]}"
               for y in range(2021, 2027) for m in range(1, 13)
               if f"{y}-{m:02}" <= "2026-09" and f"{y}-{m:02}" not in changed_months}
    assert len(notices) == 66
    confirmed, expiry = export._cpc_lpg_confirmed(prices, notices)
    assert all(confirmed[f"2025-{m:02}-02"] == 19.75 for m in (8, 9, 10))
    assert confirmed["2025-11-02"] == 20.20
    assert confirmed["2026-09-02"] == 22.90 and expiry["2026-09-02"] == "2026-09-30"
    del notices["2023-08-02"]
    with_gap, _ = export._cpc_lpg_confirmed(prices, notices)
    assert "2025-08-02" not in with_gap
    assert with_gap["2026-09-02"] == 22.90  # a later real price resets the proof chain


def test_cpc_confirmation_export_has_real_price_fx_source_and_bounded_month(tmp_path, conn, monkeypatch):
    monkeypatch.setattr(export, "TREE", [("一、測試", ["propane_cpc"])])
    _seed(conn, "tw.spot.propane_cpc", frequency="M", unit="TWD/kg", currency="TWD",
          values=[("2026-04-02", "", "20"), ("2026-06-02", "", "24")])
    _seed(conn, "intl.fx.usdtwd", values=[("2026-04-01", "", "40"),
                                        ("2026-05-01", "", "32"),
                                        ("2026-06-01", "", "30"),
                                        ("2026-06-03", "", "50")])
    # Extra observed dates form the book-wide axis without inventing price observations.
    _seed(conn, "cn.spot.methanol", values=[("2026-05-29", "", "700"),
                                          ("2026-06-01", "", "700"),
                                          ("2026-07-01", "", "700")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-04-01", "", "7")])
    days = ["2026-05-02", "2026-06-02"]
    _seed(conn, "tw.event.lpg_industrial_cpc", frequency="I", price_type="adjustment",
          unit="TWD/kg", currency="TWD", values=[(d, d[:7], "0") for d in days],
          row_locators={d: json.dumps({"event": "unchanged", "source_url": "https://www.cpc.com.tw/News_Content.aspx?s=1",
                                      "valid_through": "2026-05-31" if d[5:7] == "05" else "2026-06-30"}) for d in days})
    path = tmp_path / "cpc.xlsx"
    export.build_catalog(conn, path, window_days=0)
    with closing(load_workbook(path)) as wb:
        ws = wb["測試"]
        values = {ws.cell(r, 1).value: ws.cell(r, 2).value for r in range(5, ws.max_row+1)}
        assert values["2026-05-29"] == 625  # 20 / 32 * 1000; confirmation-date historical FX
        assert values["2026-06-01"] is None
        assert values["2026-06-02"] == 800  # actual tax/price change wins even with zero notice
        assert values["2026-07-01"] == 800  # original actual quote retains its existing 31-day cap
        assert 0 not in values.values()
        ov = wb["總覽(當月)"]
        assert ov["F4"].value == "tw.spot.propane_cpc"
        assert ov["J4"].value == 0.8 and ov["K4"].value == "USD/kg"
        assert ov["O4"].value == "2026-06-02"


def test_cpc_latest_confirmation_is_labelled_and_uses_its_historical_fx(tmp_path, conn, monkeypatch):
    monkeypatch.setattr(export, "TREE", [("一、測試", ["propane_cpc"])])
    _seed(conn, "tw.spot.propane_cpc", frequency="M", unit="TWD/kg", currency="TWD",
          values=[("2026-04-02", "", "20")])
    _seed(conn, "intl.fx.usdtwd", values=[("2026-04-01", "", "40"),
                                        ("2026-05-01", "", "32"),
                                        ("2026-05-05", "", "50")])
    proof = json.dumps({"event": "unchanged", "source_url": "https://www.cpc.com.tw/News_Content.aspx?s=1",
                        "valid_through": "2026-05-31"})
    _seed(conn, "tw.event.lpg_industrial_cpc", frequency="I", price_type="adjustment",
          unit="TWD/kg", currency="TWD", values=[("2026-05-02", "2026-05", "0")],
          row_locators={"2026-05-02": proof})
    path = tmp_path / "confirmation.xlsx"
    export.build_catalog(conn, path, window_days=0)
    with closing(load_workbook(path)) as wb:
        ov = wb["總覽(當月)"]
        assert [ov.cell(4, c).value for c in range(10, 17)] == [
            0.625, "USD/kg", "2026-04-02", 0.5, 25, "2026-05-02", "台灣中油（既有牌價＋不調價公告確認）"]
        assert wb["總覽(當日)"].max_row == 3  # adjustment event is not a product row


@pytest.mark.parametrize("proof", ["{}", "[]", '{"event":"unchanged","valid_through":"2027-12-31","source_url":"https://www.cpc.com.tw/x"}',
                                  '{"event":"unchanged","valid_through":"2026-05-31","source_url":"https://not-cpc.test/x"}'])
def test_cpc_invalid_confirmation_cannot_extend_prices(conn, proof):
    _seed(conn, "tw.event.lpg_industrial_cpc", frequency="I", price_type="adjustment",
          unit="TWD/kg", currency="TWD", values=[("2026-05-02", "2026-05", "0")],
          row_locators={"2026-05-02": proof})
    assert export._cpc_lpg_notices(conn) == {}
