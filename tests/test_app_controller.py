"""Exercise real worker threads without constructing a Tk window or touching live data."""

import threading
from types import SimpleNamespace

import pytest

from feedstock.app.controller import AppController, AppEvent, ExcelCloseRequest


@pytest.mark.parametrize("retry", [True, False])
def test_excel_close_prompt_keeps_worker_busy_until_user_response(tmp_path, retry):
    controller = AppController()
    target = tmp_path / "石油化學.xlsx"
    assert controller.submit("export", lambda cancel, _emit: controller.request_excel_close("export", target, cancel))
    try:
        assert controller._events.get(timeout=2).kind == "started"
        event = controller._events.get(timeout=2)
        assert event.kind == "excel-locked" and event.value.path == target
        assert controller.busy and not controller.submit("second", lambda *_args: None)
        event.value.respond(retry)
        assert controller.wait(2)
        assert controller.poll()[-1].value is retry
    finally:
        controller.cancel()
        assert controller.wait(2)


def test_cancel_unblocks_worker_waiting_for_excel_dialog(tmp_path):
    controller = AppController()
    assert controller.submit("export", lambda cancel, _emit:
                             controller.request_excel_close("export", tmp_path / "book.xlsx", cancel))
    assert controller._events.get(timeout=2).kind == "started"
    event = controller._events.get(timeout=2)
    assert event.kind == "excel-locked"
    assert controller.cancel() and controller.wait(2)
    assert event.value.answered.is_set() and event.value.retry is False
    assert controller.poll()[-1].value is False


@pytest.mark.parametrize(("retry", "closing"), [(True, False), (False, False), (False, True)])
def test_excel_dialog_runs_on_ui_thread_and_answers_worker(tmp_path, monkeypatch, retry, closing):
    from feedstock.app import window
    from feedstock.app.job_progress import JobProgress

    app = window.DesktopWindow.__new__(window.DesktopWindow)
    app.root = object()
    app.closing = closing
    app.controller = AppController()
    app.job_progress = JobProgress()
    app.job_progress.start()
    app.status_text = SimpleNamespace(set=lambda _value: None)
    app.stage_text = SimpleNamespace(set=lambda _value: None)
    request = ExcelCloseRequest(tmp_path / "石油化學.xlsx")
    ui_thread = threading.get_ident()
    calls = []

    def dialog(title, text, *, parent):
        assert threading.get_ident() == ui_thread and parent is app.root
        assert str(request.path) in text and not request.answered.is_set()
        assert app.job_progress.since is None
        calls.append((title, text))
        return retry

    monkeypatch.setattr(window.messagebox, "askretrycancel", dialog)
    app._handle(AppEvent("excel-locked", "export", request))
    assert len(calls) == int(not closing)
    assert request.answered.is_set() and request.retry is retry
    assert (app.job_progress.since is not None) is retry
    app._handle(AppEvent("excel-locked", "export", request))
    assert len(calls) == int(not closing)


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


def test_worker_progress_is_queued_between_start_and_completion():
    controller = AppController()

    def worker(_cancel, _emit):
        controller.report_progress("refresh", 4, 20)
        return "done"

    assert controller.submit("refresh", worker) and controller.wait(2)
    events = controller.poll()
    assert [event.kind for event in events] == ["started", "progress", "finished"]
    assert (events[1].name, events[1].value) == ("refresh", (4, 20))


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


def test_pause_resume_keeps_one_worker_and_continues_at_the_next_source():
    first = threading.Event()
    reach_checkpoint = threading.Event()
    calls = []

    def runner(kind, *, cancel, **_kwargs):
        calls.append("first-source")
        first.set()
        assert reach_checkpoint.wait(2)
        cancel.checkpoint()
        if not cancel.is_set():
            calls.append("second-source")
        return kind

    controller = AppController(runner)
    assert controller.start("refresh")
    try:
        assert first.wait(2)
        assert controller.pause() and controller.pause_requested
        events = controller.poll()
        reach_checkpoint.set()
        # Blocking event wait instead of sleeping/polling; the controller emits
        # the acknowledged pause only from the worker's safe checkpoint.
        events.append(controller._events.get(timeout=2))
        assert events[-1].kind == "paused"
        assert calls == ["first-source"] and controller.busy
        assert not controller.start("refresh") and not controller.start("export")
        assert controller.resume() and not controller.pause_requested
        assert controller.wait(2)
        assert calls == ["first-source", "second-source"]
        events.extend(controller.poll())
        assert [e.kind for e in events] == ["started", "pausing", "paused", "resumed", "finished"]
        assert events[-1].value == "refresh"
    finally:
        reach_checkpoint.set()
        controller.cancel()
        assert controller.wait(2)


