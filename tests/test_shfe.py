"""SHFE / INE adapter tests.

Two real payloads drive these: the 2026-08-26 file (session closed, settlement
published) and the 2026-08-27 file (session open, settlement fields still empty). The
pair is exactly the situation the revision chain exists for.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock import fold
from feedstock.errors import ParseError
from feedstock.model import Obs, Window
from feedstock.sources.shfe_daily import ShfeDaily

WINDOW = Window(date(2026, 8, 17), date(2026, 8, 27))
SETTLED = "shfe_daily_ine_20260826.json"      # settlement published
UNSETTLED = "shfe_daily_ine_20260827.json"    # session still open


def _parse(fixture: str, **conf):
    conf_obj = cfg(**conf)
    return ShfeDaily("cn.fut.ine.crude", conf_obj).parse(
        make_response(load_fixture(fixture)), WINDOW, conf_obj)


def test_reads_settlement_for_a_closed_session():
    batch = _parse(SETTLED, exchange="ine", product="sc", field="settle", unit="CNY/bbl")
    assert batch.observations
    assert all(o.status == "ok" for o in batch.observations)
    assert all(o.unit == "CNY/bbl" for o in batch.observations)
    assert batch.observations[0].obs_date == date(2026, 8, 26)
    # The front contract's settlement, as published.
    front = next(o for o in batch.observations if o.point_key == "2026-10")
    assert front.value == Decimal("564.5")
    # High and low ride along on the same row rather than becoming separate series.
    assert front.high is not None and front.low is not None


def test_open_session_yields_no_quote_not_a_fabricated_price():
    """Settlement is published after the close; before it, there is genuinely no price.

    Storing no_quote here (rather than skipping, or inventing a close) is what lets the
    afternoon run record an honest revision when the number appears.
    """
    batch = _parse(UNSETTLED, exchange="ine", product="sc", field="settle")
    assert batch.observations
    assert all(o.status == "no_quote" for o in batch.observations)
    assert all(o.value is None for o in batch.observations)
    assert batch.observations[0].obs_date == date(2026, 8, 27)


def test_obs_date_comes_from_the_payloads_own_report_date():
    """Never from the date we asked for — the file is the authority on what it contains."""
    for fixture, expected in ((SETTLED, date(2026, 8, 26)), (UNSETTLED, date(2026, 8, 27))):
        batch = _parse(fixture, exchange="ine", product="sc")
        assert {o.obs_date for o in batch.observations} == {expected}


def test_tas_and_subtotal_rows_are_excluded():
    """'sc_tas' is a different instrument and '小计' is a subtotal, not a contract."""
    batch = _parse(SETTLED, exchange="ine", product="sc")
    assert all(len(o.point_key) == 7 and o.point_key[4] == "-" for o in batch.observations)
    # sc_f has more contracts than sc_tas; if TAS leaked in we would see duplicates.
    assert len({o.point_key for o in batch.observations}) == len(batch.observations)


def test_shfe_host_products_parse_too():
    batch = ShfeDaily("cn.fut.shfe.fuel_oil", cfg(exchange="shfe", product="fu")).parse(
        make_response(load_fixture("shfe_daily_shfe_20260826.json")), WINDOW,
        cfg(exchange="shfe", product="fu", field="settle", unit="CNY/MT"))
    assert batch.observations
    assert all(o.status == "ok" for o in batch.observations)
    assert all(o.currency == "CNY" for o in batch.observations)


def test_absent_product_is_history_not_error():
    """Fuel oil was delisted until 2018-07-16; mid-2018 files genuinely lack fu_f.

    Regression: raising here failed a ten-year backfill at the listing gap. A typo'd
    product now yields no_data on every file instead, which `status` surfaces.
    """
    conf = cfg(exchange="ine", product="zzz")
    batch = ShfeDaily("x", conf).parse(make_response(load_fixture(SETTLED)), WINDOW, conf)
    assert batch.observations == ()


def test_unknown_exchange_is_rejected_at_plan_time():
    conf = cfg(exchange="nasdaq", product="sc")
    with pytest.raises(ParseError, match="unknown exchange"):
        ShfeDaily("x", conf).plan(WINDOW, conf)


def test_plan_skips_weekends_and_uses_the_right_host():
    conf = cfg(exchange="ine", product="sc")
    requests = ShfeDaily("x", conf).plan(Window(date(2026, 8, 24), date(2026, 8, 30)), conf)
    assert len(requests) == 5                     # Mon-Fri only
    assert all("www.ine.com.cn" in r.url for r in requests)
    assert requests[0].request_key == "ine:20260824"

    shfe = ShfeDaily("x", cfg(exchange="shfe", product="fu")).plan(
        Window(date(2026, 8, 24), date(2026, 8, 24)), cfg(exchange="shfe", product="fu"))
    assert "www.shfe.com.cn" in shfe[0].url


@pytest.mark.parametrize(("delivery", "expected"), [("2609", "2026-09"), ("2712", "2027-12")])
def test_delivery_month_is_four_digits_here(delivery, expected):
    """YYMM upstream — unlike CZCE's three-digit form, which needs decade inference."""
    assert ShfeDaily._delivery_month(delivery) == expected


