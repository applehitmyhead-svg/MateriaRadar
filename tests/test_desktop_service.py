"""Desktop jobs keep history and existing workbooks safe through failure/cancel paths."""

from __future__ import annotations

import sqlite3
import threading
import zipfile
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from feedstock import catalogs, config, db, export, seed, service
from feedstock.engine import RunOutcome, SeriesOutcome
from feedstock.errors import ConfigError
from feedstock.lock import BusyError, IngestLock


def test_snapshot_uses_latest_successful_series_check_when_refresh_is_partial(data_dir):
    db.init()
    with closing(db.connect()) as conn:
        conn.execute(
            "INSERT INTO series(series_key,source_type,display_name,active,created_utc,"
            "last_success_utc,last_attempt_utc) VALUES('active.price','test','Active',1,?,?,?)",
            ("2026-09-01T00:00:00.000Z", "2026-09-15T03:22:22.411Z",
             "2026-09-15T03:22:22.411Z"),
        )
        conn.execute(
            "INSERT INTO series(series_key,source_type,display_name,active,created_utc,"
            "last_success_utc,last_attempt_utc) VALUES('inactive.price','test','Inactive',0,?,?,?)",
            ("2026-09-01T00:00:00.000Z", "2026-09-15T04:00:00.000Z",
             "2026-09-15T04:00:00.000Z"),
        )
        conn.execute(
            "INSERT INTO run(mode,trigger,started_utc,finished_utc,status,argv,host,pid,"
            "code_version) VALUES('ingest','cli',?,?, 'partial','','',1,'test')",
            ("2026-09-15T03:00:00.000Z", "2026-09-15T03:22:22.412Z"),
        )

    assert service.snapshot()["latest_successful_update"] == "2026-09-15T03:22:22.411Z"


@pytest.mark.parametrize("pre_status", ["success", "partial", "cancelled"])
def test_pending_excel_is_rebuilt_before_ingest_with_one_progress_and_cancel_boundary(
        data_dir, monkeypatch, pre_status):
    specs = [SimpleNamespace(key="cn.test", active=True, frequency="B", source="test", adapter_config={})]
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=specs))
    stages, counts = [], []
    output = data_dir / "reports" / "石油化學.xlsx"

    class FakeEngine:
        def ingest(self, selected, **kwargs):
            assert stages == ["rebuild"] and counts[-1] == (1, 3)
            stages.append("ingest")
            outcome = SeriesOutcome("cn.test", "ok")
            kwargs["progress"](1, 1, outcome)
            return RunOutcome(1, "ok", [outcome])

    monkeypatch.setattr(service, "make_engine", lambda *_args: FakeEngine())

    def rebuild(conn, **kwargs):
        assert kwargs["catalog"] == "petrochem" and kwargs["out_dir"] == output.parent
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE unintended_write(value)")
        before = not stages
        if before:
            with pytest.raises(BusyError):
                IngestLock().acquire()
        stages.append("rebuild" if before else "export")
        kwargs["on_progress"](0, 1)
        if before and pre_status == "cancelled":
            return service.JobResult("cancelled", pending=[output])
        kwargs["on_progress"](1, 1)
        return (service.JobResult("partial", failed=1, pending=[output]) if before and pre_status == "partial"
                else service.JobResult("success", outputs=[output]))

    monkeypatch.setattr(service, "export_books", rebuild)
    result = service.run_job("refresh", catalog="petrochem", out_dir=output.parent,
                             rebuild_first=True, emit=lambda _: None,
                             on_progress=lambda done, total: counts.append((done, total)))
    assert stages == (["rebuild"] if pre_status == "cancelled" else ["rebuild", "ingest", "export"])
    assert result.status == ("cancelled" if pre_status == "cancelled" else "success")
    assert result.failed == 0
    assert {total for _, total in counts} == {3}
    assert [done for done, _ in counts] == sorted(done for done, _ in counts)
    assert counts[-1] == ((0, 3) if pre_status == "cancelled" else (3, 3))
    with IngestLock():
        pass


