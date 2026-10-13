"""Editable daily time rows; no scheduler or filesystem calls on the UI thread."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from .. import settings
from .controls import AddTimeButton, Switch, remove_button

TIME_OPTIONS = tuple(f"{hour:02d}:{minute:02d}" for hour in range(24) for minute in range(0, 60, 15))


class ScheduleRow(ttk.Frame):
    def __init__(self, master: ttk.Frame, time: str, enabled: bool,
                 remove: Callable[[ScheduleRow], None], hint: str = "") -> None:
        super().__init__(master)
        self.time = tk.StringVar(self, value=time)
        self.enabled = tk.BooleanVar(self, value=enabled)
        self.combo = ttk.Combobox(self, textvariable=self.time, values=TIME_OPTIONS,
                                  state="normal", width=5, height=8)
        self.combo.pack(side="left")
        self.remove_button = remove_button(self, lambda: remove(self))
        self.remove_button.configure(padx=2, pady=0)
        self.remove_button.pack(side="left", padx=(10, 0))
        self.toggle = Switch(self, variable=self.enabled)
        self.toggle.pack(side="right")
        self.hint = ttk.Label(self, text=hint, style="Muted.TLabel", justify="left", wraplength=280)
        self.hint.bind("<Configure>", lambda event: self.hint.configure(wraplength=max(80, event.width)))


class ScheduleEditor(ttk.Frame):
    def __init__(self, master: ttk.Frame, preferences: settings.Settings, *, hint: str = "") -> None:
        super().__init__(master)
        self.rows: list[ScheduleRow] = []
        self.hint_text = hint
        self.time_rows = ttk.Frame(self)
        self.time_rows.pack(fill="x")
        self.add_button = AddTimeButton(self, command=self.add)
        self.add_button.pack(anchor="w", pady=(6, 0))
        for time, enabled in zip(preferences.schedule_times, preferences.schedule_enabled, strict=True):
            self._append(time, enabled)

    def set_values(self, preferences: settings.Settings) -> None:
        for row in self.rows:
            row.destroy()
        self.rows.clear()
        for time, enabled in zip(preferences.schedule_times, preferences.schedule_enabled, strict=True):
            self._append(time, enabled)

    def values(self) -> tuple[tuple[str, ...], tuple[bool, ...]]:
        return (tuple(row.time.get().strip() for row in self.rows),
                tuple(row.enabled.get() for row in self.rows))

    def _append(self, time: str, enabled: bool = True) -> None:
        row = ScheduleRow(self.time_rows, time, enabled, self.remove, self.hint_text)
        row.pack(fill="x", pady=3)
        self.rows.append(row)
        self._limits()

    def _limits(self) -> None:
        self.add_button.set_enabled(len(self.rows) < settings.MAX_SCHEDULE_TIMES)
        for row in self.rows:
            row.remove_button.configure(state="disabled" if len(self.rows) == 1 else "normal")
            if self.hint_text and row is self.rows[-1]:
                row.hint.pack(side="left", fill="x", expand=True, padx=(8, 8), before=row.toggle)
            else:
                row.hint.pack_forget()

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
