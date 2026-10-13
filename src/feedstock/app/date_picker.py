"""A local Tk calendar with limits supplied by the real chart history."""
from __future__ import annotations

import calendar
import tkinter as tk
from dataclasses import dataclass
from datetime import date, timedelta
from tkinter import ttk

from . import theme
from .controls import IconButton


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
        self.overrideredirect(True)
        style = ttk.Style(self)
        style.configure("Calendar.TButton", padding=(2, 2), font=theme.font(self, "Arial", 9))
        style.configure("Selected.Calendar.TButton", background=theme.PRIMARY, foreground=theme.ON_ACCENT)
        style.map("Selected.Calendar.TButton", background=[("active", theme.PRIMARY_HOVER)],
                  foreground=[("active", theme.WHITE)])
        style.map("Calendar.TButton", background=[("active", theme.BUTTON_HOVER)])
        style.configure("Calendar.TCombobox", padding=1, font=theme.font(self, "Arial", 9))
        body = ttk.Frame(self, padding=8, style="Card.TFrame", relief="solid", borderwidth=1)
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body, style="Card.TFrame")
        head.pack(fill="x", pady=(0, 5))
        self.previous = IconButton(head, kind="previous", size=16, command=lambda: self.shift(-1))
        self.previous.pack(side="left")
        self.year = tk.StringVar(value=str(self.selected.year))
        self.month = tk.StringVar(value=f"{self.selected.month:02d}")
        ttk.Label(head, text=tx("年", "Year"), style="Card.TLabel", font=theme.font(self, "Arial", 8)).pack(side="left", padx=(4, 2))
        self.years = ttk.Combobox(head, textvariable=self.year, width=5, state="readonly",
                                  style="Calendar.TCombobox", font=theme.font(self, "Arial", 9),
                                  values=tuple(str(y) for y in range(bounds.first.year, bounds.last.year + 1)))
        self.years.pack(side="left")
        ttk.Label(head, text=tx("月", "Month"), style="Card.TLabel", font=theme.font(self, "Arial", 8)).pack(side="left", padx=(4, 2))
        self.months = ttk.Combobox(head, textvariable=self.month, width=3, state="readonly",
                                   style="Calendar.TCombobox", font=theme.font(self, "Arial", 9))
        self.months.pack(side="left")
        self.next = IconButton(head, kind="next", size=16, command=lambda: self.shift(1))
        self.next.pack(side="right", padx=(4, 0))
        self.years.bind("<<ComboboxSelected>>", lambda _: self.render())
        self.months.bind("<<ComboboxSelected>>", lambda _: self.render())
        grid = ttk.Frame(body, style="Card.TFrame")
        grid.pack(fill="x")
        weekdays = tx("一 二 三 四 五 六 日", "Mon Tue Wed Thu Fri Sat Sun").split()
        for col, text in enumerate(weekdays):
            grid.columnconfigure(col, weight=1, uniform="day")
            ttk.Label(grid, text=text, anchor="center", style="Card.TLabel", font=theme.font(self, "Arial", 8)).grid(row=0, column=col, pady=(0, 3))
        self.days = []
        for cell in range(42):
            button = ttk.Button(grid, width=3, style="Calendar.TButton")
            button.grid(row=cell // 7 + 1, column=cell % 7, padx=1, pady=1, sticky="ew")
            self.days.append(button)
        ttk.Label(body, text=tx(f"可用資料：{bounds.first} – {bounds.last}",
                                f"Available: {bounds.first} – {bounds.last}"),
                  style="Card.TLabel", font=theme.font(self, "Arial", 8)).pack(anchor="w", pady=(5, 0))
        self.bind("<Escape>", lambda _: self.destroy())
        self.render()
        self.update_idletasks()
        root = parent.winfo_toplevel()
        left, top, right, bottom = 0, 0, self.winfo_screenwidth(), self.winfo_screenheight()
        if root.winfo_viewable():
            left, top = max(left, root.winfo_rootx()), max(top, root.winfo_rooty())
            right = min(right, root.winfo_rootx() + root.winfo_width())
            bottom = min(bottom, root.winfo_rooty() + root.winfo_height())
        width, height = self.winfo_reqwidth(), self.winfo_reqheight()
        x, y = parent.winfo_rootx(), parent.winfo_rooty() + parent.winfo_height() + 2
        if y + height > bottom:
            y = parent.winfo_rooty() - height - 2
        x = max(left, min(x, right - width))
        y = max(top, min(y, bottom - height))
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
                             style="Selected.Calendar.TButton" if value == self.selected else "Calendar.TButton",
                             command=lambda d=value: self.pick(d))

    def pick(self, day):
        if day is not None and self.bounds.first <= day <= self.bounds.last:
            self.choose(day.isoformat())
            if self.winfo_exists():
                self.destroy()


