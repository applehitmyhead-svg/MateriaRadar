from dataclasses import replace
from datetime import date

from feedstock import config, market, market_settings, registry, service
from test_ppi_history import _seed


def test_removed_source_cannot_be_reenabled_by_old_preferences(data_dir):
    cfg = config.load()
    assert "census_trade" not in registry.SOURCES
    assert not any(s.source == "census_trade" for s in cfg.series)
    market_settings.save(market_settings.Preferences(sources={"census_trade": True}))
    market_settings.save_source_key("census_api_key", "fixture-only")
    old = replace(cfg.series[0], key="intl.us.customs.methanol_import", source="census_trade")
    mixed = config.Config([*cfg.series, old], {})
    assert not any(s.source == "census_trade" for s in service.ingest_specs(mixed, None, False))


def test_removed_database_rows_do_not_return_in_ui_or_excel(conn):
    key = "intl.us.customs.methanol_import"
    _seed(conn, key, values=[("2026-09-01", "", "100")])
    conn.execute("UPDATE series SET source_type='census_trade' WHERE series_key=?", (key,))
    before = [tuple(r) for r in conn.execute("SELECT * FROM observation")]
    data = market.MarketData(conn, today=date(2026, 10, 14), metadata=False)
    assert key not in data.series
    assert all(q.series.key != key for q in data.quotes())
    assert "census_trade" not in data.configured_sources
    assert "census_trade" not in data.source_health
    assert [tuple(r) for r in conn.execute("SELECT * FROM observation")] == before
