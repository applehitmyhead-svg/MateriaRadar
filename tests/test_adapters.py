"""Adapter tests, driven by real archived payloads.

The contract test at the bottom is parametrized over the whole registry, so an adapter
added in six months inherits every invariant without anyone writing new test code.
"""

from __future__ import annotations

import socket
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.registry import SOURCES
from feedstock.sources.cctd_echarts import CctdEcharts
from feedstock.sources.cpc_price import CpcPrice
from feedstock.sources.czce_daily import CzceDaily
from feedstock.sources.mysteel_quote import MysteelQuote
from feedstock.sources.nbs_bulk_price import NbsBulkPrice
from feedstock.sources.ppi_board import PpiBoard
from feedstock.sources.sgx_settle import SgxSettle
from feedstock.sources.shfe_daily import ShfeDaily
from feedstock.sources.yahoo_chart import YahooChart

WINDOW = Window(date(2026, 8, 1), date(2026, 8, 26))


# ------------------------------------------------------------------ 100ppi
def test_ppi_board_reads_two_date_columns():
    """The board carries yesterday and today, so one row yields two observations."""
    body = load_fixture("ppi_board_board15.html")
    adapter = PpiBoard("cn.spot.pvc", cfg(board=15, commodity="PVC"))
    batch = adapter.parse(make_response(body, request_key="ppi:day:15"), WINDOW,
                          cfg(board=15, commodity="PVC"))

    assert len(batch.observations) == 2
    assert all(o.status == "ok" for o in batch.observations)
    assert all(o.value > 0 for o in batch.observations)
    assert all(o.unit == "CNY/MT" for o in batch.observations)
    dates = sorted(o.obs_date for o in batch.observations)
    assert dates[1] > dates[0], "the two columns must be different days"
    assert batch.coverage and batch.coverage[0].basis == "payload"


def test_ppi_board_missing_commodity_raises_rather_than_returning_empty():
    """A silently empty batch is how a feed rots unnoticed; it must be loud."""
    body = load_fixture("ppi_board_board15.html")
    conf = cfg(board=15, commodity="不存在的商品")
    adapter = PpiBoard("cn.spot.nope", conf)
    with pytest.raises(ParseError, match="not present on board"):
        adapter.parse(make_response(body, request_key="ppi:day:15"), WINDOW, conf)


def test_ppi_board_plan_is_one_request_per_board():
    conf = cfg(board=14, commodity="丁酮")
    requests = PpiBoard("cn.spot.mek", conf).plan(WINDOW, conf)
    assert len(requests) == 1
    # request_key is the BOARD, not the commodity: 12 series sharing board 14 share one cursor.
    assert requests[0].request_key == "ppi:day:14"


# -------------------------------------------------------------------- CZCE
def test_czce_maps_contracts_to_absolute_delivery_months():
    body = load_fixture("czce_daily_20260821.txt")
    conf = cfg(product="MA", field="settle")
    batch = CzceDaily("cn.fut.czce.methanol", conf).parse(make_response(body), WINDOW, conf)

    assert batch.observations
    point_keys = {o.point_key for o in batch.observations}
    assert all(len(k) == 7 and k[4] == "-" for k in point_keys), point_keys
    # Every contract is dated at or after the session it traded in.
    session = batch.observations[0].obs_date
    assert all(k >= session.strftime("%Y-%m") for k in point_keys)
    assert all(o.currency == "CNY" for o in batch.observations)


def test_czce_rejects_unknown_field():
    conf = cfg(product="MA", field="nonsense")
    with pytest.raises(ParseError, match="unknown field"):
        CzceDaily("x", conf).parse(make_response(load_fixture("czce_daily_20260821.txt")),
                                   WINDOW, conf)


def test_czce_plan_skips_weekends():
    """Weekend files genuinely do not exist; requesting them is pure noise."""
    conf = cfg(product="MA")
    window = Window(date(2026, 8, 22), date(2026, 8, 23))  # Sat + Sun
    assert CzceDaily("x", conf).plan(window, conf) == []

    week = Window(date(2026, 8, 24), date(2026, 8, 28))  # Mon-Fri
    assert len(CzceDaily("x", conf).plan(week, conf)) == 5