def test_seven_desktop_workbooks_are_readable_without_macros(conn, tmp_path):
    folder = tmp_path / "七本 活頁簿"
    counts = []
    result = service.export_books(conn, out_dir=folder, emit=lambda _: None,
                                  on_progress=lambda done, total: counts.append((done, total)))
    expected = {f"{book.label}.xlsx" for book in catalogs.BOOKS} | {"原物料價格總表.xlsx"}
    assert result.status == "success"
    assert counts == [(done, 8) for done in range(9)]
    assert {path.name for path in result.outputs} == expected
    assert {path.name for path in folder.glob("*.xlsx")} == expected
    for path in result.outputs:
        with zipfile.ZipFile(path) as archive:
            assert archive.testzip() is None
            assert "xl/vbaProject.bin" not in archive.namelist()
        wb = load_workbook(path, read_only=True)
        try:
            if path.name == "原物料價格總表.xlsx":
                assert {"跨產業總覽", "關注與漲跌", "比較圖表", "資料明細與來源"}.issubset(wb.sheetnames)
                continue
            assert "總覽(當日)" in wb.sheetnames
            assert "更新價格" not in wb.sheetnames
            assert "說明" in wb.sheetnames
        finally:
            wb.close()
    assert not list(folder.glob(".*.xlsx"))


def test_excel_sharing_violation_keeps_old_book_and_exports_the_others(conn, tmp_path, monkeypatch):
    folder = tmp_path / "reports"
    folder.mkdir()
    blocked = folder / "石油化學.xlsx"
    blocked.write_bytes(b"existing workbook")
    replace = service.os.replace

    def excel_owns_target(source, target):
        if Path(target) == blocked:
            raise PermissionError("Excel sharing violation")
        return replace(source, target)

    monkeypatch.setattr(service.os, "replace", excel_owns_target)
    messages = []
    result = service.export_books(conn, out_dir=folder, emit=messages.append)
    assert (result.status, result.failed, result.exit_code) == ("partial", 1, 1)
    assert len(result.outputs) == 7
    assert blocked.read_bytes() == b"existing workbook"
    assert any("待重建" in message for message in messages)
    assert not list(folder.glob(".*.xlsx"))


@pytest.mark.parametrize("retry", [True, False])
def test_locked_excel_waits_for_user_and_retries_validated_file_only(conn, tmp_path, monkeypatch, retry):
    target = tmp_path / "石油化學.xlsx"
    original = b"existing workbook"
    target.write_bytes(original)
    replace = service.os.replace
    attempts, prompts, builds, progress = [], [], [], []
    unlocked = False

    def build(_conn, path, **_kwargs):
        builds.append(path)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("[Content_Types].xml", "fixture")
            archive.writestr("xl/workbook.xml", "fixture")

    def excel_owns_target(source, destination):
        if Path(destination) == target:
            attempts.append(Path(source))
            if not unlocked:
                raise PermissionError("Excel sharing violation")
        return replace(source, destination)

    def close_excel(path):
        nonlocal unlocked
        assert path == target and path.read_bytes() == original
        assert builds == attempts and builds[0].is_file()
        assert progress == [(0, 1)]
        prompts.append(path)
        unlocked = retry
        return retry

    monkeypatch.setattr(export, "build_catalog", build)
    monkeypatch.setattr(service.os, "replace", excel_owns_target)
    result = service.export_books(conn, out_path=target, catalog="petrochem", emit=lambda _: None,
                                  on_excel_locked=close_excel,
                                  on_progress=lambda done, total: progress.append((done, total)))
    assert len(builds) == len(prompts) == 1
    assert len(attempts) == (2 if retry else 1) and all(path == builds[0] for path in attempts)
    assert result.status == ("success" if retry else "cancelled") and result.failed == 0
    assert result.outputs == ([target] if retry else []) and result.pending == ([] if retry else [target])
    assert progress == ([(0, 1), (1, 1)] if retry else [(0, 1)])
    assert not builds[0].exists()
    if retry:
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None
    else:
        assert target.read_bytes() == original