def test_cancel_wakes_paused_job_and_pause_is_unavailable_for_export():
    from feedstock.job_control import JobControl

    paused = threading.Event()
    control = JobControl(pausable=True, notify=lambda state: paused.set() if state == "paused" else None)
    assert control.pause()
    thread = threading.Thread(target=control.checkpoint)
    thread.start()
    try:
        assert paused.wait(2)
        control.set()
        thread.join(2)
        assert not thread.is_alive() and control.is_set() and not control.pause_requested
        assert not control.resume()
    finally:
        control.set()
        thread.join(2)
    release = threading.Event()
    controller = AppController(lambda _kind, **_kwargs: release.wait(2))
    assert controller.start("export")
    try:
        assert not controller.pause()
    finally:
        release.set()
        assert controller.wait(2)


def test_rebuild_uses_settings_folder_and_retains_other_preferences(data_dir, monkeypatch):
    from feedstock import service, settings
    from feedstock.app import window

    calls = []
    app = window.DesktopWindow.__new__(window.DesktopWindow)
    app.ready = True
    app.preferences = settings.Settings(language="en", schedule_times=("07:00", "15:00"))
    app.controller = AppController()
    app.scope = SimpleNamespace(get=lambda: window._t("全套報表"))
    new_preferences = settings.Settings(output_dir=str(data_dir / "new reports"), language="en",
                                        schedule_times=("07:00", "15:00"))
    monkeypatch.setattr(service, "run_job", lambda kind, **kwargs: calls.append((kind, kwargs)) or service.JobResult("success"))
    monkeypatch.setattr(window, "_details", lambda prefs, **_kwargs: {"preferences": prefs})
    assert app._start_job("export", False, preferences=new_preferences, save_preferences=True)
    assert app.controller.wait(2)
    assert settings.load() == new_preferences
    assert calls[0][0] == "export" and calls[0][1]["out_dir"] == data_dir / "new reports"
    assert not calls[0][1]["cancel"].pausable


@pytest.mark.parametrize(("kind", "daily", "catalog", "pending_name", "expected"), [
    ("refresh", True, None, "石油化學.xlsx", True),
    ("refresh", True, None, "原物料價格總表.xlsx", True),
    ("refresh", True, "battery", "鋰電光伏.xlsx", True),
    ("refresh", True, "battery", "石油化學.xlsx", False),
    ("refresh", True, "battery", "原物料價格總表.xlsx", False),
    ("refresh", True, None, "", False),
    ("refresh", False, None, "石油化學.xlsx", False),
    ("export", False, None, "石油化學.xlsx", False),
])
def test_immediate_update_prerebuilds_only_pending_files_in_selected_scope(
        data_dir, monkeypatch, kind, daily, catalog, pending_name, expected):
    from feedstock import service, settings
    from feedstock.app import window

    app = window.DesktopWindow.__new__(window.DesktopWindow)
    app.ready = True
    app.preferences = settings.Settings(output_dir=str(data_dir / "reports"))
    app.controller = AppController()
    app._catalog = lambda: catalog
    app.pending_exports = {app.preferences.resolved_output_dir() / pending_name} if pending_name else set()
    calls = []
    monkeypatch.setattr(service, "run_job", lambda kind, **kwargs: calls.append(kwargs) or service.JobResult("success"))
    monkeypatch.setattr(window, "_details", lambda *_args, **_kwargs: {})
    assert app._start_job(kind, daily) and app.controller.wait(2)
    assert calls[0].get("rebuild_first", False) is expected
    assert calls[0]["catalog"] == catalog and calls[0]["out_dir"] == app.preferences.resolved_output_dir()


def test_immediate_resume_and_repause_acknowledges_the_second_pause():
    import queue

    from feedstock.job_control import JobControl

    events = queue.Queue()
    control = JobControl(pausable=True, notify=events.put)
    assert control.pause()
    thread = threading.Thread(target=control.checkpoint)
    thread.start()
    try:
        assert [events.get(timeout=2), events.get(timeout=2)] == ["pausing", "paused"]
        # Two fast UI clicks can precede the worker regaining its condition lock.
        with control._pause_condition:
            assert control.resume() and control.pause()
        assert [events.get(timeout=2) for _ in range(3)] == ["resumed", "pausing", "paused"]
        assert control.paused and control.pause_requested
    finally:
        control.set()
        thread.join(2)
        assert not thread.is_alive()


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