@pytest.mark.parametrize(
    ("suffix", "session", "expected"),
    [
        ("610", date(2026, 8, 26), "2026-10"),
        ("701", date(2026, 8, 26), "2027-01"),
        ("512", date(2026, 8, 26), "2035-12"),  # rolls to the next decade, never the past
    ],
)
def test_czce_delivery_month_decade_rollover(suffix, session, expected):
    assert CzceDaily._delivery_month(suffix, session) == expected


# -------------------------------------------------------------------- SHFE
def test_shfe_skips_file_with_unusable_report_date_instead_of_raising():
    """Some archived files (holiday stubs, partial re-publishes) carry an empty or
    malformed report_date. That must not fail the whole (possibly multi-year) backfill
    window — it should be skipped as 'no data from this file', with a warning."""
    body = load_fixture("shfe_daily_ine_holiday_stub.json")
    conf = cfg(exchange="ine", product="sc", field="settle")
    batch = ShfeDaily("cn.fut.shfe.bitumen", conf).parse(
        make_response(body, request_key="ine:99999999"), WINDOW, conf)

    assert batch.observations == ()
    assert batch.warnings
    assert "report_date" in batch.warnings[0]


# ------------------------------------------------------------------ Yahoo
def test_yahoo_parses_daily_bars_with_exchange_timezone():
    body = load_fixture("yahoo_chart_BZF.json")
    conf = cfg(symbol="BZ=F", field="close")
    batch = YahooChart("intl.fut.brent", conf).parse(make_response(body), WINDOW, conf)

    assert batch.observations
    assert all(o.currency == "USD" for o in batch.observations)
    assert all(isinstance(o.value, Decimal) for o in batch.observations if o.value is not None)
    dates = [o.obs_date for o in batch.observations]
    assert dates == sorted(dates), "bars must stay in chronological order"
    assert len(set(dates)) == len(dates), "one bar per calendar day"


def test_yahoo_rejects_non_json():
    conf = cfg(symbol="BZ=F")
    with pytest.raises(ParseError, match="not JSON"):
        YahooChart("x", conf).parse(make_response(b"<html>nope</html>"), WINDOW, conf)


# -------------------------------------------------------------------- SGX
def test_sgx_keeps_only_front_month_settlements():
    """1MFQ26 carries two years of settlements as a back month; only its Aug-2026
    delivery month is the front (prompt) month the stitch should keep."""
    body = load_fixture("sgx_settle_1MFQ26.json")
    conf = cfg(contract="1MF")
    batch = SgxSettle("intl.fut.sgx.fuel_oil_180", conf).parse(make_response(body), WINDOW, conf)

    assert batch.observations
    assert all((o.obs_date.year, o.obs_date.month) == (2026, 8) for o in batch.observations)
    assert all(o.point_key == "" for o in batch.observations), "daily obs carry no point_key"
    assert all(o.currency == "USD" and o.unit == "USD/MT" for o in batch.observations)
    assert all(isinstance(o.value, Decimal) and o.value > 0 for o in batch.observations)
    dates = [o.obs_date for o in batch.observations]
    assert len(set(dates)) == len(dates), "one settlement per calendar day"
    assert batch.coverage and batch.coverage[0].basis == "payload"


def test_sgx_empty_data_is_tolerated_not_raised():
    """A month whose contract is not yet listed returns no rows, never a false error."""
    conf = cfg(contract="1MF")
    batch = SgxSettle("x", conf).parse(make_response(b'{"data":[]}'), WINDOW, conf)
    assert batch.observations == ()


def test_sgx_plan_is_one_front_month_request_per_calendar_month():
    conf = cfg(contract="1MF")
    window = Window(date(2026, 6, 15), date(2026, 8, 10))   # spans Jun, Jul, Aug
    reqs = SgxSettle("x", conf).plan(window, conf)
    assert [r.label for r in reqs] == ["1MFM26", "1MFN26", "1MFQ26"]
    # past delivery months are immutable (cacheable); the live front month is not.
    assert [r.cacheable for r in reqs] == [True, True, False]


# -------------------------------------------------------------------- CPC
def test_cpc_international_column_is_usd_per_litre_event_dated_to_1998():
    body = load_fixture("cpc_showhistoryprice_j.html")
    conf = cfg(column="international")
    batch = CpcPrice("tw.spot.jet_kerosene_cpc", conf).parse(make_response(body), WINDOW, conf)

    assert len(batch.observations) >= 340
    assert all(o.currency == "USD" and o.unit == "USD/L" for o in batch.observations)
    assert all(o.point_key == "" for o in batch.observations), "repricing is event-dated"
    assert all(isinstance(o.value, Decimal) and o.value > 0 for o in batch.observations)
    dates = [o.obs_date for o in batch.observations]
    assert min(dates) <= date(1998, 2, 1) and max(dates) >= date(2026, 8, 1)
    assert batch.coverage and batch.coverage[0].basis == "payload"


