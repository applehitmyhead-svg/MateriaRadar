"""Native acceptance helper control flow; all launchd calls are replaced locally."""

from __future__ import annotations

import importlib.util
import os
import plistlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from feedstock import __version__
from feedstock.scheduler import desktop


@pytest.fixture
def native_verifier(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "packaging/verify_native_scheduler.py"
    spec = importlib.util.spec_from_file_location("native_verifier_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.sys, "platform", "darwin")
    monkeypatch.setattr(module.os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(module.os, "access", lambda *args: True)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "home")
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path / "original-data"))
    bundle = tmp_path / "Feedstock.app"
    cli = bundle / "Contents/MacOS/feedstock-cli"
    cli.parent.mkdir(parents=True)
    cli.write_bytes(b"fake frozen CLI")
    state = SimpleNamespace(bundle=bundle, loaded=False, calls=[], removals=[], data=None,
                            plist=None, failure=None, fail_cleanup=False)

    def install(times):
        assert times == ["23:59"]
        assert desktop.LABEL.startswith("com.feedstock.acceptance.")
        assert desktop.command() == [str(cli), "--version"]
        state.data = Path(os.environ["FEEDSTOCK_DATA_DIR"])
        assert state.data != tmp_path / "original-data"
        state.plist = Path.home() / "Library/LaunchAgents" / f"{desktop.LABEL}.plist"
        state.plist.parent.mkdir(parents=True, exist_ok=True)
        state.plist.write_bytes(plistlib.dumps({"ProgramArguments": desktop.command()}))
        state.loaded = True
        if state.failure == "install":
            raise RuntimeError("install partially failed")

    def status():
        return desktop.ScheduleStatus(enabled=state.loaded, owned=True, exists=True, description="test")

    def remove(*, owned_only):
        state.removals.append((desktop.LABEL, owned_only))
        assert owned_only is True
        if state.fail_cleanup:
            raise RuntimeError("cleanup refused")
        state.loaded = False
        if state.plist:
            state.plist.unlink(missing_ok=True)

    def launchctl(*arguments, **kwargs):
        state.calls.append(arguments)
        assert "-k" not in arguments
        assert arguments[0] in {"print", "kickstart"}
        assert "com.feedstock.acceptance." in arguments[-1]
        if arguments[0] == "kickstart":
            if state.failure == "kickstart":
                return SimpleNamespace(returncode=1, stdout="", stderr="kickstart failed")
            log = state.data / "logs/launchd.log"
            log.parent.mkdir(parents=True)
            log.write_text(f"feedstock {__version__}\n", encoding="utf-8")
        code = 0 if state.loaded else 1
        output = "state = not running\nlast exit code = 0\n"
        if state.failure == "exit":
            output = "state = not running\nlast exit code = 7\n"
        return SimpleNamespace(returncode=code, stdout=output, stderr="")

    monkeypatch.setattr(desktop, "install", install)
    monkeypatch.setattr(desktop, "status", status)
    monkeypatch.setattr(desktop, "remove", remove)
    monkeypatch.setattr(module, "_launchctl", launchctl)
    return module, state


@pytest.mark.parametrize("failure", [None, "install", "kickstart", "exit"])
def test_acceptance_job_cleanup_and_environment_restore_on_success_or_failure(native_verifier, failure):
    module, state = native_verifier
    state.failure = failure
    prior_env = os.environ["FEEDSTOCK_DATA_DIR"]
    prior_label = desktop.LABEL
    prior_command = desktop.command
    report = module.verify_native_scheduler(state.bundle)
    assert report["status"] == ("passed" if failure is None else "failed")
    assert report["cleanup"] == {"plist_removed": True, "job_unloaded": True}
    assert report["price_refresh_tested"] is False
    assert report["bundle_unchanged"] is True
    assert len(state.removals) == 1 and state.removals[0][1] is True
    assert not state.loaded and not state.plist.exists()
    assert not state.data.parent.exists(), "temporary user data must be cleaned"
    assert os.environ["FEEDSTOCK_DATA_DIR"] == prior_env
    assert prior_label == desktop.LABEL and desktop.command is prior_command
    assert sum(call[0] == "kickstart" for call in state.calls) == (0 if failure == "install" else 1)


def test_cleanup_failure_is_explicit_and_does_not_report_success(native_verifier):
    module, state = native_verifier
    state.fail_cleanup = True
    prior_label = desktop.LABEL
    report = module.verify_native_scheduler(state.bundle)
    assert report["status"] == "failed"
    assert "cleanup refused" in report["cleanup_error"]
    assert prior_label == desktop.LABEL
    assert len(state.removals) == 1


def test_non_mac_platform_fails_without_scheduler_calls(native_verifier, monkeypatch):
    module, state = native_verifier
    monkeypatch.setattr(module.sys, "platform", "win32")
    report = module.verify_native_scheduler(state.bundle)
    assert report["status"] == "failed" and "requires macOS" in report["error"]
    assert not state.calls and not state.removals


def test_report_path_cannot_modify_app_bundle(native_verifier):
    module, state = native_verifier
    with pytest.raises(SystemExit) as error:
        module.main(["--bundle", str(state.bundle), "--report", str(state.bundle / "report.json")])
    assert error.value.code == 2
    assert not state.calls and not state.removals
