"""Scheduler command output must survive a Chinese Windows console."""

import ctypes
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from types import SimpleNamespace

import pytest

from feedstock import schedule_win


def test_schedule_artifacts_use_windowless_entry_and_selected_data_dir(data_dir, monkeypatch):
    root = data_dir / "repo 空白 & 路徑"
    interpreter = root / ".venv" / "Scripts" / "python.exe"
    interpreter.parent.mkdir(parents=True)
    interpreter.with_name("pythonw.exe").touch()
    monkeypatch.setattr(sys, "executable", str(interpreter))
    monkeypatch.setattr(schedule_win, "repo_root", lambda: root)
    monkeypatch.setattr(schedule_win.shutil, "which", lambda _name: "uv.exe")

    _compatibility_launcher, task = schedule_win.write_artifacts(schedule_win.DEFAULT_TIMES)
    xml = ET.parse(task)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert xml.findtext("t:Actions/t:Exec/t:Command", namespaces=ns) == str(interpreter.with_name("pythonw.exe"))
    assert xml.findtext("t:Actions/t:Exec/t:WorkingDirectory", namespaces=ns) == str(root)
    assert xml.findtext("t:Actions/t:Exec/t:Arguments", namespaces=ns) == subprocess.list2cmdline([
        "-m", "feedstock.app", "--headless", "--data-dir", str(data_dir), "refresh"])
    assert xml.findtext("t:Settings/t:MultipleInstancesPolicy", namespaces=ns) == "IgnoreNew"


def test_missing_windowless_interpreter_does_not_write_schedule(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(schedule_win, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(schedule_win.shutil, "which", lambda _name: "uv.exe")
    from feedstock.errors import ConfigError

    with pytest.raises(ConfigError, match=r"pythonw\.exe"):
        schedule_win.write_artifacts(schedule_win.DEFAULT_TIMES)
    assert not (tmp_path / "bin").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows background process")
@pytest.mark.parametrize("result", [0, 3, "exception"])
def test_native_windowless_job_exits_and_logs_result(tmp_path, result):
    # Run the real GUI-subsystem interpreter without console-suppression flags.
    # Only the job is replaced: no network, formal database or Excel file is touched.
    script = """
import ctypes, json, pathlib, sys
from feedstock import cli
from feedstock.app import main
folder = pathlib.Path(sys.argv[1])
folder.mkdir()
(folder / 'process.json').write_text(json.dumps({
    'console': ctypes.windll.kernel32.GetConsoleWindow(),
    'stdout_missing': sys.stdout is None, 'stderr_missing': sys.stderr is None,
}))
def job(argv):
    print('中文背景工作完成')
    print('測試錯誤日誌', file=sys.stderr)
    result = json.loads(sys.argv[2])
    if result == 'exception':
        raise RuntimeError('測試失敗')
    return result
cli.main = job
raise SystemExit(main(['--headless', '--data-dir', str(folder), 'refresh']))
"""
    folder = tmp_path / "背景 日誌"
    completed = subprocess.run([str(schedule_win.windowless_python()), "-c", script,
                                str(folder), json.dumps(result)], timeout=20)
    expected = 1 if result == "exception" else result
    assert completed.returncode == expected
    process = json.loads((folder / "process.json").read_text())
    assert process == {"console": 0, "stdout_missing": True, "stderr_missing": True}
    log = (folder / "logs/headless.log").read_text(encoding="utf-8")
    assert "中文背景工作完成" in log
    assert "測試錯誤日誌" in log
    assert f"exit {expected}" in log
    if result == "exception":
        assert "RuntimeError: 測試失敗" in log


@pytest.mark.skipif(sys.platform != "win32", reason="native Windows launcher")
@pytest.mark.parametrize("exit_code", [0, 1])
def test_scheduled_refresh_exports_and_propagates_result(tmp_path, exit_code):
    # Python stands in for uv, records real argv and returns the requested job status.
    # No real scheduler, data directory, network or workbook is touched.
    (tmp_path / "run").write_text(
        "import pathlib, sys\n"
        "pathlib.Path('argv.txt').write_text(' '.join(sys.argv[1:]))\n"
        f"sys.exit({exit_code})\n", encoding="utf-8")
    launcher = tmp_path / "ingest.cmd"
    launcher.write_text(schedule_win.render_cmd(sys.executable, tmp_path), encoding="ascii", newline="")
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path / "profile"))
    outcome = subprocess.run(["cmd.exe", "/c", str(launcher)], env=env, capture_output=True)
    assert outcome.returncode == exit_code
    assert (tmp_path / "argv.txt").read_text() == "--frozen --no-sync feedstock refresh"
    assert f"exit {exit_code}" in (tmp_path / "profile/Feedstock/logs/scheduled-refresh.log").read_text(encoding="utf-8")


@pytest.mark.parametrize(("console_cp", "oem_cp", "expected"), [
    (65001, 950, "cp65001"),
    (950, 950, "cp950"),
    (0, 950, "cp950"),
])
def test_schtasks_encoding_uses_console_then_oem(monkeypatch, console_cp, oem_cp, expected):
    monkeypatch.setattr(schedule_win.sys, "platform", "win32")
    kernel = SimpleNamespace(GetConsoleOutputCP=lambda: console_cp, GetOEMCP=lambda: oem_cp)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)
    assert schedule_win._schtasks_encoding() == expected


@pytest.mark.parametrize("encoding", ["cp65001", "cp950"])
@pytest.mark.parametrize("action", ["status", "install", "remove"])
def test_scheduler_decodes_chinese_child_output(monkeypatch, tmp_path, capsys, encoding, action):
    # Run a real child emitting the same bytes as schtasks, without changing OS tasks.
    # Python's own text-mode pipe readers must decode correctly, including when its
    # default locale/UTF-8 mode differs from the child's console encoding.
    real_run = subprocess.run
    message = "Next Run Time: 2026/9/9 上午 07:00:00\r\n"
    payload = message.encode(encoding)

    def run_fixture(args, **kwargs):
        assert args[:2] == ["schtasks", {"status": "/Query", "install": "/Create",
                                       "remove": "/Delete"}[action]]
        return real_run([sys.executable, "-c",
                         f"import sys; sys.stdout.buffer.write({payload!r})"], **kwargs)

    monkeypatch.setattr(schedule_win, "_schtasks_encoding", lambda: encoding)
    monkeypatch.setattr(schedule_win.subprocess, "run", run_fixture)
    monkeypatch.setattr(schedule_win, "write_artifacts",
                        lambda times: (tmp_path / "ingest.cmd", tmp_path / "task.xml"))
    result = (schedule_win.install(schedule_win.DEFAULT_TIMES) if action == "install"
              else getattr(schedule_win, action)())
    assert result == 0
    assert message.strip() in capsys.readouterr().out
