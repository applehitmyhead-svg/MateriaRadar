"""Price identity, original units, reference periods, comparison and saved preferences."""
from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest

from feedstock import market, market_settings
from test_ppi_history import _seed


def test_search_hides_six_month_old_prices_without_removing_history(conn):
    key = "cn.spot.methanol"
    _seed(conn, key, values=[("2026-04-06", "", "100"), ("2026-04-07", "", "110")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    assert market.searchable_quotes([quote], today=data.today) == [quote]
    older = replace(quote, latest=replace(quote.latest, day="2026-04-06"))
    assert market.searchable_quotes([older], today=data.today) == []
    assert market.searchable_quotes([replace(quote, latest=None)], today=data.today) == []
    newer = replace(older, latest=replace(older.latest, day="2026-10-07"))
    assert market.searchable_quotes([newer], today=data.today) == [newer]
    assert len(data.history(key, "2026-01-01", "2026-10-07")) == 2
    assert key in data.series and quote in data.quotes()
    assert market.search_quote_cutoff(date(2024, 8, 31)) == date(2024, 2, 29)
    assert market.search_quote_cutoff(date(2025, 8, 31)) == date(2025, 2, 28)


def test_korean_auto_flow_does_not_compare_import_with_export(conn):
    _seed(conn, "kr.customs.test", values=[("2026-09-01", "", "100")])
    quote = market.MarketData(conn, metadata=False).quote("kr.customs.test")
    series = replace(quote.series, source="krcustoms", config={"flow": "auto"})
    imported = replace(quote.latest, config={"flow": "auto"}, value_raw="1000t imp", source_type="krcustoms")
    exported = replace(imported, day="2026-08-01", value_raw="1000t exp")
    assert market.trade_basis(imported, series) == "CIF"
    assert market.trade_basis(exported, series) == "FOB"
    assert market.Quote(series, imported, exported, "current").change_pct is None


def test_configured_adjustment_events_never_become_empty_price_series(conn):
    data = market.MarketData(conn)
    assert "tw.event.lpg_industrial_cpc" not in data.series
    assert all(q.series.quote_type != "adjustment" for q in data.quotes())


def test_configured_exchange_rates_are_not_products_before_first_fetch(conn):
    from feedstock.config import load

    fx_keys = {s.key for s in load().series if ".fx." in s.key and s.active}
    assert {"tw.fx.usdtwd", "intl.fx.usdtwd", "intl.fx.usdcny"} <= fx_keys
    data = market.MarketData(conn, metadata=False)
    assert not fx_keys.intersection(data.series)
    assert all(".fx." not in q.series.key for q in data.quotes())


def test_stored_exchange_rates_are_hidden_without_losing_historical_conversion(conn):
    rates = {"tw.fx.usdtwd": ("TWD", "30", "32"),
             "intl.fx.usdtwd": ("TWD", "30", "32"),
             "intl.fx.usdcny": ("CNY", "7", "8")}
    for key, (currency, previous, latest) in rates.items():
        _seed(conn, key, unit=f"{currency}/USD", currency=currency,
              values=[("2026-09-10", "", previous), ("2026-09-12", "", latest)])
    _seed(conn, "tw.spot.test", unit="TWD/kg", currency="TWD",
          values=[("2026-09-10", "", "300"), ("2026-09-11", "", "330")])
    _seed(conn, "cn.spot.methanol", values=[("2026-09-10", "", "700"), ("2026-09-11", "", "770")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    quotes = data.quotes()
    assert not set(rates).intersection(data.series)
    assert all(".fx." not in q.series.key for q in quotes)
    assert market.filter_quotes(quotes, search="tw.fx.usdtwd") == []
    assert market.filter_quotes(quotes, favorites=set(rates)) == []
    for key, expected, fx_key in (("tw.spot.test", 11, "intl.fx.usdtwd"),
                                  ("cn.spot.methanol", 110, "intl.fx.usdcny")):
        value, basis = data.fx(data.quote(key).latest)
        assert value == expected
        assert fx_key in basis and "2026-09-10" in basis and "2026-09-12" not in basis
    result = market.compare(data, ["tw.fx.usdtwd", "tw.spot.test"], "2026-09-01", "2026-09-12")
    assert result.unavailable == {"tw.fx.usdtwd": "unknown_series"}
    assert set(result.series) == {"tw.spot.test"}
    # Display filtering leaves every original rate and date in the database.
    for key, (_, previous, latest) in rates.items():
        rows = conn.execute("SELECT obs_date,value_text FROM v_price WHERE series_key=? ORDER BY obs_date", (key,))
        assert [tuple(row) for row in rows] == [("2026-09-10", previous), ("2026-09-12", latest)]


@pytest.mark.parametrize(("frequency", "ranking_frequency"), [("B", "daily"), ("W", "W"), ("M", "M")])
def test_search_and_rankings_reject_exchange_rates_in_preexisting_quote_lists(conn, frequency, ranking_frequency):
    _seed(conn, "tw.spot.test", frequency=frequency,
          values=[("2026-09-10", "", "100"), ("2026-09-11", "", "110")])
    today = date(2026, 9, 12)
    quote = market.MarketData(conn, today=today, metadata=False).quote("tw.spot.test")
    rates = [replace(quote, series=replace(quote.series, key=key))
             for key in ("tw.fx.usdtwd", "intl.fx.usdtwd", "intl.fx.usdcny")]
    assert market.filter_quotes([*rates, quote]) == [quote]
    assert market.ranking_frequencies(rates, "petrochem") == set()
    ranked = market.rankings([*rates, quote], ranking_frequency, today=today)
    assert ranked["petrochem"] == ([quote], [])
    assert all(not gains and not losses for industry, (gains, losses) in ranked.items() if industry != "petrochem")


def test_native_quote_fx_and_weekend_do_not_create_a_daily_price(conn):
    _seed(conn, "cn.spot.methanol", values=[("2026-09-10", "", "700"), ("2026-09-11", "", "770")])
    _seed(conn, "intl.fx.usdcny", values=[("2026-09-10", "", "7"), ("2026-09-12", "", "8")])
    data = market.MarketData(conn, today=date(2026, 9, 12))
    q = data.quote("cn.spot.methanol")
    assert q.latest.value == Decimal("770")
    assert q.latest.unit == "CNY/MT"
    assert q.change_pct == 10
    assert q.latest.day == "2026-09-11" and q.state == "closed"
    usd, basis = data.fx(q.latest)
    assert usd == 110
    assert "2026-09-10" in basis and "2026-09-12" not in basis
    assert data.history(q.series.key, "2026-09-12", "2026-09-12") == []
    assert market.filter_quotes([q], search="Methanol") == [q]
    assert market.filter_quotes([q], search="甲醇") == [q]


def test_unit_change_suppresses_percent_and_futures_keep_existing_near_month_rule(conn):
    key = "cn.fut.ine.crude"
    _seed(conn, key, unit="CNY/bbl", values=[("2026-09-11", "2026-09", "100"),
                                           ("2026-09-11", "2026-10", "703.3"),
                                           ("2026-09-11", "2026-11", "710")])
    q = market.MarketData(conn, today=date(2026, 9, 12)).quote(key)
    assert (q.latest.value, q.latest.unit, q.latest.point_key) == (Decimal("703.3"), "CNY/bbl", "2026-10")
    previous = replace(q.latest, day="2026-09-10", unit="CNY/MT")
    assert market.Quote(q.series, q.latest, previous, "current").change_pct is None


def test_quarter_validity_is_not_mislabelled_monthly(conn):
    key = "intl.eu.reference.methanol_methanex"
    _seed(conn, key, frequency="Q", price_type="producer", unit="EUR/MT", currency="EUR",
          values=[("2026-07-01", "2026-Q3", "915")])
    data = market.MarketData(conn, today=date(2026, 9, 12))
    q = data.quote(key)
    assert (q.latest.frequency, q.latest.valid_through, q.state) == ("Q", "2026-09-30", "valid")
    assert data.fx(q.latest) == (None, "")


def test_index_keeps_real_baseline_dates_and_spreads_require_verified_basis(conn):
    for key, prices in [("cn.spot.a", [("2026-09-08", "", "100"), ("2026-09-10", "", "200")]),
                        ("cn.spot.b", [("2026-09-09", "", "50"), ("2026-09-10", "", "60")])]:
        _seed(conn, key, values=prices)
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    keys = ["cn.spot.a", "cn.spot.b"]
    result = market.compare(data, keys, "2026-09-01", "2026-09-12", "indexed")
    assert result.base_date is None
    assert result.base_dates == {keys[0]: "2026-09-08", keys[1]: "2026-09-09"}
    assert all(points[0][1] == 100 for points in result.series.values())
    assert [v for _, v in result.series[keys[0]]] == [100, 200]
    native = market.compare(data, keys, "2026-09-01", "2026-09-12", "absolute")
    assert native.mode == "absolute" and native.spread is None
    for key in keys:
        data.series[key] = replace(data.series[key], config={"comparison_group": "verified_same_grade"})
    result = market.compare(data, keys, "2026-09-01", "2026-09-12", "absolute")
    assert result.spread == ("2026-09-10", Decimal("140"))
    with pytest.raises(ValueError, match="four distinct"):
        market.compare(data, keys * 3, "2026-09-01", "2026-09-12")
    result = market.compare(data, keys, "2026-09-08", "2026-09-09", "indexed")
    assert len(result.series) == 2 and all(points[0][1] == 100 for points in result.series.values())


@pytest.mark.parametrize(("unit", "currency", "expected"), [
    ("CNY/MT", "CNY", "absolute"), ("USD/MT", "USD", "indexed"), ("CNY/kg", "CNY", "indexed"),
])
def test_default_comparison_uses_prices_and_falls_back_only_for_currency_or_units(conn, unit, currency, expected):
    _seed(conn, "cn.spot.a", values=[("2026-09-01", "", "500"), ("2026-09-11", "", "600")])
    _seed(conn, "cn.spot.b", unit=unit, currency=currency,
          values=[("2026-09-01", "", "200"), ("2026-09-11", "", "220")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    result = market.compare(data, ["cn.spot.a", "cn.spot.b"], "2026-09-01", "2026-09-12")
    assert result.mode == expected and result.native_fallback == (expected == "indexed")
    assert [v for _, v in result.series["cn.spot.a"]] == ([500, 600] if expected == "absolute" else [100, 120])
    same = market.compare(data, ["cn.spot.a"], "2026-09-01", "2026-09-12")
    assert same.mode == "absolute" and not same.native_fallback


def test_mixed_frequency_and_units_use_real_quotes_without_blocking_available_series(conn):
    _seed(conn, "cn.spot.daily", values=[("2026-08-28", "", "100"), ("2026-09-11", "", "120")])
    _seed(conn, "intl.spot.monthly", unit="USD/gal", currency="USD", frequency="M",
          values=[("2026-08-01", "2026-08", "2"), ("2026-09-01", "2026-09", "3")])
    _seed(conn, "intl.spot.empty", values=[])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    keys = ["cn.spot.daily", "intl.spot.monthly", "intl.spot.empty", "missing"]
    result = market.compare(data, keys, "2026-08-01", "2026-09-12", "absolute")
    assert result.mode == "indexed" and result.native_fallback
    assert result.unavailable == {"intl.spot.empty": "no_observations", "missing": "unknown_series"}
    assert result.base_dates == {keys[0]: "2026-08-28", keys[1]: "2026-08-01"}
    assert [(p.day, v) for p, v in result.series[keys[1]]] == [("2026-08-01", 100), ("2026-09-01", 150)]
    assert result.spread is None


def test_technical_version_changes_do_not_hide_trends_but_economic_changes_do(conn):
    key = "cn.spot.a"
    _seed(conn, key, values=[("2026-09-01", "", "100")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    a = data.quote(key).latest
    b = replace(a, day="2026-09-11", value=Decimal("120"), version=a.version+1, config={"lookback_days": 400})
    data._history[(key, "2026-09-01", "2026-09-12", True)] = [a, b]
    assert market.Quote(data.series[key], b, a, "current").change_pct == 20
    result = market.compare(data, [key], "2026-09-01", "2026-09-12")
    assert [v for _, v in result.series[key]] == [100, 120]
    # A source's publication cadence is retained on its points, not resampled
    # into invented daily quotes or treated as a specification change.
    weekly = replace(a, frequency="W", price_type="producer_bulletin")
    data._history[(key, "2026-09-01", "2026-09-12", True)] = [weekly, b]
    result = market.compare(data, [key], "2026-09-01", "2026-09-12")
    assert [(p.frequency, v) for p, v in result.series[key]] == [("W", 100), ("B", 120)]
    b = replace(b, config={"basis": "Another port FOB"})
    data._history[(key, "2026-09-01", "2026-09-12", True)] = [a, b]
    assert market.Quote(data.series[key], b, a, "current").change_pct is None
    assert market.compare(data, [key], "2026-09-01", "2026-09-12").unavailable == {key: "basis_changed"}


def test_rankings_separate_industries_frequency_and_changes_without_filling_gaps(conn):
    keys = [f"cn.spot.rank{i}" for i in range(24)]
    for i, key in enumerate(keys):
        _seed(conn, key, frequency="M" if i == 23 else "B", values=[
            ("2026-09-01", "", "100"), ("2026-09-11", "", str(112-i))])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    quotes = [data.quote(k) for k in keys]
    ranked = market.rankings(quotes, today=data.today)
    assert tuple(ranked) == market.INDUSTRY_ORDER
    gains, losses = ranked["petrochem"]
    assert len(gains) == 12 and len(losses) == 10
    assert tuple(map(len, market.rankings(quotes, limit=10, today=data.today)["petrochem"])) == (10, 10)
    assert gains[0].change_pct == 12 and losses[0].change_pct == -10
    assert keys[12] not in {q.series.key for q in gains + losses}  # Unchanged prices are not movers.
    assert all(not g and not d for k, (g, d) in ranked.items() if k != "petrochem")
    assert market.rankings(quotes, "M", today=data.today)["petrochem"][1][0].series.key == keys[23]


def test_daily_change_uses_previous_actual_quote_across_a_closed_weekend(conn):
    key = "cn.spot.weekend"
    _seed(conn, key, values=[("2026-10-01", "", "50"), ("2026-10-02", "", "100"),
                             ("2026-10-05", "", "110")])
    data = market.MarketData(conn, today=date(2026, 10, 6), metadata=False)
    quote = market.rankings([data.quote(key)], today=data.today)["petrochem"][0][0]
    assert quote.latest.day == "2026-10-05" and quote.previous.day == "2026-10-02"
    assert quote.previous.value == 100 and quote.change_pct == 10
    assert [point.day for point in data.history(key, "2026-10-01", "2026-10-06")] == [
        "2026-10-01", "2026-10-02", "2026-10-05"]


def test_all_seven_industries_include_every_mover_and_unchanged_candidate(conn):
    key = "cn.spot.ranking_base"
    _seed(conn, key, values=[("2026-10-05", "", "100"), ("2026-10-06", "", "100")])
    today = date(2026, 10, 7)
    base = market.MarketData(conn, today=today, metadata=False).quote(key)
    quotes = []
    for industry in market.INDUSTRY_ORDER:
        for i, value in enumerate([*range(101, 117), *range(84, 100), 100]):
            series_key = f"test.{industry}.{i}"
            quotes.append(replace(base, series=replace(base.series, key=series_key, industry=industry),
                                  latest=replace(base.latest, key=series_key, value=Decimal(value)),
                                  previous=replace(base.previous, key=series_key)))
    stale = replace(base, latest=replace(base.latest, day="2026-09-30"))
    incompatible = replace(base, latest=replace(base.latest, unit="USD/MT", currency="USD"))
    participants = market.ranking_candidates([*quotes, stale, incompatible], today=today)
    groups = market.rankings(quotes, today=today)
    for industry in market.INDUSTRY_ORDER:
        assert tuple(map(len, groups[industry])) == (16, 16)
        assert len(participants[industry]) == 33
        assert sum(q.change_pct == 0 for q in participants[industry]) == 1
        assert all(q.latest.day == "2026-10-06" for q in participants[industry])


def test_history_calendar_limits_exclude_future_withdrawn_and_closed_revisions(conn):
    key = "cn.spot.calendar"
    _seed(conn, key, values=[("2024-01-01", "", "50"), ("2024-02-01", "", "60"),
                             ("2024-02-29", "", "70"), ("2026-09-30", "", "80"),
                             ("2026-10-08", "", "90")])
    conn.execute("UPDATE observation SET known_to_utc='2026-10-01T00:00:00Z' WHERE obs_date='2024-01-01'")
    conn.execute("UPDATE observation SET status='withdrawn',value_text=NULL,value_num=NULL WHERE obs_date='2024-02-01'")
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    assert data.history_bounds()[key] == ("2024-02-29", "2026-09-30")
    assert key not in market.MarketData(conn, today=date(2024, 2, 28), metadata=False).history_bounds()


def test_calendar_limits_match_merged_history_when_month_board_is_suppressed(conn):
    spine, fill = "cn.spot.calendar_spine", "cn.spot.calendar_fill"
    _seed(conn, spine, frequency="M", values=[("2026-08-01", "2026-08", "100"),
                                             ("2026-09-01", "2026-09", "110")])
    _seed(conn, fill, values=[("2026-08-03", "", "101"), ("2026-09-02", "", "111")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    data.series[spine] = replace(data.series[spine], fills=(fill,))
    assert data.history_bounds()[spine] == ("2026-08-03", "2026-09-02")
    assert [p.day for p in data.history(spine, "2026-08-01", "2026-10-07")] == ["2026-08-03", "2026-09-02"]


def test_removed_and_retired_sources_keep_history_but_leave_daily_product_catalog(conn, monkeypatch):
    from feedstock import config

    legacy = _seed(conn, "cn.spot.legacy", values=[("2026-09-01", "", "100")])
    retired = _seed(conn, "cn.spot.retired", values=[("2017-12-01", "", "200")])
    monkeypatch.setattr(config, "load", lambda: config.Config([replace(retired, active=False)], {}))
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    assert data.quotes() == []
    assert data.source_health == {}
    assert data.history_bounds()[legacy.key] == ("2026-09-01", "2026-09-01")
    assert data.history(retired.key, "2005-01-01", "2026-10-07")[0].value == 200
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 2


def test_source_retirement_preserves_official_and_key_pending_international_feeds():
    from feedstock.config import load

    specs = {s.key: s for s in load().series}
    assert not specs["cn.spot.jet_kerosene_ndrc"].active
    assert not specs["cn.spot.ethylene"].active
    for source in ("fred_csv", "methanex", "comext", "comtrade", "worldbank_pinksheet"):
        group = [s for s in specs.values() if s.source == source]
        assert group and all(s.active for s in group)


@pytest.mark.parametrize(("today", "cutoff"), [
    (date(2026, 9, 14), date(2026, 8, 14)),
    (date(2026, 3, 31), date(2026, 2, 28)),
    (date(2026, 4, 30), date(2026, 3, 30)),
    (date(2024, 3, 31), date(2024, 2, 29)),
    (date(2026, 1, 31), date(2025, 12, 31)),
])
def test_monthly_rankings_use_an_inclusive_calendar_boundary_in_all_industries(conn, today, cutoff):
    identities = []
    for industry in market.INDUSTRY_ORDER:
        for age, day, value in (("old_gain", cutoff - timedelta(days=1), "200"),
                                ("old_loss", cutoff - timedelta(days=1), "10"),
                                ("boundary_gain", cutoff, "110"),
                                ("boundary_loss", cutoff, "90"),
                                ("recent_gain", today, "105")):
            key = f"cn.spot.{industry}_{age}"
            _seed(conn, key, frequency="M", values=[
                ((cutoff - timedelta(days=40)).isoformat(), "", "100"), (day.isoformat(), "", value)])
            identities.append((key, industry))
    data = market.MarketData(conn, today=today, metadata=False)
    quotes = []
    for key, industry in identities:
        quote = data.quote(key)
        quotes.append(replace(quote, series=replace(quote.series, industry=industry),
                              latest=replace(quote.latest, confirmed_on=today.isoformat())))
    assert market.monthly_ranking_cutoff(today) == cutoff
    ranked = market.rankings(quotes, "M", limit=1, today=today)
    counts = market.rankings(quotes, "M", limit=len(quotes), today=today)
    for industry, (gains, losses) in ranked.items():
        assert [q.series.key for q in gains] == [f"cn.spot.{industry}_boundary_gain"]
        assert [q.series.key for q in losses] == [f"cn.spot.{industry}_boundary_loss"]
        assert tuple(map(len, counts[industry])) == (2, 1)
    old = quotes[0]
    # Filtering rankings preserves stored history, search results and older comparison points.
    assert market.filter_quotes([old], search=old.series.key) == [old]
    assert len(data.history(old.series.key, old.previous.day, today.isoformat())) == 2
    assert ranked["petrochem"][0][0].previous.day < cutoff.isoformat()


def test_daily_rankings_use_an_inclusive_three_day_boundary_in_all_industries(conn):
    today = date(2026, 9, 30)
    cutoff = today - timedelta(days=3)
    identities = []
    for industry in market.INDUSTRY_ORDER:
        for age, day, value in (("old_gain", cutoff - timedelta(days=1), "200"),
                                ("old_loss", cutoff - timedelta(days=1), "10"),
                                ("boundary_gain", cutoff, "110"),
                                ("boundary_loss", cutoff, "90"),
                                ("recent_gain", today, "105")):
            key = f"cn.spot.{industry}_{age}"
            _seed(conn, key, frequency="B", values=[
                ((cutoff - timedelta(days=40)).isoformat(), "", "100"), (day.isoformat(), "", value)])
            identities.append((key, industry))
    data = market.MarketData(conn, today=today, metadata=False)
    quotes = []
    for key, industry in identities:
        quote = data.quote(key)
        quotes.append(replace(quote, series=replace(quote.series, industry=industry),
                              latest=replace(quote.latest, confirmed_on=today.isoformat())))
    assert market.daily_ranking_cutoff(today) == cutoff
    ranked = market.rankings(quotes, limit=1, today=today)
    counts = market.rankings(quotes, limit=len(quotes), today=today)
    for industry, (gains, losses) in ranked.items():
        assert [q.series.key for q in gains] == [f"cn.spot.{industry}_boundary_gain"]
        assert [q.series.key for q in losses] == [f"cn.spot.{industry}_boundary_loss"]
        assert tuple(map(len, counts[industry])) == (2, 1)


def test_daily_age_filter_does_not_change_weekly_ten_day_or_quarterly_rankings(conn):
    quotes = []
    for frequency in ("B", "D", "I", "W", "Q"):
        key = f"cn.spot.old_{frequency}"
        _seed(conn, key, frequency=frequency, values=[("2025-01-01", "", "100"), ("2025-02-01", "", "110")])
        quotes.append(market.MarketData(conn, today=date(2026, 9, 14), metadata=False).quote(key))
    assert market.rankings(quotes, today=date(2026, 9, 14))["petrochem"][0] == []
    for frequency in ("I", "W", "Q"):
        assert market.rankings(quotes, frequency, today=date(2026, 9, 14))["petrochem"][0][0].latest.frequency == frequency


def test_other_ranking_frequencies_require_comparable_quotes_in_the_selected_industry(conn):
    quotes = []
    for frequency in ("B", "W", "I", "Q"):
        key = f"cn.spot.cadence_{frequency}"
        _seed(conn, key, frequency=frequency, values=[("2026-09-01", "", "100"), ("2026-09-11", "", "110")])
        quotes.append(market.MarketData(conn, today=date(2026, 9, 14), metadata=False).quote(key))
    assert market.ranking_frequencies(quotes, "petrochem") == {"B", "W", "I", "Q"}
    assert market.ranking_frequencies(quotes, "inorganic") == set()
    unavailable = [replace(quotes[1], state="disabled"), replace(quotes[2], state="key_required"),
                   replace(quotes[3], previous=None)]
    assert market.ranking_frequencies([quotes[0], *unavailable], "petrochem") == {"B"}
    shared = replace(quotes[2], series=replace(quotes[2].series, key="cn.spot.methanol"))
    assert market.ranking_frequencies([shared], "coalchem") == {"I"}


def test_saved_comparison_and_favorites_roundtrip_does_not_change_legacy_settings(data_dir):
    legacy = data_dir / "settings.json"
    legacy.write_text('{"language":"en"}')
    preset = market_settings.Preset("Methanol", ("one", "two"), days=90)
    assert preset.mode == "absolute"
    prefs = market_settings.Preferences(("one",), (preset,), {"census_trade": False})
    market_settings.save(prefs)
    assert market_settings.load() == prefs
    assert legacy.read_text() == '{"language":"en"}'
    with pytest.raises(ValueError):
        market_settings.save(replace(prefs, comparisons=(market_settings.Preset("bad", ("a",) * 5),)))
    assert market_settings.load() == prefs


def test_chemicalbook_legacy_delivery_region_matches_explicit_quote_region(conn):
    from dataclasses import replace

    from feedstock import market
    from test_ppi_history import _seed

    key = "cn.spot.dcpd_test"
    _seed(conn, key, values=[("2026-09-01", "", "7000")])
    data = market.MarketData(conn, today=date(2026, 9, 12), metadata=False)
    series = replace(data.series[key], source="chemicalbook_quotes", region="cn", grade="98%")
    base = replace(data.quote(key).latest, source_type="chemicalbook_quotes", config={
        "region": "山东", "grade": "98%", "supplier": "same producer", "spec_brand": "98% domestic"})
    current = replace(base, day="2026-09-11", config=base.config | {"region": "cn", "quote_region": "山东"})
    data.series[key] = series
    data._history[(key, "2026-09-01", "2026-09-12", True)] = [base, current]
    assert len(market.compare(data, [key], "2026-09-01", "2026-09-12").series[key]) == 2
    for field, value in (("quote_region", "湖北"), ("supplier", "other producer"),
                         ("spec_brand", "99% imported"), ("grade", "99%")):
        changed = replace(current, config=current.config | {field: value})
        data._history[(key, "2026-09-01", "2026-09-12", True)] = [base, changed]
        result = market.compare(data, [key], "2026-09-01", "2026-09-12")
        assert not result.series and result.unavailable[key] == "basis_changed"
