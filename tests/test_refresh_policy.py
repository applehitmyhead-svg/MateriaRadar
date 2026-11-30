"""Due updates reuse complete successful checks and retain explicit recovery paths."""
from __future__ import annotations

from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from feedstock import cli, clock, config, db, market_settings, refresh_policy, seed, service
from feedstock.engine import Engine, ensure_series
from feedstock.registry import get as get_source
from test_engine import FakeTransport, _spec

CHECKED = datetime(2026, 9, 14, 0, 0, tzinfo=UTC)


def successful_series(spec):
    with closing(db.connect()) as conn, clock.freeze(CHECKED):
        db.migrate(conn)
        result = Engine(conn, config.Config([spec], {}), transport=FakeTransport()).ingest([spec])
        assert result.status == "ok", result.series


@pytest.mark.parametrize("frequency,hours", [("B", 1), ("D", 1), ("W", 24), ("I", 24), ("M", 24), ("Q", 24)])
def test_recheck_boundary_uses_successful_fetch_time_not_quote_date(data_dir, frequency, hours):
    spec = _spec(frequency=frequency)
    cfg = config.Config([spec], {})
    successful_series(spec)
    with clock.freeze(CHECKED + timedelta(hours=hours, milliseconds=-1)):
        plan = refresh_policy.plan(cfg)
        assert (plan.specs, plan.fresh, plan.total) == ([], 1, 1)
        assert refresh_policy.plan(cfg, full=True).specs == [spec]
    with clock.freeze(CHECKED + timedelta(hours=hours)):
        assert refresh_policy.plan(cfg).specs == [spec]


@pytest.mark.parametrize("status", ["failed", "skipped"])
def test_failed_and_cancelled_work_can_retry_after_recent_success(data_dir, status):
    spec = _spec()
    successful_series(spec)
    with closing(db.connect()) as conn:
        conn.execute("UPDATE run_series SET status=?", (status,))
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([spec], {})).specs == [spec]


@pytest.mark.parametrize("status", ["not_modified", "no_data"])
def test_valid_unchanged_or_unpublished_response_is_not_repeated(data_dir, status):
    spec = _spec(frequency="M")
    successful_series(spec)
    with closing(db.connect()) as conn:
        conn.execute("UPDATE run_series SET status=?", (status,))
    with clock.freeze(CHECKED + timedelta(hours=1)):
        assert refresh_policy.plan(config.Config([spec], {})).fresh == 1


@pytest.mark.parametrize("change", [
    {"adapter_config": {"symbol": "CL=F", "field": "close"}},
    {"display_name": "New description"}, {"unit": "USD/MT", "quantity_unit": "MT"},
    {"currency": "CNY"}, {"frequency": "M"}, {"tz": "Asia/Shanghai"},
    {"decimals": 2}, {"price_type": "spot"},
])
def test_config_or_price_semantics_changes_bypass_recent_check(data_dir, change):
    spec = _spec()
    successful_series(spec)
    updated = replace(spec, **change)
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([updated], {})).specs == [updated]


def test_new_parser_and_unchecked_version_can_retry(data_dir, monkeypatch):
    spec = _spec()
    successful_series(spec)
    adapter = get_source(spec.source)
    monkeypatch.setattr(adapter, "parser_version", "new-test-version")
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([spec], {})).specs == [spec]
        with closing(db.connect()) as conn:
            ensure_series(conn, spec)
        # The registered new version still has no successful check of its own.
        assert refresh_policy.plan(config.Config([spec], {})).specs == [spec]


@pytest.mark.parametrize("mode", ["backfill", "reparse"])
def test_historical_work_does_not_throttle_incremental_checks(data_dir, mode):
    spec = _spec()
    successful_series(spec)
    with closing(db.connect()) as conn:
        conn.execute("UPDATE run SET mode=?", (mode,))
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([spec], {})).specs == [spec]


@pytest.mark.parametrize("stamp", [None, "invalid", "2026-09-15T00:00:00.000Z"])
def test_missing_malformed_or_future_check_cannot_block_updates(data_dir, stamp):
    spec = _spec()
    successful_series(spec)
    with closing(db.connect()) as conn:
        conn.execute("UPDATE series SET last_success_utc=?", (stamp,))
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([spec], {})).specs == [spec]


@pytest.mark.parametrize("full", [False, True])
def test_key_and_disabled_source_filters_are_preserved_in_both_modes(data_dir, monkeypatch, full):
    base = _spec()
    disabled = replace(base, key="disabled", source="fred_csv")
    inactive = replace(base, key="inactive", active=False)
    keyed = replace(base, key="keyed", adapter_config={"api_key_name": "census"})
    cfg = config.Config([base, disabled, inactive, keyed], {})
    market_settings.save(market_settings.Preferences(sources={"fred_csv": False}))
    monkeypatch.setattr(config, "load_secrets", lambda: {})
    assert refresh_policy.plan(cfg, full=full).specs == [base]
    monkeypatch.setattr(config, "load_secrets", lambda: {"census": "test-key"})
    assert refresh_policy.plan(cfg, full=full).specs == [base, keyed]


