"""Editable daily time rows; no scheduler or filesystem calls on the UI thread."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from .. import settings
from .i18n import tr

TIME_OPTIONS = tuple(f"{hour:02d}:{minute:02d}" for hour in range(24) for minute in range(0, 60, 15))


class ScheduleRow(ttk.Frame):
    def __init__(self, master: ttk.Frame, time: str, enabled: bool,
                 remove: Callable[[ScheduleRow], None]) -> None:
        super().__init__(master)
        self.time = tk.StringVar(self, value=time)
        self.enabled = tk.BooleanVar(self, value=enabled)
        self.toggle_label = tk.StringVar(self)
        self.remove_button = ttk.Button(self, text="−", width=3, command=lambda: remove(self))
        self.remove_button.pack(side="left", padx=(0, 10))
        self.combo = ttk.Combobox(self, textvariable=self.time, values=TIME_OPTIONS,
                                  state="normal", width=10, height=8)
        self.combo.pack(side="left", fill="x", expand=True)
        self.toggle = ttk.Checkbutton(self, textvariable=self.toggle_label, variable=self.enabled,
                                      style="Large.TCheckbutton", cursor="hand2")
        self.toggle.pack(side="right", padx=(16, 0))
        self.enabled.trace_add("write", self._label)
        self._label()

    def _label(self, *_args) -> None:
        self.toggle_label.set(tr("啟用") if self.enabled.get() else tr("停用"))


class ScheduleEditor(ttk.Frame):
    def __init__(self, master: ttk.Frame, preferences: settings.Settings) -> None:
        super().__init__(master)
        self.rows: list[ScheduleRow] = []
        self.time_rows = ttk.Frame(self)
        self.time_rows.pack(fill="x")
        self.add_button = ttk.Button(self, text="+ " + tr("新增時間"), command=self.add)
        self.add_button.pack(anchor="w", pady=(6, 0))
        for time, enabled in zip(preferences.schedule_times, preferences.schedule_enabled, strict=True):
            self._append(time, enabled)

    def values(self) -> tuple[tuple[str, ...], tuple[bool, ...]]:
        return (tuple(row.time.get().strip() for row in self.rows),
                tuple(row.enabled.get() for row in self.rows))

    def _append(self, time: str, enabled: bool = True) -> None:
        row = ScheduleRow(self.time_rows, time, enabled, self.remove)
        row.pack(fill="x", pady=3)
        self.rows.append(row)
        self._limits()

    def _limits(self) -> None:
        self.add_button.state(["disabled"] if len(self.rows) >= settings.MAX_SCHEDULE_TIMES else ["!disabled"])
        for row in self.rows:
            row.remove_button.state(["disabled"] if len(self.rows) == 1 else ["!disabled"])

    def add(self) -> None:
        if len(self.rows) >= settings.MAX_SCHEDULE_TIMES:
            return
        self._append(settings.next_schedule_time(self.values()[0]))
        self.rows[-1].combo.focus_set()

    def remove(self, row: ScheduleRow) -> None:
        if len(self.rows) <= 1 or row not in self.rows:
            return
        self.rows.remove(row)
        row.destroy()
        self._limits()
