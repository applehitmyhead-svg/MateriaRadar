"""Saved comparison deletion and one-click updates with isolated Tk and HTTP."""
from __future__ import annotations

import gc
import json
import threading
import time
import tkinter as tk
import urllib.error
from types import SimpleNamespace

import pytest

from feedstock import market_settings, settings, update_credentials, updates
from feedstock.app import theme
from feedstock.app.controller import AppController, AppEvent
from feedstock.app.dashboard import Dashboard
from feedstock.app.preset_picker import PresetPicker
from feedstock.app.schedule_editor import ScheduleEditor
from feedstock.app.update_panel import UpdatePanel
from test_updates import EXE, Opener, release_payload


@pytest.fixture(scope="module")
def root():
    # One Tcl interpreter for this UI suite; only the UI thread owns its lifetime.
    gc.collect()
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display not available: {exc}")
    window.geometry("700x480+0+0")
    window.callback_errors = []
    window.report_callback_exception = lambda kind, exc, trace: window.callback_errors.append(str(exc))
    theme.initialize_fonts(window, "medium")
    yield window
    window.destroy()
    gc.collect()


@pytest.fixture(autouse=True)
def clean_widgets(root):
    gc.collect()
    gc_enabled = gc.isenabled()
    gc.disable()
    root.callback_errors.clear()
    yield
    for timer in root.tk.call("after", "info"):
        root.tk.call("after", "cancel", timer)
    for widget in root.winfo_children():
        widget.destroy()
    root.grab_release()
    if gc_enabled:
        gc.enable()
    gc.collect()
    assert not root.callback_errors


def test_saved_comparison_delete_persists_only_requested_name(root, tmp_path, monkeypatch):
    target = tmp_path / "market-settings.json"
    presets = (market_settings.Preset("甲醇", ("a",)),
               market_settings.Preset("跨市場比較", ("b", "c")))
    original = market_settings.Preferences(("favorite",), presets, {"example": False})
    market_settings.save(original, target)
    original = market_settings.load(target)
    state = SimpleNamespace(prefs=original, preset=tk.StringVar(root, "甲醇"),
                            selected=["b", "c"], mode="absolute", chart=object(),
                            owner=SimpleNamespace(app_name="test"))
    def save(preferences):
        market_settings.save(preferences, target)
        state.prefs = preferences
    state._save_preferences = save
    state.preset_combo = PresetPicker(
        root, variable=state.preset, values=[p.name for p in presets],
        command=lambda: None, remove=lambda name: Dashboard._delete_preset(state, name),
        tx=lambda zh, en: en)
    state.preset_combo.pack()
    root.update()
    active_chart = state.chart
    popup = state.preset_combo.toggle()
    root.update()
    label, button = state.preset_combo.rows["甲醇"]
    assert button.kind == "remove" and button.cget("text") == "×"
    assert button.winfo_rootx() > label.winfo_rootx()
    button.invoke()
    root.update()
    persisted = market_settings.load(target)
    assert [p.name for p in persisted.comparisons] == ["跨市場比較"]
    assert persisted.favorites == original.favorites and persisted.sources == original.sources
    assert state.selected == ["b", "c"] and state.chart is active_chart and state.mode == "absolute"
    assert state.preset.get() == "" and popup.winfo_exists()
    state.preset_combo.rows["跨市場比較"][0].invoke()
    assert state.preset.get() == "跨市場比較" and not popup.winfo_exists()


def test_failed_comparison_save_keeps_name_and_active_chart(root, monkeypatch):
    original = market_settings.Preferences(comparisons=(market_settings.Preset("keep", ("a",)),))
    errors = []
    def fail(_prefs):
        raise OSError("write denied")
    state = SimpleNamespace(prefs=original, preset=tk.StringVar(root, "keep"),
                            _save_preferences=fail, owner=SimpleNamespace(app_name="test"))
    monkeypatch.setattr("feedstock.app.dashboard.messagebox.showerror", lambda *a, **k: errors.append(a))
    Dashboard._delete_preset(state, "keep")
    assert state.prefs == original and state.preset.get() == "keep" and len(errors) == 1