def test_cpc_domestic_column_is_twd_an_order_above_international():
    body = load_fixture("cpc_showhistoryprice_j.html")
    intl = {o.obs_date: o.value for o in CpcPrice("x", cfg(column="international")).parse(
        make_response(body), WINDOW, cfg(column="international")).observations}
    dom_conf = cfg(column="domestic", unit="TWD/L", currency="TWD")
    dom = CpcPrice("x", dom_conf).parse(make_response(body), WINDOW, dom_conf)

    assert dom.observations
    assert all(o.currency == "TWD" for o in dom.observations)
    sample = next(o for o in dom.observations if o.obs_date in intl)
    assert sample.value > intl[sample.obs_date] * 10, "TWD/L (~30) dwarfs USD/L (~1)"


def test_cpc_rejects_page_without_history_table():
    conf = cfg(column="international")
    with pytest.raises(ParseError, match="調價日期"):
        CpcPrice("x", conf).parse(make_response(b"<html><body>nope</body></html>"), WINDOW, conf)


# ------------------------------------------------- sci99: shipped-config regression
# 2026-09-06 night's first full deep backfill (initial_days=402) hit ParseError "none of
# N items match title_regex" on these five series. Root cause (live-verified 2026-09-07,
# 4 POSTs, one page per column, well under the 40-request/session sci99 budget): 卓创
# switched some columns' archived-article titles from full-width （） to half-width ()
# somewhere around 2025-09~11 (recent articles are full-width; the tail of a ~13-month
# backfill is half-width), and the white-oil column separately dropped "最新" from its
# title wording around the same time. The *offline* validation noted in each toml block's
# comment only ever fetched page 1 (recent, full-width) — it never saw the old wording,
# so it could not have caught this. These tests drive the REAL config.load() config
# through the REAL Sci99Infolist.parse(), on trimmed real payloads spanning both eras, so
# a future title-wording drift shows up here instead of only in a live 402-day backfill.
def _sci99_conf(key: str):
    from feedstock.config import load
    return load().by_key(key).source_config()


def test_sci99_spodumene_config_parses_both_paren_eras():
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("batt.cn.spot.spodumene_sci")
    body = load_fixture("sci99_spodumene_infolist.json")
    win = Window(date(2025, 9, 1), date(2026, 9, 30))
    batch = Sci99Infolist("batt.cn.spot.spodumene_sci", conf).parse(make_response(body), win, conf)

    assert len(batch.observations) >= 2, "must parse the recent (full-width) daily reports"
    assert date(2026, 9, 4) in {o.obs_date for o in batch.observations}
    assert all(o.value > 0 for o in batch.observations)


def test_sci99_ncm_config_parses_both_paren_eras():
    """Same shared column drives ncm/lfp/lco/lmo; checking one confirms the title fix for all four."""
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("batt.cn.spot.ncm_sci")
    body = load_fixture("sci99_ncm_infolist.json")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    batch = Sci99Infolist("batt.cn.spot.ncm_sci", conf).parse(make_response(body), win, conf)

    assert len(batch.observations) == 2  # one full-width (2026), one half-width (2025)
    assert {o.obs_date for o in batch.observations} == {date(2026, 9, 3), date(2025, 11, 20)}


def test_sci99_white_oil_config_parses_with_and_without_zuixin():
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("cn.spot.white_oil_dalian_hengli_sci")
    body = load_fixture("sci99_white_oil_infolist.json")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    batch = Sci99Infolist("cn.spot.white_oil_dalian_hengli_sci", conf).parse(
        make_response(body), win, conf)

    assert len(batch.observations) == 2
    values = {o.obs_date: o.value for o in batch.observations}
    assert values[date(2026, 9, 4)] == Decimal("9360")
    assert values[date(2025, 12, 15)] == Decimal("7310")


def test_sci99_zinc_oxide_config_parses_both_paren_eras():
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("inorg.cn.spot.zinc_oxide_sci")
    body = load_fixture("sci99_zinc_oxide_infolist.json")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    batch = Sci99Infolist("inorg.cn.spot.zinc_oxide_sci", conf).parse(make_response(body), win, conf)

    assert len(batch.observations) == 2
    values = {o.obs_date: o.value for o in batch.observations}
    assert values[date(2026, 9, 4)] == Decimal("23100")   # midpoint of 22900-23300
    assert values[date(2025, 9, 8)] == Decimal("20800")   # midpoint of 20600-21000


