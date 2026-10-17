"""Thread-safe job coordination with no dependency on Tk or optional exporters."""

from __future__ import annotations

import contextlib
import queue
import threading
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..job_control import JobControl
from ..redaction import redact_text

Operation = Callable[[threading.Event, Callable[[str], None]], Any]


@dataclass(frozen=True, slots=True)
class AppEvent:
    kind: str
    name: str
    value: Any = None


@dataclass(slots=True)
class ExcelCloseRequest:
    path: Path
    answered: threading.Event = field(default_factory=threading.Event)
    retry: bool = False

    def respond(self, retry: bool) -> None:
        self.retry = retry
        self.answered.set()


class AppController:
    """One worker per window; cancellation never unlocks a still-running job.

    Consumers drain events from the UI thread. Workers only enqueue values; they never
    receive widgets, Tk variables, or callbacks which touch the interface.
    """

    def __init__(self, runner: Callable[..., Any] | None = None,
                 *, log_path: Callable[[], Path] | None = None) -> None:
        self._runner = runner
        self._log_path = log_path
        self._events: queue.Queue[AppEvent] = queue.Queue()
        self._guard = threading.Lock()
        self._thread: threading.Thread | None = None
        self._cancel: JobControl | None = None
        self._busy = False
        self._cancellable = False

    @property
    def busy(self) -> bool:
        with self._guard:
            return self._busy

    def submit(self, name: str, operation: Operation, *, cancellable: bool = True,
               pausable: bool = False) -> bool:
        with self._guard:
            if self._busy:
                return False
            self._busy = True
            self._cancellable = cancellable
            cancel = JobControl(pausable=pausable and cancellable,
                                notify=lambda state: self._events.put(AppEvent(state, name)))
            self._cancel = cancel
            thread = threading.Thread(target=self._work, args=(name, operation, cancel),
                                      name=f"feedstock-{name}", daemon=False)
            self._thread = thread
            # Emit start before launching, so a fast worker cannot finish before start.
            self._events.put(AppEvent("started", name, cancellable))
            try:
                thread.start()
            except Exception:
                self._busy = False
                self._cancel = None
                self._thread = None
                raise
            return True

    def start(self, kind: str, **kwargs: Any) -> bool:
        if kind not in {"refresh", "export", "init"}:
            raise ValueError(f"Unknown desktop job: {kind}")

        def operation(cancel: threading.Event, emit: Callable[[str], None]) -> Any:
            runner = self._runner
            if runner is None:
                from ..service import run_job

                runner = run_job
            return runner(kind, cancel=cancel, emit=emit, **kwargs)

        return self.submit(kind, operation, pausable=kind == "refresh")

    def _work(self, name: str, operation: Operation, cancel: threading.Event) -> None:
        handle = None
        def emit(message: str) -> None:
            message = redact_text(message).replace("\r", r"\r").replace("\n", r"\n")
            self._events.put(AppEvent("log", name, message))
            if handle is not None:
                # Disk/log trouble must not abort a successfully fetched price.
                with contextlib.suppress(OSError):
                    handle.write(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {message}\n")

        try:
            if self._log_path is not None:
                try:
                    path = self._log_path()
                    path.parent.mkdir(parents=True, exist_ok=True)
                    handle = path.open("a", encoding="utf-8", buffering=1)
                except OSError as exc:
                    emit(f"無法寫入日誌，畫面仍會顯示作業進度：{exc}")
            result = operation(cancel, emit)
        except BaseException as exc:
            event = AppEvent("error", name, {"message": redact_text(exc),
                                              "traceback": redact_text(traceback.format_exc())})
            if handle is not None:
                with contextlib.suppress(OSError):
                    handle.write(event.value["traceback"])
        else:
            event = AppEvent("finished", name, result)
        finally:
            if handle is not None:
                with contextlib.suppress(OSError):
                    handle.close()
            # Publish completion while holding the same lock as submit: no subsequent
            # job can have a start event reordered in front of this completion.
            with self._guard:
                self._busy = False
                self._cancel = None
                self._cancellable = False
                self._events.put(event)

    def cancel(self) -> bool:
        with self._guard:
            if not self._busy or not self._cancellable or self._cancel is None:
                return False
            self._cancel.set()
            return True

    def report_progress(self, name: str, done: int, total: int) -> None:
        """Workers report counts through the event queue, never through Tk."""
        self._events.put(AppEvent("progress", name, (done, total)))

    def request_excel_close(self, name: str, path: Path, cancel: threading.Event) -> bool:
        """Wait for a UI-thread response, retaining the worker and its export locks."""
        if cancel.is_set():
            return False
        request = ExcelCloseRequest(path)
        self._events.put(AppEvent("excel-locked", name, request))
        while not request.answered.wait(0.1):
            if cancel.is_set():
                request.respond(False)
                return False
        return request.retry and not cancel.is_set()

    @property
    def pause_requested(self) -> bool:
        with self._guard:
            return bool(self._cancel and self._cancel.pause_requested)

    def pause(self) -> bool:
        with self._guard:
            return bool(self._busy and self._cancel and self._cancel.pause())

    def resume(self) -> bool:
        with self._guard:
            return bool(self._busy and self._cancel and self._cancel.resume())

    def poll(self, limit: int = 250) -> list[AppEvent]:
        events: list[AppEvent] = []
        for _ in range(limit):
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                break
        return events

    def wait(self, timeout: float | None = None) -> bool:
        """Only for tests / non-Tk consumers; the GUI polls instead of joining."""
        with self._guard:
            thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return not self.busy
