"""The ingest engine: plan -> fetch -> archive -> parse -> fold, per series.

Two invariants shape this module:

  ERROR ISOLATION. Each series runs in its own transaction. One provider being down never
  costs us the other nine series' data, and a failed series leaves its cursor untouched so
  the next run retries the same window.

  THE CURSOR NEVER RETREATS AND NEVER RUNS AHEAD. It records the newest obs_date actually
  RECEIVED, never the window we asked for. Setting it from window.end would silently skip
  a day the provider published late.
"""

from __future__ import annotations

import os
import socket
import sqlite3
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import archive, clock, fold
from .config import Config, SeriesSpec
from .errors import ConfigError, FetchCancelled, FetchError, ParseError
from .model import Request, Response, Window
from .redaction import redact_text, redact_url
from .registry import get as get_source
from .transport import Attempt as TransportAttempt
from .transport import FetchActivity, Transport


@dataclass(slots=True)
class SeriesOutcome:
    key: str
    status: str
    stats: fold.FoldStats = field(default_factory=fold.FoldStats)
    error: str | None = None
    window: Window | None = None


@dataclass(frozen=True, slots=True)
class SeriesActivity:
    done: int
    total: int
    key: str
    request_index: int
    request_total: int
    label: str
    stage: str
    attempt: int
    max_attempts: int
    elapsed_seconds: int
    retry_index: int = 0
    retry_total: int = 0

    def message(self) -> str:
        prefix = f"[{self.done}/{self.total}] "
        if self.retry_total:
            prefix += f"第二輪重試 {self.retry_index}/{self.retry_total}："
        return (f"{prefix}{self.key}：請求 {self.request_index}/{self.request_total}"
                f"（{self.label}）；{self.stage} {self.attempt}/{self.max_attempts}；"
                f"來源已用 {self.elapsed_seconds} 秒。")


@dataclass(slots=True)
class RunOutcome:
    run_id: int
    status: str
    series: list[SeriesOutcome] = field(default_factory=list)
    cancelled: bool = False

    @property
    def failed(self) -> list[SeriesOutcome]:
        return [s for s in self.series if s.status == "failed"]


def _code_version() -> str:
    from . import __version__
    return __version__


# Runaway guard for two-hop sources: no listing page legitimately names this many
# articles inside one series window.
_MAX_FOLLOW_UPS = 500
_MAX_MEMO_BYTES = 64 * 1024 * 1024
_MAX_SERIES_BYTES = 128 * 1024 * 1024


def ensure_series(conn: sqlite3.Connection, spec: SeriesSpec) -> tuple[int, int]:
    """Register a series and its current version. Returns (series_id, sv_id).

    A change to the adapter-visible config creates a NEW version rather than mutating the
    old one — stored observations keep pointing at the meaning that was in force when they
    were written.
    """
    row = conn.execute("SELECT series_id FROM series WHERE series_key = ?", (spec.key,)).fetchone()
    if row is None:
        cursor = conn.execute(
            "INSERT INTO series(series_key, source_type, display_name, active, created_utc)"
            " VALUES(?,?,?,?,?)",
            (spec.key, spec.source, spec.display_name, int(spec.active), clock.ts()),
        )
        series_id = int(cursor.lastrowid)
    else:
        series_id = int(row["series_id"])
        conn.execute(
            "UPDATE series SET display_name = ?, active = ?, source_type = ? WHERE series_id = ?",
            (spec.display_name, int(spec.active), spec.source, series_id),
        )

    adapter = get_source(spec.source)
    current = conn.execute(
        "SELECT sv_id, config_hash, parser_version, unit, currency, frequency, decimals,"
        " price_type FROM series_version"
        "  WHERE series_id = ? ORDER BY version DESC LIMIT 1",
        (series_id,),
    ).fetchone()
    # A new version whenever the adapter config, the parser, or any descriptive field the
    # store reads back changed. The descriptive fields sit outside config_hash, yet v_health
    # serves the latest version's frequency to the catalogs (當日/當月 split, as-of carry), so
    # a cadence edit alone must register too (tw.spot.jet_kerosene_cpc D->M, 2026-09-05).
    if current and current["config_hash"] == spec.config_hash \
            and current["parser_version"] == adapter.parser_version \
            and (current["unit"], current["currency"], current["frequency"],
                 current["decimals"], current["price_type"]) == (
                spec.unit, spec.currency, spec.frequency, spec.decimals, spec.price_type):
        return series_id, int(current["sv_id"])

    next_version = conn.execute(
        "SELECT COALESCE(MAX(version), 0) + 1 FROM series_version WHERE series_id = ?",
        (series_id,),
    ).fetchone()[0]
    cursor = conn.execute(
        "INSERT INTO series_version("
        " series_id, version, unit, currency, quantity_unit, tz, frequency, price_type,"
        " decimals, on_duplicate, parser_version, config_json, config_hash, valid_from_utc)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (series_id, next_version, spec.unit, spec.currency, spec.quantity_unit, spec.tz,
         spec.frequency, spec.price_type, spec.decimals,
         spec.adapter_config.get("on_duplicate", "error"), adapter.parser_version,
         spec.config_json, spec.config_hash, clock.ts()),
    )
    return series_id, int(cursor.lastrowid)