def test_preset_popup_toggle_outside_click_and_empty_state(root):
    chosen = []
    value = tk.StringVar(root)
    picker = PresetPicker(root, variable=value, values=["A", "B"],
                          command=lambda: chosen.append(value.get()), remove=lambda _: None,
                          tx=lambda zh, en: en)
    picker.pack()
    root.update()
    popup = picker.toggle()
    root.update()
    assert picker.toggle() is None and not popup.winfo_exists()
    popup = picker.toggle()
    root.update()
    root.event_generate("<ButtonPress-1>", x=680, y=460)
    root.update()
    assert not popup.winfo_exists() and not chosen
    picker.set_values([])
    popup = picker.toggle()
    root.update()
    assert not picker.rows and popup.winfo_exists()
    picker.close()


def test_schedule_hint_moves_after_last_remove_button(root):
    editor = ScheduleEditor(root, settings.Settings(), hint="Time rows must be an hour apart.")
    editor.pack(fill="x")
    root.update()
    for length in (3, 4, 5, 4, 3, 2, 1):
        while len(editor.rows) < length:
            editor.add()
        while len(editor.rows) > length:
            editor.remove(editor.rows[-1])
        root.update()
        last = editor.rows[-1]
        assert [r for r in editor.rows if r.hint.winfo_ismapped()] == [last]
        assert last.hint.winfo_rootx() >= last.remove_button.winfo_rootx()+last.remove_button.winfo_width()
        assert last.hint.winfo_rootx()+last.hint.winfo_width() <= last.toggle.winfo_rootx()
    assert str(last.remove_button.cget("state")) == "disabled"
    editor.remove(last)
    assert len(editor.rows) == 1


@pytest.fixture
def updater(root, data_dir, monkeypatch):
    installs = []
    owner = SimpleNamespace(root=root, dashboard=SimpleNamespace(tx=lambda zh, en: zh),
                            controller=AppController(), closing=False, ready=True)
    owner._set_busy = lambda *args: None
    def install(file):
        installs.append(file)
        assert owner.controller.submit("app-update-install", lambda cancel, emit: True, cancellable=False)
    owner._install_update = install
    panel = UpdatePanel(root, owner)
    panel.pack(fill="x")
    monkeypatch.setattr(update_credentials, "load_token", lambda: "")
    monkeypatch.setattr(updates.paths, "is_frozen", lambda: False)
    # Pin the installed side independently of the project release version.
    monkeypatch.setattr(updates, "__version__", "0.3.20")
    monkeypatch.setattr("feedstock.app.update_panel.__version__", "0.3.20")
    root.update()
    yield panel, installs
    if owner.controller.busy:
        owner.controller.cancel()
        owner.controller.wait(2)
    for event in owner.controller.poll():
        panel.handle(event)


def pump(panel, condition, timeout=8):
    deadline = time.monotonic()+timeout
    while time.monotonic() < deadline:
        for event in panel.owner.controller.poll():
            panel.handle(event)
        panel.owner.root.update()
        if condition():
            return
        time.sleep(0.005)
    raise AssertionError(f"Update UI did not reach the expected state: {panel.status.get()}; active={panel.active}")


def test_one_click_checks_downloads_verifies_and_starts_installer(updater, monkeypatch):
    panel, installs = updater
    assert len([w for w in panel.winfo_children() if isinstance(w, tk.ttk.Button)]) == 1
    raw, extra = release_payload()
    opener = Opener([json.dumps(raw).encode(), *extra, EXE])
    service = updates.GitHubUpdates(opener=opener)
    monkeypatch.setattr(updates, "GitHubUpdates", lambda token="": service)
    panel.check_button.invoke()
    pump(panel, lambda: bool(installs) and not panel.active and not panel.owner.controller.busy)
    assert len(installs) == 1 and installs[0].path.read_bytes() == EXE
    assert panel.percent.get() == 100 and panel.progress.winfo_ismapped()
    assert "安裝程式" in panel.status.get() and len(opener.requests) == 2


