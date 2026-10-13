"""Exercise OS scheduler contracts through fake subprocesses, never real tasks."""

from __future__ import annotations

import plistlib
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import replace
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import pytest

from feedstock import paths, settings
from feedstock.errors import ConfigError
from feedstock.scheduler import desktop

NS = {"t": desktop.NS}


def _result(code=0, stdout=b"", stderr=b""):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


@pytest.fixture
def windows(data_dir, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    # Fake schtasks errors are UTF-8; avoid calling a Windows API on the test host.
    monkeypatch.setattr(desktop.schedule_win, "_schtasks_encoding", lambda: "utf-8")
    argv = [str(data_dir / "應用 程式 & 新版" / "Feedstock.exe"), "--headless", "desktop-refresh", "--scheduled"]
    monkeypatch.setattr(desktop, "command", lambda: argv)
    state = SimpleNamespace(xml=None, calls=[], argv=argv)

    def run(args):
        state.calls.append(args)
        assert args[0] == "schtasks"
        if args[1] == "/Query":
            return _result(0, state.xml.encode("utf-16")) if state.xml else _result(1)
        if args[1] == "/Create":
            state.xml = Path(args[args.index("/XML") + 1]).read_text(encoding="utf-16")
            return _result()
        if args[1] == "/Delete":
            state.xml = None
            return _result()
        pytest.fail(f"unexpected scheduler command: {args}")

    monkeypatch.setattr(desktop, "_run", run)
    return state


@pytest.fixture
def mac(data_dir, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    argv = ["/Applications/Feedstock 測試.app/Contents/MacOS/feedstock-cli", "desktop-refresh", "--scheduled"]
    target = data_dir / "LaunchAgents" / "test.plist"
    monkeypatch.setattr(desktop, "command", lambda: argv)
    monkeypatch.setattr(desktop, "_plist_path", lambda: target)
    monkeypatch.setattr(desktop, "_domain", lambda: "gui/501")
    state = SimpleNamespace(target=target, loaded=None, fail_enable=False, calls=[], argv=argv)

    def run(args):
        state.calls.append(args)
        assert args[0] == "launchctl"
        assert "-k" not in args, "never terminate an update through kickstart -k"
        action = args[1]
        if action == "print":
            return _result(0 if state.loaded is not None else 1)
        if action == "bootout":
            state.loaded = None
            return _result()
        if action == "bootstrap":
            if state.loaded is not None:
                return _result(1, stderr=b"service already loaded")
            state.loaded = plistlib.loads(Path(args[3]).read_bytes())
            return _result()
        if action == "enable":
            return _result(1, stderr=b"enable failed") if state.fail_enable else _result()
        pytest.fail(f"unexpected scheduler command: {args}")

    monkeypatch.setattr(desktop, "_run", run)
    return state


def _foreign_xml(xml):
    root = ET.fromstring(xml)
    root.find("t:Actions/t:Exec/t:Command", NS).text = "other-install.exe"
    return ET.tostring(root, encoding="unicode")


def test_windows_preview_preserves_executable_and_quoted_arguments(windows, monkeypatch):
    windows.argv.extend(["--out-dir", 'C:\\中文 空白 & 資料\\quote"tail'])
    root = ET.fromstring(desktop.preview(["07:05", "15:40"]))
    assert root.findtext("t:Actions/t:Exec/t:Command", namespaces=NS) == windows.argv[0]
    assert root.findtext("t:Actions/t:Exec/t:Arguments", namespaces=NS) == subprocess.list2cmdline(windows.argv[1:])
    assert root.findtext("t:Actions/t:Exec/t:WorkingDirectory", namespaces=NS) == str(Path(windows.argv[0]).parent)
    assert root.findtext("t:Settings/t:MultipleInstancesPolicy", namespaces=NS) == "IgnoreNew"
    assert [node.text[-8:] for node in root.findall("t:Triggers/t:CalendarTrigger/t:StartBoundary", NS)] == ["07:05:00", "15:40:00"]
    assert windows.calls == [], "preview must not contact the OS"


def test_windows_install_status_remove_only_own_task(windows):
    assert not desktop.status().exists
    desktop.install(["07:00"])
    current = desktop.status()
    assert (current.exists, current.enabled, current.owned) == (True, True, True)
    desktop.remove(owned_only=True)
    assert windows.xml is None
    assert any(args[1] == "/Delete" for args in windows.calls)


@pytest.mark.parametrize("enabled", [True, False])
def test_windows_foreign_task_requires_explicit_takeover(windows, enabled):
    windows.xml = _foreign_xml(desktop.preview(["07:00"]))
    if not enabled:
        root = ET.fromstring(windows.xml)
        root.find("t:Settings/t:Enabled", NS).text = "false"
        windows.xml = ET.tostring(root, encoding="unicode")
    original = windows.xml
    current = desktop.status()
    assert current.exists and not current.owned
    with pytest.raises(ConfigError, match="切換"):
        desktop.install(["07:00"])
    desktop.remove(owned_only=True)
    assert windows.xml == original
    assert all(args[1] == "/Query" for args in windows.calls)


def test_windows_explicit_takeover_keeps_previous_xml_backup(windows, data_dir):
    windows.xml = _foreign_xml(desktop.preview(["11:00"]))
    original = windows.xml
    desktop.install(["07:00"], replace_existing=True)
    backups = list((data_dir / "scheduler").glob("previous-task-*.xml"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-16") == original
    assert desktop.status().owned


def test_windows_malformed_task_remains_existing_and_protected(windows):
    windows.xml = "<broken XML"
    status = desktop.status()
    assert status.exists and not status.owned
    with pytest.raises(ConfigError):
        desktop.install(["07:00"])
    desktop.remove(owned_only=True)
    assert windows.xml == "<broken XML"


def test_mac_plist_keeps_argument_boundaries_and_user_environment(mac, data_dir):
    rendered = plistlib.loads(desktop.preview(["07:05", "15:40"]).encode("utf-8"))
    assert rendered["ProgramArguments"] == mac.argv
    assert rendered["StartCalendarInterval"] == [{"Hour": 7, "Minute": 5}, {"Hour": 15, "Minute": 40}]
    assert rendered["EnvironmentVariables"]["FEEDSTOCK_DATA_DIR"] == str(data_dir)
    assert rendered["StandardOutPath"] == str(data_dir / "logs" / "launchd.log")
    assert rendered["RunAtLoad"] is False
    assert mac.calls == []


def test_mac_install_and_owned_remove(mac):
    desktop.install(["07:00"])
    current = desktop.status()
    assert (current.exists, current.enabled, current.owned) == (True, True, True)
    assert mac.loaded["ProgramArguments"] == mac.argv
    desktop.remove(owned_only=True)
    assert not mac.target.exists()
    assert mac.loaded is None


@pytest.mark.parametrize("loaded", [False, True])
def test_mac_foreign_task_is_never_removed_without_ownership(mac, loaded):
    stored = {"Label": desktop.LABEL, "ProgramArguments": ["/other/feedstock-cli"]}
    mac.target.parent.mkdir()
    mac.target.write_bytes(plistlib.dumps(stored))
    mac.loaded = stored if loaded else None
    original = mac.target.read_bytes()
    with pytest.raises(ConfigError, match="切換"):
        desktop.install(["07:00"])
    desktop.remove(owned_only=True)
    assert mac.target.read_bytes() == original
    assert mac.loaded == (stored if loaded else None)
    assert all(args[1] == "print" for args in mac.calls)


@pytest.mark.parametrize("location", [
    "/Volumes/Feedstock/Feedstock.app/Contents/MacOS/feedstock-cli",
    "/private/var/folders/random/AppTranslocation/id/d/Feedstock.app/Contents/MacOS/feedstock-cli",
])
def test_mac_cannot_register_from_dmg_or_translocation(mac, monkeypatch, location):
    class ResolvedPosixPath(PurePosixPath):
        def resolve(self):
            return self

    # Model native POSIX paths even when this portable test runs on Windows.
    monkeypatch.setattr(desktop, "Path", lambda value: ResolvedPosixPath(value) if str(value).startswith("/") else Path(value))
    mac.argv[0] = location
    with pytest.raises(ConfigError, match="Applications"):
        desktop.install(["07:00"])
    assert not mac.target.exists()
    assert not mac.calls


@pytest.mark.parametrize("payload", [b"invalid plist", plistlib.dumps(["unexpected", "array"])])
def test_malformed_mac_plist_is_reported_as_existing_and_protected(mac, payload):
    mac.target.parent.mkdir()
    mac.target.write_bytes(payload)
    current = desktop.status()
    assert current.exists and not current.owned and not current.enabled
    with pytest.raises(ConfigError):
        desktop.install(["07:00"])
    desktop.remove(owned_only=True)
    assert mac.target.read_bytes() == payload


@pytest.mark.parametrize("previous", [False, True])
def test_mac_install_failure_restores_file_and_loaded_job(mac, previous):
    prior = {"Label": desktop.LABEL, "ProgramArguments": ["/previous/feedstock-cli"]}
    if previous:
        mac.target.parent.mkdir()
        mac.target.write_bytes(plistlib.dumps(prior))
        mac.loaded = prior
    mac.fail_enable = True
    with pytest.raises(ConfigError, match="enable failed"):
        desktop.install(["07:00"], replace_existing=previous)
    assert mac.loaded == (prior if previous else None)
    if previous:
        assert plistlib.loads(mac.target.read_bytes()) == prior
    else:
        assert not mac.target.exists()


@pytest.mark.parametrize("platform,filename", [("win32", "Feedstock.exe"), ("darwin", "feedstock-cli")])
def test_frozen_scheduler_command_uses_bundle_sibling(tmp_path, monkeypatch, platform, filename):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "應用 程式" / "Feedstock.exe"))
    command = desktop.command()
    assert command[0] == str(tmp_path / "應用 程式" / filename)
    assert "--scheduled" in command
    assert "--headless" in command if platform == "win32" else "--headless" not in command


def test_development_windows_scheduler_requires_windowless_interpreter(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(paths, "is_frozen", lambda: False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    with pytest.raises(ConfigError, match=r"pythonw\.exe"):
        desktop.command()
    (tmp_path / "pythonw.exe").touch()
    assert desktop.command()[0] == str(tmp_path / "pythonw.exe")


def test_invalid_schedule_input_does_not_contact_operating_system(windows):
    with pytest.raises(ConfigError):
        desktop.install(["99:00"])
    assert windows.calls == []


def _registered_times(state, platform):
    if platform == "windows":
        if state.xml is None:
            return ()
        root = ET.fromstring(state.xml)
        return tuple(node.text[-8:-3] for node in root.findall("t:Triggers/t:CalendarTrigger/t:StartBoundary", NS))
    if state.loaded is None:
        return ()
    return tuple(f"{slot['Hour']:02d}:{slot['Minute']:02d}" for slot in state.loaded["StartCalendarInterval"])


@pytest.mark.parametrize("platform", ["windows", "mac"])
def test_saving_preferences_immediately_replaces_triggers_and_preserves_off_rows(platform, request):
    state = request.getfixturevalue(platform)
    preferences = settings.Settings(schedule_enabled=(True, False, True))
    desktop.save_preferences(preferences)
    assert _registered_times(state, platform) == ("07:00", "15:00")
    assert settings.load() == preferences
    changed = settings.Settings(schedule_times=("08:13", "12:20"), schedule_enabled=(False, True))
    desktop.save_preferences(changed)
    assert _registered_times(state, platform) == ("12:20",)
    assert settings.load() == changed
    desktop.save_preferences(settings.Settings(schedule_times=changed.schedule_times,
                                               schedule_enabled=(False, False)))
    assert _registered_times(state, platform) == ()
    assert not desktop.status().exists
    assert settings.load().schedule_times == changed.schedule_times
    assert settings.load().active_schedule_times == ()
    assert desktop._times() == (), "all-off settings must never fall back to the three default times"


@pytest.mark.parametrize("platform", ["windows", "mac"])
@pytest.mark.parametrize("previous", [False, True])
@pytest.mark.parametrize("turn_off", [False, True])
def test_preference_write_failure_restores_the_exact_previous_schedule(platform, previous, turn_off,
                                                                     request, monkeypatch):
    state = request.getfixturevalue(platform)
    original = settings.Settings(schedule_times=("06:13", "18:40"))
    settings.save(original)
    if previous:
        desktop.install(original.active_schedule_times)
    before = state.xml if platform == "windows" else state.target.read_bytes() if previous else None
    before_preferences = settings.settings_path().read_bytes()

    def denied(*_args):
        raise settings.SettingsError("locked settings")

    monkeypatch.setattr(settings, "save", denied)
    preferences = settings.Settings(schedule_enabled=(not turn_off,) * 3)
    with pytest.raises(settings.SettingsError, match="locked settings"):
        desktop.save_preferences(preferences)
    after = state.xml if platform == "windows" else state.target.read_bytes() if state.target.exists() else None
    assert after == before
    assert _registered_times(state, platform) == (original.active_schedule_times if previous else ())
    assert settings.settings_path().read_bytes() == before_preferences


@pytest.mark.parametrize("platform", ["windows", "mac"])
def test_os_failure_does_not_save_new_times(platform, request, monkeypatch):
    state = request.getfixturevalue(platform)
    original = settings.Settings()
    settings.save(original)
    desktop.install(original.active_schedule_times)
    before = state.xml if platform == "windows" else state.target.read_bytes()
    if platform == "windows":
        native = desktop._run

        def fail_create(args):
            return _result(1, stderr=b"create denied") if args[1] == "/Create" else native(args)

        monkeypatch.setattr(desktop, "_run", fail_create)
    else:
        state.fail_enable = True
    with pytest.raises(ConfigError, match="create denied" if platform == "windows" else "enable failed"):
        desktop.save_preferences(settings.Settings(schedule_times=("08:00",)))
    assert settings.load() == original
    assert (state.xml if platform == "windows" else state.target.read_bytes()) == before
    assert _registered_times(state, platform) == original.active_schedule_times


@pytest.mark.parametrize("platform", ["windows", "mac"])
@pytest.mark.parametrize("enabled", [True, False])
def test_settings_save_preserves_foreign_tasks_and_preferences(platform, enabled, request):
    state = request.getfixturevalue(platform)
    original = settings.Settings()
    settings.save(original)
    _foreign_schedule(state, platform, ["07:00"])
    before = _schedule_state(state, platform)
    with pytest.raises(ConfigError, match="切換"):
        desktop.save_preferences(settings.Settings(schedule_times=("08:00", "12:00", "16:00"),
                                                   schedule_enabled=(enabled,) * 3))
    assert _schedule_state(state, platform) == before
    assert settings.load() == original
    assert all(args[1] == ("/Query" if platform == "windows" else "print") for args in state.calls)


@pytest.mark.parametrize("times", [[], ["07:00", "07:30"], ["23:30", "00:00"],
                                  ["07:00", "07:00"], [f"{hour:02d}:00" for hour in range(6)]])
def test_invalid_or_all_off_install_cannot_register_a_task(windows, times):
    with pytest.raises(ConfigError):
        desktop.install(times)
    assert windows.calls == []


def _schedule_state(state, platform):
    if platform == "windows":
        return state.xml
    return (state.target.read_bytes() if state.target.exists() else None, state.loaded)


def _foreign_schedule(state, platform, times):
    if platform == "windows":
        state.xml = _foreign_xml(desktop.preview(times))
    else:
        stored = {"Label": desktop.LABEL, "ProgramArguments": ["/other/feedstock-cli"],
                  "StartCalendarInterval": [{"Hour": int(t[:2]), "Minute": int(t[3:])} for t in times]}
        state.target.parent.mkdir(exist_ok=True)
        state.target.write_bytes(plistlib.dumps(stored))
        state.loaded = stored


@pytest.mark.parametrize("platform", ["windows", "mac"])
@pytest.mark.parametrize("owner", ["none", "owned", "foreign"])
@pytest.mark.parametrize("change", ["theme", "other_preferences"])
def test_non_schedule_preferences_save_without_touching_any_task(platform, owner, change, request):
    state = request.getfixturevalue(platform)
    original = settings.Settings()
    settings.save(original)
    if owner == "owned":
        desktop.install(original.active_schedule_times)
    elif owner == "foreign":
        _foreign_schedule(state, platform, original.active_schedule_times)
    before = _schedule_state(state, platform)
    state.calls.clear()
    changed = (replace(original, theme="dark") if change == "theme" else
               replace(original, output_dir=str(settings.settings_path().parent / "new Excel"),
                       language="en", daily=False))
    desktop.save_preferences(changed)
    assert settings.load() == changed
    assert _schedule_state(state, platform) == before
    assert state.calls == [], "appearance, language and output preferences must not contact the scheduler"


@pytest.mark.parametrize("platform", ["windows", "mac"])
def test_disabled_time_edits_and_row_order_preserve_foreign_task(platform, request):
    state = request.getfixturevalue(platform)
    original = settings.Settings(schedule_enabled=(True, False, True))
    settings.save(original)
    _foreign_schedule(state, platform, original.active_schedule_times)
    before = _schedule_state(state, platform)
    state.calls.clear()
    changed = replace(original, schedule_times=("15:00", "12:00", "07:00"))
    desktop.save_preferences(changed)
    assert settings.load() == changed
    assert _schedule_state(state, platform) == before
    assert not state.calls


def test_theme_save_compares_the_requested_settings_file(windows, tmp_path):
    default = settings.Settings()
    settings.save(default)
    target = tmp_path / "alternate" / "settings.json"
    original = settings.Settings(schedule_times=("08:00", "16:00"))
    settings.save(original, target)
    windows.xml = _foreign_xml(desktop.preview(original.active_schedule_times))
    before = windows.xml
    changed = replace(original, theme="dark")
    desktop.save_preferences(changed, target)
    assert settings.load(target) == changed
    assert settings.load() == default
    assert windows.xml == before
    assert not windows.calls


@pytest.mark.parametrize("platform", ["windows", "mac"])
def test_failed_theme_write_keeps_preferences_and_foreign_schedule(platform, request, monkeypatch):
    state = request.getfixturevalue(platform)
    original = settings.Settings()
    settings.save(original)
    before_settings = settings.settings_path().read_bytes()
    _foreign_schedule(state, platform, original.active_schedule_times)
    before = _schedule_state(state, platform)
    state.calls.clear()

    def denied(*_args):
        raise settings.SettingsError("locked settings")

    monkeypatch.setattr(settings, "save", denied)
    with pytest.raises(settings.SettingsError, match="locked settings"):
        desktop.save_preferences(replace(original, theme="dark"))
    assert settings.settings_path().read_bytes() == before_settings
    assert _schedule_state(state, platform) == before
    assert not state.calls


@pytest.mark.parametrize("platform", ["windows", "mac"])
def test_first_theme_save_does_not_create_a_background_schedule(platform, request):
    state = request.getfixturevalue(platform)
    assert not settings.settings_path().exists()
    desktop.save_preferences(settings.Settings(theme="dark"))
    assert settings.load().theme == "dark"
    assert _schedule_state(state, platform) == (None if platform == "windows" else (None, None))
    assert not state.calls
