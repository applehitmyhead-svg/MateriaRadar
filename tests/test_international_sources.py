"""Official payload contracts, units, periods and key redaction for new sources."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock import config, service
from feedstock.engine import _redact
from feedstock.errors import ParseError
from feedstock.model import SourceConfig, Window
from feedstock.sources.census_trade import CensusTrade
from feedstock.sources.comext import Comext
from feedstock.sources.fred_csv import FredCsv
from feedstock.sources.methanex import Methanex

WINDOW = Window(date(2016, 1, 1), date(2026, 9, 12))


@pytest.mark.parametrize("region,value,unit,point", [
    ("asia", "550", "USD/MT", "2026-09"), ("cn", "525", "USD/MT", "2026-09"),
    ("na", "4.25", "USD/gal", "2026-09"), ("eu", "915", "EUR/MT", "2026-Q3"),
])
def test_methanex_official_page_and_history_agree(region, value, unit, point):
    conf = cfg(region=region)
    adapter = Methanex("test", conf)
    response = make_response(load_fixture("methanex_pricing.html"), request_key="methanex:current")
    current = adapter.parse(response, WINDOW, conf).observations[0]
    assert (current.value, current.unit, current.point_key) == (Decimal(value), unit, point)
    assert "valid_through=2026-09-30" in current.locator
    follow = adapter.follow(response, WINDOW, conf)
    assert len(follow) == 1 and follow[0].url.startswith("https://www.methanex.com/wp-content/")
    historical = adapter.parse(make_response(load_fixture("methanex_history.xlsx"),
                                             request_key="methanex:history"), WINDOW, conf).observations
    assert len(historical) >= 40
    latest = historical[-1]
    assert (latest.value, latest.unit, latest.point_key) == (current.value, current.unit, current.point_key)
    if region == "eu":
        assert all(o.obs_date.month in {1, 4, 7, 10} and "-Q" in o.point_key for o in historical)


def test_methanex_structure_and_history_link_are_validated():
    conf = cfg(region="asia")
    adapter = Methanex("test", conf)
    with pytest.raises(ParseError):
        adapter.parse(make_response(b"<html>no prices</html>"), WINDOW, conf)
    body = b'<a href="https://other.example/prices.xlsx">Historical Methanex Posted Price</a>'
    with pytest.raises(ParseError, match="official"):
        adapter.follow(make_response(body, request_key="methanex:current"), WINDOW, conf)


def test_comext_100kg_is_converted_once_and_month_is_preserved():
    conf = cfg(hs="290511", flow="import")
    adapter = Comext("eu.test", conf)
    result = adapter.parse(make_response(load_fixture("comext_methanol_import.json")), WINDOW, conf)
    p = result.observations[0]
    assert p.value == Decimal("192773446") / Decimal("4189703.14") * 10
    assert (p.unit, p.point_key, p.obs_date) == ("EUR/MT", "2026-06", date(2026, 6, 1))
    assert "net_100kg=4189703.14" in p.locator
    params = parse_qs(urlsplit(adapter.plan(WINDOW, conf)[-1].url).query)
    assert params["reporter"] == ["EU27_2020"] and params["partner"] == ["EXT_EU27_2020"]


@pytest.mark.parametrize("mutation", ["unit", "flow", "reporter", "duplicate_dimension"])
def test_comext_rejects_scope_and_unit_drift(mutation):
    payload = json.loads(load_fixture("comext_methanol_import.json"))
    if mutation == "unit":
        payload["dimension"]["indicators"]["category"]["index"] = {"VALUE_IN_EUROS": 0, "QUANTITY_IN_KG": 1}
    elif mutation == "duplicate_dimension":
        payload["id"][-1] = "flow"
    else:
        payload["dimension"][mutation]["category"]["index"] = {"wrong": 0}
    conf = cfg(hs="290511", flow="import")
    with pytest.raises(ParseError):
        Comext("test", conf).parse(make_response(json.dumps(payload).encode()), WINDOW, conf)


def test_comext_zero_and_confidential_mass_never_produce_a_quote():
    conf = cfg(hs="290511", flow="import")
    for kind in ("zero", "confidential", "missing"):
        payload = json.loads(load_fixture("comext_methanol_import.json"))
        if kind == "zero":
            payload["value"]["1"] = 0
        elif kind == "missing":
            del payload["value"]["1"]
        else:
            payload["status"] = {"1": "c"}
        assert not Comext("test", conf).parse(make_response(json.dumps(payload).encode()), WINDOW, conf).observations


@pytest.mark.parametrize("flow,amount,quantity,commodity", [
    ("import", "GEN_CIF_MO", "GEN_QY1_MO", "I_COMMODITY"),
    ("export", "ALL_VAL_MO", "QTY_1_MO", "E_COMMODITY"),
])
def test_census_uses_declared_net_kg_and_preserves_trade_direction(flow, amount, quantity, commodity):
    conf = SourceConfig({"hs": "2905450000", "flow": flow}, {"census_api_key": "example-not-a-real-key"})
    adapter = CensusTrade("test", conf)
    body = [[commodity, amount, quantity, "UNIT_QY1", "time", "CTY_CODE", "DISTRICT"],
            ["2905450000", "1000000", "2000000", "KG", "2026-06", "-", "-"]]
    if flow == "export":
        body[0].append("DF")
        body[1].append("-")
    result = adapter.parse(make_response(json.dumps(body).encode()), WINDOW, conf)
    assert result.observations[0].value == 500
    assert ("CIF" if flow == "import" else "FAS") in result.observations[0].locator
    request = adapter.plan(WINDOW, conf)[0]
    assert "example-not-a-real-key" not in _redact(request.url)
    assert "key=***" in _redact(request.url)
    body[1][3] = "L"
    with pytest.raises(ParseError, match="statistical unit"):
        adapter.parse(make_response(json.dumps(body).encode()), WINDOW, conf)


def test_census_missing_key_is_skipped_without_enabling_inactive_sources(data_dir):
    cfg = config.load()
    selected = service.ingest_specs(cfg, None, False)
    assert not any(s.source == "census_trade" for s in selected)
    from feedstock.market_settings import Preferences, save, save_source_key
    save_source_key("census_api_key", "fixture-key")
    assert not any(s.source == "census_trade" for s in service.ingest_specs(cfg, None, False))
    save(Preferences(sources={"census_trade": True}))
    assert len([s for s in service.ingest_specs(cfg, None, False) if s.source == "census_trade"]) == 10
    save(Preferences(sources={"census_trade": False}))
    assert not any(s.source == "census_trade" for s in service.ingest_specs(cfg, None, False))
    inactive = replace(cfg.series[0], active=False)
    save(Preferences(sources={inactive.source: True}))
    assert inactive not in service.ingest_specs(config.Config([inactive], {}), None, False)


def test_fred_wti_fixture_keeps_barrels_and_holiday_missing_value():
    conf = cfg(fred_id="DCOILWTICO", unit="USD/bbl")
    result = FredCsv("test", conf).parse(make_response(load_fixture("fred_wti.csv")), WINDOW, conf)
    assert result.observations[-1].unit == "USD/bbl"
    assert next(o for o in result.observations if o.obs_date == date(2026, 9, 7)).status == "no_quote"
