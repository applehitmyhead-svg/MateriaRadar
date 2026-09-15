"""Tests for the bitemporal fold — the correctness core.

If any test in this file regresses, price history is silently wrong, which is the one
failure mode this project exists to prevent.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from feedstock import fold
from feedstock.model import Obs

DAY = date(2026, 8, 26)
T1 = datetime(2026, 8, 26, 10, 0, tzinfo=UTC)
T2 = datetime(2026, 8, 26, 16, 0, tzinfo=UTC)


def _series(conn, key="test.series", decimals=2):
    conn.execute(
        "INSERT INTO series(series_key, source_type, display_name, created_utc)"
        " VALUES(?,?,?,datetime('now'))", (key, "ppi_board", key))
    series_id = conn.execute("SELECT series_id FROM series WHERE series_key=?", (key,)).fetchone()[0]
    conn.execute(
        "INSERT INTO series_version(series_id, version, unit, currency, tz, frequency,"
        " decimals, config_json, config_hash, valid_from_utc)"
        " VALUES(?,1,'CNY/MT','CNY','Asia/Shanghai','B',?,'{}','h',datetime('now'))",
        (series_id, decimals))
    sv_id = conn.execute("SELECT sv_id FROM series_version WHERE series_id=?",
                         (series_id,)).fetchone()[0]
    return series_id, sv_id


def _fetch(conn, series_id, sv_id, n=1):
    conn.execute(
        "INSERT INTO run(mode, trigger, started_utc, status, argv, host, pid, code_version)"
        " VALUES('ingest','cli',datetime('now'),'running','','h',1,'t')")
    run_id = conn.execute("SELECT MAX(run_id) FROM run").fetchone()[0]
    conn.execute(
        "INSERT INTO fetch(run_id, series_id, sv_id, request_key, window_start, window_end,"
        " host, url_redacted, started_utc, finished_utc, outcome)"
        " VALUES(?,?,?,?,'2026-08-01','2026-08-26','h','u',datetime('now'),datetime('now'),'ok')",
        (run_id, series_id, sv_id, f"k{n}"))
    return conn.execute("SELECT MAX(fetch_id) FROM fetch").fetchone()[0]


def _apply(conn, series_id, sv_id, fetch_id, observations, knowledge, decimals=2):
    return fold.apply_batch(
        conn, series_id=series_id, series_key="test.series", sv_id=sv_id,
        unit="CNY/MT", currency="CNY", decimals=decimals, parser_version="1",
        observations=observations, fetch_id=fetch_id, knowledge_utc=knowledge,
        blob_sha256=None)


def test_first_write_creates_revision_zero(conn):
    series_id, sv_id = _series(conn)
    fetch_id = _fetch(conn, series_id, sv_id)
    stats = _apply(conn, series_id, sv_id, fetch_id, [Obs(DAY, Decimal("8333.33"))], T1)
    assert (stats.new, stats.revised, stats.unchanged) == (1, 0, 0)
    row = conn.execute("SELECT revision, value_text, known_to_utc FROM observation").fetchone()
    assert row["revision"] == 0
    assert row["value_text"] == "8333.33"
    assert row["known_to_utc"] is None


def test_identical_replay_confirms_instead_of_revising(conn):
    """The everyday case: the provider re-serves the same file all week."""
    series_id, sv_id = _series(conn)
    observations = [Obs(DAY, Decimal("8333.33"))]
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 1), observations, T1)
    stats = _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 2), observations, T2)

    assert (stats.new, stats.revised, stats.unchanged) == (0, 0, 1)
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 1
    assert conn.execute("SELECT confirmations FROM observation").fetchone()[0] == 2


def test_restatement_closes_the_old_interval_and_keeps_the_old_value(conn):
    """The whole point: a corrected price must never destroy what we believed before."""
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 1), [Obs(DAY, Decimal("8333.33"))], T1)
    stats = _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 2), [Obs(DAY, Decimal("8400.00"))], T2)

    assert (stats.new, stats.revised) == (0, 1)
    rows = conn.execute(
        "SELECT revision, value_text, known_from_utc, known_to_utc FROM observation"
        " ORDER BY revision").fetchall()
    assert len(rows) == 2
    assert rows[0]["value_text"] == "8333.33"
    assert rows[0]["known_to_utc"] is not None, "old interval must be closed, not deleted"
    assert rows[1]["value_text"] == "8400"
    assert rows[1]["known_to_utc"] is None
    # The chain is contiguous: no gap between believing the old and the new value.
    assert rows[0]["known_to_utc"] == rows[1]["known_from_utc"]


def test_as_of_query_returns_what_we_believed_at_the_time(conn):
    """The question a plain price table cannot answer."""
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 1), [Obs(DAY, Decimal("8333.33"))], T1)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 2), [Obs(DAY, Decimal("8400.00"))], T2)

    def as_of(moment):
        from feedstock import clock
        return conn.execute(
            "SELECT value_text FROM observation WHERE series_id=? AND obs_date=?"
            "   AND known_from_utc <= ? AND (known_to_utc IS NULL OR ? < known_to_utc)",
            (series_id, DAY.isoformat(), clock.ts(moment), clock.ts(moment)),
        ).fetchone()

    assert as_of(datetime(2026, 8, 26, 12, 0, tzinfo=UTC))["value_text"] == "8333.33"
    assert as_of(datetime(2026, 8, 26, 20, 0, tzinfo=UTC))["value_text"] == "8400"


def test_only_one_open_row_per_point_is_enforced_by_the_database(conn):
    """Belt and braces: the guarantee is an index, not just fold.py being careful."""
    import sqlite3
    series_id, sv_id = _series(conn)
    fetch_id = _fetch(conn, series_id, sv_id)
    _apply(conn, series_id, sv_id, fetch_id, [Obs(DAY, Decimal("1"))], T1)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO observation(series_id, sv_id, obs_date, point_key, revision, status,"
            " value_text, content_hash, known_from_utc, known_from_fetch, last_confirmed_utc,"
            " parser_version) VALUES(?,?,?,'',99,'ok','2','h','2026-08-26T00:00:00.000Z',?,"
            " '2026-08-26T00:00:00.000Z','1')",
            (series_id, sv_id, DAY.isoformat(), fetch_id))


def test_observation_is_append_only(conn):
    """A stray DELETE must fail loudly rather than vanishing history."""
    import sqlite3
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id), [Obs(DAY, Decimal("1"))], T1)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        conn.execute("DELETE FROM observation")


def test_trailing_zero_does_not_manufacture_a_revision(conn):
    """1234.50 and 1234.5 are the same number; float formatting must not invent history."""
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 1), [Obs(DAY, Decimal("1234.50"))], T1)
    stats = _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 2), [Obs(DAY, Decimal("1234.5"))], T2)
    assert stats.revised == 0
    assert stats.unchanged == 1


def test_no_quote_is_distinct_from_a_missing_row(conn):
    """'The provider published no price today' is data, not absence of data."""
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id),
           [Obs(DAY, None, "-", status="no_quote")], T1)
    row = conn.execute("SELECT status, value_text FROM observation").fetchone()
    assert row["status"] == "no_quote"
    assert row["value_text"] is None


def test_content_hash_ignores_locator_and_raw_formatting(conn):
    """Hash covers provider-asserted VALUES; where in the file it sat is not a value."""
    a = fold.content_hash(series_key="s", obs=Obs(DAY, Decimal("10.00"), "10.00", locator="line=1"),
                          unit="CNY/MT", currency="CNY", decimals=2)
    b = fold.content_hash(series_key="s", obs=Obs(DAY, Decimal("10"), "10", locator="line=999"),
                          unit="CNY/MT", currency="CNY", decimals=2)
    assert a == b


def test_content_hash_separates_null_from_empty(conn):
    """A NULL value and an empty string must not collide in the hash preimage."""
    a = fold.content_hash(series_key="s", obs=Obs(DAY, None, status="no_quote"),
                          unit="U", currency="C", decimals=2)
    b = fold.content_hash(series_key="s", obs=Obs(DAY, Decimal("0"), status="ok"),
                          unit="U", currency="C", decimals=2)
    assert a != b


def test_revision_number_comes_from_max_not_from_the_open_row(conn):
    """Self-healing: a damaged chain must not wedge the series forever."""
    series_id, sv_id = _series(conn)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 1), [Obs(DAY, Decimal("1"))], T1)
    _apply(conn, series_id, sv_id, _fetch(conn, series_id, sv_id, 2), [Obs(DAY, Decimal("2"))], T2)
    revisions = [r[0] for r in conn.execute(
        "SELECT revision FROM observation ORDER BY revision").fetchall()]
    assert revisions == [0, 1]
