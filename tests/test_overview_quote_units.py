"""Original quote bases in daily and monthly overviews, independently of grids."""
from contextlib import closing

import pytest
from openpyxl import load_workbook

from feedstock import export
from test_ppi_history import _seed


@pytest.mark.parametrize("frequency,sheet", [("B", "總覽(當日)"), ("M", "總覽(當月)")])
def test_original_quotes_and_currency_columns(tmp_path, conn, monkeypatch, frequency, sheet):
    monkeypatch.setattr(export, "TREE", [("一、測試", ["crude_ine", "crude_brent", "jet_kerosene_usgulf"])])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7")])
    _seed(conn, "cn.fut.ine.crude", frequency=frequency, unit="CNY/bbl",
          values=[("2026-09-08", "2026-10", "703.3"), ("2026-09-08", "2026-11", "710")])
    _seed(conn, "intl.fut.brent", frequency=frequency, unit="USD/bbl", currency="USD",
          values=[("2026-09-07", "", "98"), ("2026-09-08", "", "99.330001831")])
    _seed(conn, "intl.spot.kerosene", frequency=frequency, unit="USD/gal", currency="USD",
          values=[("2026-09-07", "", "2.123"), ("2026-09-08", "", "2.345")])
    target = tmp_path / "quotes.xlsx"
    export.build_catalog(conn, target)
    with closing(load_workbook(target)) as wb:
        ws = wb[sheet]
        assert [ws.cell(3, c).value for c in range(7, 12)] == [
            "人民幣計價", "單位", "當日USDCNY", "美金計價", "單位"]
        assert [ws.cell(4, c).value for c in (7, 8, 10, 11)] == [703.3, "CNY/bbl", 100.47, "USD/bbl"]
        assert [ws.cell(5, c).value for c in (10, 11, 13)] == [99.33, "USD/bbl", 98]
        assert [ws.cell(6, c).value for c in (10, 11, 13)] == [2.345, "USD/gal", 2.123]
        assert ws["J6"].number_format == "#,##0.0000"
        assert ws.column_dimensions["K"].hidden is False
        assert ws.column_dimensions["M"].hidden is True
        assert ws.auto_filter.ref == "A3:Z6"
        assert ws["S3"].value == "較上次報價％（原幣）"
        assert wb["測試"]["D5"].value == round(2.345 * 330.96, 2)
