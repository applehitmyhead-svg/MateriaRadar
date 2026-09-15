"""Auditable, resumable history recovery using the ordinary versioned ingest engine.

A successful job means its source was processed and returned observations, never that
every calendar day has a price. Empty responses and failures remain retryable.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import os
import re
import tempfile
import tomllib
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

from . import clock, db
from .config import Config
from .errors import ConfigError
from .registry import get as get_source


@dataclass(frozen=True)
class Job:
    id: str
    series: str
    mode: str
    since: date | None
    until: date | None
    reason: str


@dataclass(frozen=True)
class Plan:
    id: str
    jobs: list[Job]
    delay_ms: int = 1000
    timeout_seconds: float = 15
    max_attempts: int = 1


def month_windows(start: date, end: date):
    """Inclusive date-only windows, including both partial boundary months."""
    if end < start:
        raise ConfigError("backfill until precedes since")
    cursor = start
    while cursor <= end:
        last = date(cursor.year, cursor.month, calendar.monthrange(cursor.year, cursor.month)[1])
        stop = min(last, end)
        yield cursor, stop
        if stop == end:
            break
        cursor = date(last.year + (last.month == 12), last.month % 12 + 1, 1)


def load_plan(path: Path, cfg: Config) -> Plan:
    with path.open("rb") as handle:
        raw = tomllib.load(handle)
    if raw.get("version") != 1:
        raise ConfigError("backfill plan requires version = 1")
    plan_id = raw.get("id", "")
    if not isinstance(plan_id, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", plan_id):
        raise ConfigError("backfill plan id must contain lowercase letters, digits, - or _")
    jobs = []
    seen = set()
    for item in raw.get("jobs", []):
        identity = item.get("id", "")
        if not isinstance(identity, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", identity):
            raise ConfigError("each backfill job needs a unique plain id")
        spec = cfg.by_key(item.get("series", ""))
        mode = item.get("mode")
        reason = item.get("reason", "")
        if mode not in {"ingest", "reparse"} or not isinstance(reason, str) or not reason.strip():
            raise ConfigError(f"{identity}: requires ingest/reparse mode and a reason")
        if mode == "reparse":
            if any(key in item for key in ("since", "until", "chunk")):
                raise ConfigError(f"{identity}: reparse uses archived windows, not date overrides")
            windows = [(None, None)]
        else:
            try:
                start = date.fromisoformat(str(item["since"]))
                end = date.fromisoformat(str(item["until"]))
            except (KeyError, ValueError) as exc:
                raise ConfigError(f"{identity}: requires since/until dates") from exc
            if end < start or item.get("chunk") not in {None, "month"}:
                raise ConfigError(f"{identity}: invalid date range or chunk")
            windows = list(month_windows(start, end)) if item.get("chunk") else [(start, end)]
        for start, end in windows:
            job_id = f"{identity}:{start:%Y-%m}" if item.get("chunk") else identity
            if job_id in seen:
                raise ConfigError(f"duplicate backfill job {job_id}")
            seen.add(job_id)
            jobs.append(Job(job_id, spec.key, mode, start, end, reason))
    if not jobs:
        raise ConfigError("backfill plan has no jobs")
    settings = raw.get("settings", {})
    delay = int(settings.get("delay_ms", 1000))
    timeout = float(settings.get("timeout_seconds", 15))
    attempts = int(settings.get("max_attempts", 1))
    if not 0 <= delay <= 60_000 or not 0 < timeout <= 120 or not 1 <= attempts <= 5:
        raise ConfigError("backfill transport settings outside allowed bounds")
    return Plan(plan_id, jobs, delay, timeout, attempts)


def _fingerprint(job: Job, cfg: Config, conn) -> str:
    spec = cfg.by_key(job.series)
    payload = {"job": asdict(job), "spec": asdict(spec),
               "parser_version": get_source(spec.source).parser_version}
    if job.mode == "reparse":
        payload["last_archive"] = conn.execute(
            "SELECT MAX(fetch_id) FROM fetch f JOIN series s USING(series_id)"
            " WHERE s.series_key=? AND f.outcome='ok' AND f.sha256 IS NOT NULL",
            (job.series,)).fetchone()[0]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _save(path: Path, state: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.stem}-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def _completed(conn, previous: dict, fingerprint: str, series: str) -> bool:
    if previous.get("status") != "completed" or previous.get("fingerprint") != fingerprint:
        return False
    row = conn.execute(
        "SELECT r.started_utc, rs.status, rs.n_new+rs.n_revised+rs.n_unchanged AS points"
        " FROM run r JOIN run_series rs USING(run_id) JOIN series s USING(series_id)"
        " WHERE r.run_id=? AND s.series_key=?",
        (previous.get("run_id"), series)).fetchone()
    return bool(row and row["started_utc"] == previous.get("run_started_utc")
                and row["status"] != "failed" and row["points"] > 0)


def run_plan(conn, cfg: Config, plan: Plan, engine, *, state_path: Path | None = None,
             only: list[str] | None = None, max_jobs: int | None = None,
             retry_completed: bool = False, emit=print) -> dict:
    """Caller holds IngestLock. Each job uses Engine's per-series transaction/ledger."""
    jobs = [job for job in plan.jobs if not only or job.id in only or job.id.split(":")[0] in only]
    if only and any(not any(job.id == name or job.id.split(":")[0] == name for job in jobs)
                    for name in only):
        raise ConfigError("unknown --job in backfill plan")
    if max_jobs is not None and max_jobs < 1:
        raise ConfigError("--max-jobs must be positive")
    path = state_path or db.data_dir() / "backfill" / f"{plan.id}.json"
    database = str(Path(conn.execute("PRAGMA database_list").fetchone()[2]).resolve())
    if path.resolve() == Path(database):
        raise ConfigError("backfill state cannot overwrite its database")
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "version": 1, "plan_id": plan.id, "database": database, "jobs": {}}
    if state.get("version") != 1 or state.get("plan_id") != plan.id or state.get("database") != database:
        raise ConfigError("backfill state belongs to another plan or database")
    attempted = skipped = unresolved = 0
    for job in jobs:
        fingerprint = _fingerprint(job, cfg, conn)
        previous = state["jobs"].get(job.id, {})
        if not retry_completed and _completed(conn, previous, fingerprint, job.series):
            skipped += 1
            continue
        if max_jobs is not None and attempted >= max_jobs:
            unresolved += 1
            continue
        emit(f"回填 {job.id}：{job.series} {job.mode} {job.since or ''} {job.until or ''}")
        attempt = {"started_utc": clock.ts(), "fingerprint": fingerprint, "status": "running"}
        history = previous.get("attempts", [])
        state["jobs"][job.id] = {**asdict(job), "since": str(job.since) if job.since else None,
                                  "until": str(job.until) if job.until else None,
                                  **attempt, "attempts": history}
        _save(path, state)
        specs = [cfg.by_key(job.series)]
        result = (engine.reparse(specs) if job.mode == "reparse" else
                  engine.ingest(specs, mode="backfill", since=job.since, until=job.until))
        detail = result.series[0]
        stats = asdict(detail.stats)
        points = detail.stats.new + detail.stats.revised + detail.stats.unchanged
        status = ("failed" if detail.status == "failed" else
                  "completed" if points else "unresolved")
        attempt.update(status=status, run_id=result.run_id, finished_utc=clock.ts(),
                       stats=stats, error=detail.error,
                       run_started_utc=conn.execute("SELECT started_utc FROM run WHERE run_id=?",
                                                    (result.run_id,)).fetchone()[0])
        history.append(dict(attempt))
        state["jobs"][job.id].update(attempt)
        _save(path, state)
        attempted += 1
        unresolved += status != "completed"
        emit(f"  {status} run={result.run_id} {stats}" + (f" {detail.error}" if detail.error else ""))
    summary = {"attempted": attempted, "skipped_completed": skipped, "unresolved": unresolved,
               "state": str(path), "jobs": len(jobs)}
    emit(f"回填結果：{json.dumps(summary, ensure_ascii=False)}")
    return summary
