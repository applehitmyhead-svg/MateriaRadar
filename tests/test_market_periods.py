"""Previous complete periods, real-sample means and economic identity boundaries."""
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from feedstock import market, market_periods
from test_ppi_history import _seed


@pytest.mark.parametrize(("frequency", "today", "current", "previous"), [
    ("W", date(2026, 9, 21), "2026-09-14 ~ 2026-09-18", "2026-09-07 ~ 2026-09-11"),
    ("W", date(2026, 10, 7), "2026-09-28 ~ 2026-10-02", "2026-09-21 ~ 2026-09-25"),
    ("W", date(2026, 1, 5), "2025-12-29 ~ 2026-01-02", "2025-12-22 ~ 2025-12-26"),
    ("M", date(2026, 10, 7), "2026-09-01 ~ 2026-09-30", "2026-08-01 ~ 2026-08-31"),
    ("M", date(2024, 3, 1), "2024-02-01 ~ 2024-02-29", "2024-01-01 ~ 2024-01-31"),
    ("M", date(2026, 1, 31), "2025-12-01 ~ 2025-12-31", "2025-11-01 ~ 2025-11-30"),
])
def test_completed_period_ranges(frequency, today, current, previous):
    a, b = market_periods.completed_periods(frequency, today)
    assert (a.label, b.label) == (current, previous)


@pytest.mark.parametrize("frequency", ["W", "M"])
def test_movers_compare_only_adjacent_period_means_and_never_use_an_older_gap(conn, frequency):
    today = date(2026, 10, 8)
    current, previous = market_periods.completed_periods(frequency, today)
    _, older = market_periods.completed_periods(frequency, previous.first)
    for suffix, value, has_previous in (("gain", "110", True), ("loss", "90", True),
                                        ("gap", "110", False)):
        values = [(older.first.isoformat(), "", "10"), (current.first.isoformat(), "", value),
                  (current.last.isoformat(), "", value), (today.isoformat(), "", "999")]
        if has_previous:
            values.extend([(previous.first.isoformat(), "", "80"), (previous.last.isoformat(), "", "120")])
        _seed(conn, f"cn.spot.period_{suffix}", values=sorted(values))
    data = market.MarketData(conn, today=today, metadata=False)
    averages = data.period_averages([data.quote(f"cn.spot.period_{suffix}") for suffix in ("gain", "loss", "gap")])[frequency]
    gains, losses, waiting = market_periods.groups(averages)["petrochem"]
    for rows, expected in ((gains, Decimal(10)), (losses, Decimal(-10))):
        assert len(rows) == 1
        quote = rows[0]
        assert quote.previous.value == 100 and quote.previous.period == previous
        assert quote.latest.period == current and quote.change_pct == expected
        assert {point.day for point in quote.previous.points} == {
            previous.first.isoformat(), previous.last.isoformat()}
    assert len(waiting) == 1 and waiting[0].previous is None and waiting[0].change_pct is None


def test_daily_quotes_supply_both_views_without_filling_gaps_or_altering_history(conn):
    key = "intl.spot.average"
    _seed(conn, key, unit="USD/bbl", currency="USD", values=[
        ("2026-08-03", "", "100"), ("2026-08-04", "", "200"),
        ("2026-09-21", "", "200"), ("2026-09-25", "", "400"),
        ("2026-09-28", "", "300"), ("2026-09-30", "", "500"),
        ("2026-10-02", "", "700"), ("2026-10-05", "", "999")])
    before = list(map(tuple, conn.execute("SELECT * FROM observation ORDER BY rowid")))
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    result = data.period_averages([quote])
    weekly, monthly = result["W"][0], result["M"][0]
    assert weekly.latest.value == 500 and len(weekly.latest.points) == 3
    assert weekly.previous.value == 300 and len(weekly.previous.points) == 2
    assert abs(weekly.change_pct - Decimal(200) / 3) < Decimal("0.0000000001")
    assert monthly.latest.value == 350 and len(monthly.latest.points) == 4
    assert monthly.previous.value == 150
    assert weekly.latest.unit == monthly.latest.unit == "USD/bbl"
    assert monthly.latest.period.label == "2026-09-01 ~ 2026-09-30"
    assert quote.latest.value == 999 and quote.latest.day == "2026-10-05"
    assert before == list(map(tuple, conn.execute("SELECT * FROM observation ORDER BY rowid")))


