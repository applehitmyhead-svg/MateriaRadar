"""Cooperative pause at safe boundaries, with normal Event cancellation semantics."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable


class JobControl(threading.Event):
    """A cancelled job wakes immediately, including while waiting for resume.

    Only checkpoints pause work; ``is_set`` always means cancellation. Network
    timeouts and SQLite transactions must never wait on the pause condition.
    """

    def __init__(self, *, pausable: bool = False, notify: Callable[[str], None] | None = None):
        super().__init__()
        self.pausable = pausable
        self._pause_condition = threading.Condition()
        self._pause_requested = False
        self._paused = False
        self._notify = notify or (lambda _: None)

    @property
    def pause_requested(self) -> bool:
        with self._pause_condition:
            return self._pause_requested

    @property
    def paused(self) -> bool:
        with self._pause_condition:
            return self._paused

    def pause(self) -> bool:
        with self._pause_condition:
            if not self.pausable or self.is_set() or self._pause_requested:
                return False
            self._pause_requested = True
            self._notify("pausing")
            return True

    def resume(self) -> bool:
        with self._pause_condition:
            if self.is_set() or not self._pause_requested:
                return False
            self._pause_requested = self._paused = False
            self._notify("resumed")
            self._pause_condition.notify_all()
            return True

    def set(self) -> None:
        with self._pause_condition:
            super().set()
            self._pause_requested = self._paused = False
            self._pause_condition.notify_all()

    def checkpoint(self) -> float:
        """Return paused seconds so a caller can extend its active-work budget."""
        with self._pause_condition:
            if not self._pause_requested or self.is_set():
                return 0.0
            start = time.monotonic()
            while self._pause_requested and not self.is_set():
                if not self._paused:
                    self._paused = True
                    self._notify("paused")
                self._pause_condition.wait()
            self._paused = False
            return time.monotonic() - start