@pytest.mark.parametrize("bad", ["610", "26139", "2613"])
def test_bad_delivery_month_raises(bad):
    with pytest.raises(ParseError):
        ShfeDaily._delivery_month(bad)


def test_no_quote_then_settlement_becomes_a_revision(conn):
    """The end-to-end scenario: morning run stores no_quote, afternoon run fills it in.

    The morning's 'we did not know yet' must survive as history rather than being
    overwritten as though we had always known the settlement.
    """
    conn.execute(
        "INSERT INTO series(series_key, source_type, display_name, created_utc)"
        " VALUES('cn.fut.ine.crude','shfe_daily','sc',datetime('now'))")
    series_id = conn.execute("SELECT series_id FROM series").fetchone()[0]
    conn.execute(
        "INSERT INTO series_version(series_id, version, unit, currency, tz, frequency,"
        " decimals, config_json, config_hash, valid_from_utc)"
        " VALUES(?,1,'CNY/bbl','CNY','Asia/Shanghai','B',2,'{}','h',datetime('now'))",
        (series_id,))
    sv_id = conn.execute("SELECT sv_id FROM series_version").fetchone()[0]
    conn.execute(
        "INSERT INTO run(mode, trigger, started_utc, status, argv, host, pid, code_version)"
        " VALUES('ingest','cli',datetime('now'),'running','','h',1,'t')")

    def fetch_row(n):
        conn.execute(
            "INSERT INTO fetch(run_id, series_id, sv_id, request_key, window_start, window_end,"
            " host, url_redacted, started_utc, finished_utc, outcome)"
            " VALUES(1,?,?,?,'2026-08-27','2026-08-27','h','u',datetime('now'),datetime('now'),'ok')",
            (series_id, sv_id, f"ine:2026082{n}"))
        return conn.execute("SELECT MAX(fetch_id) FROM fetch").fetchone()[0]

    day = date(2026, 8, 27)
    morning = _parse(UNSETTLED, exchange="ine", product="sc")
    front = [o for o in morning.observations if o.point_key == "2026-10"]
    assert front and front[0].status == "no_quote"

    def apply(observations, knowledge, fid):
        return fold.apply_batch(
            conn, series_id=series_id, series_key="cn.fut.ine.crude", sv_id=sv_id,
            unit="CNY/bbl", currency="CNY", decimals=2, parser_version="1",
            observations=observations, fetch_id=fid, knowledge_utc=knowledge,
            blob_sha256=None)

    apply(list(front), datetime(2026, 8, 27, 2, 0, tzinfo=UTC), fetch_row(7))
    stats = apply([Obs(day, Decimal("571.30"), "571.3", point_key="2026-10")],
                  datetime(2026, 8, 27, 9, 0, tzinfo=UTC), fetch_row(8))

    assert stats.revised == 1 and stats.new == 0
    rows = conn.execute(
        "SELECT revision, status, value_text, known_to_utc FROM observation ORDER BY revision"
    ).fetchall()
    assert [(r["revision"], r["status"]) for r in rows] == [(0, "no_quote"), (1, "ok")]
    assert rows[0]["known_to_utc"] is not None, "the 'not yet published' interval must close"
    assert rows[1]["value_text"] == "571.3"


def test_empty_settlement_is_not_read_as_zero():
    """A blank field means 'no price', and zero is a price. Conflating them is a silent lie."""
    raw = json.loads(load_fixture(UNSETTLED).decode("utf-8-sig"))
    assert any(str(r.get("SETTLEMENTPRICE", "")).strip() == ""
               for r in raw["o_curinstrument"]), "fixture should contain blank settlements"
    batch = _parse(UNSETTLED, exchange="ine", product="sc")
    assert all(o.value != Decimal(0) for o in batch.observations)
    assert all(o.value is None for o in batch.observations)