def test_incomplete_connections_are_disabled_even_if_user_switch_is_on(data_dir, monkeypatch):
    base = _spec()
    incomplete = replace(base, key="pending", adapter_config={"setup_required": True})
    market_settings.save(market_settings.Preferences(sources={base.source: True}))
    monkeypatch.setattr(config, "load_secrets", lambda: {})
    assert refresh_policy.plan(config.Config([incomplete], {}), full=True).specs == []
    assert refresh_policy.plan(config.Config([base, incomplete], {}), full=True).specs == [base]


def test_monthly_customs_and_shared_fx_are_in_due_book_scope_without_database(data_dir):
    specs = [_spec("coal.monthly", frequency="M"), _spec("intl.fx.usdcny"),
             _spec("cn.spot.methanol"), _spec("grease.unrelated")]
    assert refresh_policy.plan(config.Config(specs, {}), "coalchem").specs == specs[:3]
    assert not db.db_path().exists()


def test_plan_reads_without_writing_price_history(data_dir, monkeypatch):
    spec = _spec()
    successful_series(spec)
    connect, seen = db.connect, []
    with closing(connect(readonly=True)) as conn:
        before = [tuple(r) for r in conn.execute("SELECT * FROM observation")]
        successes = [tuple(r) for r in conn.execute("SELECT last_success_utc FROM series")]

    def readonly_connection(*args, **kwargs):
        assert kwargs.get("readonly") is True
        seen.append(True)
        return connect(*args, **kwargs)

    monkeypatch.setattr(db, "connect", readonly_connection)
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        assert refresh_policy.plan(config.Config([spec], {})).fresh == 1
    assert seen
    with closing(connect(readonly=True)) as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM observation")] == before
        assert [tuple(r) for r in conn.execute("SELECT last_success_utc FROM series")] == successes


def test_no_due_sources_never_start_http_or_advance_last_update_but_rebuild_reports(data_dir, monkeypatch):
    spec = _spec()
    successful_series(spec)
    monkeypatch.setattr(config, "load", lambda: config.Config([spec], {}))
    monkeypatch.setattr(service, "make_engine", lambda *a, **k: pytest.fail("a fresh check must not start HTTP"))
    exported, messages = [], []

    def export_snapshot(conn, **kwargs):
        assert conn.in_transaction
        exported.append(kwargs)
        return service.JobResult("success")

    monkeypatch.setattr(service, "export_books", export_snapshot)
    with closing(db.connect(readonly=True)) as conn:
        runs = conn.execute("SELECT count(*) FROM run").fetchone()[0]
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        result = service.run_job("refresh", out_dir=data_dir / "reports", emit=messages.append)
    assert result.status == "success" and exported
    assert any("檢查 0 項" in msg and "略過剛已成功檢查的 1 項" in msg for msg in messages)
    with closing(db.connect(readonly=True)) as conn:
        assert conn.execute("SELECT count(*) FROM run").fetchone()[0] == runs
        assert conn.execute("SELECT last_success_utc FROM series").fetchone()[0] == clock.ts(CHECKED)


@pytest.mark.parametrize("argv,expected", [(["refresh"], True), (["refresh", "--daily"], True), (["refresh", "--full"], False)])
def test_legacy_background_default_is_due_and_full_check_is_explicit(data_dir, monkeypatch, argv, expected):
    captured = []
    monkeypatch.setattr(seed, "ensure_database", lambda **kw: None)
    monkeypatch.setattr(cli, "cmd_refresh", lambda args: captured.append(args.daily) or 0)
    assert cli.main(argv) == 0
    assert captured == [expected]


@pytest.mark.parametrize("end,due", [("2020-10-01", True), ("2026-09-14", False), (None, True)])
def test_bounded_customs_backlog_is_due_without_daily_cooldown(data_dir, end, due):
    # Seed a real successful row, then match the customs metadata. No HTTP.
    spec = _spec(frequency="M")
    successful_series(spec)
    spec = replace(spec, source="comtrade")
    with closing(db.connect()) as conn:
        conn.execute("UPDATE series SET source_type='comtrade'")
        conn.execute("UPDATE series_version SET parser_version=?", (get_source("comtrade").parser_version,))
        conn.execute("UPDATE run_series SET window_end=?", (end,))
    with clock.freeze(CHECKED + timedelta(minutes=1)):
        planned = refresh_policy.plan(config.Config([spec], {}))
        assert bool(planned.specs) is due
