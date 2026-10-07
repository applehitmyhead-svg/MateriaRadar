"""A local Tk calendar with limits supplied by the real chart history."""
from __future__ import annotations

import calendar
import tkinter as tk
from dataclasses import dataclass
from datetime import date, timedelta
from tkinter import ttk


@dataclass(frozen=True)
class DateBounds:
    first: date
    last: date

    def __post_init__(self):
        if self.first > self.last:
            raise ValueError("Empty date range")

    def clamp(self, day: date) -> date:
        return max(self.first, min(self.last, day))

    def months(self, year: int) -> tuple[int, ...]:
        if not self.first.year <= year <= self.last.year:
            return ()
        return tuple(range(self.first.month if year == self.first.year else 1,
                           (self.last.month if year == self.last.year else 12) + 1))

    def period(self, days: int) -> tuple[str, str]:
        return self.clamp(self.last - timedelta(days=days)).isoformat(), self.last.isoformat()

    def validate(self, start: str, end: str) -> None:
        a, b = date.fromisoformat(start), date.fromisoformat(end)
        if (a.isoformat(), b.isoformat()) != (start, end):
            raise ValueError("Invalid isoformat date")
        if a > b:
            raise ValueError("Start date must precede end date")
        if a < self.first or b > self.last:
            raise ValueError(f"Available dates: {self.first.isoformat()} – {self.last.isoformat()}")


class CalendarPopup(tk.Toplevel):
    def __init__(self, parent, bounds: DateBounds, selected: date, choose, tx):
        super().__init__(parent)
        self.withdraw()
        self.bounds, self.choose, self.tx = bounds, choose, tx
        self.selected = bounds.clamp(selected)
        self.title(tx("選擇日期", "Choose a date"))
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        body = ttk.Frame(self, padding=14, style="Card.TFrame")
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 10))
        self.previous = ttk.Button(head, text="‹", width=3, command=lambda: self.shift(-1))
        self.previous.pack(side="left")
        self.year = tk.StringVar(value=str(self.selected.year))
        self.month = tk.StringVar(value=f"{self.selected.month:02d}")
        ttk.Label(head, text=tx("年", "Year"), style="Card.TLabel").pack(side="left", padx=(8, 4))
        self.years = ttk.Combobox(head, textvariable=self.year, width=5, state="readonly",
                                  values=tuple(str(y) for y in range(bounds.first.year, bounds.last.year + 1)))
        self.years.pack(side="left")
        ttk.Label(head, text=tx("月", "Month"), style="Card.TLabel").pack(side="left", padx=(8, 4))
        self.months = ttk.Combobox(head, textvariable=self.month, width=3, state="readonly")
        self.months.pack(side="left")
        self.next = ttk.Button(head, text="›", width=3, command=lambda: self.shift(1))
        self.next.pack(side="right", padx=(8, 0))
        self.years.bind("<<ComboboxSelected>>", lambda _: self.render())
        self.months.bind("<<ComboboxSelected>>", lambda _: self.render())
        grid = ttk.Frame(body, style="Card.TFrame")
        grid.pack(fill="x")
        weekdays = tx("一 二 三 四 五 六 日", "Mon Tue Wed Thu Fri Sat Sun").split()
        for col, text in enumerate(weekdays):
            grid.columnconfigure(col, weight=1, uniform="day")
            ttk.Label(grid, text=text, anchor="center", style="Card.TLabel").grid(row=0, column=col, pady=(0, 5))
        self.days = []
        for cell in range(42):
            button = ttk.Button(grid, width=4)
            button.grid(row=cell // 7 + 1, column=cell % 7, padx=2, pady=2, sticky="ew")
            self.days.append(button)
        ttk.Label(body, text=tx(f"可用資料：{bounds.first} – {bounds.last}",
                                f"Available: {bounds.first} – {bounds.last}"),
                  style="Card.TLabel").pack(anchor="w", pady=(10, 0))
        self.bind("<Escape>", lambda _: self.destroy())
        self.render()
        self.update_idletasks()
        x, y = parent.winfo_rootx(), parent.winfo_rooty() + parent.winfo_height()
        x = max(0, min(x, self.winfo_screenwidth() - self.winfo_reqwidth()))
        y = max(0, min(y, self.winfo_screenheight() - self.winfo_reqheight()))
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        self.focus_set()

    def shift(self, offset):
        current = int(self.year.get()) * 12 + int(self.month.get()) - 1 + offset
        year, month = divmod(current, 12)
        if month + 1 not in self.bounds.months(year):
            return
        self.year.set(str(year))
        self.month.set(f"{month + 1:02d}")
        self.render()

    def render(self):
        year = int(self.year.get())
        allowed = self.bounds.months(year)
        month = max(allowed[0], min(allowed[-1], int(self.month.get())))
        self.month.set(f"{month:02d}")
        self.months.configure(values=tuple(f"{m:02d}" for m in allowed))
        self.previous.configure(state="disabled" if (year, month) == (self.bounds.first.year, self.bounds.first.month) else "normal")
        self.next.configure(state="disabled" if (year, month) == (self.bounds.last.year, self.bounds.last.month) else "normal")
        cells = [d for week in calendar.Calendar(firstweekday=0).monthdayscalendar(year, month) for d in week]
        cells += [0] * (42 - len(cells))
        for button, day in zip(self.days, cells, strict=True):
            value = date(year, month, day) if day else None
            enabled = value is not None and self.bounds.first <= value <= self.bounds.last
            button.configure(text=str(day) if day else "", state="normal" if enabled else "disabled",
                             style="Primary.TButton" if value == self.selected else "TButton",
                             command=lambda d=value: self.pick(d))

    def pick(self, day):
        if day is not None and self.bounds.first <= day <= self.bounds.last:
            self.choose(day.isoformat())
            if self.winfo_exists():
                self.destroy()


class DateEntry(ttk.Frame):
    def __init__(self, parent, variable, tx, command, *, style="TFrame"):
        super().__init__(parent, style=style)
        self.variable, self.tx, self.command = variable, tx, command
        self.bounds = None
        self.popup = None
        self.entry = ttk.Entry(self, textvariable=variable, width=11)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _: command())
        self.button = ttk.Button(self, text="▦", width=3, command=self.open, cursor="hand2")
        self.button.pack(side="left", padx=(2, 0))
        self.set_bounds(None)
        self.bind("<Destroy>", self._destroy, add=True)

    def set_bounds(self, bounds):
        if self.popup and self.popup.winfo_exists() and bounds != self.bounds:
            self.popup.destroy()
        self.bounds = bounds
        state = "normal" if bounds else "disabled"
        self.entry.configure(state=state)
        self.button.configure(state=state)

    def open(self):
        if not self.bounds:
            return None
        if self.popup and self.popup.winfo_exists():
            self.popup.lift()
            return self.popup
        try:
            selected = date.fromisoformat(self.variable.get())
        except ValueError:
            selected = self.bounds.last
        self.popup = CalendarPopup(self, self.bounds, selected, self._choose, self.tx)
        return self.popup

    def _choose(self, value):
        self.variable.set(value)
        self.command()

    def _destroy(self, event):
        if event.widget is self and self.popup and self.popup.winfo_exists():
            self.popup.destroy()
