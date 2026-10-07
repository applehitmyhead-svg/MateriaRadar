"""Calendar bounds, leap dates and selection controls, without third-party widgets."""
import tkinter as tk
from datetime import date, timedelta
from tkinter import ttk

import pytest

from feedstock.app.date_picker import CalendarPopup, DateBounds, DateEntry


def test_calendar_bounds_limit_year_month_day_and_period():
    bounds = DateBounds(date(2024, 2, 29), date(2026, 9, 30))
    assert bounds.months(2023) == bounds.months(2027) == ()
    assert bounds.months(2024) == tuple(range(2, 13))
    assert bounds.months(2025) == tuple(range(1, 13))
    assert bounds.months(2026) == tuple(range(1, 10))
    assert bounds.clamp(date(2024, 2, 28)) == date(2024, 2, 29)
    assert bounds.clamp(date(2026, 10, 1)) == date(2026, 9, 30)
    assert bounds.period(1095) == ("2024-02-29", "2026-09-30")
    bounds.validate("2024-02-29", "2026-09-30")
    for start, end in (("2024-02-28", "2026-09-30"), ("2024-02-29", "2026-10-01")):
        with pytest.raises(ValueError, match="Available dates"):
            bounds.validate(start, end)
    with pytest.raises(ValueError, match="precede"):
        bounds.validate("2026-09-30", "2024-02-29")
    with pytest.raises(ValueError):
        bounds.validate("2025-02-29", "2026-09-30")
    with pytest.raises(ValueError, match="Invalid isoformat"):
        bounds.validate("20240229", "20260930")


@pytest.fixture(scope="module")
def root():
    try:
        window = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk display not available: {exc}")
    window.withdraw()
    yield window
    window.destroy()


def test_popup_disables_outside_days_and_months_and_allows_leap_day(root):
    selected = []
    bounds = DateBounds(date(2024, 2, 29), date(2026, 9, 10))
    popup = CalendarPopup(root, bounds, bounds.first, selected.append, lambda zh, en: en)
    assert tuple(popup.years["values"]) == ("2024", "2025", "2026")
    assert str(popup.previous.cget("state")) == "disabled"
    assert [b.cget("text") for b in popup.days if not b.instate(("disabled",))] == ["29"]
    popup.shift(-1)
    assert popup.month.get() == "02"
    popup.year.set("2026")
    popup.month.set("12")
    popup.render()
    assert popup.month.get() == "09" and str(popup.next.cget("state")) == "disabled"
    assert [b.cget("text") for b in popup.days if not b.instate(("disabled",))] == [str(d) for d in range(1, 11)]
    popup.pick(bounds.last + timedelta(days=1))
    assert selected == [] and popup.winfo_exists()
    popup.year.set("2024")
    popup.month.set("02")
    popup.render()
    next(b for b in popup.days if b.cget("text") == "29").invoke()
    assert selected == ["2024-02-29"] and not popup.winfo_exists()


def test_date_entry_is_disabled_without_history_and_respects_changed_selection(root):
    value, changes = tk.StringVar(root, "2027-01-01"), []
    field = DateEntry(root, value, lambda zh, en: en, lambda: changes.append(value.get()))
    assert str(field.button.cget("state")) == "disabled" and field.entry.instate(("disabled",))
    assert field.open() is None
    bounds = DateBounds(date(2026, 9, 3), date(2026, 9, 7))
    field.set_bounds(bounds)
    popup = field.open()
    assert popup.selected == bounds.last
    popup.pick(bounds.first)
    assert value.get() == "2026-09-03" and changes == ["2026-09-03"]
    field.open()
    field.set_bounds(None)
    assert not field.popup.winfo_exists() and str(field.button.cget("state")) == "disabled"
    field.destroy()


def test_one_compact_calendar_toggles_and_dismisses_on_outside_click(root):
    root.deiconify()
    root.geometry("600x400+0+0")
    fields = [DateEntry(root, tk.StringVar(root, "2026-09-03"), lambda zh, en: en, lambda: None) for _ in range(4)]
    for field in fields:
        field.pack(side="left")
        field.set_bounds(DateBounds(date(2024, 2, 29), date(2026, 9, 7)))
    outside = ttk.Frame(root, width=80, height=100)
    outside.pack(side="left")
    outside.bind("<ButtonPress-1>", lambda _: "break")
    root.update()
    try:
        first = fields[0].open()
        root.update()
        assert first.winfo_width() < 310 and first.winfo_height() < 275
        assert first.winfo_rootx() >= root.winfo_rootx() and first.winfo_rooty() >= root.winfo_rooty()
        assert first.winfo_rootx() + first.winfo_width() <= root.winfo_rootx() + root.winfo_width()
        assert first.winfo_rooty() + first.winfo_height() <= root.winfo_rooty() + root.winfo_height()
        assert fields[0].open() is None and not first.winfo_exists()
        old = None
        for field in fields:
            popup = field.open()
            if old is not None:
                assert not old.winfo_exists()
            root.update()
            assert sum(bool(f.popup and f.popup.winfo_exists()) for f in fields) == 1
            old = popup
        # Inside clicks (including calendar navigation) must keep it open.
        popup.previous.event_generate("<ButtonPress-1>")
        root.update()
        assert popup.winfo_exists()
        # The actual application toplevel binding handles blank-page clicks.
        root.event_generate("<ButtonPress-1>", x=500, y=350)
        root.update()
        assert not popup.winfo_exists()
        popup = fields[0].open()
        outside.event_generate("<ButtonPress-1>", x=20, y=20)
        root.update()
        assert not popup.winfo_exists()
    finally:
        outside.destroy()
        for field in fields:
            field.destroy()
        root.withdraw()


def test_automatic_date_input_debounces_and_calendar_applies_without_a_button(root):
    root.deiconify()
    value, changes = tk.StringVar(root, "2026-09-03"), []
    field = DateEntry(root, value, lambda zh, en: en, lambda: changes.append(value.get()), auto_apply=True)
    field.pack()
    field.set_bounds(DateBounds(date(2026, 9, 1), date(2026, 9, 30)))
    root.update()
    field.entry.focus_force()
    root.update()
    try:
        field.entry.event_generate("<FocusOut>")
        assert changes == []  # Just moving focus cannot turn a preset into custom dates.
        for text in ("2026-09-0", "2026-09-07", "2026-09-08"):
            value.set(text)
            field.entry.event_generate("<KeyRelease>", keysym="8")
        assert changes == []
        done = tk.BooleanVar(root)
        root.after(550, lambda: done.set(True))
        root.wait_variable(done)
        assert changes == ["2026-09-08"]
        # Invalid/future dates cannot refresh the chart.
        for text in ("2026-09-", "2026-02-30", "2026-10-01", "20260908"):
            value.set(text)
            field.entry.event_generate("<KeyRelease>", keysym="8")
            field.entry.event_generate("<FocusOut>")
        assert changes == ["2026-09-08"] and field.entry.instate(("invalid",))
        value.set("2026-09-08")
        popup = field.open()
        popup.pick(date(2026, 9, 12))
        assert changes[-1] == "2026-09-12" and not field.entry.instate(("invalid",))
        field.entry.event_generate("<FocusOut>")
        assert changes.count("2026-09-12") == 1
    finally:
        field.destroy()
        root.withdraw()
