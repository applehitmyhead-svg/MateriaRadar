"""Process-owned advisory locks shared by CLI, GUI, and scheduled jobs.

The JSON file is diagnostic only. The OS lock, released even after a process crash,
is the sole authority on whether another writer is active.
"""

from __future__ import annotations

import errno
import json
import os
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from .errors import FeedstockError


class BusyError(FeedstockError):
    """Another process holds the requested write/output lock."""


def _lock_path(path: Path | None) -> Path:
    if path is not None:
        return Path(path)
    from .paths import data_dir

    return data_dir() / "ingest.lock"


def _metadata_path(path: Path) -> Path:
    return path.with_name(path.name + ".json")


def read_metadata(path: Path | None = None) -> dict:
    """Return best-effort owner information; stale metadata never implies busy."""
    try:
        value = json.loads(_metadata_path(_lock_path(path)).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


class IngestLock:
    """Nonblocking OS lock; an explicit path also works for an output-file lock.

    Use a dedicated lock path (for example ``report.xlsx.lock``), never the output
    itself. The lock file stays in place so waiting processes always lock one inode.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = _lock_path(path)
        self._file: BinaryIO | None = None

    def acquire(self) -> IngestLock:
        if self._file is not None:
            raise RuntimeError("this lock instance is already acquired")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            # msvcrt locks a byte range. This byte is never truncated or replaced.
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                owner = read_metadata(self.path)
                suffix = f"（PID {owner['pid']}）" if owner.get("pid") else ""
                raise BusyError(f"已有工作正在執行{suffix}，請稍後再試。") from exc
            raise
        self._file = handle
        # An unavailable diagnostic file must not disable the actual lock.
        with suppress(OSError):
            _metadata_path(self.path).write_text(
                json.dumps({"pid": os.getpid(), "acquired_utc": datetime.now(UTC).isoformat()}),
                encoding="utf-8",
            )
        return self

    def release(self) -> None:
        handle = self._file
        if handle is None:
            return
        self._file = None
        try:
            # Remove metadata before unlocking so an incoming owner keeps its JSON.
            with suppress(OSError):
                _metadata_path(self.path).unlink(missing_ok=True)
            handle.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def __enter__(self) -> IngestLock:
        return self.acquire()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.release()
