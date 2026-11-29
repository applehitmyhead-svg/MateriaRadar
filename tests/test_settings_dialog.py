"""Settings close/reset acceptance using isolated files and a real Tk event loop."""
from __future__ import annotations

import gc
import threading
import time
import tkinter as tk
from dataclasses import replace

import pytest

from feedstock import settings
from feedstock.app import window
from feedstock.scheduler import desktop


@pytest.fixture(scope="module")
def ui():
    gc.collect()
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display not available: {exc}")
    errors = []
    root.report_callback_exception = lambda kind, exc, trace: errors.append(str(exc))
    owner = window.DesktopWindow(root, smoke=True)
    yield owner, root, errors
    assert owner.controller.wait(3)
    root.destroy()
    gc.collect()
    assert not errors, errors

@pytest.fixture
def app(ui, tmp_path, monkeypatch):
    owner, root, errors = ui
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FEEDSTOCK_LANGUAGE", "en")
    from feedstock.app.i18n import set_language
    set_language("en")
    owner.preferences = settings.Settings()
    owner.output_dir = None
    owner._apply_theme("light")
    owner._apply_font_size("medium")
    target = tmp_path / "settings.json"
    settings.save(owner.preferences, target)
    monkeypatch.setattr(settings, "settings_path", lambda: target)
    monkeypatch.setattr(window, "_details", lambda prefs: {"preferences": prefs})
    def apply_details(result):
        owner.preferences = result["preferences"]
        owner.output_dir = owner.preferences.resolved_output_dir()
        owner._apply_theme(owner.preferences.theme)
        owner._apply_font_size(owner.preferences.font_size)
    monkeypatch.setattr(owner, "_apply_details", apply_details)
    owner.settings_errors = []
    monkeypatch.setattr(window.messagebox, "showerror", lambda *a, **k: owner.settings_errors.append(a))
    def no_scheduler():
        raise AssertionError("Ordinary preferences must not query the OS scheduler")
    monkeypatch.setattr(desktop, "status", no_scheduler)
    yield owner, root, target
    assert owner.controller.wait(3), "A settings worker was left running"
    dialog = getattr(owner, "settings_dialog", None)
    if dialog is not None and dialog.winfo_exists():
        dialog.appearance_accepted = True
        dialog.destroy()
    root.grab_release()
    root.update_idletasks()
    assert not errors, errors

def pump(owner, root, condition=lambda: True):
    # The real Tk mainloop also services cross-thread cleanup of old Tk variables.
    # Repeated update() calls leave Tcl's dispatching flag off on newer runtimes.
    limit = time.monotonic() + 4
    settled, failures = [], []

    def tick():
        try:
            owner._poll()
            if (not owner.controller.busy
                    and not getattr(getattr(owner, "settings_dialog", None), "saving", False)
                    and condition()):
                settled.append(True)
            if settled or time.monotonic() >= limit:
                root.quit()
            else:
                root.after(10, tick)
        except BaseException as exc:
            failures.append(exc)
            root.quit()

    root.after(0, tick)
    root.mainloop()
    if failures:
        raise failures[0]
    assert settled, "Settings operation did not settle"

def close(owner, root):
    owner.settings_close()
    pump(owner, root, lambda: not owner.settings_dialog.winfo_exists())

def test_unchanged_close_preserves_auto_language_default_path_without_write(app):
    owner, root, target = app
    before = target.read_bytes(), target.stat().st_mtime_ns
    owner._settings()
    close(owner, root)
    assert (target.read_bytes(), target.stat().st_mtime_ns) == before
    assert owner.preferences.language == "auto" and owner.preferences.output_dir == ""

def test_close_saves_all_changed_controls_and_reopens_with_them(app, monkeypatch, tmp_path):
    owner, root, target = app
    calls = []
    monkeypatch.setattr(desktop, "status", lambda: desktop.ScheduleStatus(True, "fixture", True, True))
    monkeypatch.setattr(desktop, "_windows_query", lambda: "<fixture/>")
    monkeypatch.setattr(desktop, "install", lambda times: calls.append(tuple(times)))
    owner._settings()
    owner.settings_folder.set(str(tmp_path / "reports"))
    owner.settings_daily.set(False)
    owner.settings_language.set("繁體中文")
    owner.settings_theme_mode.set("dark")
    owner._apply_theme("dark")
    owner.settings_font_size.set("large")
    owner._apply_font_size("large")
    owner.settings_schedule_editor.rows[0].time.set("08:00")
    owner.settings_schedule_editor.rows[-1].enabled.set(False)
    close(owner, root)
    saved = settings.load(target)
    assert saved == replace(settings.Settings(), output_dir=str(tmp_path / "reports"),
                            daily=False, language="zh-TW", theme="dark", font_size="large",
                            schedule_times=("08:00", "11:00", "15:00"),
                            schedule_enabled=(True, True, False))
    assert calls == [("08:00", "11:00")]
    owner._settings()
    assert owner.settings_theme_mode.get() == "dark"
    assert owner.settings_font_size.get() == "large"
    assert owner.settings_schedule_editor.values() == (saved.schedule_times, saved.schedule_enabled)
    close(owner, root)
    assert calls == [("08:00", "11:00")]

