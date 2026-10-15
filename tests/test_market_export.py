"""Shared native quote semantics, real dates, usable Excel charts and pending files."""
from contextlib import closing
from datetime import date
from decimal import Decimal

from openpyxl import load_workbook

from feedstock import config, market, market_export, market_settings
from test_ppi_history import _seed


def test_summary_has_original_units_real_history_and_hidden_data_charts(conn, tmp_path, monkeypatch):
    keys = ["cn.spot.a", "cn.spot.b", "cn.spot.c", "cn.spot.d"]
    specs = []
    for i, key in enumerate(keys):
        specs.append(_seed(conn, key, unit="USD/gal", currency="USD",
                           values=[("2026-09-01", "", str(2+i)), ("2026-09-11", "", str(3+i))]))
    monkeypatch.setattr(config, "load", lambda: config.Config(specs, {}))
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    data.series = {k: data.series[k] for k in keys}
    market_settings.save(market_settings.Preferences((keys[0],), (
        market_settings.Preset("=Literal name", tuple(keys), start="2026-09-01", end="2026-09-12"),)))
    target = tmp_path / "summary.xlsx"
    market_export.build_summary(data, target)
    with closing(load_workbook(target)) as wb:
        assert [s.title for s in wb if s.sheet_state == "visible"] == [
            "跨產業總覽", "關注與漲跌", "比較圖表", "資料明細與來源", "產品識別碼"]
        summary = wb["跨產業總覽"]
        assert (summary["F4"].value, summary["G4"].value, summary["J4"].value) == (3, "USD/gal", "2026-09-11")
        assert summary["L4"].value == 0.5
        assert summary["O4"].hyperlink and summary["S3"].value == "有效期間至"
        assert wb["關注與漲跌"]["A4"].value == "★"
        chart_ws = wb["比較圖表"]
        assert chart_ws["A4"].value == "=Literal name" and chart_ws["A4"].data_type == "s"
        chart = chart_ws._charts[0]
        assert len(chart.series) == 4 and not chart.visible_cells_only
        assert chart.x_axis.axPos == "b" and chart.x_axis.numFmt.formatCode == "yyyy-mm"
        for series in chart.series:
            ref = series.xVal.numRef.f
            sheet = wb[ref.split("!")[0].strip("'")]
            assert sheet.sheet_state == "hidden"
            assert sheet["A2"].value.date() == date(2026, 9, 1)
            assert sheet["A3"].value.date() == date(2026, 9, 11)
        detail = wb["資料明細與來源"]
        assert detail.max_row == 11  # Eight actual points, no synthetic weekend row.
        assert all(row[3] != "2026-09-12" for row in detail.iter_rows(min_row=4, values_only=True))


def test_confirmation_keeps_original_observation_and_historical_fx(conn):
    import json
    key = "tw.spot.propane_cpc"
    _seed(conn, key, frequency="M", unit="TWD/kg", currency="TWD",
          values=[("2026-04-02", "", "20")])
    event = "tw.event.lpg_industrial_cpc"
    proof = json.dumps({"event": "unchanged", "valid_through": "2026-05-31",
                        "source_url": "https://www.cpc.com.tw/News_Content.aspx?n=28&s=123"})
    _seed(conn, event, frequency="I", price_type="adjustment", unit="TWD/kg", currency="TWD",
          values=[("2026-05-02", "2026-05", "0")], row_locators={"2026-05-02": proof})
    _seed(conn, "intl.fx.usdtwd", values=[("2026-04-02", "", "30"),
                                        ("2026-05-01", "", "32"), ("2026-05-20", "", "35")])
    data = market.MarketData(conn, today=date(2026, 5, 15))
    q = data.quote(key)
    assert (q.latest.day, q.latest.display_day, q.latest.valid_through) == ("2026-04-02", "2026-05-02", "2026-05-31")
    assert q.state == "valid" and q.change_pct == 0
    assert data.fx(q.latest)[0] == Decimal("0.625")
    assert data.history(key, "2026-05-01", "2026-05-31") == []
    assert len(data.history(key, "2026-04-01", "2026-05-31")) == 1