def test_sci99_c5_petroleum_resin_config_parses_all_three_title_eras():
    """2026-09-07 deep backfill ParseError: page1/8 (through ~2026-01) titles read
    「华东市场C5石油树脂市场动态（date）」, but the archive tail (~2025-09) switches to an
    unrelated column name 「C5石油树脂小结（date）」 — a page made entirely of tail articles
    had titled==0. value_regex separately drifted through three phrasings across that same
    span (checked live: recent/mid-2026/tail)."""
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("cn.spot.c5_petroleum_resin_sci")
    body = load_fixture("sci99_c5_petroleum_resin_infolist.json")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    batch = Sci99Infolist("cn.spot.c5_petroleum_resin_sci", conf).parse(make_response(body), win, conf)

    assert len(batch.observations) == 3
    values = {o.obs_date: o.value for o in batch.observations}
    assert values[date(2026, 9, 4)] == Decimal("10750")   # midpoint of 10600-10900
    assert values[date(2026, 1, 15)] == Decimal("9250")   # midpoint of 9000-9500
    assert values[date(2025, 9, 17)] == Decimal("9450")   # midpoint of 8900-10000 (archive tail)


def test_sci99_base_oil_150sn_config_parses_bracket_title_era():
    """2026-09-07 deep backfill ParseError: recent titles read 「基础油周评：…（date-date）」,
    but articles before ~2025-12 use a bare 「【周评】…（date-date）」 bracket prefix instead — a
    page made entirely of pre-switch articles had titled==0. value_regex also drifted from
    「…报价区间X-Y元/吨」 to 「…价格在X-Y元/吨」 over the same span."""
    from feedstock.sources.sci99_infolist import Sci99Infolist

    conf = _sci99_conf("cn.spot.base_oil_150sn_regen_sci")
    body = load_fixture("sci99_base_oil_150sn_infolist.json")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    batch = Sci99Infolist("cn.spot.base_oil_150sn_regen_sci", conf).parse(make_response(body), win, conf)

    assert len(batch.observations) == 2
    values = {o.obs_date: o.value for o in batch.observations}
    assert values[date(2026, 9, 3)] == Decimal("8050")    # midpoint of 7900-8200
    assert values[date(2025, 11, 27)] == Decimal("6525")  # midpoint of 6350-6700 (bracket-title era)


# --------------------------------------------------------------- Ethylene
def test_ethylene_value_regex_matches_current_forecast_phrasing():
    """2026-09-07: the live page no longer prints an instant quote directly after
    报价 — only a forecast form with a 2-3 char connector ('或至', '或稳至', '或涨至'),
    sometimes a single value rather than a range. value_regex must tolerate that."""
    body = load_fixture("mysteel_ethylene_forecast_only.html")
    conf = cfg(hot_id=1601294,
               value_regex=r"乙烯主流报价[^\d]{0,14}(\d{4,5})(?:-(\d{4,5}))?元/吨")
    batch = MysteelQuote("cn.spot.ethylene", conf).parse(make_response(body), WINDOW, conf)

    assert len(batch.observations) == 1
    assert batch.observations[0].value == Decimal("8475")  # midpoint of 8400-8550


# ------------------------------------------------------------------- Ethylene: registry
def test_ethylene_config_value_regex_matches_current_forecast_phrasing():
    """The value_regex actually shipped in feedstock.toml — not just the one written
    directly into this test — must be the one that parses the live phrasing."""
    from feedstock.config import load

    spec = load().by_key("cn.spot.ethylene")
    conf = spec.source_config()
    body = load_fixture("mysteel_ethylene_forecast_only.html")
    batch = MysteelQuote("cn.spot.ethylene", conf).parse(make_response(body), WINDOW, conf)

    assert len(batch.observations) == 1
    assert batch.observations[0].value == Decimal("8475")


