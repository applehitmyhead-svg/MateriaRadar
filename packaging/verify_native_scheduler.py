"""Verify native macOS scheduling with an isolated, harmless frozen --version job.

This checks registration, launch, status and removal, not price ingestion. The app
bundle runs in place; this script never moves, modifies or signs it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch

CAPABILITIES = ["scheduler_registration", "scheduler_launch", "scheduler_status", "scheduler_remove"]


def _launchctl(*arguments: str, timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["launchctl", *arguments], capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=timeout, check=False,
    )


def _checked_launchctl(*arguments: str) -> None:
    result = _launchctl(*arguments)
    if result.returncode:
        raise RuntimeError(f"launchctl {arguments[0]} failed: {(result.stderr or result.stdout).strip()}")


def _fingerprint(bundle: Path) -> dict[str, str]:
    files = ("Contents/MacOS/feedstock-cli", "Contents/Info.plist",
             "Contents/_CodeSignature/CodeResources")
    hashes = {}
    for name in files:
        if (bundle / name).is_file():
            with (bundle / name).open("rb") as handle:
                hashes[name] = hashlib.file_digest(handle, "sha256").hexdigest()
    return hashes


def _wait_for_version(service: str, log: Path, expected: str) -> dict:
    deadline = time.monotonic() + 30
    last_state = "unavailable"
    last_exit = None
    while (remaining := deadline - time.monotonic()) > 0:
        result = _launchctl("print", service, timeout=min(5, remaining))
        if result.returncode:
            raise RuntimeError("The registered acceptance job disappeared before completion.")
        state = re.search(r"(?m)^\s*state\s*=\s*(.+)$", result.stdout)
        exit_code = re.search(r"(?m)^\s*last exit code\s*=\s*(-?\d+)\s*$", result.stdout)
        last_state = state.group(1).strip() if state else "unavailable"
        last_exit = int(exit_code.group(1)) if exit_code else None
        running = last_state == "running" or re.search(r"(?m)^\s*pid\s*=\s*\d+\s*$", result.stdout)
        if not running and last_exit is not None:
            if last_exit != 0:
                raise RuntimeError(f"Frozen version job exited with code {last_exit}.")
            output = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
            if any(line.strip().casefold() == expected.casefold() for line in output.splitlines()):
                return {"version": expected, "last_exit_code": 0, "state": last_state}
        time.sleep(min(0.25, max(0, deadline - time.monotonic())))
    raise RuntimeError(f"Version job did not finish within 30 seconds (state={last_state}, exit={last_exit}).")


def verify_native_scheduler(bundle: Path) -> dict:
    report = {"status": "failed", "capabilities": CAPABILITIES, "price_refresh_tested": False,
              "bundle": bundle.name, "cleanup": {"plist_removed": False, "job_unloaded": False}}
    if sys.platform != "darwin":
        report["error"] = "Native LaunchAgent verification requires macOS; no scheduler was changed."
        return report
    bundle = bundle.expanduser().resolve()
    cli = (bundle / "Contents/MacOS/feedstock-cli").resolve()
    if (bundle.suffix != ".app" or not bundle.is_dir() or not cli.is_file()
            or not cli.is_relative_to(bundle) or not os.access(cli, os.X_OK)):
        report["error"] = "--bundle must name an existing .app with an executable Contents/MacOS/feedstock-cli."
        return report
    from feedstock import __version__
    from feedstock.scheduler import desktop

    label = f"com.feedstock.acceptance.{uuid.uuid4().hex}"
    identifier = f"gui/{os.getuid()}/{label}"
    plist = Path.home() / "Library/LaunchAgents" / f"{label}.plist"
    report["label"] = label
    original = _fingerprint(bundle)
    with tempfile.TemporaryDirectory(prefix="feedstock-scheduler-acceptance-") as directory:
        work = Path(directory)
        data = work / "isolated data"
        command = [str(cli), "--version"]
        safe_to_clean = False
        with patch.dict(os.environ, {"FEEDSTOCK_DATA_DIR": str(data), "PYTHONUTF8": "1"}), \
                patch.object(desktop, "LABEL", label), patch.object(desktop, "command", lambda: command):
            try:
                # A UUID collision must never grant permission to alter another job.
                if plist.exists() or _launchctl("print", identifier).returncode == 0:
                    raise RuntimeError("Acceptance label already exists; refusing to modify it.")
                safe_to_clean = True
                desktop.install(["23:59"])
                registered = desktop.status()
                if not (registered.exists and registered.enabled and registered.owned):
                    raise RuntimeError("Acceptance LaunchAgent was not registered, enabled and owned.")
                report["registered"] = True
                # No -k: never terminate an existing process to force a test run.
                _checked_launchctl("kickstart", identifier)
                report["launch"] = _wait_for_version(identifier, data / "logs/launchd.log",
                                                     f"feedstock {__version__}")
                report["status"] = "passed"
            except Exception as exc:
                report["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                if safe_to_clean:
                    try:
                        desktop.remove(owned_only=True)
                        report["cleanup"] = {
                            "plist_removed": not plist.exists(),
                            "job_unloaded": _launchctl("print", identifier).returncode != 0,
                        }
                        if not all(report["cleanup"].values()):
                            raise RuntimeError("Acceptance job/plist remains after owned-only removal.")
                    except Exception as exc:
                        report["status"] = "failed"
                        report["cleanup_error"] = f"{type(exc).__name__}: {exc}"
                try:
                    report["bundle_unchanged"] = _fingerprint(bundle) == original
                    if not report["bundle_unchanged"]:
                        report["status"] = "failed"
                        report["error"] = "Bundle executable or signing metadata changed during verification."
                except OSError as exc:
                    report["status"] = "failed"
                    report["error"] = f"Cannot verify unchanged bundle: {exc}"
        # Report useful diagnostics without exposing the runner's local paths.
        for key in ("error", "cleanup_error"):
            if key in report:
                for path, marker in ((bundle, "<BUNDLE>"), (work, "<TEST_ROOT>"),
                                     (Path.home(), "<HOME>")):
                    report[key] = report[key].replace(str(path), marker)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path, help="Existing macOS .app bundle to execute in place")
    parser.add_argument("--report", type=Path, help="Write the native scheduler acceptance report as JSON")
    args = parser.parse_args(argv)
    if args.report and args.report.resolve().is_relative_to(args.bundle.resolve()):
        parser.error("--report must be outside the app bundle")
    try:
        report = verify_native_scheduler(args.bundle)
    except Exception as exc:
        report = {"status": "failed", "capabilities": CAPABILITIES,
                  "price_refresh_tested": False, "error": f"{type(exc).__name__}: {exc}"}
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
