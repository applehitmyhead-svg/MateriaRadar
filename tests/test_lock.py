"""The operating system, rather than leftover metadata, owns process exclusion."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from feedstock.lock import BusyError, IngestLock, read_metadata


def _child(code: str, path: Path) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    return subprocess.run(
        [sys.executable, "-c", code, str(path)], env=env,
        capture_output=True, text=True, encoding="utf-8", timeout=15,
    )


def test_second_process_cannot_acquire_live_lock(tmp_path):
    path = tmp_path / "含空白 路徑" / "ingest.lock"
    with IngestLock(path):
        owner = read_metadata(path)
        assert owner["pid"] == os.getpid()
        result = _child(
            "import sys; from pathlib import Path; "
            "from feedstock.lock import IngestLock, BusyError\n"
            "try: IngestLock(Path(sys.argv[1])).acquire()\n"
            "except BusyError: sys.exit(17)\n"
            "sys.exit(99)\n", path,
        )
        assert result.returncode == 17, result.stderr
    assert read_metadata(path) == {}
    assert path.is_file(), "never unlink the lock inode"


def test_crash_releases_lock_despite_stale_metadata(tmp_path):
    path = tmp_path / "ingest.lock"
    result = _child(
        "import os, sys; from pathlib import Path; from feedstock.lock import IngestLock; "
        "lock = IngestLock(Path(sys.argv[1])); lock.acquire(); os._exit(23)", path,
    )
    assert result.returncode == 23, result.stderr
    assert read_metadata(path).get("pid") != os.getpid()
    with IngestLock(path):
        assert read_metadata(path)["pid"] == os.getpid()


def test_output_locks_are_independent_and_exception_releases(tmp_path):
    first, second = tmp_path / "first.xlsx.lock", tmp_path / "second.xlsx.lock"
    with pytest.raises(ValueError), IngestLock(first), IngestLock(second):
        raise ValueError("export failed")
    with IngestLock(first), IngestLock(second):
        pass


def test_same_process_cannot_start_second_owner(tmp_path):
    path = tmp_path / "ingest.lock"
    with IngestLock(path), pytest.raises(BusyError):
        IngestLock(path).acquire()


def test_default_location_and_bad_metadata_are_safe(data_dir):
    path = data_dir / "ingest.lock"
    metadata = path.with_name(path.name + ".json")
    metadata.write_text("{broken", encoding="utf-8")
    assert read_metadata() == {}
    with IngestLock() as lock:
        assert lock.path == path
        assert json.loads(metadata.read_text(encoding="utf-8"))["pid"] == os.getpid()
        with pytest.raises(RuntimeError, match="already acquired"):
            lock.acquire()
