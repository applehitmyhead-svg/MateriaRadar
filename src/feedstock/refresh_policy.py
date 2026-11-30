"""Choose due price series without treating a successful check as a new quote."""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from . import catalogs, clock, config, db, market_settings
from .config import SeriesSpec
from .registry import get as get_source


@dataclass(frozen=True)
class RefreshPlan:
    specs: list[SeriesSpec]
    fresh: int = 0

    @property
    def total(self) -> int:
        return len(self.specs) + self.fresh


def _due(spec: SeriesSpec, row, moment: datetime) -> bool:
    if row is None or not row["last_success_utc"]:
        return True
    # Failures, cancelled work and historical operations must not suppress a
    # fresh incremental check, even if an earlier successful fetch was recent.
    if row["last_status"] not in {"ok", "not_modified", "no_data"} or row["last_mode"] != "ingest":
        return True
    if row["source_type"] != spec.source or row["display_name"] != spec.display_name:
        return True
    if row["config_hash"] != spec.config_hash or row["parser_version"] != get_source(spec.source).parser_version:
        return True
    fields = ("unit", "currency", "quantity_unit", "tz", "frequency", "decimals", "price_type")
    if any(row[field] != getattr(spec, field) for field in fields):
        return True
    try:
        checked = clock.parse_ts(row["last_success_utc"])
        version_started = clock.parse_ts(row["valid_from_utc"])
    except ValueError:
        return True
    if checked > moment or checked < version_started:
        return True
    # A bounded customs catch-up checked only an old interval. Let the next
    # scheduled run continue it; do not present an unexamined tail as current.
    if spec.source == "comtrade" and spec.frequency == "M":
        try:
            if date.fromisoformat(row["last_window_end"]) < moment.astimezone(ZoneInfo(spec.tz)).date():
                return True
        except (TypeError, ValueError):
            return True
    # Short checks catch late publications and revisions without assuming exact
    # publication dates or waiting an entire week/month/quarter for another try.
    interval = timedelta(hours=1 if spec.frequency in {"B", "D"} else 24)
    return moment - checked >= interval


def plan(cfg, catalog: str | None = None, *, full: bool = False) -> RefreshPlan:
    preferences, secrets = market_settings.load(), config.load_secrets()
    secret_names = {name for name, value in secrets.items() if str(value).strip()}
    enabled = {source for source in {s.source for s in cfg.series}
               if market_settings.source_enabled(source, cfg.series, secret_names, preferences)}
    specs = [s for s in cfg.series if s.active and s.source in enabled
             and not market_settings.source_problem(s, secret_names)]
    if catalog:
        specs = catalogs.scope_keys(catalogs.book(catalog), specs)
    if full or not specs or not db.db_path().is_file():
        return RefreshPlan(specs)
    with closing(db.connect(readonly=True)) as conn:
        conn.execute("BEGIN")
        if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
            return RefreshPlan(specs)
        rows = {row["series_key"]: row for row in conn.execute("""
            SELECT s.*, v.config_hash, v.parser_version, v.unit, v.currency,
                   v.quantity_unit, v.tz, v.frequency, v.decimals, v.price_type,
                   v.valid_from_utc, rs.status last_status, r.mode last_mode,
                   rs.window_end last_window_end
            FROM series s
            JOIN series_version v ON v.sv_id=(
                SELECT sv_id FROM series_version WHERE series_id=s.series_id
                ORDER BY version DESC LIMIT 1)
            LEFT JOIN run_series rs ON rs.series_id=s.series_id AND rs.run_id=(
                SELECT max(run_id) FROM run_series WHERE series_id=s.series_id)
            LEFT JOIN run r ON r.run_id=rs.run_id
        """)}
    moment = clock.now()
    selected = [s for s in specs if _due(s, rows.get(s.key), moment)]
    return RefreshPlan(selected, len(specs) - len(selected))