@pytest.mark.parametrize("kind", ["refresh", "export"])
def test_desktop_jobs_forward_excel_prompt_to_pre_and_final_rebuild(data_dir, monkeypatch, kind):
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=[]))
    attempts = []

    def prompt(_path):
        return True

    def rebuild(_conn, **kwargs):
        attempts.append(kwargs["on_excel_locked"])
        return service.JobResult("success")

    monkeypatch.setattr(service, "export_books", rebuild)
    result = service.run_job(kind, catalog="petrochem", rebuild_first=True,
                             on_excel_locked=prompt, emit=lambda _: None)
    assert result.status == "success" and attempts == [prompt] * (2 if kind == "refresh" else 1)


@pytest.mark.parametrize("failure", ["not_zip", "missing_parts", "macro_in_xlsx"])
def test_invalid_generated_book_never_replaces_original(conn, tmp_path, monkeypatch, failure):
    target = tmp_path / "existing.xlsx"
    target.write_bytes(b"original")

    def invalid_builder(conn, path, **kwargs):
        if failure == "not_zip":
            path.write_bytes(b"partial ZIP")
        else:
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("[Content_Types].xml", "types")
                if failure == "macro_in_xlsx":
                    archive.writestr("xl/workbook.xml", "workbook")
                    archive.writestr("xl/vbaProject.bin", "unexpected VBA")

    monkeypatch.setattr(export, "build_catalog", invalid_builder)
    with pytest.raises(ConfigError):
        service.export_books(conn, catalog="petrochem", out_path=target, emit=lambda _: None)
    assert target.read_bytes() == b"original"
    assert not list(tmp_path.glob(".*.xlsx"))


def test_cancel_after_generation_preserves_old_file(conn, tmp_path, monkeypatch):
    target = tmp_path / "existing.xlsx"
    target.write_bytes(b"original")
    cancel = threading.Event()
    builder = export.build_catalog

    def build_then_cancel(*args, **kwargs):
        builder(*args, **kwargs)
        cancel.set()

    monkeypatch.setattr(export, "build_catalog", build_then_cancel)
    counts = []
    result = service.export_books(conn, catalog="petrochem", out_path=target,
                                  cancel=cancel, emit=lambda _: None,
                                  on_progress=lambda done, total: counts.append((done, total)))
    assert (result.status, result.exit_code, result.outputs) == ("cancelled", 130, [])
    assert target.read_bytes() == b"original"
    assert counts == [(0, 1)]
    assert not list(tmp_path.glob(".*.xlsx"))


def test_output_lock_skips_book_without_touching_it(conn, tmp_path):
    target = tmp_path / "locked.xlsx"
    target.write_bytes(b"original")
    with IngestLock(tmp_path / ".locked.xlsx.lock"):
        result = service.export_books(conn, catalog="petrochem", out_path=target,
                                      emit=lambda _: None)
    assert (result.status, result.failed, result.outputs) == ("partial", 1, [])
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("catalog", [None, "grease"])
def test_busy_output_folder_skips_whole_job_before_reading(conn, tmp_path, monkeypatch, catalog):
    def unexpected_builder(*args, **kwargs):
        pytest.fail("a busy export job must not start reading its snapshot")

    monkeypatch.setattr(export, "build_catalog", unexpected_builder)
    monkeypatch.setattr(export, "build_grease_catalog", unexpected_builder)
    messages = []
    with IngestLock(tmp_path / ".feedstock-export.lock"):
        result = service.export_books(conn, out_dir=tmp_path, catalog=catalog, emit=messages.append)
    assert result.status == "partial"
    assert result.failed == (len(catalogs.BOOKS) + 1 if catalog is None else 1)
    assert result.outputs == []
    assert any("另一個活頁簿匯出" in message for message in messages)


