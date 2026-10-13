"""Display-currency histories retain original observations and historical FX."""
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from feedstock import market
from test_ppi_history import _seed


@pytest.mark.parametrize(("currency", "unit", "fx_key", "rates", "values", "expected"), [
    ("CNY", "CNY/MT", "intl.fx.usdcny", ("7", "8"), ("700", "800"), (100, 100)),
    ("TWD", "TWD/kg", "intl.fx.usdtwd", ("30", "32"), ("60", "64"), (2, 2)),
    ("EUR", "EUR/MT", "intl.fx.eurusd", ("1.1", "1.2"), ("500", "500"), (550, 600)),
    ("USD", "UScent/kg", "", ("", ""), ("234.37", "250"), (Decimal("2.3437"), Decimal("2.5"))),
    ("USD", "USD/bbl", "", ("", ""), ("99.33", "100"), (Decimal("99.33"), 100)),
])
def test_currency_history_uses_each_quote_date_and_preserves_original_points(
        conn, currency, unit, fx_key, rates, values, expected):
    key = "cn.spot.currency_test"
    _seed(conn, key, currency=currency, unit=unit,
          values=[("2026-09-02", "", values[0]), ("2026-09-11", "", values[1])])
    if fx_key:
        _seed(conn, fx_key, values=[("2026-09-01", "", rates[0]),
                                   ("2026-09-10", "", rates[1]),
                                   ("2026-09-20", "", "1000")])
    data = market.MarketData(conn, today=date(2026, 9, 21), metadata=False)
    before = data.history(key, "2026-09-01", "2026-09-21")
    result = market.compare(data, [key], "2026-09-01", "2026-09-21", currency="USD")
    assert result.currency == "USD" and result.mode == "absolute"
    assert result.unit(key) == "USD/" + unit.split("/", 1)[1]
    assert [(p.day, v) for p, v in result.series[key]] == list(zip(
        ("2026-09-02", "2026-09-11"), expected, strict=True))
    assert all(original is shown[0] for original, shown in zip(before, result.series[key], strict=True))
    assert [p.value for p in before] == list(map(Decimal, values))
    assert all(p.unit == unit and p.currency == currency for p in before)
    assert [result.quote_price(key, i) for i in range(2)] == list(expected)
    assert [tuple(row) for row in conn.execute("SELECT obs_date,value_text FROM v_price WHERE series_key=? ORDER BY obs_date",
                            (key,))] == [("2026-09-02", values[0]), ("2026-09-11", values[1])]


def test_same_quantity_different_currencies_restore_absolute_usd_prices(conn):
    keys = ["cn.spot.currency_cny", "intl.spot.currency_usd"]
    _seed(conn, keys[0], values=[("2026-09-02", "", "700"), ("2026-09-11", "", "800")])
    _seed(conn, keys[1], currency="USD", unit="USD/MT",
          values=[("2026-09-02", "", "100"), ("2026-09-11", "", "110")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7"), ("2026-09-10", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    native = market.compare(data, keys, "2026-09-01", "2026-09-12")
    assert native.mode == "indexed" and native.native_fallback
    usd = market.compare(data, keys, "2026-09-01", "2026-09-12", currency="USD")
    assert usd.mode == "absolute" and not usd.native_fallback
    assert usd.unit(keys[0]) == usd.unit(keys[1]) == "USD/MT"
    assert [v for _, v in usd.series[keys[0]]] == [100, 100]
    assert [v for _, v in usd.series[keys[1]]] == [100, 110]
    assert usd.spread is None  # Currency normalization does not prove matching terms.


@pytest.mark.parametrize(("unit", "currency"), [("USD/bbl", "USD"), ("CNY/kg", "CNY")])
def test_quantity_units_still_require_indexing_after_usd_conversion(conn, unit, currency):
    keys = ["cn.spot.currency_mt", "intl.spot.currency_other"]
    _seed(conn, keys[0], values=[("2026-09-02", "", "700"), ("2026-09-11", "", "800")])
    _seed(conn, keys[1], currency=currency, unit=unit,
          values=[("2026-09-02", "", "70"), ("2026-09-11", "", "80")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7"), ("2026-09-10", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    usd = market.compare(data, keys, "2026-09-01", "2026-09-12", currency="USD")
    assert usd.mode == "indexed" and usd.native_fallback and usd.spread is None
    assert [v for _, v in usd.series[keys[0]]] == [100, 100]
    assert usd.unit(keys[0]) == "USD/MT"
    assert usd.unit(keys[1]) == "USD/" + unit.split("/", 1)[1]
    assert usd.quote_price(keys[0], 1) == 100


def test_indexed_usd_curve_uses_converted_baseline_and_keeps_quote_price_tooltips(conn):
    key = "cn.spot.currency_index"
    _seed(conn, key, values=[("2026-09-02", "", "1400"), ("2026-09-11", "", "1680")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7"), ("2026-09-10", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    usd = market.compare(data, [key], "2026-09-01", "2026-09-12", "indexed", currency="USD")
    assert [v for _, v in usd.series[key]] == [100, 105]
    assert usd.base_dates[key] == "2026-09-02"
    assert [usd.quote_price(key, i) for i in range(2)] == [200, 210]


def test_missing_early_fx_never_uses_a_future_rate_and_index_starts_at_real_convertible_quote(conn):
    key = "cn.spot.currency_missing"
    _seed(conn, key, values=[("2026-09-02", "", "700"), ("2026-09-11", "", "800")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-10", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    usd = market.compare(data, [key], "2026-09-01", "2026-09-12", "indexed", currency="USD")
    assert usd.missing_fx == {key: 1}
    assert [(p.day, v) for p, v in usd.series[key]] == [("2026-09-11", 100)]
    assert usd.base_dates[key] == "2026-09-11"
    native = market.compare(data, [key], "2026-09-01", "2026-09-12")
    assert [p.day for p, _ in native.series[key]] == ["2026-09-02", "2026-09-11"]


def test_missing_fx_excludes_only_affected_series_and_does_not_fill_zero(conn):
    keys = ["cn.spot.currency_missing", "intl.spot.currency_usd"]
    _seed(conn, keys[0], values=[("2026-09-02", "", "700")])
    _seed(conn, keys[1], currency="USD", unit="USD/MT", values=[("2026-09-02", "", "100")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    usd = market.compare(data, keys, "2026-09-01", "2026-09-12", currency="USD")
    assert usd.unavailable == {keys[0]: "missing_fx"}
    assert usd.missing_fx == {keys[0]: 1} and set(usd.series) == {keys[1]}
    assert usd.unit(keys[0]) == "" and usd.series[keys[1]][0][1] == 100


def test_currency_conversion_does_not_merge_changed_economic_identity(conn):
    key = "cn.spot.currency_basis"
    _seed(conn, key, values=[("2026-09-02", "", "700")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    point = data.quote(key).latest
    data._history[(key, "2026-09-01", "2026-09-12", True)] = [
        point, replace(point, day="2026-09-11", config={"grade": "different_grade"})]
    result = market.compare(data, [key], "2026-09-01", "2026-09-12", currency="USD")
    assert result.unavailable == {key: "basis_changed"} and not result.series


def test_unknown_display_currency_is_rejected(conn):
    _seed(conn, "cn.spot.currency_test", values=[("2026-09-02", "", "700")])
    data = market.MarketData(conn, metadata=False)
    with pytest.raises(ValueError, match="Unknown display currency"):
        market.compare(data, ["cn.spot.currency_test"], "2026-09-01", "2026-09-12", currency="EUR")