def plan_window(conn: sqlite3.Connection, spec: SeriesSpec, series_id: int,
                *, since: date | None = None, until: date | None = None,
                checked_cache: bool = True) -> Window:
    """Incremental window: from the cursor minus a lookback, to today in the series tz.

    The lookback is what catches restatements — providers correct yesterday's number more
    often than anyone expects, and a window that starts at cursor+1 would never see it.
    """
    today = clock.today_in(spec.tz)
    end = until or today
    if since is not None:
        return Window(since, end)
    row = conn.execute("SELECT cursor_obs_date FROM series WHERE series_id = ?",
                       (series_id,)).fetchone()
    cursor = row["cursor_obs_date"] if row else None
    if cursor:
        start = date.fromisoformat(cursor) - timedelta(days=spec.lookback_days)
    elif initial_since := spec.adapter_config.get("initial_since"):
        # Event chains can depend on a fixed historical anchor. A rolling number of
        # initial days eventually loses that anchor on a fresh installation.
        start = date.fromisoformat(str(initial_since))
    else:
        start = end - timedelta(days=int(spec.adapter_config.get("initial_days", 30)))
    if checked_cache and until is None and spec.source == "comtrade":
        # Empty customs responses are successful checks, but do not move the
        # observation cursor. Repeatedly starting from a 2017 quote otherwise
        # downloads nine years of already-checked empty months on every update.
        # Merge only connected, committed check windows of the CURRENT meaning.
        # This also accepts existing pre-upgrade run records without a migration.
        # A narrow explicit recovery cannot jump across an unchecked interval;
        # check, backfill, failed and rolled-back runs never move this checkpoint.
        checked = start
        for row in conn.execute(
            "SELECT rs.window_start, rs.window_end FROM run_series rs"
            " JOIN run r USING(run_id) WHERE rs.series_id=? AND r.mode='ingest'"
            " AND rs.status IN ('ok','not_modified')"
            " AND EXISTS(SELECT 1 FROM fetch f WHERE f.run_id=rs.run_id"
            " AND f.series_id=rs.series_id AND f.sv_id=(SELECT MAX(sv_id)"
            " FROM series_version WHERE series_id=rs.series_id) AND f.outcome='ok')"
            " ORDER BY rs.window_start,rs.window_end", (series_id,),
        ):
            if not row["window_start"] or not row["window_end"]:
                continue
            lower = date.fromisoformat(row["window_start"])
            upper = min(date.fromisoformat(row["window_end"]), end)
            if lower <= checked + timedelta(days=1):
                checked = max(checked, upper)
        anchor = checked
        if str(spec.adapter_config.get("freq", "M")).upper() == "A":
            # Annual filings for the previous year may still arrive late this
            # year. Keep that completed year plus the configured revision span.
            anchor = date(max(1, checked.year - 1), 1, 1)
        start = max(start, anchor - timedelta(days=spec.lookback_days))
        if str(spec.adapter_config.get("freq", "M")).upper() == "M":
            # A fresh/changed series may have years without eligible shipments.
            # Commit bounded, contiguous checks so retries can make progress;
            # never record an unchecked tail as successful or move the price date.
            # Keep at least a year of forward progress beyond the revision span.
            months = max(24, (spec.lookback_days + 30) // 28 + 12)
            year, month = divmod(start.year * 12 + start.month - 1 + months, 12)
            end = min(end, date(year, month + 1, 1))
    return Window(min(start, end), end)


class Engine:
    def __init__(self, conn: sqlite3.Connection, config: Config, *,
                 transport: Transport | None = None, secrets: dict[str, str] | None = None,
                 request_delay_ms: int = 150) -> None:
        self.conn = conn
        self.config = config
        self.transport = transport or Transport()
        self.secrets = secrets or {}
        self.request_delay_ms = request_delay_ms
        self.source_timeout = float(config.settings.get("incremental_source_timeout_seconds", 300))
        if not 0 < self.source_timeout < float("inf"):
            raise ConfigError("incremental_source_timeout_seconds must be positive")
        self.first_timeout = min(float(config.settings.get("first_pass_timeout_seconds", 10)), self.transport.timeout) \
            if isinstance(self.transport, Transport) else float(config.settings.get("first_pass_timeout_seconds", 10))
        self.first_source_timeout = min(float(config.settings.get("first_pass_source_timeout_seconds", 60)), self.source_timeout)
        if not 0 < self.first_timeout < float("inf") or not 0 < self.first_source_timeout < float("inf"):
            raise ConfigError("first-pass timeouts must be positive")
        # In-run response memo, keyed by the actual wire request. Many series share one
        # board/table page (a 化工 board serves ~45 of our series; one 现期表 day serves
        # ~15), so without this a monthly backfill would fetch the identical URL once per
        # series — thousands of needless hits against a provider we want to stay polite
        # with. Cleared at the start of every run: a memo that outlived the run would
        # serve stale bytes to a later ingest.
        self._memo: dict[tuple[str, str, bytes | None], Response] = {}
        self._memo_bytes = 0
        self._failures: dict[tuple[str, str, bytes | None], FetchError] = {}

    # ------------------------------------------------------------------- runs
    def start_run(self, mode: str, *, trigger: str = "cli") -> int:
        cursor = self.conn.execute(
            "INSERT INTO run(mode, trigger, started_utc, status, argv, host, pid, code_version)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (mode, trigger, clock.ts(), "running", redact_text(" ".join(sys.argv[1:]), secrets=self.secrets.values()),
             socket.gethostname(), os.getpid(), _code_version()),
        )
        return int(cursor.lastrowid)

    def finish_run(self, run_id: int, outcome: RunOutcome) -> None:
        totals = {"new": 0, "revised": 0, "unchanged": 0}
        for series in outcome.series:
            totals["new"] += series.stats.new
            totals["revised"] += series.stats.revised
            totals["unchanged"] += series.stats.unchanged
        self.conn.execute(
            "UPDATE run SET finished_utc = ?, status = ?, n_series = ?, n_failed = ?,"
            " n_new = ?, n_revised = ?, n_unchanged = ? WHERE run_id = ?",
            (clock.ts(), outcome.status, len(outcome.series), len(outcome.failed),
             totals["new"], totals["revised"], totals["unchanged"], run_id),
        )

    def ingest(self, specs: list[SeriesSpec], *, mode: str = "ingest",
               since: date | None = None, until: date | None = None,
               dry_run: bool = False,
               cancel: Callable[[], bool] | None = None,
               trigger: str = "cli",
               progress: Callable[[int, int, SeriesOutcome], None] | None = None,
               activity: Callable[[SeriesActivity], None] | None = None,
               retry_slow: bool = False,
               checkpoint: Callable[[], float] | None = None) -> RunOutcome:
        """Fetch, parse and store every spec in one run.

        `progress(done, total, outcome)` reports completed series. `activity(state)`
        reports the current request, retry and elapsed time while a source is running.
        Explicit recovery/backfill keeps its requested historical window; ordinary
        incremental work also has a per-source budget so other providers can proceed.
        """
        # A dry run is recorded as 'check' so the ledger never shows an ingest that
        # stored nothing.
        self._memo.clear()
        self._memo_bytes = 0
        self._failures.clear()
        run_id = self.start_run("check" if dry_run else mode, trigger=trigger)
        outcome = RunOutcome(run_id=run_id, status="ok")
        deferred: list[tuple[int, SeriesSpec]] = []
        conditional_cache = mode != "backfill" and since is None and until is None
        fast_pass = retry_slow and conditional_cache and not dry_run
        for index, spec in enumerate(specs, 1):
            if checkpoint is not None:
                checkpoint()
            if cancel is not None and cancel():
                outcome.cancelled = True
                break
            # Conditional cursors identify a wire request, not its observation window.
            # An unchanged two-hop listing can still contain unvisited old articles.
            # Explicit recovery windows must receive the body and follow it again,
            # without replacing incremental cursors for articles they did not follow.
            result = self._one_series(run_id, spec, since=since, until=until, dry_run=dry_run,
                                      conditional_cache=conditional_cache, cancel=cancel,
                                      activity=activity, done=index - 1, total=len(specs),
                                      fast_pass=fast_pass, checkpoint=checkpoint)
            outcome.series.append(result)
            if result.status == "deferred":
                deferred.append((index - 1, spec))
            if progress is not None:
                progress(index, len(specs), result)
            if result.status == "skipped" and result.error == "cancelled":
                outcome.cancelled = True
                break
        if not outcome.cancelled:
            # A shared board can serve dozens of commodities. One timeout defers
            # all of them in the first pass; clear it so the second pass really
            # retries. A terminal second-pass failure is then shared as well.
            self._failures.clear()
            for retry_index, (position, spec) in enumerate(deferred, 1):
                if checkpoint is not None:
                    checkpoint()
                if cancel is not None and cancel():
                    outcome.cancelled = True
                    break
                if activity is not None:
                    activity(SeriesActivity(len(specs), len(specs), spec.key, 0, 0, "—",
                                            "準備重試", 0, getattr(self.transport, "max_attempts", 1),
                                            0, retry_index, len(deferred)))
                result = self._one_series(
                    run_id, spec, since=since, until=until, dry_run=False,
                    conditional_cache=conditional_cache, cancel=cancel, activity=activity,
                    done=len(specs), total=len(specs), retry_index=retry_index,
                    retry_total=len(deferred), checkpoint=checkpoint)
                outcome.series[position] = result
                if progress is not None:
                    progress(len(specs), len(specs), result)
                if result.status == "skipped" and result.error == "cancelled":
                    outcome.cancelled = True
                    break
        if outcome.cancelled:
            for position, _spec in deferred:
                if outcome.series[position].status == "deferred":
                    outcome.series[position] = SeriesOutcome(_spec.key, "skipped", error="cancelled")
        if outcome.failed:
            outcome.status = "failed" if len(outcome.failed) == len(outcome.series) else "partial"
        if outcome.cancelled:
            outcome.status = "partial"
        self.finish_run(run_id, outcome)
        return outcome

    # ---------------------------------------------------------------- reparse
    def reparse(self, specs: list[SeriesSpec]) -> RunOutcome:
        """Re-run parse() over each series' ARCHIVED payloads — no network at all.

        The reason blobs are archived: when a parser bump (or a caught parse bug —
        mysteel_nenghua v1 took the pre-adjustment price on hybrid 更新 phrasing) changes
        what a payload means, the store can be corrected offline. Re-fetching would both
        hammer the provider (mysteel's behavior-verify triggers on bulk refetch) and be
        impossible for delisted documents.

        Bitemporal semantics: a reparse is NEW knowledge — "we re-read the archive today
        and now believe X" — so corrections fold at the CURRENT knowledge time. Replaying
        at the original fetch times would try to close newer intervals from an older
        instant (the known_to < known_from constraint rightly refuses). And because two
        archived payloads can carry the same point (an original notice and its mid-month
        更新), each point takes its value from the payload with the LATEST original
        knowledge time only — re-walking the whole sequence would insert flip-flop
        junk revisions. Unchanged values fold as confirmations, so a no-op reparse
        leaves the chain untouched.
        """
        run_id = self.start_run("reparse")
        outcome = RunOutcome(run_id=run_id, status="ok")
        for spec in specs:
            started = clock.now()
            try:
                series_id, sv_id = ensure_series(self.conn, spec)
                cfg = spec.source_config(self.secrets)
                adapter = get_source(spec.source)(spec.key, cfg)
                stats = fold.FoldStats()
                self.conn.execute("BEGIN IMMEDIATE")      # same per-series unit as ingest
                rows = self.conn.execute(
                    "SELECT f.fetch_id, f.request_key, f.url_redacted, f.window_start,"
                    "       f.window_end, f.finished_utc, f.sha256"
                    "  FROM fetch f JOIN (SELECT MAX(fetch_id) AS mx FROM fetch"
                    "    WHERE series_id = ? AND sha256 IS NOT NULL AND outcome = 'ok'"
                    "    GROUP BY request_key) latest ON latest.mx = f.fetch_id"
                    "  ORDER BY f.finished_utc, f.fetch_id", (series_id,)).fetchall()

                # Pass 1: parse everything; the newest payload wins each point.
                window = None
                winner: dict[tuple, tuple] = {}    # (obs_date, point_key) -> (obs, row)
                for row in rows:
                    if not archive.path_for(row["sha256"]).is_file():
                        raise ParseError("原始回應未隨歷史種子附上或已遺失；可查價與匯出，"
                                         "但此批歷史無法重新解析。請先取得對應 raw 封存。")
                    window = Window(date.fromisoformat(row["window_start"]),
                                    date.fromisoformat(row["window_end"]))
                    response = Response(
                        request=Request(request_key=row["request_key"],
                                        url=row["url_redacted"] or ""),
                        status=200, headers={}, body=archive.load(row["sha256"]),
                        sha256=row["sha256"],
                        finished_utc=datetime.fromisoformat(row["finished_utc"]),
                    )
                    for obs in adapter.parse(response, window, cfg).observations:
                        winner[(obs.obs_date, obs.point_key)] = (obs, row)

                # Pass 2: fold the winners at TODAY's knowledge time, provenance intact.
                for obs, row in winner.values():
                    applied = fold.apply_batch(
                        self.conn, series_id=series_id, series_key=spec.key, sv_id=sv_id,
                        unit=spec.unit, currency=spec.currency, decimals=spec.decimals,
                        parser_version=adapter.parser_version, observations=[obs],
                        fetch_id=row["fetch_id"], knowledge_utc=clock.now(),
                        blob_sha256=row["sha256"],
                        on_duplicate=spec.adapter_config.get("on_duplicate", "error"),
                    )
                    stats.new += applied.new
                    stats.revised += applied.revised
                    stats.unchanged += applied.unchanged
                status = "ok" if rows else "no_data"
                self._record_series_result(run_id, series_id, status, window, stats, started)
                self.conn.execute("COMMIT")
                outcome.series.append(SeriesOutcome(spec.key, status, stats, window=window))
            except Exception as exc:
                safe_error = redact_text(f"{type(exc).__name__}: {exc}", secrets=self.secrets.values())[:2000]
                if self.conn.in_transaction:
                    self.conn.execute("ROLLBACK")
                # Same failure bookkeeping as ingest: the attempt and the error must be
                # visible in series/run_series, not only on the CLI's stdout.
                row = self.conn.execute("SELECT series_id FROM series WHERE series_key = ?",
                                        (spec.key,)).fetchone()
                if row is not None:
                    self.conn.execute(
                        "UPDATE series SET last_attempt_utc = ? WHERE series_id = ?",
                        (clock.ts(), int(row["series_id"])))
                    self._record_series_result(run_id, int(row["series_id"]), "failed",
                                               None, fold.FoldStats(), started,
                                               error=safe_error)
                outcome.series.append(SeriesOutcome(
                    spec.key, "failed", error=safe_error))
        if outcome.failed:
            outcome.status = "failed" if len(outcome.failed) == len(outcome.series) else "partial"
        self.finish_run(run_id, outcome)
        return outcome

    # --------------------------------------------------------------- internals
    def _one_series(self, run_id: int, spec: SeriesSpec, *, since: date | None,
                    until: date | None, dry_run: bool,
                    conditional_cache: bool = True, cancel=None, activity=None,
                    done: int = 0, total: int = 0, fast_pass: bool = False,
                    retry_index: int = 0, retry_total: int = 0,
                    checkpoint: Callable[[], float] | None = None) -> SeriesOutcome:
        started = clock.now()
        start_tick = time.monotonic()
        budget = self.first_source_timeout if fast_pass else self.source_timeout
        deadline = start_tick + budget if conditional_cache else None

        def pause_between_requests():
            nonlocal deadline, start_tick
            if checkpoint is not None:
                elapsed = checkpoint()
                start_tick += elapsed
                if deadline is not None:
                    deadline += elapsed
                return elapsed
            return 0.0

        try:
            # Registration is idempotent config bookkeeping and stays OUTSIDE the
            # transaction: a series that fails its very first run must still exist
            # (with its last_attempt) for the failure to be recorded against.
            series_id, sv_id = ensure_series(self.conn, spec)
            window = plan_window(self.conn, spec, series_id, since=since, until=until,
                                 checked_cache=conditional_cache)
            adapter = get_source(spec.source)(spec.key, spec.source_config(self.secrets))
            cfg = spec.source_config(self.secrets)
            requests = adapter.plan(window, cfg)

            stats = fold.FoldStats()
            newest: date | None = None
            any_payload = False
            any_not_modified = False

            # Two-hop sources (a listing page that names article pages): an adapter may
            # define follow(response, window, cfg) -> list[Request]. The default is
            # one level. A paged archive may explicitly opt into two bounded levels
            # (index -> archive page -> dated report); all I/O stays here.
            # A listing that answers 304 yields no follow-ups, which is exactly right:
            # unchanged listing means its articles were already ingested.
            follow_hook = getattr(adapter, "follow", None)
            follow_depth = getattr(adapter, "max_follow_depth", 1)
            if type(follow_depth) is not int or not 0 <= follow_depth <= 2:
                raise ParseError("Source follow depth must be an integer from zero to two")
            queue = deque((request, 0) for request in requests)
            queued_keys = {request.request_key for request in requests}
            followed = 0

            # PHASE 1 — network, NO transaction. Holding the write lock across HTTP
            # round trips starved concurrent writers for minutes on slow sources
            # (independent-review finding); fetched responses are collected and all
            # DB writes happen in one short transaction afterwards. Responses cost no
            # extra memory: the in-run memo already retains every one of them.
            to_fold: list[tuple[Request, Response, list]] = []
            request_index = 0
            series_bytes = 0

            while queue:
                pause_between_requests()
                Transport._check_work(cancel, deadline)
                request, depth = queue.popleft()
                request_index += 1

                def report(state: FetchActivity, request=request, index=request_index) -> None:
                    if activity is not None:
                        activity(SeriesActivity(done, total, spec.key, index,
                                                index + len(queue),
                                                request.label or request.request_key,
                                                state.stage, state.attempt, state.max_attempts,
                                                int(time.monotonic() - start_tick), retry_index,
                                                retry_total))

                report(FetchActivity("準備請求", 0, getattr(self.transport, "max_attempts", 1)))
                memo_key = (request.method, request.url, request.body)
                if (memoized := self._memo.get(memo_key)) is not None:
                    response = Response(
                        request=request, status=memoized.status, headers=memoized.headers,
                        body=memoized.body, sha256=memoized.sha256,
                        finished_utc=memoized.finished_utc, from_cache=True,
                    )
                    attempts = []
                else:
                    cached = self.conn.execute(
                        "SELECT etag, last_modified FROM source_cursor"
                        "  WHERE series_id = ? AND request_key = ?",
                        (series_id, request.request_key),
                    ).fetchone() if conditional_cache else None
                    try:
                        if (failure := self._failures.get(memo_key)) is not None:
                            raise failure
                        if self.request_delay_ms and self._memo:
                            # Politeness gap between real network hits during bulk work;
                            # the first request of a run goes out immediately.
                            Transport._pause(self.request_delay_ms / 1000, cancel, deadline)
                        work = {"deadline": deadline, "cancel": cancel, "activity": report} \
                            if isinstance(self.transport, Transport) else {}
                        if work and checkpoint is not None:
                            work["checkpoint"] = pause_between_requests
                        if fast_pass and work:
                            work.update(attempt_timeout=self.first_timeout, max_attempts=1)
                        response, attempts = self.transport.fetch(
                            request,
                            etag=cached["etag"] if cached else None,
                            last_modified=cached["last_modified"] if cached else None,
                            **work,
                        )
                    except FetchError as exc:
                        if (fast_pass or retry_total) and exc.kind != "source_timeout":
                            self._failures[memo_key] = exc
                        # A 404 on a date-addressed source means "no session that day".
                        if exc.kind == "http_404" and spec.source not in {"fred_csv", "methanex", "comext", "comtrade"}:
                            if not dry_run:
                                self._record_fetch(run_id, series_id, sv_id, request, window,
                                                   attempts=None, outcome="skipped", sha256=None)
                            continue
                        raise
                    if response is not None:
                        size = len(response.body)
                        while self._memo and self._memo_bytes + size > _MAX_MEMO_BYTES:
                            expired = self._memo.pop(next(iter(self._memo)))
                            self._memo_bytes -= len(expired.body)
                        if size <= _MAX_MEMO_BYTES:
                            self._memo[memo_key] = response
                            self._memo_bytes += size

                if response is None:  # 304: nothing changed since last time
                    any_not_modified = True
                    continue
                series_bytes += len(response.body)
                if series_bytes > _MAX_SERIES_BYTES:
                    raise FetchError("來源累計資料超過安全上限，請縮小歷史日期區間。",
                                     kind="payload_too_large")
                any_payload = True

                if follow_hook is not None and depth < follow_depth:
                    for follow_up in follow_hook(response, window, cfg):
                        if follow_up.request_key in queued_keys:
                            continue
                        followed += 1
                        if followed > _MAX_FOLLOW_UPS:
                            raise ParseError(
                                f"{spec.key}: follow() produced more than "
                                f"{_MAX_FOLLOW_UPS} requests — runaway listing")
                        queued_keys.add(follow_up.request_key)
                        queue.append((follow_up, depth + 1))

                # A dry run must leave NO trace. Archiving the payload or storing its ETag
                # here would make the next real run receive 304 Not Modified and store
                # nothing — the dry run would silently cost you the data it was meant to
                # preview.
                if dry_run:
                    batch = adapter.parse(response, window, cfg)
                    stats.new += len(batch.observations)
                    continue

                to_fold.append((request, response, attempts))

            # PHASE 2 — the per-series transaction the module docstring promises. The
            # connection is autocommit (isolation_level=None), so without this a
            # mid-series error left PARTIAL folds behind — observed in the wild when a
            # reparse died on a constraint halfway through a series. Archive, parse and
            # fold commit or roll back as one unit; failure records are written after
            # ROLLBACK, so they persist while the half-done work does not.
            if not dry_run:
                pause_between_requests()
                Transport._check_work(cancel, deadline)
                self.conn.execute("BEGIN IMMEDIATE")
                for request, response, attempts in to_fold:
                    Transport._check_work(cancel, deadline)
                    fetch_id, blob_digest = self._record_payload(
                        run_id, series_id, sv_id, request, window, response, attempts,
                        cache_cursor=conditional_cache,
                    )
                    batch = adapter.parse(response, window, cfg)
                    self.conn.execute(
                        "INSERT OR IGNORE INTO parse_result("
                        " fetch_id, series_id, parser_version, ok, n_obs, cover_start, cover_end, parsed_utc)"
                        " VALUES(?,?,?,1,?,?,?,?)",
                        (fetch_id, series_id, adapter.parser_version, len(batch.observations),
                         batch.coverage[0].start.isoformat() if batch.coverage else None,
                         batch.coverage[0].end.isoformat() if batch.coverage else None, clock.ts()),
                    )
                    applied = fold.apply_batch(
                        self.conn, series_id=series_id, series_key=spec.key, sv_id=sv_id,
                        unit=spec.unit, currency=spec.currency, decimals=spec.decimals,
                        parser_version=adapter.parser_version,
                        observations=list(batch.observations), fetch_id=fetch_id,
                        knowledge_utc=response.finished_utc, blob_sha256=blob_digest,
                        on_duplicate=spec.adapter_config.get("on_duplicate", "error"),
                    )
                    stats.new += applied.new
                    stats.revised += applied.revised
                    stats.unchanged += applied.unchanged
                    for obs in batch.observations:
                        if newest is None or obs.obs_date > newest:
                            newest = obs.obs_date

                self._advance_cursor(series_id, newest)
                self.conn.execute(
                    "UPDATE series SET last_attempt_utc = ?, last_success_utc = ? WHERE series_id = ?",
                    (clock.ts(), clock.ts(), series_id),
                )
            # "nothing changed since last time" and "the provider had nothing" are
            # different facts, and only one of them is a reason to go looking.
            if any_payload:
                status = "ok"
            elif any_not_modified:
                status = "not_modified"
            else:
                status = "no_data"
            self._record_series_result(run_id, series_id, status, window, stats, started)
            if self.conn.in_transaction:
                self.conn.execute("COMMIT")
            return SeriesOutcome(spec.key, status, stats, window=window)

        except FetchCancelled:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            row = self.conn.execute("SELECT series_id FROM series WHERE series_key=?", (spec.key,)).fetchone()
            if row is not None:
                self._record_series_result(run_id, int(row["series_id"]), "skipped", None,
                                           fold.FoldStats(), started, error="cancelled")
            return SeriesOutcome(spec.key, "skipped", error="cancelled")
        except (FetchError, ParseError, Exception) as exc:
            if self.conn.in_transaction:
                self.conn.execute("ROLLBACK")
            row = self.conn.execute("SELECT series_id FROM series WHERE series_key = ?",
                                    (spec.key,)).fetchone()
            defer = fast_pass and isinstance(exc, FetchError) and exc.retryable
            status = "deferred" if defer else "failed"
            safe_error = redact_text(f"{type(exc).__name__}: {exc}", secrets=self.secrets.values())[:2000]
            if row is not None:
                self.conn.execute("UPDATE series SET last_attempt_utc = ? WHERE series_id = ?",
                                  (clock.ts(), int(row["series_id"])))
                self._record_series_result(run_id, int(row["series_id"]), "skipped" if defer else "failed", None,
                                           fold.FoldStats(), started,
                                           error=safe_error)
            return SeriesOutcome(spec.key, status, error=safe_error)

    def _record_payload(self, run_id: int, series_id: int, sv_id: int, request, window: Window,
                        response: Response, attempts, *, cache_cursor: bool = True) -> tuple[int, str]:
        digest = archive.store(self.conn, response.body,
                               media_type=response.headers.get("Content-Type"))
        if attempts:
            last = attempts[-1]
        else:
            # Served from the in-run memo: no wire attempt happened for THIS series, but
            # the fetch row must still exist — it is the provenance every observation of
            # this series points at. Timing fields carry the original fetch's instant.
            stamp = clock.ts(response.finished_utc)
            last = TransportAttempt(1, stamp, stamp, 0, response.status, "ok")
        cursor = self.conn.execute(
            "INSERT INTO fetch("
            " run_id, series_id, sv_id, request_key, label, window_start, window_end, host,"
            " url_redacted, attempt, started_utc, finished_utc, latency_ms, http_status,"
            " outcome, sha256, etag, last_modified)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, series_id, sv_id, request.request_key, request.label,
             window.start.isoformat(), window.end.isoformat(),
             _host_of(request.url), _redact(request.url, secrets=self.secrets.values()), last.attempt,
             last.started_utc, clock.ts(response.finished_utc), last.latency_ms,
             response.status, "ok", digest,
             response.headers.get("ETag"), response.headers.get("Last-Modified")),
        )
        # Fetch provenance still records the response validators. Only incremental
        # runs can claim that a shared listing's current contents have been followed.
        if request.cacheable and cache_cursor:
            self.conn.execute(
                "INSERT INTO source_cursor(series_id, request_key, etag, last_modified, last_ok_utc,"
                " consecutive_failures) VALUES(?,?,?,?,?,0)"
                " ON CONFLICT(series_id, request_key) DO UPDATE SET"
                " etag = excluded.etag, last_modified = excluded.last_modified,"
                " last_ok_utc = excluded.last_ok_utc, consecutive_failures = 0",
                (series_id, request.request_key, response.headers.get("ETag"),
                 response.headers.get("Last-Modified"), clock.ts()),
            )
        return int(cursor.lastrowid), digest

    def _record_fetch(self, run_id, series_id, sv_id, request, window, *, attempts, outcome,
                      sha256) -> None:
        now = clock.ts()
        self.conn.execute(
            "INSERT INTO fetch("
            " run_id, series_id, sv_id, request_key, label, window_start, window_end, host,"
            " url_redacted, attempt, started_utc, finished_utc, outcome, sha256)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, series_id, sv_id, request.request_key, request.label,
             window.start.isoformat(), window.end.isoformat(), _host_of(request.url),
             _redact(request.url, secrets=self.secrets.values()), 1, now, now, outcome, sha256),
        )

    def _advance_cursor(self, series_id: int, newest: date | None) -> None:
        """Move the cursor only forward, and only to a date we actually received."""
        if newest is None:
            return
        row = self.conn.execute("SELECT cursor_obs_date FROM series WHERE series_id = ?",
                                (series_id,)).fetchone()
        current = row["cursor_obs_date"] if row else None
        if current is None or newest.isoformat() > current:
            self.conn.execute("UPDATE series SET cursor_obs_date = ? WHERE series_id = ?",
                              (newest.isoformat(), series_id))

    def _record_series_result(self, run_id: int, series_id: int, status: str,
                              window: Window | None, stats: fold.FoldStats, started,
                              error: str | None = None) -> None:
        duration = int((clock.now() - started).total_seconds() * 1000)
        self.conn.execute(
            "INSERT OR REPLACE INTO run_series("
            " run_id, series_id, status, window_start, window_end, n_new, n_revised,"
            " n_unchanged, n_rejected, duration_ms, error_type, error_msg)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, series_id, status,
             window.start.isoformat() if window else None,
             window.end.isoformat() if window else None,
             stats.new, stats.revised, stats.unchanged, stats.rejected, duration,
             (error or "").split(":")[0] or None,
             redact_text(error, secrets=self.secrets.values()) if error else None),
        )


def _host_of(url: str) -> str:
    from urllib.parse import urlparse
    return urlparse(url).hostname or ""


# Query parameters that carry credentials. 'code' is Opinet's name for its API key. The
# archive is append-only, so a key that reaches a stored URL cannot be scrubbed later.
def _redact(url: str, *, secrets=()) -> str:
    """Sanitize every diagnostic URL before append-only provenance is stored."""
    return redact_text(redact_url(url), secrets=secrets)
