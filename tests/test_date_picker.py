"""Calendar bounds, leap dates and selection controls, without third-party widgets."""
import tkinter as tk
from datetime import date, timedelta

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
    assert popup.previous.instate(("disabled",))
    assert [b.cget("text") for b in popup.days if not b.instate(("disabled",))] == ["29"]
    popup.shift(-1)
    assert popup.month.get() == "02"
    popup.year.set("2026")
    popup.month.set("12")
    popup.render()
    assert popup.month.get() == "09" and popup.next.instate(("disabled",))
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
    assert field.button.instate(("disabled",)) and field.entry.instate(("disabled",))
    assert field.open() is None
    bounds = DateBounds(date(2026, 9, 3), date(2026, 9, 7))
    field.set_bounds(bounds)
    popup = field.open()
    assert popup.selected == bounds.last
    popup.pick(bounds.first)
    assert value.get() == "2026-09-03" and changes == ["2026-09-03"]
    field.open()
    field.set_bounds(None)
    assert not field.popup.winfo_exists() and field.button.instate(("disabled",))
