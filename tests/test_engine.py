"""Engine tests: dry-run purity, error isolation, and cursor discipline.

These use a fake transport so no test ever touches the network.
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from feedstock.archive import sha256_of
from feedstock.config import Config, SeriesSpec
from feedstock.engine import Engine
from feedstock.errors import FetchError
from feedstock.model import Response
from feedstock.transport import Attempt

YAHOO_BODY = b"""{"chart":{"result":[{"meta":{"currency":"USD",
"exchangeTimezoneName":"America/New_York"},"timestamp":[1787752800],
"indicators":{"quote":[{"close":[86.89],"high":[87.5],"low":[86.0]}]}}],"error":null}}"""


class FakeTransport:
    """Serves canned bytes and records what was asked for."""

    def __init__(self, body: bytes = YAHOO_BODY, *, fail: bool = False) -> None:
        self.body = body
        self.fail = fail
        self.calls: list[str] = []
        self.conditional: list[tuple[str | None, str | None]] = []

    def fetch(self, request, *, etag=None, last_modified=None):
        self.calls.append(request.request_key)
        self.conditional.append((etag, last_modified))
        if self.fail:
            raise FetchError("provider is down", kind="network_error", retryable=True)
        response = Response(
            request=request, status=200,
            headers={"ETag": '"abc123"', "Content-Type": "application/json"},
            body=self.body, sha256=sha256_of(self.body),
            finished_utc=datetime(2026, 8, 26, 12, 0, tzinfo=UTC),
        )
        attempt = Attempt(1, "2026-08-26T12:00:00.000Z", "2026-08-26T12:00:00.000Z",
                          10, 200, "ok")
        return response, [attempt]


def test_a_missing_fred_series_is_failure_not_a_market_holiday(conn):
    class Missing:
        def fetch(self, request, **kwargs):
            raise FetchError("Series not found", kind="http_404", retryable=False)
    spec = _spec("intl.test.fred", source="fred_csv", adapter_config={"fred_id": "MISSING"})
    result = _engine(conn, Missing(), [spec]).ingest([spec])
    assert result.series[0].status == "failed"
    assert conn.execute("SELECT last_success_utc FROM series WHERE series_key=?", (spec.key,)).fetchone()[0] is None


def _spec(key="intl.fut.brent", **overrides) -> SeriesSpec:
    base = dict(
        key=key, source="yahoo_chart", display_name=key, unit="USD/bbl", currency="USD",
        quantity_unit="bbl", tz="America/New_York", frequency="B", decimals=4,
        price_type="assessment", active=True, lookback_days=3,
        adapter_config={"symbol": "BZ=F", "field": "close"},
    )
    base.update(overrides)
    return SeriesSpec(**base)


def _engine(conn, transport, specs):
    return Engine(conn, Config(specs, {}), transport=transport)


def test_dry_run_writes_nothing_at_all(conn):
    """A dry run must leave no trace — not even an ETag.

    Regression: the ETag written during a dry run made the next real run receive 304 Not
    Modified, so the dry run silently cost the data it was meant to preview.
    """
    transport = FakeTransport()
    spec = _spec()
    outcome = _engine(conn, transport, [spec]).ingest(
        [spec], since=date(2026, 8, 25), until=date(2026, 8, 26), dry_run=True)

    assert outcome.status == "ok"
    assert outcome.series[0].stats.new > 0, "a dry run should still report what it would write"

    for table in ("observation", "fetch", "blob", "source_cursor", "parse_result"):
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert count == 0, f"dry run wrote {count} rows to {table}"

    assert conn.execute("SELECT cursor_obs_date FROM series").fetchone()[0] is None


def test_dry_run_is_recorded_as_a_check_not_an_ingest(conn):
    transport = FakeTransport()
    spec = _spec()
    outcome = _engine(conn, transport, [spec]).ingest([spec], dry_run=True)
    mode = conn.execute("SELECT mode FROM run WHERE run_id = ?", (outcome.run_id,)).fetchone()[0]
    assert mode == "check"


def test_dry_run_then_real_run_still_stores_the_data(conn):
    """The end-to-end shape of the regression."""
    transport = FakeTransport()
    spec = _spec()
    engine = _engine(conn, transport, [spec])
    engine.ingest([spec], dry_run=True)
    engine.ingest([spec])

    stored = conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0]
    assert stored > 0, "the real run after a dry run must still store observations"
    # The real run must not have been handed a conditional header by the dry run.
    assert transport.conditional[-1] == (None, None)


class ConditionalListingTransport:
    """An unchanged listing spans two months; articles are fetched only by follow()."""

    def __init__(self):
        self.calls = []

    def fetch(self, request, *, etag=None, last_modified=None):
        self.calls.append((request.request_key, etag, last_modified))
        finished = datetime(2026, 9, 8, tzinfo=UTC)
        if etag is not None or last_modified is not None:
            return None, [Attempt(1, finished.isoformat(), finished.isoformat(),
                                  1, 304, "not_modified")]
        if request.request_key.startswith("cng:list:"):
            body = """<a href="https://jiage.cngold.org/c/2025-08-01/c10000001.html">磷酸一铵</a>
                <a href="https://jiage.cngold.org/c/2025-09-01/c10000002.html">磷酸一铵</a>""".encode()
        else:
            body = """<table><tr><th>产品价格</th></tr><tr><td>磷酸一铵</td>
                <td>55%粉状</td><td>3400.00</td><td>元/吨</td></tr></table>""".encode()
        response = Response(request, 200, {"ETag": '"unchanged"'}, body, sha256_of(body), finished)
        return response, [Attempt(1, finished.isoformat(), finished.isoformat(), 1, 200, "ok")]


def _conditional_listing_spec():
    return _spec(key="fert.cn.spot.map_cngold", source="cngold_price", unit="CNY/MT",
                 currency="CNY", quantity_unit="MT", tz="Asia/Shanghai", decimals=2,
                 adapter_config={"section": "linsuanyian", "list_id": "4347", "max_pages": 1,
                                 "daily": True, "title_match": "磷酸一铵", "grade_match": "55%粉状"})


@pytest.mark.parametrize("mode", ["backfill", "ingest"])
def test_explicit_months_revisit_unchanged_listing_to_follow_each_month(conn, mode):
    """A shared listing cursor must not make month two return 304 before follow()."""
    spec = _conditional_listing_spec()
    transport = ConditionalListingTransport()
    engine = _engine(conn, transport, [spec])
    for start, end in ((date(2025, 8, 1), date(2025, 8, 31)),
                       (date(2025, 9, 1), date(2025, 9, 30))):
        outcome = engine.ingest([spec], mode=mode, since=start, until=end)
        assert outcome.status == "ok"
        assert outcome.series[0].stats.new == 1
    assert [row[0] for row in conn.execute("SELECT obs_date FROM observation ORDER BY obs_date")] == [
        "2025-08-01", "2025-09-01"]
    assert [key for key, _, _ in transport.calls if key.startswith("cng:post:")] == [
        "cng:post:2025-08-01", "cng:post:2025-09-01"]
    assert all(etag is None and modified is None for _, etag, modified in transport.calls)


@pytest.mark.parametrize(("options", "conditional"), [
    ({}, True), ({"mode": "backfill"}, False),
    ({"since": date(2025, 8, 1)}, False), ({"until": date(2025, 9, 30)}, False),
])
def test_only_ordinary_incremental_ingest_retains_conditional_requests(
        conn, monkeypatch, options, conditional):
    from feedstock import clock

    monkeypatch.setattr(clock, "today_in", lambda tz: date(2025, 9, 30))
    spec = _conditional_listing_spec()
    transport = ConditionalListingTransport()
    engine = _engine(conn, transport, [spec])
    engine.ingest([spec])  # Establish validators through an ordinary incremental run.
    cursors = [tuple(row) for row in conn.execute("SELECT * FROM source_cursor ORDER BY request_key")]
    transport.calls.clear()
    outcome = engine.ingest([spec], **options)
    assert outcome.status == "ok"
    if conditional:
        assert transport.calls == [("cng:list:linsuanyian:1", '"unchanged"', None)]
        assert outcome.series[0].status == "not_modified"
    else:
        assert all(etag is None and modified is None for _, etag, modified in transport.calls)
        assert outcome.series[0].stats.unchanged > 0
        assert [tuple(row) for row in conn.execute(
            "SELECT * FROM source_cursor ORDER BY request_key")] == cursors


def test_old_month_fetch_does_not_hide_new_articles_from_next_incremental_run(conn, monkeypatch):
    """Historical follow only visits August; its ETag must not suppress September."""
    from feedstock import clock

    monkeypatch.setattr(clock, "today_in", lambda tz: date(2025, 9, 30))
    spec = _conditional_listing_spec()
    transport = ConditionalListingTransport()
    engine = _engine(conn, transport, [spec])
    historical = engine.ingest([spec], mode="backfill",
                               since=date(2025, 8, 1), until=date(2025, 8, 31))
    assert historical.series[0].stats.new == 1
    assert conn.execute("SELECT COUNT(*) FROM source_cursor").fetchone()[0] == 0
    # Original response validators remain in the fetch ledger for provenance.
    assert conn.execute("SELECT COUNT(*) FROM fetch WHERE etag IS NOT NULL").fetchone()[0] == 2
    normal = engine.ingest([spec])
    assert normal.status == "ok" and normal.series[0].stats.new == 1
    assert [row[0] for row in conn.execute("SELECT obs_date FROM observation ORDER BY obs_date")] == [
        "2025-08-01", "2025-09-01"]
    assert conn.execute("SELECT COUNT(*) FROM source_cursor").fetchone()[0] == 3
    assert engine.ingest([spec]).series[0].status == "not_modified"


def test_ingest_reports_progress_per_series(conn):
    """The refresh console prints one line per series through this hook — the only
    liveness signal the user has during a run that can take half an hour."""
    transport = FakeTransport()
    specs = [_spec(), _spec(key="intl.fut.wti", adapter_config={"symbol": "CL=F", "field": "close"})]
    seen: list[tuple[int, int, str, str]] = []
    outcome = _engine(conn, transport, specs).ingest(
        specs, progress=lambda done, total, r: seen.append((done, total, r.key, r.status)))
    assert [s[:2] for s in seen] == [(1, 2), (2, 2)]
    assert [s[2] for s in seen] == ["intl.fut.brent", "intl.fut.wti"]
    assert [s[3] for s in seen] == [r.status for r in outcome.series]


def test_daily_refresh_scope_drops_only_monthly_cadence_series():
    """更新當日價格 keeps B/D/I series and drops every frequency-M one — the customs,
    Comtrade, e-Stat and World Bank tier — without a hand-kept key list."""
    from feedstock.cli import _daily_specs
    specs = [_spec(frequency="B"), _spec(key="tw.spot.jet", frequency="D"),
             _spec(key="cn.spot.nparaffin_yitai", frequency="I"),
             _spec(key="kr.customs.mtbe", source="krcustoms", frequency="M"),
             _spec(key="es.trade.lab_export", source="comtrade", frequency="M"),
             _spec(key="cn.spot.jet_kerosene_official", source="mysteel_nenghua", frequency="M")]
    assert [s.key for s in _daily_specs(specs)] == [
        "intl.fut.brent", "tw.spot.jet", "cn.spot.nparaffin_yitai"]


def test_catalog_scope_splits_series_per_workbook_and_shares_fx():
    """Each catalog's buttons fetch only its own series: grease.* for oleochem, the rest
    for petrochem, with the intl.fx.* rates riding along with both; None keeps everything."""
    from feedstock.cli import _catalog_specs
    specs = [_spec(), _spec(key="cn.spot.mek"), _spec(key="kr.customs.mtbe"),
             _spec(key="intl.fx.usdcny"), _spec(key="intl.fx.usdmyr"),
             _spec(key="grease.cn.stearic_acid"), _spec(key="grease.id.cpo_fob")]
    keys = lambda cat: [s.key for s in _catalog_specs(specs, cat)]  # noqa: E731
    assert keys("grease") == ["intl.fx.usdcny", "intl.fx.usdmyr",
                              "grease.cn.stearic_acid", "grease.id.cpo_fob"]
    assert keys("petrochem") == ["intl.fut.brent", "cn.spot.mek", "kr.customs.mtbe",
                                 "intl.fx.usdcny", "intl.fx.usdmyr"]
    assert keys(None) == [s.key for s in specs]


def test_real_run_stores_and_advances_the_cursor(conn):
    transport = FakeTransport()
    spec = _spec()
    _engine(conn, transport, [spec]).ingest([spec])

    row = conn.execute("SELECT value_text, status FROM observation").fetchone()
    assert row["value_text"] == "86.89"
    assert row["status"] == "ok"
    assert conn.execute("SELECT cursor_obs_date FROM series").fetchone()[0] == "2026-08-26"
    assert conn.execute("SELECT COUNT(*) FROM blob").fetchone()[0] == 1


def test_one_failing_series_does_not_cost_the_others_their_data(conn):
    """Error isolation: a provider being down must not abort the whole run."""
    good, bad = _spec("intl.fut.brent"), _spec("intl.fut.wti")

    class SelectiveTransport(FakeTransport):
        def fetch(self, request, *, etag=None, last_modified=None):
            if "CL=F" in request.url:
                raise FetchError("down", kind="network_error", retryable=True)
            return super().fetch(request, etag=etag, last_modified=last_modified)

    bad = _spec("intl.fut.wti", adapter_config={"symbol": "CL=F", "field": "close"})
    outcome = _engine(conn, SelectiveTransport(), [good, bad]).ingest([good, bad])

    assert outcome.status == "partial"
    assert [s.status for s in outcome.series] == ["ok", "failed"]
    # The healthy series is committed; the failed one stored nothing and kept its cursor.
    stored = conn.execute(
        "SELECT s.series_key, s.cursor_obs_date, COUNT(o.obs_id) AS n"
        "  FROM series s LEFT JOIN observation o ON o.series_id = s.series_id"
        " GROUP BY s.series_key ORDER BY s.series_key").fetchall()
    by_key = {r["series_key"]: r for r in stored}
    assert by_key["intl.fut.brent"]["n"] > 0
    assert by_key["intl.fut.wti"]["n"] == 0
    assert by_key["intl.fut.wti"]["cursor_obs_date"] is None


def test_cursor_never_retreats(conn):
    """It records the newest date RECEIVED, so a short window cannot rewind it."""
    transport = FakeTransport()
    spec = _spec()
    engine = _engine(conn, transport, [spec])
    engine.ingest([spec])
    assert conn.execute("SELECT cursor_obs_date FROM series").fetchone()[0] == "2026-08-26"

    older = b"""{"chart":{"result":[{"meta":{"currency":"USD",
    "exchangeTimezoneName":"America/New_York"},"timestamp":[1787148000],
    "indicators":{"quote":[{"close":[80.0],"high":[81.0],"low":[79.0]}]}}],"error":null}}"""
    engine.transport = FakeTransport(older)
    engine.ingest([spec], since=date(2026, 8, 19), until=date(2026, 8, 19))
    assert conn.execute("SELECT cursor_obs_date FROM series").fetchone()[0] == "2026-08-26"


@pytest.mark.parametrize("dry", [True, False])
def test_run_ledger_always_records_the_attempt(conn, dry):
    transport = FakeTransport()
    spec = _spec()
    outcome = _engine(conn, transport, [spec]).ingest([spec], dry_run=dry)
    row = conn.execute("SELECT status, finished_utc, n_series FROM run WHERE run_id = ?",
                       (outcome.run_id,)).fetchone()
    assert row["status"] == "ok"
    assert row["finished_utc"] is not None
    assert row["n_series"] == 1


def test_cli_prints_chinese_without_crashing(capsys, monkeypatch):
    """Every commodity name here is Chinese; a cp950 console must not kill the command.

    Regression: `feedstock sql` raised UnicodeEncodeError partway through a table on a
    Windows console, losing both the output and the exit code.
    """
    import io
    import sys as _sys

    from feedstock.cli import _force_utf8_output

    # Simulate a legacy console that cannot encode CJK.
    cp950 = io.TextIOWrapper(io.BytesIO(), encoding="cp950", errors="strict")
    monkeypatch.setattr(_sys, "stdout", cp950)
    monkeypatch.setattr(_sys, "stderr", cp950)
    _force_utf8_output()
    print("丁酮 MEK 华东现货")          # would raise UnicodeEncodeError before the fix
    cp950.flush()


def test_memo_shared_page_serves_second_series_without_crashing(conn):
    """Two series reading the same URL: one wire fetch, two fetch rows, both stored.

    Regression: the memoized response carried an empty attempts list and
    _record_payload crashed on attempts[-1], failing every series after the first
    on each shared page — 72 of 76 in the first bulk backfill.
    """
    transport = FakeTransport()
    a = _spec("intl.fut.brent")
    b = _spec("intl.fut.brent2", adapter_config={"symbol": "BZ=F", "field": "close"})
    outcome = _engine(conn, transport, [a, b]).ingest([a, b])

    assert [s.status for s in outcome.series] == ["ok", "ok"], \
        [s.error for s in outcome.series]
    assert len(transport.calls) == 1, "second series must be served from the memo"
    assert conn.execute("SELECT COUNT(*) FROM fetch").fetchone()[0] == 2
    per_series = conn.execute(
        "SELECT s.series_key, COUNT(o.obs_id) AS n FROM series s"
        "  JOIN observation o ON o.series_id = s.series_id GROUP BY 1").fetchall()
    assert all(r["n"] > 0 for r in per_series)


# ------------------------------------------------------------- scheduling
def test_schedule_artifacts_render_without_touching_schtasks(tmp_path, monkeypatch):
    """The renderers are pure: reviewable output, no registration side effects."""
    from datetime import time

    from feedstock import schedule_win

    times = schedule_win.parse_times(["07:00", "11:00", "15:00"])
    assert times == (time(7, 0), time(11, 0), time(15, 0))

    xml = schedule_win.render_task_xml(times, tmp_path / "ingest.cmd")
    assert xml.count("<CalendarTrigger>") == 3
    for stamp in ("T07:00:00", "T11:00:00", "T15:00:00"):
        assert stamp in xml
    # The laptop flags that decide whether the task ever actually runs.
    assert "<DisallowStartIfOnBatteries>false<" in xml
    assert "<StopIfGoingOnBatteries>false<" in xml
    assert "<StartWhenAvailable>true<" in xml
    assert "<MultipleInstancesPolicy>IgnoreNew<" in xml

    cmd = schedule_win.render_cmd(r"C:\tools\uv.exe", tmp_path)
    assert "--frozen --no-sync" in cmd, "a scheduled run must never mutate the venv"
    assert r"%LOCALAPPDATA%\Feedstock\logs" in cmd, "logs live outside the repo"
    assert cmd.startswith("@echo off")


def test_schedule_default_times_are_the_three_trading_slots():
    from datetime import time

    from feedstock import schedule_win
    assert schedule_win.parse_times(None) == (time(7, 0), time(11, 0), time(15, 0))


def test_schedule_rejects_malformed_times():
    from feedstock import schedule_win
    from feedstock.errors import ConfigError
    with pytest.raises(ConfigError, match="HH:MM"):
        schedule_win.parse_times(["7am"])


# ------------------------------------------------------------- two-hop follow
class TwoHopTransport:
    """Serves the nenghua listing for /list/ URLs and one article body otherwise."""

    def __init__(self, listing: bytes, article: bytes) -> None:
        self.listing = listing
        self.article = article
        self.calls: list[str] = []

    def fetch(self, request, *, etag=None, last_modified=None):
        self.calls.append(request.request_key)
        body = self.listing if "/list/" in request.url else self.article
        response = Response(
            request=request, status=200, headers={"Content-Type": "text/html"},
            body=body, sha256=sha256_of(body),
            finished_utc=datetime(2026, 8, 26, 12, 0, tzinfo=UTC),
        )
        attempt = Attempt(1, "2026-08-26T12:00:00.000Z", "2026-08-26T12:00:00.000Z",
                          10, 200, "ok")
        return response, [attempt]


def test_engine_follows_listing_derived_requests_one_level(conn):
    """The follow() hook: the engine fetches the planned listing, asks the adapter for
    second-hop article requests, fetches those in order, and folds their observations.
    Articles are never followed again and never fetched twice."""
    from conftest import load_fixture

    transport = TwoHopTransport(load_fixture("nenghua_list_p1.html"),
                                load_fixture("nenghua_art_petro_202608.html"))
    spec = _spec(
        key="cn.spot.jet_kerosene_official_petro", source="mysteel_nenghua",
        unit="CNY/MT", currency="CNY", quantity_unit="MT", tz="Asia/Shanghai",
        frequency="M", decimals=0, price_type="assessment",
        adapter_config={"company": "petrochina"},
    )
    outcome = _engine(conn, transport, [spec]).ingest(
        [spec], since=date(2026, 6, 1), until=date(2026, 8, 27))

    assert outcome.status == "ok"
    assert transport.calls[0] == "nh:list:1"
    articles = [c for c in transport.calls if c.startswith("nh:art:")]
    assert articles, "the listing names 中石油 notices inside the window"
    assert len(articles) == len(set(articles)), "no article fetched twice"
    n_obs = conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0]
    assert n_obs >= 1
    assert outcome.series[0].stats.new >= 1


class TwoPayloadTransport:
    """First request gets valid JSON, the second gets garbage — mid-series failure."""

    def __init__(self, good: bytes) -> None:
        self.good = good
        self.n = 0

    def fetch(self, request, *, etag=None, last_modified=None):
        self.n += 1
        body = self.good if self.n == 1 else b"<html>challenge page</html>"
        response = Response(
            request=request, status=200, headers={"Content-Type": "application/json"},
            body=body, sha256=sha256_of(body),
            finished_utc=datetime(2026, 8, 26, 12, 0, tzinfo=UTC),
        )
        attempt = Attempt(1, "2026-08-26T12:00:00.000Z", "2026-08-26T12:00:00.000Z",
                          10, 200, "ok")
        return response, [attempt]


def test_mid_series_parse_failure_rolls_back_the_whole_series(conn):
    """The docstring's per-series transaction, now real: a failure on payload 2 must
    not leave payload 1's observations behind. Regression: the connection is autocommit
    and nothing ever issued BEGIN, so a reparse that died on a constraint mid-series
    was observed committing half its work."""
    good = (b'{"count":2,"items":[{"priodTitle":"2024.01","hsSgn":"2901210000",'
            b'"expTtwg":"1,000.0","expUsdAmt":"834","impTtwg":"0","impUsdAmt":"0"}]}')
    transport = TwoPayloadTransport(good)
    spec = _spec(
        key="kr.customs.ethylene_export", source="krcustoms",
        unit="USD/MT", currency="USD", quantity_unit="MT", tz="Asia/Seoul",
        frequency="M", decimals=2, price_type="assessment",
        adapter_config={"hsk": "2901210000", "flow": "export"},
    )
    # window spanning two 5-year chunks -> exactly two planned requests
    outcome = _engine(conn, transport, [spec]).ingest(
        [spec], since=date(2020, 1, 1), until=date(2026, 8, 27))

    assert transport.n == 2
    assert outcome.series[0].status == "failed"
    n_obs = conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0]
    assert n_obs == 0, "payload 1's fold must roll back with the failed series"
    cursor = conn.execute("SELECT cursor_obs_date FROM series").fetchone()
    assert cursor is None or cursor[0] is None, "a failed series leaves its cursor untouched"


class ConcurrentWriteTransport:
    """On the second fetch, tries a write on a SEPARATE connection to the same DB.

    Proves the write lock is not held across network I/O: with the transaction
    spanning the fetch loop this write dies with 'database is locked'."""

    def __init__(self, good: bytes, db_path) -> None:
        self.good = good
        self.db_path = db_path
        self.n = 0
        self.other_write = "not attempted"

    def fetch(self, request, *, etag=None, last_modified=None):
        self.n += 1
        if self.n == 2:
            from feedstock import db as db_mod
            other = db_mod.connect(self.db_path)
            other.execute("PRAGMA busy_timeout = 300")
            try:
                other.execute("CREATE TABLE IF NOT EXISTS _probe(x)")
                other.execute("INSERT INTO _probe VALUES (1)")
                other.execute("DROP TABLE _probe")
                self.other_write = "succeeded"
            except Exception as exc:
                self.other_write = f"blocked: {exc}"
            finally:
                other.close()
        response = Response(
            request=request, status=200, headers={"Content-Type": "application/json"},
            body=self.good, sha256=sha256_of(self.good),
            finished_utc=datetime(2026, 8, 26, 12, 0, tzinfo=UTC),
        )
        attempt = Attempt(1, "2026-08-26T12:00:00.000Z", "2026-08-26T12:00:00.000Z",
                          10, 200, "ok")
        return response, [attempt]


def test_write_lock_is_not_held_across_network_io(conn, data_dir):
    """Independent-review advisory A1: BEGIN IMMEDIATE before the fetch loop starved
    concurrent writers for the whole network phase of a series. The transaction must
    cover only the archive/parse/fold phase."""
    good = (b'{"count":2,"items":[{"priodTitle":"2024.01","hsSgn":"2901210000",'
            b'"expTtwg":"1,000.0","expUsdAmt":"834","impTtwg":"0","impUsdAmt":"0"}]}')
    transport = ConcurrentWriteTransport(good, data_dir / "test.db")
    spec = _spec(
        key="kr.customs.ethylene_export", source="krcustoms",
        unit="USD/MT", currency="USD", quantity_unit="MT", tz="Asia/Seoul",
        frequency="M", decimals=2, price_type="assessment",
        adapter_config={"hsk": "2901210000", "flow": "export"},
    )
    outcome = _engine(conn, transport, [spec]).ingest(
        [spec], since=date(2020, 1, 1), until=date(2026, 8, 27))

    assert transport.n == 2
    assert transport.other_write == "succeeded", transport.other_write
    assert outcome.series[0].status == "ok"
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] > 0


def test_ensure_series_opens_a_new_version_when_the_cadence_changes(conn):
    """The descriptive fields (frequency, unit, currency, decimals, price_type) sit outside
    config_hash, yet v_health reads them off the latest series_version — the catalogs split
    當日/當月 and carry as-of values by that frequency. Editing a series from D to M
    (tw.spot.jet_kerosene_cpc, 2026-09-05) must therefore register a new version."""
    from feedstock.engine import ensure_series
    daily = _spec(frequency="D")
    series_id, sv1 = ensure_series(conn, daily)
    assert ensure_series(conn, daily) == (series_id, sv1)                 # unchanged: same version
    monthly = _spec(frequency="M")
    series_id2, sv2 = ensure_series(conn, monthly)
    assert series_id2 == series_id and sv2 != sv1
    assert conn.execute("SELECT frequency FROM v_health WHERE series_key=?",
                        (daily.key,)).fetchone()[0] == "M"
    assert ensure_series(conn, monthly) == (series_id, sv2)               # idempotent again


@pytest.mark.parametrize('depth,expected,status',[(1,2,'ok'),(2,3,'ok'),(3,0,'failed')])
def test_explicit_nested_archive_is_bounded(conn,monkeypatch,depth,expected,status):
    from decimal import Decimal

    import feedstock.engine as module
    from feedstock.model import Obs, ParsedBatch, Request
    class Nested:
        parser_version='1'
        max_follow_depth=depth
        def __init__(self,*args):pass
        def plan(self,*args):return [Request('0','https://example.test/0')]
        def follow(self,response,*args):
            n=int(response.request.request_key)+1
            return [Request(str(n),'https://example.test/'+str(n))]
        def parse(self,response,*args):
            n=int(response.request.request_key)
            return ParsedBatch((Obs(date(2026,8,20+n),Decimal(n+1),str(n+1)),))
    monkeypatch.setattr(module,'get_source',lambda name:Nested)
    transport=FakeTransport()
    spec=_spec(source='nested',adapter_config={})
    outcome=_engine(conn,transport,[spec]).ingest([spec],since=date(2026,8,20),until=date(2026,8,26))
    assert outcome.series[0].status==status
    assert len(transport.calls)==expected