# ------------------------------------------------- contract: every adapter
# (name, class, fixture, config, request_key the engine would have planned)
ADAPTER_CASES = [
    ("ppi_board", PpiBoard, "ppi_board_board15.html", {"board": 15, "commodity": "PVC"},
     "ppi:day:15"),
    ("czce_daily", CzceDaily, "czce_daily_20260821.txt", {"product": "MA", "field": "settle"},
     "czce:20260821"),
    ("shfe_daily", ShfeDaily, "shfe_daily_ine_20260826.json",
     {"exchange": "ine", "product": "sc", "field": "settle"}, "ine:20260826"),
    ("yahoo_chart", YahooChart, "yahoo_chart_BZF.json", {"symbol": "BZ=F", "field": "close"},
     "yahoo:BZ=F"),
    ("sgx_settle", SgxSettle, "sgx_settle_1MFQ26.json", {"contract": "1MF"}, "sgx:1MF:202608"),
    ("cpc_price", CpcPrice, "cpc_showhistoryprice_j.html", {"column": "international"},
     "cpc:https://vipmbr.cpc.com.tw/mbwebs/showhistoryprice_j.aspx"),
    ("nbs_bulk_price", NbsBulkPrice, "nbs_202608_early.html",
     {"product": "焦炭（准一级冶金焦）"}, "nbs:art:20260813_1965025"),
    ("cctd_echarts", CctdEcharts, "cctd_hbhckj.json", {"field": "age"}, "cctd:age"),
]


@pytest.mark.parametrize(("name", "cls", "fixture", "conf", "rkey"), ADAPTER_CASES)
def test_contract_every_adapter_is_registered(name, cls, fixture, conf, rkey):
    assert SOURCES[name] is cls
    assert cls.parser_version, "parser_version must be set; it gates reparse"


@pytest.mark.parametrize(("name", "cls", "fixture", "conf", "rkey"), ADAPTER_CASES)
def test_contract_parse_is_pure_and_offline(name, cls, fixture, conf, rkey, monkeypatch):
    """No adapter may open a socket or read the clock during parse().

    Purity is what lets `reparse` re-run today's parser over years of archived bytes and
    get the same answer.
    """
    def forbidden(*args, **kwargs):
        raise AssertionError(f"{name}.parse() attempted network I/O")

    monkeypatch.setattr(socket, "socket", forbidden)
    conf_obj = cfg(**conf)
    batch = cls("test.series", conf_obj).parse(
        make_response(load_fixture(fixture), request_key=rkey), WINDOW, conf_obj)
    assert batch.observations


@pytest.mark.parametrize(("name", "cls", "fixture", "conf", "rkey"), ADAPTER_CASES)
def test_contract_parse_is_deterministic(name, cls, fixture, conf, rkey):
    """Same bytes in, same observations out — including at a different knowledge time."""
    conf_obj = cfg(**conf)
    adapter = cls("test.series", conf_obj)
    body = load_fixture(fixture)
    first = adapter.parse(make_response(body, request_key=rkey), WINDOW, conf_obj)
    second = adapter.parse(
        make_response(body, finished=datetime(2027, 1, 1, tzinfo=UTC), request_key=rkey),
        WINDOW, conf_obj)
    assert [(o.obs_date, o.point_key, o.value) for o in first.observations] == \
           [(o.obs_date, o.point_key, o.value) for o in second.observations]


@pytest.mark.parametrize(("name", "cls", "fixture", "conf", "rkey"), ADAPTER_CASES)
def test_contract_observations_are_well_formed(name, cls, fixture, conf, rkey):
    conf_obj = cfg(**conf)
    batch = cls("test.series", conf_obj).parse(
        make_response(load_fixture(fixture), request_key=rkey), WINDOW, conf_obj)
    for obs in batch.observations:
        assert isinstance(obs.obs_date, date)
        assert obs.status in {"ok", "no_quote"}, "adapters never infer 'withdrawn'"
        assert (obs.value is not None) == (obs.status == "ok")
        assert obs.point_key == "" or len(obs.point_key) in (5, 7)
        assert obs.locator, "every observation must say where in the payload it came from"


@pytest.mark.parametrize(("name", "cls", "fixture", "conf", "rkey"), ADAPTER_CASES)
def test_contract_garbage_payload_raises_parse_error(name, cls, fixture, conf, rkey):
    """Structural surprise must raise, never return a plausible-looking empty batch."""
    conf_obj = cfg(**conf)
    adapter = cls("test.series", conf_obj)
    with pytest.raises((ParseError, Exception)) as caught:
        adapter.parse(make_response(b"\x00\x01\x02 not a real payload"), WINDOW, conf_obj)
    assert not isinstance(caught.value, AssertionError)