@pytest.mark.parametrize("state", ["current", "local_newer", "unverified_build", "platform_unavailable"])
def test_no_install_for_current_older_or_unverified_release(updater, monkeypatch, state):
    panel, installs = updater
    service = SimpleNamespace(check=lambda **kw: updates.CheckResult("0.3.20", "0.3.20", state))
    monkeypatch.setattr(updates, "GitHubUpdates", lambda token="": service)
    panel.check_button.invoke()
    pump(panel, lambda: not panel.active and not panel.owner.controller.busy)
    assert not installs and not panel.progress.winfo_ismapped()
    if state == "current":
        assert panel.status.get() == "已是最新版本。"
    if state == "unverified_build":
        assert "無法確認" in panel.status.get()
    panel.close()
    assert not panel._popup_exists()


def test_bad_checksum_never_installs_and_offers_retry(updater, monkeypatch):
    panel, installs = updater
    raw, extra = release_payload()
    service = updates.GitHubUpdates(opener=Opener([json.dumps(raw).encode(), *extra, b"MZwrong"]))
    monkeypatch.setattr(updates, "GitHubUpdates", lambda token="": service)
    panel.check_button.invoke()
    pump(panel, lambda: "校驗不符" in panel.status.get())
    assert not installs and panel.retry_button.winfo_ismapped()


def test_closing_during_check_prevents_automatic_download(updater, monkeypatch):
    panel, installs = updater
    gate = threading.Event()
    release = updates.Release("0.3.21", updates.ReleaseAsset(
        "test", 100, "a"*64, "2026-10-13T00:00:00Z", updates.RELEASE_ROOT+"/v0.3.21/test"))
    def check(**kw):
        gate.wait(1)
        return updates.CheckResult("0.3.20", "0.3.21", "new_version", release)
    monkeypatch.setattr(updates, "GitHubUpdates", lambda token="": SimpleNamespace(check=check))
    panel.check_button.invoke()
    pump(panel, lambda: panel.active)
    panel.close()
    gate.set()
    pump(panel, lambda: not panel.active and not panel.owner.controller.busy)
    assert not installs and panel.release is None


def test_unavailable_public_channel_offers_retry_without_a_token_input(updater, monkeypatch):
    panel, installs = updater
    error = urllib.error.HTTPError(updates.CHANNEL_URL, 404, "not found", {}, None)
    service = updates.GitHubUpdates(opener=Opener([error]))
    monkeypatch.setattr(updates, "GitHubUpdates", lambda: service)
    panel.check_button.invoke()
    pump(panel, lambda: "公開更新通道" in panel.status.get())
    assert not installs and panel.retry_button.winfo_ismapped()
    assert not hasattr(panel, "access_entry") and not hasattr(panel, "access_button")


def test_install_error_keeps_popup_open_for_retry(updater, monkeypatch):
    panel, _installs = updater
    raw, extra = release_payload()
    service = updates.GitHubUpdates(opener=Opener([json.dumps(raw).encode(), *extra, EXE]))
    monkeypatch.setattr(updates, "GitHubUpdates", lambda token="": service)
    def fail(file):
        raise updates.UpdateError("job_running")
    panel.owner._install_update = fail
    panel.check_button.invoke()
    pump(panel, lambda: "背景更新" in panel.status.get())
    assert panel._popup_exists() and panel.retry_button.winfo_ismapped() and not panel.active


def test_installer_started_requests_clean_shutdown_before_dismissing_settings(updater, monkeypatch):
    panel, _installs = updater
    panel._open_dialog()
    monkeypatch.setattr(updates.paths, "is_frozen", lambda: True)
    panel.handle(AppEvent("finished", "app-update-install", True))
    assert panel.owner.closing
    # The window's poll closes after event handling, avoiding Tk calls during destruction.
    assert panel.owner.root.winfo_exists() and panel._popup_exists()
