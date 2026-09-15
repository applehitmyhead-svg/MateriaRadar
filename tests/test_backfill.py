"""Recovery must resume across failures without losing a month or falsifying success."""

import json
from dataclasses import replace
from datetime import date

import pytest

from feedstock import backfill
from feedstock.config import Config
from feedstock.engine import Engine
from feedstock.errors import ConfigError
from test_engine import FakeTransport, _spec


def _job(identity="prices", **kwargs):
    return backfill.Job(identity, "intl.fut.brent", "ingest", date(2026, 8, 25),
                        date(2026, 8, 26), "Recover a missing publication", **kwargs)


def test_month_windows_keep_first_and_partial_last_month():
    assert list(backfill.month_windows(date(2025, 8, 1), date(2025, 10, 8))) == [
        (date(2025, 8, 1), date(2025, 8, 31)),
        (date(2025, 9, 1), date(2025, 9, 30)),
        (date(2025, 10, 1), date(2025, 10, 8)),
    ]
    assert list(backfill.month_windows(date(2023, 12, 31), date(2024, 2, 29))) == [
        (date(2023, 12, 31), date(2023, 12, 31)),
        (date(2024, 1, 1), date(2024, 1, 31)),
        (date(2024, 2, 1), date(2024, 2, 29)),
    ]


def test_plan_rejects_invalid_later_job_before_any_run(tmp_path):
    path = tmp_path / "plan.toml"
    path.write_text('''version = 1
id = "recovery"
[[jobs]]
id = "one"
series = "intl.fut.brent"
mode = "ingest"
since = "2025-08-01"
until = "2025-09-08"
chunk = "month"
reason = "Missing months"
[[jobs]]
id = "two"
series = "missing"
mode = "reparse"
reason = "Invalid key"
''', encoding="utf-8")
    with pytest.raises(ConfigError, match="no series"):
        backfill.load_plan(path, Config([_spec()], {}))
    path.write_text(path.read_text().split('[[jobs]]\nid = "two"')[0])
    plan = backfill.load_plan(path, Config([_spec()], {}))
    assert [job.id for job in plan.jobs] == ["one:2025-08", "one:2025-09"]


def test_resume_retries_failure_skips_success_and_preserves_provenance(conn, tmp_path):
    cfg = Config([_spec()], {})
    transport = FakeTransport(fail=True)
    engine = Engine(conn, cfg, transport=transport, request_delay_ms=0)
    plan = backfill.Plan("recovery", [_job()])
    state = tmp_path / "progress.json"
    first = backfill.run_plan(conn, cfg, plan, engine, state_path=state)
    assert first["unresolved"] == 1
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 0
    transport.fail = False
    second = backfill.run_plan(conn, cfg, plan, engine, state_path=state)
    assert second["unresolved"] == 0
    fetches = len(transport.calls)
    third = backfill.run_plan(conn, cfg, plan, engine, state_path=state)
    assert third["skipped_completed"] == 1
    assert len(transport.calls) == fetches
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM observation o JOIN fetch f ON f.fetch_id=o.known_from_fetch"
                        " WHERE o.blob_sha256=f.sha256").fetchone()[0] == 1
    statuses = [a["status"] for a in json.loads(state.read_text())["jobs"]["prices"]["attempts"]]
    assert statuses == ["failed", "completed"]


def test_changed_semantics_reexecutes_without_duplicate_prices(conn, tmp_path):
    spec = _spec()
    cfg = Config([spec], {})
    engine = Engine(conn, cfg, transport=FakeTransport(), request_delay_ms=0)
    plan = backfill.Plan("recovery", [_job()])
    path = tmp_path / "progress.json"
    backfill.run_plan(conn, cfg, plan, engine, state_path=path)
    cfg = Config([replace(spec, frequency="D")], {})
    result = backfill.run_plan(conn, cfg, plan, engine, state_path=path)
    assert result["attempted"] == 1
    assert result["skipped_completed"] == 0
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM series_version").fetchone()[0] == 2


def test_empty_archive_is_unresolved_and_retries(conn, tmp_path):
    cfg = Config([_spec()], {})
    transport = FakeTransport()
    engine = Engine(conn, cfg, transport=transport, request_delay_ms=0)
    plan = backfill.Plan("recovery", [replace(_job(), mode="reparse", since=None, until=None)])
    state = tmp_path / "progress.json"
    for _ in range(2):
        result = backfill.run_plan(conn, cfg, plan, engine, state_path=state)
        assert result["unresolved"] == 1
        assert result["skipped_completed"] == 0
    assert transport.calls == []


def test_job_limit_keeps_unattempted_jobs_pending(conn, tmp_path):
    cfg = Config([_spec()], {})
    engine = Engine(conn, cfg, transport=FakeTransport(), request_delay_ms=0)
    plan = backfill.Plan("recovery", [_job("one"), _job("two")])
    state = tmp_path / "progress.json"
    first = backfill.run_plan(conn, cfg, plan, engine, state_path=state, max_jobs=1)
    assert first["attempted"] == first["unresolved"] == 1
    second = backfill.run_plan(conn, cfg, plan, engine, state_path=state, max_jobs=1)
    assert second["attempted"] == second["skipped_completed"] == 1
    assert second["unresolved"] == 0


def test_stale_run_marker_does_not_skip_after_database_restore(conn, tmp_path):
    cfg = Config([_spec()], {})
    engine = Engine(conn, cfg, transport=FakeTransport(), request_delay_ms=0)
    plan = backfill.Plan("recovery", [_job()])
    state = tmp_path / "progress.json"
    backfill.run_plan(conn, cfg, plan, engine, state_path=state)
    contents = json.loads(state.read_text())
    contents["jobs"]["prices"]["run_started_utc"] = "stale"
    state.write_text(json.dumps(contents))
    assert backfill.run_plan(conn, cfg, plan, engine, state_path=state)["attempted"] == 1
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 1


def test_check_command_does_not_initialize_or_lock_database(monkeypatch, tmp_path):
    from feedstock import cli, seed

    def forbidden(*args, **kwargs):
        raise AssertionError("check must be read-only")

    monkeypatch.setattr(seed, "ensure_database", forbidden)
    monkeypatch.setattr(cli.config_mod, "load", lambda: Config([_spec()], {}))
    path = tmp_path / "plan.toml"
    path.write_text('''version = 1
id = "recovery"
[[jobs]]
id = "archive"
series = "intl.fut.brent"
mode = "reparse"
reason = "Parser repair"
''')
    assert cli.main(["backfill", "--plan", str(path), "--check"]) == 0
