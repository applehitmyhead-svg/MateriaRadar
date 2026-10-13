"""Per-user headless refresh on Windows Task Scheduler and macOS launchd."""

from __future__ import annotations

import contextlib
import os
import plistlib
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from .. import paths, schedule_win, settings
from ..errors import ConfigError

LABEL = "com.feedstock.daily-ingest"
TASK_NAME = schedule_win.TASK_NAME
NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"


@dataclass(frozen=True)
class ScheduleStatus:
    enabled: bool
    description: str
    owned: bool
    exists: bool = False


def command() -> list[str]:
    job = ["--data-dir", str(paths.data_dir()), "desktop-refresh", "--scheduled"]
    if paths.is_frozen():
        folder = Path(sys.executable).parent
        if sys.platform == "win32":
            return [str(folder / "Feedstock.exe"), "--headless", *job]
        return [str(folder / "feedstock-cli"), *job]
    executable = Path(sys.executable)
    if sys.platform == "win32":
        executable = schedule_win.windowless_python()
    return [str(executable), "-m", "feedstock.app", "--headless", *job]


def _times(times=None):
    selected = settings.load().active_schedule_times if times is None else tuple(times)
    if not selected:
        return ()
    try:
        settings.Settings(schedule_times=selected)
    except settings.SettingsError as exc:
        raise ConfigError(str(exc)) from exc
    return schedule_win.parse_times(list(selected))


def _windows_xml(times=None) -> str:
    slots = _times(times)
    # Reuse tested laptop defaults; build command and arguments as XML text, never shell code.
    argv = command()
    return schedule_win.render_task_xml(slots, Path(argv[0]), arguments=argv[1:],
                                        working_directory=Path(argv[0]).parent)


def _plist(times=None) -> dict:
    return {"Label": LABEL, "ProgramArguments": command(),
            "StartCalendarInterval": [{"Hour": t.hour, "Minute": t.minute} for t in _times(times)],
            "ProcessType": "Background", "RunAtLoad": False,
            "StandardOutPath": str(paths.data_dir() / "logs" / "launchd.log"),
            "StandardErrorPath": str(paths.data_dir() / "logs" / "launchd.log"),
            "EnvironmentVariables": {"FEEDSTOCK_DATA_DIR": str(paths.data_dir()), "PYTHONUTF8": "1"}}


def preview(times=None) -> str:
    if sys.platform == "win32":
        return _windows_xml(times)
    if sys.platform == "darwin":
        return plistlib.dumps(_plist(times)).decode("utf-8")
    raise ConfigError("自動排程目前支援 Windows 與 macOS。")


def _run(argv: list[str]):
    kwargs = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
    return subprocess.run(argv, capture_output=True, timeout=30, **kwargs)


def _text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    return data.decode(schedule_win._schtasks_encoding() if sys.platform == "win32" else "utf-8",
                       errors="replace")


def _windows_query():
    result = _run(["schtasks", "/Query", "/TN", TASK_NAME, "/XML"])
    if result.returncode:
        return None
    return _text(result.stdout)


def _owned_xml(xml: str) -> bool:
    try:
        root = ET.fromstring(xml)
        node = root.find(f"{{{NS}}}Actions/{{{NS}}}Exec")
        exe = (node.findtext(f"{{{NS}}}Command") or "").strip('"')
        args = node.findtext(f"{{{NS}}}Arguments") or ""
        return (Path(exe).resolve() == Path(command()[0]).resolve()
                and args == subprocess.list2cmdline(command()[1:]))
    except (ET.ParseError, AttributeError):
        return False


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _domain() -> str:
    return f"gui/{os.getuid()}"


def status() -> ScheduleStatus:
    if sys.platform == "win32":
        xml = _windows_query()
        if xml is None:
            return ScheduleStatus(False, "自動更新尚未啟用。", False)
        try:
            root = ET.fromstring(xml)
            enabled = root.findtext(f"{{{NS}}}Settings/{{{NS}}}Enabled") != "false"
        except ET.ParseError:
            return ScheduleStatus(False, "既有排程內容無法解析，請檢查系統排程器。", False, True)
        owned = _owned_xml(xml)
        description = "自動更新已啟用。" if enabled else "自動更新已停用。"
        if not owned:
            description = "已有其他安裝／uv 版排程；啟用桌面版時需明確切換。"
        return ScheduleStatus(enabled, description, owned, True)
    if sys.platform == "darwin":
        try:
            stored = plistlib.loads(_plist_path().read_bytes())
        except FileNotFoundError:
            return ScheduleStatus(False, "自動更新尚未啟用。", False)
        except (OSError, ValueError):
            return ScheduleStatus(False, "既有排程檔案無法解析，請檢查後再切換。", False, True)
        if not isinstance(stored, dict):
            return ScheduleStatus(False, "既有排程檔案無法解析，請檢查後再切換。", False, True)
        owned = stored.get("ProgramArguments") == command()
        enabled = _run(["launchctl", "print", f"{_domain()}/{LABEL}"]).returncode == 0
        message = "自動更新已啟用。" if enabled else "排程檔案存在但未載入。"
        return ScheduleStatus(enabled, message if owned else "已有其他安裝的排程。", owned, True)
    return ScheduleStatus(False, "此系統不支援自動排程。", False)


