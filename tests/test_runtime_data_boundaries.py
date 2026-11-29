"""Regression checks at the stored preference, price, and external JSON boundaries."""
import json
from dataclasses import replace
from datetime import date

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock import export, market, market_settings, paths
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.comext import Comext
from test_ppi_history import _seed


@pytest.mark.parametrize("raw", ["[]", "{", '{"example":["bad"]}'])
def test_malformed_optional_keys_do_not_block_offline_quotes(conn, raw):
    path = paths.data_dir() / "source-keys.json"
    path.write_text(raw)
    _seed(conn, "cn.spot.a", values=[("2026-10-01", "", "100")])
    data = market.MarketData(conn, metadata=False)
    assert not data.secret_names and data.quote("cn.spot.a").latest.value == 100
    with pytest.raises(ValueError):
        market_settings.save_source_key("test", "dummy")
    assert path.read_text() == raw


def test_invalid_lpg_notice_cannot_extend_a_stored_price(conn):
    key = "tw.spot.propane_cpc"
    event = "tw.event.lpg_industrial_cpc"
    _seed(conn, key, unit="TWD/kg", currency="TWD", values=[("2026-09-02", "", "20")])
    _seed(conn, event, frequency="I", price_type="adjustment", unit="TWD/kg", currency="TWD",
          values=[("2026-10-02", "2026-10", "0")], row_locators={"2026-10-02": json.dumps({
              "event": "unchanged", "valid_through": "2026-10-31", "source_url": ["bad"]})})
    assert export._cpc_lpg_notices(conn) == {}
    q = market.MarketData(conn, today=date(2026, 10, 15), metadata=False).quote(key)
    assert q.latest.value == 20 and q.latest.confirmed_on is None


@pytest.mark.parametrize("cap", [["bad"], 10**12])
def test_invalid_cap_does_not_extend_or_break_quote(conn, cap):
    key = "cn.spot.test"
    _seed(conn, key, adapter_config={"cap_days": cap}, values=[("2026-10-01", "", "100")])
    q = market.MarketData(conn, today=date(2026, 10, 2), metadata=False).quote(key)
    assert q.latest.valid_through == q.latest.day


def test_worker_result_poll_is_rearmed_after_render_error():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from feedstock.app.dashboard import Dashboard
    stub = SimpleNamespace(_drain_results=Mock(side_effect=RuntimeError("render failed")),
                           winfo_exists=lambda: True, after=Mock(), _poll=Mock())
    with pytest.raises(RuntimeError, match="render failed"):
        Dashboard._poll(stub)
    stub.after.assert_called_once_with(90, stub._poll)


def test_structured_comparison_group_preserves_spread_identity(conn):
    keys = ["cn.spot.a", "cn.spot.b"]
    for i, key in enumerate(keys):
        _seed(conn, key, values=[("2026-10-01", "", str(100 + i))])
    data = market.MarketData(conn, metadata=False)
    def group(key, value):
        data.series[key] = replace(data.series[key], config={"comparison_group": value})
    def compare():
        return market.compare(data, keys, "2026-10-01", "2026-10-01")
    for key in keys:
        group(key, {"hs": ["123", "456"]})
    assert compare().spread == ("2026-10-01", -1)
    group(keys[1], {"hs": ["456", "123"]})
    assert len(compare().series) == 2 and compare().spread is None
    for key in keys:
        group(key, [])
    assert compare().spread is None


def test_bad_optional_items_do_not_block_prices_or_enable_disabled_sources(conn):
    target = paths.data_dir() / "market-settings.json"
    raw = json.dumps({"version": 1, "favorites": [["bad"], "cn.spot.a", "cn.spot.a"],
                      "comparisons": [{"keys": []}, {"name": "broken", "keys": [["nested"]]},
                                      {"name": "saved", "keys": ["cn.spot.a"]}],
                      "sources": {"fred_csv": False}}).encode()
    target.write_bytes(raw)
    _seed(conn, "cn.spot.a", values=[("2026-10-01", "", "100")])
    data = market.MarketData(conn, metadata=False)
    assert data.quote("cn.spot.a").latest.value == 100
    prefs = market_settings.load()
    assert prefs.favorites == ("cn.spot.a",)
    assert [p.name for p in prefs.comparisons] == ["saved"]
    assert not prefs.sources["fred_csv"] and target.read_bytes() == raw
    market_settings.save(prefs)
    assert any(p.read_bytes() == raw for p in target.parent.glob("market-settings*.bak"))
    assert market_settings.load() == prefs


@pytest.mark.parametrize("bad", ['[]', '{"version":2}', '{"version":1,"sources":[]}', '{'])
def test_invalid_source_policy_preserves_file_and_stored_price(conn, bad):
    target = paths.data_dir() / "market-settings.json"
    target.write_text(bad)
    _seed(conn, "cn.spot.a", values=[("2026-10-01", "", "100")])
    data = market.MarketData(conn, metadata=False)
    q = data.quote("cn.spot.a")
    assert q.latest.value == 100 and q.state == "disabled"
    with pytest.raises(ValueError):
        market_settings.load()
    with pytest.raises(ValueError):
        market_settings.save(market_settings.Preferences())
    assert target.read_text() == bad


@pytest.mark.parametrize("path,value", [
    (("extension",), []), (("id",), [["freq"]]), (("size",), "bad"),
    (("dimension", "time", "category", "index"), [["2026-06"]]),
    (("dimension", "time", "category", "index"), {"2026-06": []}),
    (("value",), "bad"), (("status",), True), (("status",), {"0": ["c"]}),
])
def test_comext_malformed_response_is_a_source_error(path, value):
    payload = json.loads(load_fixture("comext_methanol_import.json"))
    node = payload
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    conf = cfg(hs="290511", flow="import")
    with pytest.raises(ParseError):
        Comext("test", conf).parse(make_response(json.dumps(payload).encode()),
                                   Window(date(2026, 1, 1), date(2026, 12, 31)), conf)
