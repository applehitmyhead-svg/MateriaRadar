"""Exercise real worker threads without constructing a Tk window or touching live data."""

import threading
from types import SimpleNamespace

import pytest

from feedstock.app.controller import AppController


def test_cancel_keeps_exclusivity_until_worker_stops():
    entered = threading.Event()
    release = threading.Event()
    observed_cancel = threading.Event()

    def runner(kind, *, cancel, emit, **kwargs):
        assert kind == "refresh"
        assert kwargs["catalog"] == "battery"
        emit("[1/2] 更新測試來源")
        entered.set()
        assert cancel.wait(2)
        observed_cancel.set()
        assert release.wait(2)
        return SimpleNamespace(status="cancelled", outputs=[], failed=0)

    controller = AppController(runner)
    assert controller.start("refresh", catalog="battery")
    try:
        assert entered.wait(2)
        assert not controller.start("export")
        assert controller.cancel()
        assert observed_cancel.wait(2)
        assert controller.busy
        assert not controller.start("export")
    finally:
        release.set()
        assert controller.wait(2)
    events = controller.poll()
    assert [event.kind for event in events] == ["started", "log", "finished"]
    assert events[-1].value.status == "cancelled"
    assert not controller.cancel()


def test_worker_exception_reports_error_and_allows_next_job():
    def fail(_cancel, emit):
        emit("來源連線失敗")
        raise RuntimeError("測試錯誤")

    controller = AppController()
    assert controller.submit("broken", fail)
    assert controller.wait(2)
    assert controller.submit("next", lambda _cancel, _emit: 42)
    assert controller.wait(2)
    events = controller.poll()
    assert [event.kind for event in events] == ["started", "log", "error", "started", "finished"]
    assert events[2].value["message"] == "測試錯誤"
    assert "RuntimeError" in events[2].value["traceback"]
    assert events[-1].value == 42


def test_non_cancellable_settings_task_is_not_interrupted():
    release = threading.Event()
    controller = AppController()
    assert controller.submit("settings", lambda _cancel, _emit: release.wait(2), cancellable=False)
    try:
        assert not controller.cancel()
        assert not controller.submit("duplicate", lambda _cancel, _emit: None)
    finally:
        release.set()
        assert controller.wait(2)


def test_headless_redirects_missing_console_streams(tmp_path, monkeypatch):
    import sys

    from feedstock import cli, paths
    from feedstock.app import main

    calls = []

    def command(argv):
        calls.append(argv)
        print("中文背景日誌")
        print("錯誤訊息", file=sys.stderr)
        return 3

    monkeypatch.setattr(paths, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(cli, "main", command)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert main(["--headless", "desktop-refresh", "--scheduled"]) == 3
    assert calls == [["desktop-refresh", "--scheduled"]]
    log = (tmp_path / "logs" / "headless.log").read_text(encoding="utf-8")
    assert "中文背景日誌" in log
    assert "錯誤訊息" in log
    assert "exit 3" in log
    assert sys.stdout is None and sys.stderr is None


def test_headless_data_override_is_applied_before_logs(tmp_path, monkeypatch):
    from feedstock import cli, paths
    from feedstock.app import main

    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path / "original"))
    selected = tmp_path / "中文 資料"
    calls = []

    def command(argv):
        assert paths.data_dir() == selected
        calls.append(argv)
        return 0

    monkeypatch.setattr(cli, "main", command)
    argv = ["--data-dir", str(selected), "desktop-refresh", "--scheduled"]
    assert main(["--headless", *argv]) == 0
    assert calls == [argv]
    assert (selected / "logs" / "headless.log").is_file()
    assert not (tmp_path / "original").exists()


@pytest.mark.parametrize("code,expected", [(None, 0), (2, 2), ("error", 1)])
def test_headless_system_exit_records_completion(data_dir, monkeypatch, code, expected):
    from feedstock import cli
    from feedstock.app import main

    def command(_argv):
        raise SystemExit(code)

    monkeypatch.setattr(cli, "main", command)
    assert main(["--headless", "--help"]) == expected
    assert f"exit {expected}" in (data_dir / "logs/headless.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("existing", [False, True])
def test_startup_builds_chinese_filenames_only_when_no_outputs(tmp_path, monkeypatch, existing):
    from feedstock import catalogs, service, settings
    from feedstock.app.window import DesktopWindow
    from feedstock.scheduler import desktop

    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path / "data"))
    output = tmp_path / "表格"
    output.mkdir()
    settings.save(settings.Settings(output_dir=str(output)))
    if existing:
        (output / "石油化學.xlsx").write_bytes(b"existing-workbook")
    calls = []
    main_thread = threading.get_ident()

    def run_job(kind, **_kwargs):
        assert threading.get_ident() != main_thread
        calls.append(kind)
        targets = []
        if kind == "export":
            for book in catalogs.BOOKS:
                target = output / f"{book.label}.xlsx"
                target.write_bytes(b"fixture-workbook")
                targets.append(target)
        return service.JobResult("success", outputs=targets)

    monkeypatch.setattr(service, "run_job", run_job)
    monkeypatch.setattr(service, "snapshot", lambda: {"database_exists": True})
    monkeypatch.setattr(desktop, "status", lambda: desktop.ScheduleStatus(False, "fixture", False))
    # Invoke the real startup worker without requiring a display server in unit tests.
    window = DesktopWindow.__new__(DesktopWindow)
    window.controller = AppController()
    window._startup()
    assert window.controller.wait(2)
    events = window.controller.poll()
    assert events[-1].kind == "finished", events[-1].value
    assert calls == (["init"] if existing else ["init", "export"])
    details = events[-1].value
    assert len(details["files"]) == 7
    assert details["files"][0][1] == output / "石油化學.xlsx"
    assert details["files"][0][2] is not None
    if existing:
        assert (output / "石油化學.xlsx").read_bytes() == b"existing-workbook"


@pytest.mark.parametrize(("saved_daily", "override", "expected"), [
    (False, [], False), (True, [], True), (False, ["--daily"], True), (True, ["--full"], False),
])
def test_scheduled_cli_uses_saved_scope_unless_explicitly_overridden(
    tmp_path, monkeypatch, saved_daily, override, expected,
):
    from feedstock import cli, service, settings

    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path))
    settings.save(settings.Settings(daily=saved_daily))
    calls = []

    def run_job(kind, **kwargs):
        calls.append((kind, kwargs))
        return service.JobResult("success")

    monkeypatch.setattr(service, "run_job", run_job)
    assert cli.main(["desktop-refresh", "--scheduled", *override]) == 0
    assert calls[0][0] == "refresh"
    assert calls[0][1]["daily"] is expected
    assert calls[0][1]["scheduled"] is True