def _checked(argv):
    result = _run(argv)
    if result.returncode:
        raise ConfigError(f"排程操作失敗：{_text(result.stderr or result.stdout).strip()}")


def install(times=None, *, replace_existing: bool = False) -> None:
    slots = _times(times)
    if not slots:
        raise ConfigError("請先開啟至少一個排程時間。")
    rendered = preview([slot.strftime("%H:%M") for slot in slots])
    existing = status()
    saved_xml = _windows_query() if sys.platform == "win32" else None
    has_existing = saved_xml is not None if sys.platform == "win32" else _plist_path().exists()
    if has_existing and not existing.owned and not replace_existing:
        raise ConfigError("已有 uv 或另一安裝版本的排程。請確認切換後再啟用桌面版。")
    folder = paths.data_dir() / "scheduler"
    folder.mkdir(parents=True, exist_ok=True)
    (paths.data_dir() / "logs").mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        if saved_xml and not existing.owned:
            descriptor, backup = tempfile.mkstemp(prefix="previous-task-", suffix=".xml", dir=folder)
            os.close(descriptor)
            Path(backup).write_text(saved_xml, encoding="utf-16")
        target = folder / "desktop-task.xml"
        target.write_text(rendered, encoding="utf-16")
        _checked(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(target), "/F"])
    else:
        executable = Path(command()[0]).resolve()
        if str(executable).startswith("/Volumes/") or "AppTranslocation" in executable.parts:
            raise ConfigError("請先將 Feedstock 拖入 Applications，再啟用自動更新。")
        target = _plist_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        previous = target.read_bytes() if target.exists() else None
        if previous and not existing.owned:
            descriptor, backup = tempfile.mkstemp(prefix="previous-task-", suffix=".plist", dir=folder)
            os.close(descriptor)
            Path(backup).write_bytes(previous)
        if existing.enabled:
            _checked(["launchctl", "bootout", f"{_domain()}/{LABEL}"])
        target.write_text(rendered, encoding="utf-8")
        bootstrapped = False
        try:
            _checked(["launchctl", "bootstrap", _domain(), str(target)])
            bootstrapped = True
            _checked(["launchctl", "enable", f"{_domain()}/{LABEL}"])
        except BaseException:
            if bootstrapped:
                _run(["launchctl", "bootout", f"{_domain()}/{LABEL}"])
            if previous is not None:
                target.write_bytes(previous)
            else:
                target.unlink(missing_ok=True)
            if previous and existing.enabled:
                with contextlib.suppress(ConfigError):
                    _checked(["launchctl", "bootstrap", _domain(), str(target)])
            raise


def remove(*, owned_only: bool = False) -> None:
    existing = status()
    if not existing.owned:
        if owned_only or not existing.enabled:
            return
        raise ConfigError("這個排程屬於其他安裝版本，未移除。")
    if sys.platform == "win32":
        _checked(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
    elif sys.platform == "darwin":
        if existing.enabled:
            _checked(["launchctl", "bootout", f"{_domain()}/{LABEL}"])
        _plist_path().unlink(missing_ok=True)


def _restore_schedule(previous: str | bytes | None, enabled: bool) -> None:
    """Restore the exact OS schedule if the atomic preferences write fails."""
    if sys.platform == "win32":
        if previous is None:
            remove(owned_only=True)
        else:
            target = paths.data_dir() / "scheduler" / "desktop-task.xml"
            target.write_text(previous, encoding="utf-16")
            _checked(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(target), "/F"])
    elif sys.platform == "darwin":
        remove(owned_only=True)
        if previous is not None:
            target = _plist_path()
            target.write_bytes(previous)
            if enabled:
                _checked(["launchctl", "bootstrap", _domain(), str(target)])


def save_preferences(preferences: settings.Settings, path: Path | None = None) -> None:
    """Persist preferences; update OS triggers only when enabled times change."""
    # Settings construction validates every row, including disabled times.
    if not isinstance(preferences, settings.Settings):
        raise settings.SettingsError("只能儲存有效的 Settings 設定。")
    current = settings.load(path)
    if sorted(preferences.active_schedule_times) == sorted(current.active_schedule_times):
        # Appearance, language, output and disabled rows do not change OS triggers.
        # In particular, a foreign task must not block saving these preferences.
        settings.save(preferences, path)
        return
    existing = status()
    if existing.exists and not existing.owned:
        raise ConfigError("已有 uv 或另一安裝版本的排程。請確認切換後再啟用桌面版。")
    previous = (_windows_query() if sys.platform == "win32" else
                _plist_path().read_bytes() if sys.platform == "darwin" and _plist_path().exists() else None)
    times = preferences.active_schedule_times
    if times:
        install(times)
    else:
        remove(owned_only=True)
    try:
        settings.save(preferences, path)
    except settings.SettingsError as exc:
        try:
            _restore_schedule(previous, existing.enabled)
        except Exception as restore_error:
            raise ConfigError(f"設定儲存失敗，排程還原也失敗：{exc}；{restore_error}") from exc
        raise