def test_usd_currency_with_cent_quote_unit_scales_only_comparison_price(conn, tmp_path):
    key = "intl.spot.rubber_tsr20_sgx"
    _seed(conn, key, currency="USD", unit="UScent/kg", values=[("2026-09-04", "", "234.37")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    data.series = {key: data.series[key]}
    point = data.quote(key).latest
    assert (point.value, point.unit) == (Decimal("234.37"), "UScent/kg")
    assert data.fx(point) == (Decimal("2.3437"), "100 UScent = 1 USD")
    target = tmp_path / "summary.xlsx"
    market_export.build_summary(data, target)
    with closing(load_workbook(target)) as wb:
        row = next(wb["跨產業總覽"].iter_rows(min_row=4, max_row=4, values_only=True))
        assert row[5:9] == (234.37, "UScent/kg", 2.3437, "USD/kg")


def test_index_rejects_unit_drift_from_an_approved_fill(conn):
    from dataclasses import replace

    _seed(conn, "cn.spot.a", values=[("2026-09-01", "", "10")])
    data = market.MarketData(conn, today=date(2026, 9, 12))
    a = data.quote("cn.spot.a").latest
    data._history[("cn.spot.a", "2026-09-01", "2026-09-12", True)] = [
        a, replace(a, key="cn.spot.fill", day="2026-09-11", unit="CNY/kg")]
    result = market.compare(data, ["cn.spot.a"], "2026-09-01", "2026-09-12")
    assert result.series == {} and result.unavailable == {"cn.spot.a": "basis_changed"}


def test_excel_chart_retains_nonmatching_monthly_and_daily_dates(conn, tmp_path):
    daily, monthly, empty = "cn.spot.a", "intl.spot.b", "intl.spot.empty"
    _seed(conn, daily, values=[("2026-08-28", "", "10"), ("2026-09-11", "", "12")])
    _seed(conn, monthly, frequency="M", unit="USD/gal", currency="USD",
          values=[("2026-08-01", "2026-08", "1"), ("2026-09-01", "2026-09", "2")])
    _seed(conn, empty, values=[])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    data.series = {k: data.series[k] for k in (daily, monthly, empty)}
    market_settings.save(market_settings.Preferences(comparisons=(
        market_settings.Preset("Mixed cadence", (daily, monthly, empty), mode="absolute",
                               start="2026-08-01", end="2026-09-12"),)))
    target = tmp_path / "mixed.xlsx"
    market_export.build_summary(data, target)
    with closing(load_workbook(target)) as wb:
        ws = wb["比較圖表"]
        assert ws["B4"].value == "起點＝100"
        assert "2/3" in ws["E4"].value and "自動使用起點＝100" in ws["E4"].value
        assert "2026-08-28" in ws["D4"].value and "2026-08-01" in ws["D4"].value
        chart = ws._charts[0]
        assert len(chart.series) == 2
        ref = chart.series[0].xVal.numRef.f
        sheet = wb[ref.split("!")[0].strip("'")]
        assert [(sheet.cell(n, 1).value.date(), sheet.cell(n, 2).value) for n in (2, 3)] == [
            (date(2026, 8, 28), 100), (date(2026, 9, 11), 120)]
        assert [(sheet.cell(n, 3).value.date(), sheet.cell(n, 4).value) for n in (2, 3)] == [
            (date(2026, 8, 1), 100), (date(2026, 9, 1), 200)]


def test_requested_material_history_is_not_capped_and_keeps_monthly_and_suppliers(conn):
    from openpyxl import Workbook

    first, second = "cn.spot.dcpd_98_chuanheyuan_cb", "cn.spot.dcpd_98_hengjiu_cb"
    _seed(conn, first, unit="CNY/MT", currency="CNY", values=[
        ("2022-08-01", "", "7000"), ("2022-08-01", "2022-08", "7100"),
        ("2026-10-14", "", "7200")])
    _seed(conn, second, unit="CNY/MT", currency="CNY", values=[("2022-08-01", "", "8000")])
    _seed(conn, "cn.spot.unrelated", values=[("2022-08-01", "", "99")])
    data = market.MarketData(conn, today=date(2026, 10, 16), metadata=False)
    wb = Workbook()
    # Historical storage may predate the verified producer classification.
    from dataclasses import replace
    for key in (first, second):
        data.series[key] = replace(data.series[key], quote_type="producer")
    market_export.material_history_sheet(wb.active, data)
    ws = wb.active
    rows = list(ws.iter_rows(min_row=4, values_only=True))
    assert len(rows) == 4
    assert {(r[3], r[4], r[5], r[10]) for r in rows} == {
        ("2022-08-01", "日報價", 7000, first), ("2022-08-01", "2022-08", 7100, first),
        ("2026-10-14", "日報價", 7200, first), ("2022-08-01", "日報價", 8000, second)}
    assert all(r[6] == "CNY/MT" and r[7] == "廠商參考價" for r in rows)
    assert ws.column_dimensions["K"].hidden and ws.column_dimensions["L"].hidden
    assert ws.freeze_panes == "D4" and ws.auto_filter.ref == "A3:L7"
    assert ws["I4"].hyperlink and ws["L4"].hyperlink
    wb.close()