def test_older_multi_book_snapshot_cannot_overwrite_newer_interleaved_export(data_dir, monkeypatch):
    db.init()
    folder = data_dir / "reports"
    nested_results = []
    scopes = catalogs.BOOKS[:2]
    monkeypatch.setattr(catalogs, "BOOKS", scopes)
    with closing(db.connect()) as writer, closing(db.connect(readonly=True)) as older, \
            closing(db.connect(readonly=True)) as newer:
        writer.execute("INSERT INTO schema_meta VALUES('test_price','old')")
        older.execute("BEGIN")
        started = False

        def builder(connection, path, **kwargs):
            nonlocal started
            value = connection.execute("SELECT value FROM schema_meta WHERE key='test_price'").fetchone()[0]
            if connection is older and not started:
                started = True
                writer.execute("UPDATE schema_meta SET value='new' WHERE key='test_price'")
                newer.execute("BEGIN")
                nested_results.append(service.export_books(newer, out_dir=folder, emit=lambda _: None))
                newer.rollback()
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("[Content_Types].xml", "types")
                archive.writestr("xl/workbook.xml", value)

        monkeypatch.setattr(export, "build_catalog", builder)
        monkeypatch.setattr(export, "build_grease_catalog", builder)
        old_result = service.export_books(older, out_dir=folder, emit=lambda _: None)
        older.rollback()
        # The second job must not publish newer books for the older job to overwrite.
        # It reports the entire output as pending, making the required retry explicit.
        assert old_result.status == "success"
        assert len(nested_results) == 1
        assert (nested_results[0].status, nested_results[0].failed, nested_results[0].outputs) == ("partial", 3, [])
        newer.execute("BEGIN")
        retry = service.export_books(newer, out_dir=folder, emit=lambda _: None)
        newer.rollback()
        assert retry.status == "success"
        assert len(retry.outputs) == 3
        for path in retry.outputs:
            if path.name == "原物料價格總表.xlsx":
                continue
            with zipfile.ZipFile(path) as archive:
                assert archive.read("xl/workbook.xml") == b"new"


@pytest.mark.parametrize("daily,expected", [
    (True, {"coal.cn.spot.example", "coal.monthly", "cn.spot.methanol", "intl.fx.usdcny"}),
    (False, {"coal.cn.spot.example", "coal.monthly", "cn.spot.methanol", "intl.fx.usdcny"}),
])
def test_single_book_scope_keeps_shared_fx_and_due_monthly_references(daily, expected):
    specs = [SimpleNamespace(key=key, frequency=frequency, active=active, source="test", adapter_config={}) for key, frequency, active in [
        ("coal.cn.spot.example", "I", True), ("coal.monthly", "M", True),
        ("cn.spot.methanol", "B", True), ("intl.fx.usdcny", "B", True),
        ("grease.unrelated", "B", True), ("coal.inactive", "B", False),
    ]]
    cfg = SimpleNamespace(series=specs)
    assert {spec.key for spec in service.ingest_specs(cfg, "coalchem", daily)} == expected