def test_invalid_time_keeps_dialog_and_changes_available(app):
    owner, root, target = app
    original = target.read_bytes()
    owner._settings()
    owner.settings_schedule_editor.rows[1].time.set("07:30")
    owner.settings_theme_mode.set("dark")
    owner.settings_close()
    root.update()
    assert owner.settings_dialog.winfo_exists() and owner.settings_errors
    assert owner.settings_theme_mode.get() == "dark"
    assert target.read_bytes() == original

def test_save_failure_keeps_draft_and_retry_succeeds(app, monkeypatch):
    owner, root, target = app
    owner._settings()
    owner.settings_theme_mode.set("dark")
    original = target.read_bytes()
    def fail(prefs):
        raise settings.SettingsError("simulated write failure")
    monkeypatch.setattr(desktop, "save_preferences", fail)
    owner.settings_close()
    pump(owner, root)
    assert owner.settings_dialog.winfo_exists()
    assert owner.settings_errors and target.read_bytes() == original
    assert str(owner.settings_reset_button.cget("state")) == "normal"
    monkeypatch.setattr(desktop, "save_preferences", lambda prefs: settings.save(prefs, target))
    close(owner, root)
    assert settings.load(target).theme == "dark"

def test_reset_cancel_keeps_saved_and_draft_settings(app, monkeypatch):
    owner, root, target = app
    owner._settings()
    owner.settings_theme_mode.set("dark")
    before = target.read_bytes()
    monkeypatch.setattr(window.messagebox, "askokcancel", lambda *a, **k: False)
    owner.settings_reset_button.invoke()
    root.update()
    assert owner.settings_theme_mode.get() == "dark"
    assert target.read_bytes() == before and owner.settings_dialog.winfo_exists()

def test_reset_confirm_saves_factory_defaults_and_retains_other_user_data(app, monkeypatch, tmp_path):
    owner, root, target = app
    original = replace(settings.Settings(), theme="dark", font_size="large",
                       daily=False, language="en", output_dir=str(tmp_path / "reports"))
    settings.save(original, target)
    owner.preferences = original
    other = {}
    for name in ["market-settings.json", "source-keys.json", "feedstock.db"]:
        p = tmp_path / name
        p.write_bytes(b"existing user data")
        other[p] = p.read_bytes()
    owner._settings()
    confirmations = []
    def confirm(*a, **k):
        confirmations.append(a)
        return True
    monkeypatch.setattr(window.messagebox, "askokcancel", confirm)
    owner.settings_reset_button.invoke()
    pump(owner, root)
    assert len(confirmations) == 1
    assert settings.load(target) == settings.Settings()
    assert owner.settings_dialog.winfo_exists()
    assert owner.settings_theme_mode.get() == "light"
    assert owner.settings_font_size.get() == "medium"
    assert owner.settings_daily.get()
    assert owner.settings_schedule_editor.values() == (
        ("07:00", "11:00", "15:00"), (True, True, True))
    assert {p: p.read_bytes() for p in other} == other
    close(owner, root)

def test_close_during_update_waits_then_saves_the_draft(app):
    owner, root, target = app
    owner._settings()
    owner.settings_theme_mode.set("dark")
    release = threading.Event()
    assert owner.controller.submit("app-update-check", lambda c,e: release.wait(3))
    owner.settings_close()
    assert owner.settings_dialog.winfo_exists() and settings.load(target).theme == "light"
    release.set()
    pump(owner, root, lambda: not owner.settings_dialog.winfo_exists())
    assert settings.load(target).theme == "dark"

def test_short_schedule_hint_reset_label_and_removed_preview_text(app):
    owner, root, _ = app
    owner._settings()
    assert owner.settings_reset_button.cget("text") == "Reset settings"
    assert owner.settings_schedule_editor.hint_text == "Keep one to five times."
    labels = []
    def visit(widget):
        for child in widget.winfo_children():
            if child.winfo_class() == "TLabel":
                labels.append(child.cget("text"))
            visit(child)
    visit(owner.settings_dialog)
    assert not any("Preview instantly" in text for text in labels)
    close(owner, root)


def test_reset_does_not_replace_another_installations_schedule(app, monkeypatch):
    owner, root, target = app
    original = replace(settings.Settings(), schedule_times=("08:00", "12:00", "16:00"), theme="dark")
    settings.save(original, target)
    owner.preferences = original
    monkeypatch.setattr(desktop, "status", lambda: desktop.ScheduleStatus(True, "foreign", False, True))
    monkeypatch.setattr(window.messagebox, "askokcancel", lambda *a, **k: True)
    owner._settings()
    owner.settings_reset_button.invoke()
    pump(owner, root)
    assert owner.settings_errors and owner.settings_dialog.winfo_exists()
    assert settings.load(target) == original
    assert owner.settings_theme_mode.get() == "dark"


def test_main_window_close_waits_for_settings_save_without_callback_error(app, monkeypatch):
    owner, root, target = app
    closed = []
    monkeypatch.setattr(root, "destroy", lambda: closed.append(True))
    owner._settings()
    owner.settings_font_size.set("large")
    owner._close()
    pump(owner, root, lambda: bool(closed))
    assert settings.load(target).font_size == "large"
    assert not owner.settings_dialog.winfo_exists()


@pytest.mark.parametrize("name,code", [("日本語", "ja"), ("한국어", "ko")])
def test_close_saves_new_languages_without_changing_schedule(app, name, code):
    owner, root, target = app
    owner._settings()
    owner.settings_language.set(name)
    close(owner, root)
    assert settings.load(target).language == code
    assert settings.load(target).schedule_times == ("07:00", "11:00", "15:00")
