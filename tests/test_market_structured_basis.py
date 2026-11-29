"""Structured quote identities must not break dashboard loading or merge markets."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from feedstock import market, market_periods
from feedstock.config import load
from test_ppi_history import _seed


@pytest.mark.parametrize("key", [
    "jp.trade.lab_import_tokyo",
    "jp.trade.lab_import_yokohama",
    "jp.trade.lab_import_osaka",
    "jp.trade.lab_import_kobe",
])
def test_multi_hs_customs_loads_period_dashboard_and_comparison_without_writes(conn, key):
    spec = load().by_key(key)
    original_config = deepcopy(spec.adapter_config)
    assert spec.adapter_config["hs"] == ["381700000", "381700100"]
    _seed(conn, key, frequency="M", price_type=spec.price_type,
          unit=spec.unit, currency=spec.currency, adapter_config=spec.adapter_config,
          values=[("2026-08-01", "2026-08", "100"), ("2026-09-01", "2026-09", "110")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    stored_before = list(map(tuple, conn.execute("SELECT * FROM observation ORDER BY rowid")))

    averages = data.period_averages([quote])
    assert averages["W"] == []
    monthly, = averages["M"]
    assert monthly.latest.value == 110 and monthly.previous.value == 100
    assert monthly.change_pct == 10
    comparison = market.compare(data, [key], "2026-08-01", "2026-09-30")
    assert comparison.unavailable == {}
    assert [value for _, value in comparison.series[key]] == [Decimal("100"), Decimal("110")]
    assert quote.change_pct == 10
    assert spec.adapter_config == original_config
    assert quote.latest.config["hs"] == original_config["hs"]
    assert stored_before == list(map(tuple, conn.execute("SELECT * FROM observation ORDER BY rowid")))


@pytest.mark.parametrize(("first", "second", "comparable"), [
    (["381700000", "381700100"], ["381700000", "381700100"], True),
    (["381700000", "381700100"], ["381700000", "381700200"], False),
    (["381700000", "381700100"], ["381700100", "381700000"], False),
    (["381700000"], "381700000", False),
    ({"grade": ["T300", "12K"], "delivery": {"basis": "FOB", "ports": ["Tokyo"]}},
     {"delivery": {"ports": ["Tokyo"], "basis": "FOB"}, "grade": ["T300", "12K"]}, True),
    ({"grade": ["T300", "12K"], "delivery": {"basis": "FOB", "ports": ["Tokyo"]}},
     {"grade": ["T300", "12K"], "delivery": {"basis": "CIF", "ports": ["Tokyo"]}}, False),
    ({"grade": "T300"}, [["grade", "T300"]], False),
])
def test_structured_specifications_keep_economic_boundaries(conn, monkeypatch, first, second, comparable):
    key = "cn.spot.structured_basis"
    _seed(conn, key, adapter_config={"specification": first},
          values=[("2026-09-01", "", "100"), ("2026-09-02", "", "110")])
    data = market.MarketData(conn, today=date(2026, 10, 7), metadata=False)
    quote = data.quote(key)
    points = data.history(key, "2026-09-01", "2026-09-30")
    points[-1] = replace(points[-1], config={"specification": second})
    original = deepcopy([p.config for p in points])
    monkeypatch.setattr(data, "history", lambda *_: points)

    comparison = market.compare(data, [key], "2026-09-01", "2026-09-30")
    quote = replace(quote, latest=points[-1], previous=points[0])
    means = market_periods.average_quotes([quote], {key: points}, "M", data.today)
    if comparable:
        assert comparison.unavailable == {}
        assert len(comparison.series[key]) == 2
        assert means[0].latest.value == 105
        assert quote.change_pct == 10
    else:
        assert comparison.unavailable == {key: "basis_changed"}
        assert means == []
        assert quote.change_pct is None
    assert [p.config for p in points] == original