@pytest.mark.parametrize("failed", [False, True])
def test_refresh_runs_under_writer_lock_then_exports_readonly_snapshot(data_dir, monkeypatch, failed):
    specs = [SimpleNamespace(key="cn.test", active=True, frequency="B", source="test", adapter_config={})]
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=specs))
    captured = {}
    messages = []

    class FakeEngine:
        def ingest(self, selected, *, progress, cancel, trigger, activity, retry_slow):
            assert retry_slow is True
            with pytest.raises(BusyError):
                IngestLock().acquire()
            captured.update(selected=selected, trigger=trigger)
            outcome = SeriesOutcome("cn.test", "failed" if failed else "ok",
                                    error="source unavailable" if failed else None)
            progress(1, 1, outcome)
            return RunOutcome(1, "failed" if failed else "ok", [outcome])

    monkeypatch.setattr(service, "make_engine", lambda conn, cfg: FakeEngine())

    def export_snapshot(conn, **kwargs):
        with IngestLock():
            pass
        assert conn.in_transaction
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE unintended_write(value)")
        captured["out_dir"] = kwargs["out_dir"]
        return service.JobResult("success")

    monkeypatch.setattr(service, "export_books", export_snapshot)
    folder = data_dir / "output"
    result = service.run_job("refresh", out_dir=folder, scheduled=True, emit=messages.append)
    assert result.status == ("partial" if failed else "success")
    assert result.failed == int(failed)
    assert captured == {"selected": specs, "trigger": "scheduler", "out_dir": folder}
    assert any("[1/1] cn.test:" in message for message in messages)


def test_job_progress_waits_for_deferred_retries_and_counts_all_report_attempts(data_dir, monkeypatch):
    specs = [SimpleNamespace(key=key, active=True, frequency="B", source="test", adapter_config={})
             for key in ("cn.slow", "cn.fast", "cn.failed")]
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=specs))
    counts = []

    class FakeEngine:
        def ingest(self, selected, *, progress, **kwargs):
            progress(1, 3, SeriesOutcome("cn.slow", "deferred"))
            assert counts == [(0, 11)]
            progress(2, 3, SeriesOutcome("cn.fast", "ok"))
            progress(3, 3, SeriesOutcome("cn.failed", "deferred"))
            # A log/activity index of 3/3 is not the completion count.
            assert counts[-1] == (1, 11)
            slow = SeriesOutcome("cn.slow", "ok")
            failed = SeriesOutcome("cn.failed", "failed", error="source unavailable")
            progress(3, 3, slow)
            progress(3, 3, slow)  # Duplicate events cannot inflate progress.
            progress(3, 3, failed)
            assert counts[-1] == (3, 11)
            return RunOutcome(1, "partial", [slow, SeriesOutcome("cn.fast", "ok"), failed])

    def export_snapshot(conn, *, on_progress, **kwargs):
        for done in range(9):
            on_progress(done, 8)
        return service.JobResult("partial", failed=1)

    monkeypatch.setattr(service, "make_engine", lambda conn, cfg: FakeEngine())
    monkeypatch.setattr(service, "export_books", export_snapshot)
    result = service.run_job("refresh", daily=False, out_dir=data_dir / "reports", emit=lambda _: None,
                             on_progress=lambda done, total: counts.append((done, total)))
    assert (result.status, result.failed) == ("partial", 2)
    assert counts == [(0, 11), (1, 11), (2, 11), (2, 11), (3, 11),
                      *[(3+done, 11) for done in range(9)]]


def test_cancelled_ingest_keeps_committed_work_without_export(data_dir, monkeypatch):
    cancel = threading.Event()
    spec = SimpleNamespace(key="cn.test", active=True, frequency="B", source="test", adapter_config={})
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=[spec]))

    class FakeEngine:
        def __init__(self, conn):
            self.conn = conn

        def ingest(self, specs, **kwargs):
            self.conn.execute("INSERT INTO schema_meta VALUES('finished_work','retained')")
            cancel.set()
            assert kwargs["cancel"]()
            return RunOutcome(1, "partial", cancelled=True)

    monkeypatch.setattr(service, "make_engine", lambda conn, cfg: FakeEngine(conn))
    monkeypatch.setattr(service, "export_books", lambda *args, **kwargs: pytest.fail("cancel must skip export"))
    result = service.run_job("refresh", cancel=cancel, emit=lambda _: None)
    assert (result.status, result.exit_code) == ("cancelled", 130)
    with closing(db.connect(readonly=True)) as conn:
        assert conn.execute("SELECT value FROM schema_meta WHERE key='finished_work'").fetchone()[0] == "retained"