@pytest.mark.parametrize("legacy_frequency", ["B", "M"])
def test_monthly_source_keeps_its_month_but_quarterly_prices_do_not_become_months(conn, legacy_frequency):
    for key, frequency, rows in (
        ("intl.trade.month", "M", [("2026-08-31", "2026-08", "100"), ("2026-09-30", "2026-09", "110")]),
        ("intl.spot.quarter", "Q", [("2026-07-01", "", "200"), ("2026-10-01", "", "220")]),
        ("cn.spot.legacy_board", legacy_frequency, [("2026-08-01", "2026-08", "999"), ("2026-09-01", "2026-09", "999")]),
    ):
        _seed(conn, key, frequency=frequency, values=rows)
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    monthly = data.quote("intl.trade.month")
    # Distinguish true monthly unit values from legacy month-end board snapshots.
    monthly = replace(monthly, series=replace(monthly.series, source="comtrade"))
    points = [replace(p, source_type="comtrade") for p in data.history(monthly.series.key, "2026-08-01", "2026-09-30")]
    histories = {key: data.history(key, "2026-07-01", "2026-10-07") for key in data.series}
    histories[monthly.series.key] = points
    histories["cn.spot.legacy_board"] = [replace(p, source_type="ppi_board") for p in histories["cn.spot.legacy_board"]]
    quotes = [monthly, data.quote("intl.spot.quarter"), data.quote("cn.spot.legacy_board")]
    averages = market_periods.average_quotes(quotes, histories, "M", data.today)
    assert [q.series.key for q in averages] == [monthly.series.key]
    assert averages[0].latest.value == 110 and averages[0].change_pct == 10
    assert market_periods.average_quotes(quotes, histories, "W", data.today) == []


def test_mixed_units_specs_or_frequency_are_never_averaged_or_compared(conn):
    key = "cn.spot.boundaries"
    _seed(conn, key, values=[("2026-08-10", "", "100"), ("2026-09-10", "", "110"), ("2026-09-20", "", "120")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    points = data.history(key, "2026-08-01", "2026-09-30")
    for changed in (replace(points[-1], unit="CNY/bbl"), replace(points[-1], config={"grade": "different"}),
                    replace(points[-1], frequency="W"), replace(points[-1], price_type="futures")):
        assert market_periods.average_quotes([quote], {key: [*points[:-1], changed]}, "M", data.today) == []
    changed = replace(points[0], currency="USD", unit="USD/MT")
    mean = market_periods.average_quotes([quote], {key: [changed, *points[1:]]}, "M", data.today)[0]
    assert mean.latest.value == 115 and mean.change_pct is None
    assert market_periods.groups([mean])["petrochem"] == ([], [], [mean])


def test_only_previous_complete_period_can_be_ranked_without_fx_or_disabled_sources(conn):
    key = "cn.spot.only_period"
    _seed(conn, key, values=[("2026-09-28", "", "120"), ("2026-10-01", "", "140")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    points = data.history(key, "2026-08-01", "2026-10-07")
    bad = [replace(quote, state=state) for state in ("disabled", "key_required")]
    bad.append(replace(quote, series=replace(quote.series, key="tw.fx.usdtwd")))
    averages = market_periods.average_quotes([quote, *bad], {key: points}, "W", data.today)
    assert len(averages) == 1 and averages[0].latest.value == 130 and averages[0].change_pct is None
    for industry in market.INDUSTRY_ORDER:
        q = replace(averages[0], series=replace(quote.series, industry=industry))
        assert market_periods.groups([q])[industry] == ([], [], [q])
    assert market_periods.average_quotes([quote], {key: points}, "W", date(2026, 10, 21)) == []


def test_snapshot_mean_uses_approved_daily_fill_and_only_the_selected_futures_contract(conn):
    for key, frequency, rows in (
        ("cn.spot.spine", "M", [("2026-08-01", "2026-08", "999"), ("2026-09-01", "2026-09", "999")]),
        ("cn.spot.fill", "B", [("2026-08-03", "", "100"), ("2026-09-03", "", "110")]),
        ("cn.fut.contract", "B", [("2026-09-28", "2026-09", "10"), ("2026-09-28", "2026-10", "200"),
                                   ("2026-09-28", "2026-11", "999")]),
    ):
        _seed(conn, key, frequency=frequency, values=rows)
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    data.series["cn.spot.spine"] = replace(data.series["cn.spot.spine"], fills=("cn.spot.fill",))
    result = data.period_averages([data.quote("cn.spot.spine"), data.quote("cn.fut.contract")])
    monthly = {q.series.key: q for q in result["M"]}
    assert monthly["cn.spot.spine"].latest.value == 110
    assert monthly["cn.spot.spine"].previous.value == 100
    assert monthly["cn.spot.spine"].latest.points[0].key == "cn.spot.fill"
    weekly = {q.series.key: q for q in result["W"]}
    assert weekly["cn.fut.contract"].latest.value == 200
    assert len(weekly["cn.fut.contract"].latest.points) == 1