class CalendarSession:
    """One popup for all fields in an application window, dismissed by outside clicks."""

    def __init__(self, root):
        self.owner = None
        self.root = root
        self.tag = f"FeedstockCalendar{id(root)}"
        root.bind_class(self.tag, "<ButtonPress-1>", self._outside)
        root.bind("<Escape>", lambda _: self.close(), add=True)

    def _install(self, widget):
        # Dismiss BEFORE widget handlers, including tables that return 'break'.
        # Register again on opening to cover widgets created since the last popup.
        tags = widget.bindtags()
        if self.tag not in tags:
            widget.bindtags((self.tag, *tags))
        for child in widget.winfo_children():
            self._install(child)

    def close(self):
        if self.owner is not None:
            popup = self.owner.popup
            self.owner = None
            if popup is not None and popup.winfo_exists():
                popup.destroy()

    def _outside(self, event):
        if self.owner is not None:
            popup = self.owner.popup
            if (event.widget is self.owner.button or event.widget is popup
                    or (popup is not None and str(event.widget).startswith(str(popup) + "."))):
                return
            self.close()

    def toggle(self, owner):
        if self.owner is owner and owner.popup is not None and owner.popup.winfo_exists():
            self.close()
            return None
        self.close()
        self.owner = owner
        try:
            selected = date.fromisoformat(owner.variable.get())
        except ValueError:
            selected = owner.bounds.last
        owner.popup = CalendarPopup(owner, owner.bounds, selected, owner._choose, owner.tx)
        self._install(self.root)
        return owner.popup


class DateEntry(ttk.Frame):
    def __init__(self, parent, variable, tx, command, *, style="TFrame", auto_apply=False):
        super().__init__(parent, style=style)
        self.variable, self.tx, self.command = variable, tx, command
        self.auto_apply, self._apply_timer = auto_apply, None
        self._last_applied = None
        self.bounds = None
        self.popup = None
        root = self.winfo_toplevel()
        if not hasattr(root, "feedstock_calendars"):
            root.feedstock_calendars = CalendarSession(root)
        self.calendars = root.feedstock_calendars
        ttk.Style(self).configure("Date.TButton", padding=(3, 4), font=theme.font(self, "Arial", 10))
        ttk.Style(self).map("Date.TEntry", bordercolor=[("invalid", theme.DANGER)])
        self.entry = ttk.Entry(self, textvariable=variable, width=10, font=theme.font(self, "Arial", 9), style="Date.TEntry")
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", self._apply)
        if auto_apply:
            self.entry.bind("<KeyRelease>", self._schedule_apply)
            self.entry.bind("<<Paste>>", self._schedule_apply, add=True)
            self.entry.bind("<FocusOut>", self._apply)
        self.button = IconButton(self, kind="calendar", size=18, command=self.open)
        self.calendar_icon = self.button.normal_image
        self.button.pack(side="left", padx=(2, 0))
        self.set_bounds(None)
        self.bind("<Destroy>", self._destroy, add=True)

    def set_bounds(self, bounds):
        if bounds != self.bounds:
            self._cancel_apply()
            self._last_applied = None
        if self.popup and self.popup.winfo_exists() and bounds != self.bounds:
            self.popup.destroy()
        self.bounds = bounds
        state = "normal" if bounds else "disabled"
        self.entry.configure(state=state)
        self.entry.state(["!invalid"])
        self.button.configure(state=state)

    def open(self):
        if not self.bounds:
            return None
        return self.calendars.toggle(self)

    def _choose(self, value):
        self.variable.set(value)
        self._apply()

    def _schedule_apply(self, event=None):
        if event and event.keysym in {"Return", "Tab"}:
            return
        self._cancel_apply()
        self._apply_timer = self.after(400, self._apply)

    def _cancel_apply(self):
        if self._apply_timer:
            self.after_cancel(self._apply_timer)
            self._apply_timer = None

    def _apply(self, _event=None):
        if _event and _event.type == tk.EventType.FocusOut and not self._apply_timer:
            return
        self._cancel_apply()
        if self.auto_apply:
            try:
                day = date.fromisoformat(self.variable.get())
                valid = bool(self.bounds and self.bounds.first <= day <= self.bounds.last
                             and day.isoformat() == self.variable.get())
            except ValueError:
                valid = False
            self.entry.state(["!invalid" if valid else "invalid"])
            if not valid:
                return
            applied = self.bounds, self.variable.get()
            if applied == self._last_applied:
                return
            self._last_applied = applied
        self.command()

    def _destroy(self, event):
        if event.widget is self:
            self._cancel_apply()
            if self.popup and self.popup.winfo_exists():
                self.calendars.close()
