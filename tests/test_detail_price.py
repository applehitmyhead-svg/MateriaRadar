"""Exercise the price switch using actual observations and historical FX."""
from dataclasses import replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from feedstock import market
from feedstock.app.dashboard import Dashboard
from feedstock.app.icons import raster
from test_ppi_history import _seed


class Text:
    def __init__(self):
        self.value = ""

    def set(self, value):
        self.value = value


class Button:
    def __init__(self):
        self.state = "disabled"

    def configure(self, **options):
        self.state = options["state"]

    def cget(self, _option):
        return self.state


def dashboard():
    app = Dashboard.__new__(Dashboard)
    app.detail_key = None
    app.quote_fx = {}
    app.detail_native_point = None
    app.detail_converted_price = None
    app.detail_display_usd = False
    app.detail_payload = None
    app.compare_display_usd = False
    app.detail_price = Text()
    app.detail_price_switch = Button()
    return app


@pytest.mark.parametrize(("currency", "unit", "fx_key", "rate", "value", "native", "converted"), [
    ("CNY", "CNY/MT", "intl.fx.usdcny", "7", "700", "700  CNY/MT", "100  USD/MT"),
    ("TWD", "TWD/kg", "intl.fx.usdtwd", "32", "64", "64  NTD/kg", "2  USD/kg"),
    ("EUR", "EUR/MT", "intl.fx.eurusd", "1.1", "500", "500  EUR/MT", "550  USD/MT"),
    ("USD", "UScent/kg", "", "", "234.37", "234.37  UScent/kg", "2.3437  USD/kg"),
])
def test_price_toggle_uses_historical_fx_and_keeps_original_quantity(
        conn, currency, unit, fx_key, rate, value, native, converted):
    key = "cn.spot.methanol"
    _seed(conn, key, currency=currency, unit=unit, values=[("2026-09-10", "", value)])
    if fx_key:
        _seed(conn, fx_key, values=[("2026-09-09", "", rate), ("2026-09-11", "", "1000")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    point = data.quote(key).latest
    app = dashboard()
    app._set_detail_price_context(key, point)
    assert app.detail_price.value == native and app.detail_price_switch.state == "disabled"
    app.detail_converted_price, _ = data.fx(point)
    app._render_detail_price()
    assert app.detail_price_switch.state == "normal"
    app._toggle_detail_price()
    assert app.detail_price.value == converted
    assert point.value == Decimal(value) and point.unit == unit
    app._set_detail_price_context(key, point)  # Filtering/date controls must retain the display choice.
    assert app.detail_price.value == converted
    app._toggle_detail_price()
    assert app.detail_price.value == native


@pytest.mark.parametrize(("currency", "unit"), [("CNY", "CNY/MT"), ("USD", "USD/bbl")])
def test_missing_fx_and_already_usd_disable_conversion(conn, currency, unit):
    key = "cn.spot.methanol"
    _seed(conn, key, currency=currency, unit=unit, values=[("2026-09-10", "", "700")])
    data = market.MarketData(conn, metadata=False)
    point = data.quote(key).latest
    app = dashboard()
    app._set_detail_price_context(key, point)
    app.detail_converted_price, _ = data.fx(point)
    app._render_detail_price()
    before = app.detail_price.value
    assert app.detail_price_switch.state == "disabled"
    app._toggle_detail_price()
    assert not app.detail_display_usd and app.detail_price.value == before


def test_changed_quote_revision_or_product_resets_price_display(conn):
    key = "cn.spot.methanol"
    _seed(conn, key, values=[("2026-09-10", "", "700")])
    point = market.MarketData(conn, metadata=False).quote(key).latest
    app = dashboard()
    app._set_detail_price_context(key, point)
    app.detail_converted_price = Decimal("100")
    app._render_detail_price()
    app._toggle_detail_price()
    revised = replace(point, value=Decimal("770"), revision=1)
    app._set_detail_price_context(key, revised)
    assert app.detail_converted_price is None and not app.detail_display_usd
    assert app.detail_price.value == "770  CNY/MT"
    app.detail_display_usd = True
    app.detail_converted_price = Decimal("110")
    app._set_detail_price_context("another.product", revised)
    assert app.detail_converted_price is None and not app.detail_display_usd
    app._set_detail_price_context(None, None)
    assert app.detail_price.value == "—" and app.detail_price_switch.state == "disabled"


def test_empty_chart_period_still_applies_available_fx(conn):
    key = "cn.spot.methanol"
    _seed(conn, key, values=[("2026-09-10", "", "700")])
    point = market.MarketData(conn, metadata=False).quote(key).latest
    app = dashboard()
    app._set_detail_price_context(key, point)
    app.detail_plot = SimpleNamespace()
    app.tx = lambda chinese, _english: chinese
    app._empty_plot = lambda *_: None
    app._plot((market.Comparison("absolute", {key: []}, None),
               "intl.fx.usdcny 2026-09-10 = 7", Decimal("100"), "CNY/MT"), detail=True)
    app._toggle_detail_price()
    assert app.detail_price.value == "100  USD/MT"


def test_price_arrow_artwork_preserves_transparency_at_display_sizes():
    for size in (20, 30, 40, 60):
        image = raster("price_swap", (size, size))
        assert image.mode == "RGBA" and image.size == (size, size)
        alpha = image.getchannel("A")
        assert alpha.getextrema() == (0, 255)
        assert sum(alpha.histogram()[1:255]) > 0
        assert image.getpixel((0, 0))[3] == 0


def test_price_conversion_is_available_before_chart_and_without_valid_chart_dates(conn):
    key = "cn.spot.methanol"
    _seed(conn, key, values=[("2026-09-10", "", "700")])
    point = market.MarketData(conn, metadata=False).quote(key).latest
    app = dashboard()
    app.quote_fx[key] = (point, Decimal("100"), "intl.fx.usdcny 2026-09-10 = 7")
    app._set_detail_price_context(key, point)
    assert app.detail_price_switch.state == "normal"
    app._toggle_detail_price()
    assert app.detail_price.value == "100  USD/MT"
    app.quote_fx[key] = (point, Decimal("105"), "revised FX")
    app._set_detail_price_context(key, point)
    assert app.detail_display_usd and app.detail_price.value == "105  USD/MT"


def test_detail_switch_redraws_the_same_cached_history_in_selected_currency(conn):
    key = "cn.spot.methanol"
    _seed(conn, key, values=[("2026-09-02", "", "700"), ("2026-09-11", "", "800")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7"), ("2026-09-10", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    native = market.compare(data, [key], "2026-09-01", "2026-09-12")
    usd = market.compare(data, [key], "2026-09-01", "2026-09-12", currency="USD")
    point = data.quote(key).latest
    app = dashboard()
    app._set_detail_price_context(key, point)
    app.detail_converted_price = data.fx(point)[0]
    app._render_detail_price()
    app.detail_payload = (native, "", app.detail_converted_price, point.unit, usd)
    draws = []
    app._plot = lambda payload, *, detail: draws.append(app._displayed_comparison(payload, detail=detail))
    app._toggle_detail_price()
    assert app.detail_price.value == "100  USD/MT"
    assert draws[-1].unit(key) == "USD/MT"
    assert [value for _, value in draws[-1].series[key]] == [100, 100]
    app._toggle_detail_price()
    assert app.detail_price.value == "800  CNY/MT"
    assert draws[-1].unit(key) == "CNY/MT"
    assert [value for _, value in draws[-1].series[key]] == [700, 800]
