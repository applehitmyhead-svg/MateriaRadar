from datetime import date

from feedstock.engine import ensure_series, plan_window
from test_engine import _spec


def test_fixed_history_start_only_applies_before_first_cursor(conn, monkeypatch):
    from feedstock import clock

    monkeypatch.setattr(clock, "today_in", lambda zone: date(2029, 9, 8))
    spec = _spec(adapter_config={"symbol": "BZ=F", "initial_since": "2021-01-01"},
                 lookback_days=62)
    series_id, _ = ensure_series(conn, spec)
    window = plan_window(conn, spec, series_id)
    assert window.start == date(2021, 1, 1)
    assert window.end == date(2029, 9, 8)
    conn.execute("UPDATE series SET cursor_obs_date='2029-09-02' WHERE series_id=?", (series_id,))
    window = plan_window(conn, spec, series_id)
    assert window.start == date(2029, 7, 2)
    assert window.end == date(2029, 9, 8)
    window = plan_window(conn, spec, series_id, since=date(2025, 8, 1), until=date(2025, 8, 31))
    assert window.start == date(2025, 8, 1)
    assert window.end == date(2025, 8, 31)
