"""Slow updates cannot replay empty decades, hang indefinitely, or commit late work."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import pytest

from feedstock import clock
from feedstock.app import i18n
from feedstock.config import Config, load
from feedstock.engine import Engine, SeriesActivity, ensure_series, plan_window
from feedstock.errors import FetchCancelled, FetchError
from feedstock.model import Request
from feedstock.transport import Transport
from test_engine import FakeTransport


@contextmanager
def server(handler):
    http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    http.daemon_threads = True
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        # Only legacy transport-function tests opt into this test-owned worker.
        shim = Path(__file__).with_name("http_worker_test_shim.py")
        with patch.object(Transport, "_worker_command", return_value=[sys.executable, str(shim)]):
            yield f"http://127.0.0.1:{http.server_port}"
    finally:
        http.shutdown()
        http.server_close()
        thread.join()


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def checked_run(conn, spec, *, lower, upper, status="ok", mode="ingest", sv_id=None):
    sid, current = ensure_series(conn, spec)
    run = Engine(conn, Config([spec], {})).start_run(mode)
    conn.execute("INSERT INTO run_series(run_id,series_id,status,window_start,window_end)"
                 " VALUES(?,?,?,?,?)", (run, sid, status, lower, upper))
    conn.execute("INSERT INTO fetch(run_id,series_id,sv_id,request_key,window_start,window_end,host,url_redacted,"
                 "attempt,started_utc,finished_utc,outcome) VALUES(?,?,?,?,?,?,'example.test','https://example.test',1,?,?,'ok')",
                 (run, sid, sv_id or current, "old-check", lower, upper, clock.ts(), clock.ts()))
    return sid


def old_spain(conn, monkeypatch):
    from datetime import date

    monkeypatch.setattr(clock, "today_in", lambda _tz: date(2026, 9, 14))
    spec = load().by_key("es.trade.lab_export")
    sid, _ = ensure_series(conn, spec)
    conn.execute("UPDATE series SET cursor_obs_date='2017-12-01' WHERE series_id=?", (sid,))
    return spec, sid


def test_bounded_empty_month_checks_reduce_24_requests_to_seven(conn, monkeypatch):
    from feedstock.sources.comtrade import Comtrade

    spec, sid = old_spain(conn, monkeypatch)
    before = plan_window(conn, spec, sid)
    adapter = Comtrade(spec.key, spec.source_config())
    assert len(adapter.plan(before, spec.source_config())) == 24
    checked_run(conn, spec, lower="2017-05-15", upper="2026-09-14")
    after = plan_window(conn, spec, sid)
    # February through August; do not invent a September customs quotation.
    assert len(adapter.plan(after, spec.source_config())) == 7
    assert conn.execute("SELECT cursor_obs_date FROM series WHERE series_id=?", (sid,)).fetchone()[0] == "2017-12-01"
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 0


@pytest.mark.parametrize("status,mode", [("failed", "ingest"), ("skipped", "ingest"),
                                       ("ok", "check"), ("ok", "backfill")])
def test_failed_cancelled_dry_or_backfill_checks_do_not_skip_history(conn, monkeypatch, status, mode):
    spec, sid = old_spain(conn, monkeypatch)
    before = plan_window(conn, spec, sid)
    checked_run(conn, spec, lower="2017-05-15", upper="2026-09-14", status=status, mode=mode)
    assert plan_window(conn, spec, sid) == before


def test_disconnected_recovery_and_old_meaning_cannot_skip_history(conn, monkeypatch):
    from dataclasses import replace

    spec, sid = old_spain(conn, monkeypatch)
    before = plan_window(conn, spec, sid)
    checked_run(conn, spec, lower="2026-08-01", upper="2026-09-14")
    assert plan_window(conn, spec, sid) == before
    checked_run(conn, spec, lower="2017-05-15", upper="2026-09-14")
    changed = replace(spec, adapter_config={**spec.adapter_config, "min_shipment_kg": 30000})
    ensure_series(conn, changed)
    assert plan_window(conn, changed, sid) == before


def test_overlapping_checks_continue_forward_and_backfill_keeps_full_window(conn, monkeypatch):
    from datetime import date

    spec, sid = old_spain(conn, monkeypatch)
    checked_run(conn, spec, lower="2017-05-15", upper="2026-03-01")
    checked_run(conn, spec, lower="2025-08-13", upper="2026-09-14")
    assert plan_window(conn, spec, sid).start == date(2026, 2, 26)
    assert plan_window(conn, spec, sid, checked_cache=False).start == date(2017, 5, 15)
    assert plan_window(conn, spec, sid, since=date(2016, 1, 1)).start == date(2016, 1, 1)


def test_annual_check_still_requests_previous_completed_year_and_revision_year(conn, monkeypatch):
    from dataclasses import replace

    from feedstock.sources.comtrade import Comtrade

    monthly, _sid = old_spain(conn, monkeypatch)
    annual = replace(monthly, key="annual", adapter_config={**monthly.adapter_config, "freq": "A"})
    sid, _ = ensure_series(conn, annual)
    conn.execute("UPDATE series SET cursor_obs_date='2017-01-01' WHERE series_id=?", (sid,))
    checked_run(conn, annual, lower="2016-06-15", upper="2026-09-14")
    window = plan_window(conn, annual, sid)
    requests = Comtrade(annual.key, annual.source_config()).plan(window, annual.source_config())
    assert [r.label for r in requests] == ["724-X-2024", "724-X-2025"]


def test_a_successful_empty_check_is_usable_by_the_next_ingest(conn, monkeypatch):
    from datetime import date

    spec, sid = old_spain(conn, monkeypatch)
    checked_run(conn, spec, lower="2017-05-15", upper="2026-09-14")
    engine = Engine(conn, Config([spec], {}), transport=FakeTransport(b'{"data": []}'), request_delay_ms=0)
    assert engine.ingest([spec]).status == "ok"
    monkeypatch.setattr(clock, "today_in", lambda _tz: date(2027, 3, 14))
    assert engine.ingest([spec]).status == "ok"
    assert plan_window(conn, spec, sid).start == date(2026, 8, 26)
    assert conn.execute("SELECT cursor_obs_date FROM series WHERE series_id=?", (sid,)).fetchone()[0] == "2017-12-01"


def test_cancel_between_month_requests_leaves_no_partial_folds_or_validators(conn, monkeypatch):
    spec, sid = old_spain(conn, monkeypatch)
    transport = FakeTransport(b'{"data": []}')
    seen = []
    engine = Engine(conn, Config([spec], {}), transport=transport, request_delay_ms=0)
    result = engine.ingest([spec], cancel=lambda: bool(transport.calls), activity=seen.append)
    assert result.cancelled and result.status == "partial" and not result.failed
    assert seen and seen[0].key == spec.key and seen[0].request_total == 24
    for table in ("fetch", "source_cursor", "observation", "blob"):
        assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
    assert conn.execute("SELECT last_success_utc FROM series WHERE series_id=?", (sid,)).fetchone()[0] is None


def test_pause_between_requests_extends_timeout_without_replaying_or_holding_write_lock(conn, monkeypatch):
    spec, _sid = old_spain(conn, monkeypatch)
    transport = FakeTransport(b'{"data": []}')
    elapsed = [10.0]
    monkeypatch.setattr(time, "monotonic", lambda: elapsed[0])
    paused = []

    def checkpoint():
        assert not conn.in_transaction
        if len(transport.calls) == 1 and not paused:
            paused.append(transport.calls[0])
            # A long pause must consume none of the one-second work budget.
            elapsed[0] += 100
            return 100.0
        return 0.0

    engine = Engine(conn, Config([spec], {"incremental_source_timeout_seconds": 1}),
                    transport=transport, request_delay_ms=0)
    result = engine.ingest([spec], checkpoint=checkpoint)
    assert result.status == "ok" and not result.cancelled and not result.failed
    assert paused and len(transport.calls) == len(set(transport.calls)) == 24
    assert conn.execute("SELECT count(*) FROM fetch").fetchone()[0] == 24
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 0


def test_pause_during_http_retry_wait_preserves_attempt_and_source_budgets(monkeypatch):
    from conftest import make_response

    elapsed, calls, pauses = [10.0], [], []
    monkeypatch.setattr(time, "monotonic", lambda: elapsed[0])
    monkeypatch.setattr(time, "sleep", lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds))
    transport = Transport(timeout=1, max_attempts=2)

    def attempt(request, **_kwargs):
        calls.append(request.request_key)
        if len(calls) == 1:
            raise TimeoutError("first attempt timed out")
        return make_response(b'{}')

    def checkpoint():
        if len(calls) == 1 and not pauses:
            pauses.append(elapsed[0])
            elapsed[0] += 100
            return 100.0
        return 0.0

    monkeypatch.setattr(transport, "_bounded_once", attempt)
    response, attempts = transport.fetch(Request("retry-test", "https://example.test"),
                                         deadline=15.0, checkpoint=checkpoint)
    assert response.body == b'{}' and len(attempts) == 2
    assert [a.attempt for a in attempts] == [1, 2]
    assert len(pauses) == 1 and elapsed[0] == 110.0
    assert calls == ["retry-test", "retry-test"]


def test_source_budget_retains_empty_month_checkpoint_and_other_series_continue(conn, monkeypatch):
    from test_engine import YAHOO_BODY, _spec

    spec, sid = old_spain(conn, monkeypatch)
    other = _spec()
    class Mixed(FakeTransport):
        def fetch(self, request, **kwargs):
            self.body = b'{"data": []}' if request.request_key.startswith("comtrade:") else YAHOO_BODY
            return super().fetch(request, **kwargs)
    transport = Mixed()
    engine = Engine(conn, Config([spec, other], {"incremental_source_timeout_seconds": 1}),
                    transport=transport, request_delay_ms=0)
    tick = [0]
    monkeypatch.setattr(time, "monotonic", lambda: tick[0])
    def progress(state):
        if state.key == spec.key:
            tick[0] += 2
    result = engine.ingest([spec, other], activity=progress)
    assert result.failed and "總等待時間" in result.failed[0].error
    assert result.series[1].status == "ok" and result.series[1].stats.new == 1
    assert conn.execute("SELECT count(*) FROM source_cursor WHERE series_id=?", (sid,)).fetchone()[0] == 0
    assert plan_window(conn, spec, sid).start.isoformat() == "2017-05-15"


def test_http_deadline_stops_a_body_that_never_hits_the_socket_timeout(monkeypatch):
    class Drip(QuietHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            try:
                for _ in range(1000):
                    self.wfile.write(b"x")
                    self.wfile.flush()
                    time.sleep(0.05)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass
    workers = []
    popen = subprocess.Popen
    def capture(*args, **kwargs):
        child = popen(*args, **kwargs)
        workers.append(child)
        return child
    monkeypatch.setattr(subprocess, "Popen", capture)
    with server(Drip) as url:
        start = time.monotonic()
        with pytest.raises(FetchError) as failure:
            Transport(timeout=1.0, max_attempts=1).fetch(Request("drip", url))
        assert failure.value.kind == "timeout"
        assert time.monotonic() - start < 3
    assert workers and all(child.poll() is not None for child in workers)


def test_http_worker_cancellation_stops_a_blocked_request_without_retry(monkeypatch):
    # Represents DNS, TLS, connection or body read that never returns.
    transport = Transport(timeout=30, max_attempts=3)
    monkeypatch.setattr(transport, "_worker_command", lambda: [sys.executable, "-c", "import time; time.sleep(60)"])
    start = time.monotonic()
    with pytest.raises(FetchCancelled):
        transport.fetch(Request("blocked", "https://example.test"), cancel=lambda: time.monotonic() - start > 0.3)
    assert time.monotonic() - start < 2


def test_first_pass_deadline_overrides_long_budget_and_reports_waiting(monkeypatch):
    import feedstock.transport as module

    transport = Transport(timeout=30, max_attempts=3)
    monkeypatch.setattr(transport, "_worker_command", lambda: [sys.executable, "-c", "import time; time.sleep(60)"])
    monkeypatch.setattr(module, "_WAIT_UPDATE_SECONDS", 0.02)
    events = []
    start = time.monotonic()
    with pytest.raises(FetchError) as failure:
        transport.fetch(Request("blocked", "https://example.test"),
                        attempt_timeout=0.5, max_attempts=1, activity=events.append)
    assert failure.value.kind == "timeout" and time.monotonic() - start < 2
    assert events[0].max_attempts == 1 and any(e.stage == "等待回應" for e in events)


def test_long_retry_after_defers_the_host_without_retrying_early():
    calls = []
    class Limited(QuietHandler):
        def do_GET(self):
            calls.append(self.path)
            self.send_response(429)
            self.send_header("Retry-After", "3600")
            self.send_header("Content-Length", "0")
            self.end_headers()
    with server(Limited) as url:
        transport = Transport(timeout=5, max_attempts=3)
        with pytest.raises(FetchError) as failure:
            transport.fetch(Request("limited", url), max_attempts=1)
        assert failure.value.kind == "http_429" and not failure.value.retryable
        with pytest.raises(FetchError):
            transport.fetch(Request("other-item", url + "/other"))
        assert len(calls) == 1


def test_worker_keeps_cookie_replay_headers_304_and_fetch_knowledge_time():
    class Responses(QuietHandler):
        def do_GET(self):
            if self.headers.get("If-None-Match") == '"v1"':
                self.send_response(304)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("etag", '"v1"')
            self.send_header("Set-Cookie", "session=test; Path=/")
            self.end_headers()
            self.wfile.write(json.dumps({"cookie": self.headers.get("Cookie", "")}).encode())
    with server(Responses) as url:
        transport = Transport(timeout=5)
        before = clock.now()
        first, attempts = transport.fetch(Request("cookie", url))
        assert before <= first.finished_utc <= clock.now() and attempts[0].latency_ms > 0
        assert first.headers["ETag"] == '"v1"'
        second, _ = transport.fetch(Request("cookie2", url))
        assert json.loads(second.body)["cookie"] == "session=test"
        unchanged, attempts = transport.fetch(Request("cookie3", url), etag='"v1"')
        assert unchanged is None and attempts[0].status == 304


@pytest.mark.skipif(sys.platform != "win32", reason="Windows scheduler uses pythonw")
def test_windowless_pythonw_parent_can_use_the_hidden_http_worker(tmp_path):
    from pathlib import Path

    class Bytes(QuietHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"background-ok")
    report = tmp_path / "background-worker.txt"
    code = ("from pathlib import Path; import sys; "
            "from feedstock.transport import Transport; from feedstock.model import Request; "
            "Transport._worker_command=staticmethod(lambda:[str(Path(sys.executable).with_name('python.exe')), "
            + repr(str(Path(__file__).with_name("http_worker_test_shim.py"))) + "]); "
            "r,_=Transport(timeout=5).fetch(Request('background',sys.argv[1])); "
            "Path(sys.argv[2]).write_bytes(r.body)")
    with server(Bytes) as url:
        completed = subprocess.run([str(Path(sys.executable).with_name("pythonw.exe")),
                                    "-c", code, url, str(report)], timeout=15,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
    assert completed.returncode == 0 and report.read_bytes() == b"background-ok"


def test_activity_english_keeps_request_counts_and_elapsed_time(monkeypatch):
    monkeypatch.setattr(i18n, "LANGUAGE", "en")
    text = SeriesActivity(338, 694, "es.trade.lab_export", 1, 7, "724-X-202602",
                          "等待回應", 1, 3, 10).message()
    translated = i18n.message(text)
    assert "request 1/7" in translated and "Waiting for response 1/3" in translated
    assert "source elapsed 10s" in translated
    retry = SeriesActivity(694, 694, "es.trade.lab_export", 1, 7, "724-X-202602",
                           "連線中", 1, 3, 10, 2, 5).message()
    assert "Retry pass 2/5" in i18n.message(retry)


@pytest.mark.parametrize("recovers", [True, False])
def test_slow_source_is_retried_after_all_other_sources_once_in_final_results(conn, recovers):
    from test_engine import _spec

    slow = _spec("slow", adapter_config={"symbol": "BZ=F"})
    fast = _spec("fast", adapter_config={"symbol": "CL=F"})
    order = []
    class SlowFirst(FakeTransport):
        def fetch(self, request, **kwargs):
            is_slow = "BZ=F" in request.request_key
            order.append("slow" if is_slow else "fast")
            if is_slow and (not recovers or order.count("slow") == 1):
                raise FetchError("slow response", kind="timeout", retryable=True)
            return super().fetch(request, **kwargs)
    transport = SlowFirst()
    seen = []
    outcome = Engine(conn, Config([slow, fast], {}), transport=transport, request_delay_ms=0).ingest(
        [slow, fast], retry_slow=True, activity=seen.append)
    assert order == ["slow", "fast", "slow"]
    assert len(outcome.series) == 2 and outcome.series[1].stats.new == 1
    assert outcome.series[0].status == ("ok" if recovers else "failed")
    assert len(outcome.failed) == (0 if recovers else 1)
    row = conn.execute("SELECT n_series,n_failed,n_new FROM run WHERE run_id=?", (outcome.run_id,)).fetchone()
    assert tuple(row) == (2, 0 if recovers else 1, 2 if recovers else 1)
    assert any(s.retry_total == 1 and s.key == "slow" for s in seen)


def test_parse_failure_is_not_queued_as_a_slow_network_source(conn):
    from test_engine import YAHOO_BODY, _spec

    broken, healthy = _spec("broken"), _spec("healthy", adapter_config={"symbol": "CL=F"})
    class BadBytes(FakeTransport):
        def fetch(self, request, **kwargs):
            self.body = b"broken JSON" if "BZ=F" in request.request_key else YAHOO_BODY
            return super().fetch(request, **kwargs)
    transport = BadBytes()
    outcome = Engine(conn, Config([broken, healthy], {}), transport=transport, request_delay_ms=0).ingest(
        [broken, healthy], retry_slow=True)
    assert len(transport.calls) == 2
    assert len(outcome.failed) == 1 and "ParseError" in outcome.failed[0].error


def test_retry_reuses_completed_months_without_committing_a_partial_first_pass(conn, monkeypatch):
    spec, sid = old_spain(conn, monkeypatch)
    checked_run(conn, spec, lower="2017-05-15", upper="2026-09-14")
    order = []
    class OneSlowMonth(FakeTransport):
        def fetch(self, request, **kwargs):
            order.append(request.label)
            if request.label.endswith("202603") and order.count(request.label) == 1:
                assert conn.execute("SELECT count(*) FROM source_cursor WHERE series_id=?", (sid,)).fetchone()[0] == 0
                raise FetchError("slow March", kind="timeout", retryable=True)
            return super().fetch(request, **kwargs)
    outcome = Engine(conn, Config([spec], {}), transport=OneSlowMonth(b'{"data": []}'),
                     request_delay_ms=0).ingest([spec], retry_slow=True)
    assert outcome.status == "ok" and len(outcome.series) == 1
    assert order.count("724-X-202602") == 1 and order.count("724-X-202603") == 2
    assert conn.execute("SELECT count(*) FROM fetch WHERE run_id=?", (outcome.run_id,)).fetchone()[0] == 7
    assert conn.execute("SELECT count(*) FROM source_cursor WHERE series_id=?", (sid,)).fetchone()[0] == 7
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 0


def test_cancel_at_start_of_retry_retains_the_first_pass_completed_prices(conn):
    from test_engine import _spec

    slow, fast = _spec("slow"), _spec("fast", adapter_config={"symbol": "CL=F"})
    cancelled = threading.Event()
    class Slow(FakeTransport):
        def fetch(self, request, **kwargs):
            if "BZ=F" in request.request_key:
                raise FetchError("slow", kind="timeout", retryable=True)
            return super().fetch(request, **kwargs)
    def report(state):
        if state.retry_total:
            cancelled.set()
    result = Engine(conn, Config([slow, fast], {}), transport=Slow(), request_delay_ms=0).ingest(
        [slow, fast], retry_slow=True, cancel=cancelled.is_set, activity=report)
    assert result.cancelled and not result.failed
    assert result.series[0].status == "skipped" and result.series[1].stats.new == 1
    assert conn.execute("SELECT count(*) FROM observation").fetchone()[0] == 1


@pytest.mark.parametrize("recovers", [True, False])
def test_shared_page_timeout_is_not_repeated_for_every_commodity_in_each_pass(conn, recovers):
    from test_engine import _spec

    specs = [_spec("shared-one"), _spec("shared-two"), _spec("fast", adapter_config={"symbol": "CL=F"})]
    calls = []
    class Board(FakeTransport):
        def fetch(self, request, **kwargs):
            calls.append(request.request_key)
            if "BZ=F" in request.request_key and (not recovers or len(calls) == 1):
                raise FetchError("shared page timed out", kind="timeout", retryable=True)
            return super().fetch(request, **kwargs)
    result = Engine(conn, Config(specs, {}), transport=Board(), request_delay_ms=0).ingest(specs, retry_slow=True)
    assert len(calls) == 3 and "CL=F" in calls[1]
    assert len(result.failed) == (0 if recovers else 2)
    assert result.series[2].stats.new == 1
    assert result.series[0].status == result.series[1].status == ("ok" if recovers else "failed")


def test_bounded_monthly_checks_eventually_cover_old_gap_without_inventing_prices(conn, monkeypatch):
    from datetime import date
    spec, sid = old_spain(conn, monkeypatch)
    windows = []
    for _ in range(20):
        window = plan_window(conn, spec, sid)
        assert (window.end - window.start).days <= 732
        if windows:
            assert window.start <= windows[-1].end
            assert window.end > windows[-1].end
        windows.append(window)
        checked_run(conn, spec, lower=window.start.isoformat(), upper=window.end.isoformat())
        if window.end == date(2026, 9, 14):
            break
    assert windows[-1].end == date(2026, 9, 14)
    assert len(windows) < 10
    assert conn.execute("SELECT cursor_obs_date FROM series WHERE series_id=?", (sid,)).fetchone()[0] == "2017-12-01"
    assert plan_window(conn, spec, sid, checked_cache=False).end == date(2026, 9, 14)
    explicit = plan_window(conn, spec, sid, since=date(2017, 1, 1), until=date(2026, 9, 14))
    assert explicit.start == date(2017, 1, 1) and explicit.end == date(2026, 9, 14)