def test_desktop_pause_reaches_same_ingest_and_cancellation_preserves_completed_data(data_dir, monkeypatch):
    from feedstock.app.controller import AppController

    first = threading.Event()
    reach_checkpoint = threading.Event()
    spec = SimpleNamespace(key="cn.test", active=True, frequency="B", source="test", adapter_config={})
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=[spec]))

    class FakeEngine:
        def __init__(self, conn):
            self.conn = conn

        def ingest(self, specs, *, checkpoint, cancel, **_kwargs):
            self.conn.execute("INSERT INTO schema_meta VALUES('completed_source','retained')")
            first.set()
            assert reach_checkpoint.wait(2)
            assert checkpoint.__self__ is cancel.__self__
            assert not self.conn.in_transaction
            checkpoint()
            assert cancel()
            return RunOutcome(1, "partial", cancelled=True)

    monkeypatch.setattr(service, "make_engine", lambda conn, cfg: FakeEngine(conn))
    monkeypatch.setattr(service, "export_books", lambda *args, **kwargs: pytest.fail("cancel must skip export"))
    controller = AppController(service.run_job)
    assert controller.start("refresh", out_dir=data_dir / "reports")
    try:
        assert first.wait(2)
        assert controller.pause()
        reach_checkpoint.set()
        for _ in range(20):
            event = controller._events.get(timeout=2)
            if event.kind == "paused":
                break
        assert event.kind == "paused" and controller.busy
        assert controller.cancel() and controller.wait(2)
        final = controller.poll()[-1]
        assert final.kind == "finished" and final.value.status == "cancelled"
        with closing(db.connect(readonly=True)) as conn:
            assert conn.execute("SELECT value FROM schema_meta WHERE key='completed_source'").fetchone()[0] == "retained"
    finally:
        reach_checkpoint.set()
        controller.cancel()
        assert controller.wait(2)


def test_busy_job_does_not_initialize_or_export(data_dir, monkeypatch):
    monkeypatch.setattr(seed, "ensure_database", lambda **kwargs: pytest.fail("busy job must not write"))
    with IngestLock():
        result = service.run_job("export", emit=lambda _: None)
    assert (result.status, result.exit_code) == ("skipped", 0)
    assert not db.db_path().exists()


def test_pre_cancelled_initialization_leaves_no_database(data_dir):
    cancel = threading.Event()
    cancel.set()
    result = service.run_job("init", cancel=cancel, emit=lambda _: None)
    assert result.status == "cancelled"
    assert not db.db_path().exists()


def test_all_pending_migrations_roll_back_together(tmp_path, monkeypatch):
    migration_dir = tmp_path / "migrations"
    migration_dir.mkdir()
    (migration_dir / "001_first.sql").write_text("CREATE TABLE schema_meta(key TEXT PRIMARY KEY,value TEXT);", encoding="utf-8")
    (migration_dir / "002_second.sql").write_text("CREATE TABLE prices(value);", encoding="utf-8")
    (migration_dir / "003_failed.sql").write_text("CREATE TABLE partial(value); INVALID SQL;", encoding="utf-8")
    monkeypatch.setattr(db, "migrations_dir", lambda: migration_dir)
    with closing(db.connect(tmp_path / "database.db")) as conn:
        with pytest.raises(sqlite3.OperationalError):
            db.migrate(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
        assert not conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        assert not conn.in_transaction


def test_newer_schema_is_rejected_without_mutation(tmp_path):
    target = tmp_path / "newer.db"
    with closing(db.connect(target)) as conn:
        conn.execute("CREATE TABLE valuable(data)")
        conn.execute("INSERT INTO valuable VALUES('history')")
        conn.execute("PRAGMA user_version=9999")
        with pytest.raises(ConfigError, match="newer"):
            db.migrate(conn)
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 9999
        assert conn.execute("SELECT data FROM valuable").fetchone()[0] == "history"
