"""Command line interface.

Subcommands are deliberately few in v1: the ones needed to prove the pipeline works and to
answer "where did this number come from".
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import sqlite3
import sys
from datetime import date
from pathlib import Path

from . import catalogs, db
from . import config as config_mod
from .engine import Engine
from .errors import FeedstockError
from .registry import SOURCES
from .transport import Transport

# Which FX series converts a given native unit to USD/MT. Chinese futures (cn.fut.*) are
# excluded from CNY conversion by the caller — the user prices those in native CNY.
_USD_FX = {"CNY/MT": "intl.fx.usdcny", "JPY/MT": "intl.fx.usdjpy"}


def _connect() -> sqlite3.Connection:
    return db.connect()


def _wait_writable(path: Path, timeout_s: float = 30.0) -> None:
    """Block until `path` can be opened for writing (or does not exist yet).

    Excel holds an open workbook with a deny-write share, so rebuilding into it raises
    PermissionError. The catalog's own 更新價格 macro closes the workbook a moment after it
    Shells the launcher; the seconds until Excel releases the file are the gap this covers —
    and if someone still has it open, a readable countdown replaces a traceback. Gives up
    after `timeout_s` and lets the builder raise the real error."""
    import time
    deadline = time.monotonic() + timeout_s
    announced = False
    while True:
        try:
            with open(path, "r+b"):
                return
        except FileNotFoundError:
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                return
            if not announced:
                print(f"{path.name} 仍在 Excel 中開啟，等待關閉…（最多 {int(timeout_s)} 秒）",
                      flush=True)
                announced = True
            time.sleep(1)


def cmd_init(args: argparse.Namespace) -> int:
    from . import seed

    path = seed.ensure_database()
    print(f"data dir : {db.data_dir()}")
    print(f"database : {path}")
    conn = _connect()
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    tables = conn.execute(
        "SELECT count(*) FROM sqlite_master WHERE type='table'"
    ).fetchone()[0]
    conn.close()
    print(f"schema   : v{version} ({tables} tables)")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True
    print(f"python   : {sys.version.split()[0]}")
    print(f"sqlite   : {sqlite3.sqlite_version}")
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo("Asia/Shanghai")
        print("tzdata   : ok (Asia/Shanghai resolves)")
    except Exception as exc:
        ok = False
        print(f"tzdata   : FAIL {exc}")
    print(f"data dir : {db.data_dir()}")
    print(f"adapters : {', '.join(sorted(SOURCES))}")
    try:
        cfg = config_mod.load()
        active = [s for s in cfg.series if s.active]
        print(f"config   : {len(cfg.series)} series ({len(active)} active)")
        by_source: dict[str, int] = {}
        for spec in cfg.series:
            by_source[spec.source] = by_source.get(spec.source, 0) + 1
        for name, count in sorted(by_source.items()):
            print(f"           {name}: {count}")
    except FeedstockError as exc:
        ok = False
        print(f"config   : FAIL {exc}")
    if not db.db_path().is_file():
        print("schema   : not initialized (run feedstock init)")
        return 1
    with contextlib.closing(db.connect(readonly=True)) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version:
            marker = conn.execute("SELECT value FROM schema_meta WHERE key='imported_seed_raw_included'").fetchone()
            if marker and marker[0] == "false":
                print("history  : 完整價格種子；未附舊 raw 回應，舊資料僅可查詢／匯出，無法重播")
    print(f"schema   : v{version}")
    return 0 if ok else 1


def cmd_ingest(args: argparse.Namespace) -> int:
    cfg = config_mod.load()
    specs = [cfg.by_key(k) for k in args.series] if args.series else \
        [s for s in cfg.series if s.active]
    if args.source:
        specs = [s for s in specs if s.source == args.source]
    if not specs:
        print("no matching series", file=sys.stderr)
        return 2

    conn = _connect()
    transport_kwargs = {
        "timeout": float(cfg.settings.get("timeout_seconds", 30)),
        "max_attempts": int(cfg.settings.get("max_attempts", 3)),
    }
    if user_agent := cfg.settings.get("user_agent"):
        transport_kwargs["user_agent"] = user_agent
    if relaxed := cfg.settings.get("relaxed_tls_hosts"):
        transport_kwargs["relaxed_tls_hosts"] = relaxed
    engine = Engine(conn, cfg, transport=Transport(**transport_kwargs),
                    secrets=config_mod.load_secrets(),
                    request_delay_ms=int(args.delay_ms))
    since = date.fromisoformat(args.since) if args.since else None
    until = date.fromisoformat(args.until) if args.until else None
    outcome = engine.ingest(specs, since=since, until=until, dry_run=args.dry_run,
                            activity=lambda state: print(state.message(), flush=True), retry_slow=True)

    width = max(len(s.key) for s in specs)
    for series in outcome.series:
        if series.status == "failed":
            print(f"  {series.key:<{width}}  FAILED  {series.error}")
        else:
            print(f"  {series.key:<{width}}  {series.status:<8} {series.stats}")
    print(f"\nrun {outcome.run_id}: {outcome.status} "
          f"({len(outcome.series)} series, {len(outcome.failed)} failed)"
          + ("  [dry-run: nothing written]" if args.dry_run else ""))
    conn.close()
    return 0 if outcome.status == "ok" else 1


def cmd_reparse(args: argparse.Namespace) -> int:
    """Re-parse archived payloads with the current adapters — zero network."""
    cfg = config_mod.load()
    specs = [cfg.by_key(k) for k in args.series]
    conn = _connect()
    engine = Engine(conn, cfg, secrets=config_mod.load_secrets())
    outcome = engine.reparse(specs)
    width = max(len(s.key) for s in specs)
    for series in outcome.series:
        if series.status == "failed":
            print(f"  {series.key:<{width}}  FAILED  {series.error}")
        else:
            print(f"  {series.key:<{width}}  {series.status:<8} {series.stats}")
    print(f"\nrun {outcome.run_id}: {outcome.status} (reparse, no network)")
    conn.close()
    return 0 if outcome.status == "ok" else 1


def cmd_backfill(args: argparse.Namespace) -> int:
    from . import backfill, seed, service
    from .lock import IngestLock

    cfg = config_mod.load()
    plan = backfill.load_plan(Path(args.plan), cfg)
    if args.check:
        for job in plan.jobs:
            print(f"{job.id}: {job.series} {job.mode} {job.since or ''} {job.until or ''}")
        print(f"{len(plan.jobs)} 個回填工作；設定驗證完成，未寫入資料。")
        return 0
    with IngestLock():
        seed.ensure_database()
        with contextlib.closing(_connect()) as conn:
            engine = service.make_engine(conn, cfg, delay_ms=plan.delay_ms)
            engine.transport.timeout = plan.timeout_seconds
            engine.transport.max_attempts = plan.max_attempts
            result = backfill.run_plan(conn, cfg, plan, engine, only=args.job,
                                       max_jobs=args.max_jobs, retry_completed=args.retry_completed,
                                       emit=lambda message: print(message, flush=True))
            export_failed = 0
            if args.export:
                conn.execute("BEGIN")
                try:
                    exported = service.export_books(conn, legacy=True)
                    export_failed = exported.failed
                finally:
                    conn.rollback()
    return 1 if result["unresolved"] or export_failed else 0


def cmd_get(args: argparse.Namespace) -> int:
    conn = db.connect(readonly=True)
    sql = ("SELECT obs_date, point_key, value_text, value_num, unit, currency, revision, flags"
           "  FROM v_price WHERE series_key = ?")
    params: list[object] = [args.series]
    if args.since:
        sql += " AND obs_date >= ?"
        params.append(args.since)
    if args.until:
        sql += " AND obs_date <= ?"
        params.append(args.until)
    sql += " ORDER BY obs_date DESC, point_key LIMIT ?"
    params.append(args.limit)
    rows = conn.execute(sql, params).fetchall()

    # Dual-currency: convert native CNY/MT (non-futures) or JPY/MT to USD/MT at each row's
    # as-of daily FX. `--no-usd` opts out; a series already in USD, or in any other unit,
    # simply gets no USD column.
    units = {r["unit"] for r in rows}
    unit = next(iter(units)) if len(units) == 1 else None
    fx_series = _USD_FX.get(unit or "")
    if args.series.startswith("cn.fut.") or getattr(args, "no_usd", False):
        fx_series = None
    fx = conn.execute(
        "SELECT obs_date, value_num FROM v_price WHERE series_key = ? AND value_num IS NOT NULL"
        " ORDER BY obs_date", (fx_series,)).fetchall() if fx_series else []
    conn.close()
    if not rows:
        print(f"no observations for {args.series}")
        return 1

    fx_dates = [r["obs_date"] for r in fx]
    fx_rates = [r["value_num"] for r in fx]

    def usd_of(obs_date: str, value_num: float | None) -> str:
        if not fx or value_num is None:
            return ""
        index = bisect.bisect_right(fx_dates, obs_date) - 1   # latest rate on/before the day
        return f"{value_num / fx_rates[index]:>12,.2f}" if index >= 0 else ""

    value_header = unit or "value"       # the unit labels the value column; no separate column
    header = f"{'date':<12} {'point':<8} {value_header:>14}"
    print(header + (f" {'USD/MT':>12}" if fx else ""))
    for row in rows:
        line = f"{row['obs_date']:<12} {row['point_key'] or '-':<8} {row['value_text']:>14}"
        if fx:
            line += " " + usd_of(row["obs_date"], row["value_num"])
        print(line
              + (f"  rev{row['revision']}" if row["revision"] else "")
              + (f"  [{row['flags']}]" if row["flags"] else ""))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    from . import service

    selected = args.book or ("grease" if args.grease else "coalchem" if args.coalchem else None)
    folder = getattr(args, "out_dir", None)
    if args.out and folder:
        raise config_mod.ConfigError("--out and --out-dir cannot be combined")
    if not folder:
        selected = selected or "petrochem"
    window = args.window if (args.window != 400 or not args.monthly) else 0
    with contextlib.closing(db.connect(readonly=True)) as conn:
        conn.execute("BEGIN")
        result = service.export_books(
            conn, catalog=selected, out_dir=Path(folder) if folder else None,
            out_path=Path(args.out) if args.out else None, window_days=window,
            monthly=args.monthly, legacy=not folder and not args.out)
        conn.rollback()
    return result.exit_code


def _daily_specs(specs: list) -> list:
    """The 更新當日價格 scope: every active series except the monthly-cadence ones.

    Cadence is the series' own `frequency` (B business-daily, D daily, I irregular,
    M monthly). The M set is exactly the slow customs/statistics tier — Korea customs,
    UN Comtrade, Japan e-Stat, World Bank, 中石化 monthly notices — which publishes once a
    month and costs up to half an hour of rate-limited API waits; those belong to the
    更新當月價格 button. Keyed on frequency, not on a hand-kept list, so a new series is
    classified by the one field it already has to declare."""
    return [s for s in specs if s.frequency != "M"]


# bin\refresh.cmd's per-book file names, alongside catalogs.CATALOG_LABELS' 中文 labels —
# both derived from catalogs.BOOKS, in registry order.
_CATALOG_LABEL = {b.name: f"{b.label} {b.file_stem}" for b in catalogs.BOOKS}


def _catalog_specs(specs: list, catalog: str | None) -> list:
    """Which series one catalog's own 更新 buttons fetch.

    The oleochem workbook is built from the grease.* series, the coalchem workbook from
    coal.* plus the mainline series it reuses unchanged (catalogs.COAL_SHARED — no
    duplicate ingestion), and everything else feeds the petrochem (residual) workbook; the
    intl.fx.* rates convert all three, so they ride along with any of them (three daily
    Yahoo series — cheap to fetch more than once). None means every series — the control
    workbook's button and the plain command line. `catalogs.scope_keys` implements the
    residual-vs-prefixed split generically over `catalogs.BOOKS`, so a fourth book needs no
    edit here."""
    if catalog is None:
        return list(specs)
    return catalogs.scope_keys(catalogs.book(catalog), specs)


def cmd_refresh(args: argparse.Namespace) -> int:
    """Legacy VBA/CLI refresh retains xlsm paths while sharing ingest and atomic export."""
    from . import refresh_policy, service

    cfg = config_mod.load()
    catalog = getattr(args, "catalog", None)
    selection = refresh_policy.plan(cfg, catalog, full=not args.daily)
    specs = selection.specs
    print(f"{'日常更新' if args.daily else '完整檢查所有來源'}・"
          f"{_CATALOG_LABEL.get(catalog, '七份目錄')}：{len(specs)} 個序列。", flush=True)
    print(f"更新範圍：可用 {selection.total} 項，檢查 {len(specs)} 項，略過剛已成功檢查的 {selection.fresh} 項。", flush=True)

    def progress(done, total, result):
        if result.status == "deferred":
            print(f"[{done}/{total}] {result.key}：已暫緩，第一輪完成後重試。", flush=True)
            return
        print(f"[{done}/{total}] {result.key}: {result.status} "
              f"{result.error or result.stats}", flush=True)

    with contextlib.closing(_connect()) as conn:
        if specs:
            print("先完成第一輪，等待較久的來源會排到最後重試。", flush=True)
            outcome = service.make_engine(conn, cfg).ingest(
                specs, progress=progress, activity=lambda state: print(state.message(), flush=True), retry_slow=True)
            failed = bool(outcome.failed)
        else:
            print("來源尚未到檢查時間；沿用既有價格重建報表。", flush=True)
            failed = False
        result = service.export_books(conn, catalog=catalog, window_days=args.window, legacy=True)
    return 1 if failed or result.failed else 0


def cmd_desktop_refresh(args: argparse.Namespace) -> int:
    from . import service, settings

    daily = settings.load().daily if args.daily is None else args.daily
    result = service.run_job("refresh", catalog=args.catalog, daily=daily,
                             out_dir=Path(args.out_dir) if args.out_dir else None,
                             window_days=args.window, scheduled=args.scheduled)
    return result.exit_code


def cmd_seed(args: argparse.Namespace) -> int:
    import json

    from . import paths, seed
    from .lock import IngestLock

    manifest = Path(args.manifest) if args.manifest else paths.resource_root() / "seed" / "manifest.json"
    if args.action == "pack":
        if not args.out_dir:
            raise config_mod.ConfigError("seed pack requires --out-dir")
        print(seed.pack(Path(args.source) if args.source else db.db_path(), Path(args.out_dir),
                        for_distribution=args.for_distribution))
    elif args.action == "import":
        with IngestLock():
            print(seed.import_seed(manifest, db.db_path()))
    else:
        print(json.dumps(json.loads(manifest.read_text(encoding="utf-8")), ensure_ascii=False, indent=2))
    return 0


def cmd_desktop_schedule(args: argparse.Namespace) -> int:
    from .scheduler import desktop

    if args.action == "preview":
        print(desktop.preview(args.at))
    elif args.action == "status":
        print(desktop.status().description)
    elif args.action == "install":
        desktop.install(args.at, replace_existing=args.replace_existing)
        print(desktop.status().description)
    else:
        desktop.remove(owned_only=args.owned_only)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    conn = db.connect(readonly=True)
    rows = conn.execute(
        "SELECT series_key, active, cursor_obs_date, latest_obs_date, last_ok_fetch_utc,"
        "       n_open_issues FROM v_health ORDER BY series_key"
    ).fetchall()
    conn.close()
    if not rows:
        print("no series registered yet — run `feedstock ingest` first")
        return 1
    width = max(len(r["series_key"]) for r in rows)
    print(f"{'series':<{width}}  {'latest':<12} {'last fetch (UTC)':<26} issues")
    for row in rows:
        print(f"{row['series_key']:<{width}}  {row['latest_obs_date'] or '-':<12} "
              f"{(row['last_ok_fetch_utc'] or '-'):<26} {row['n_open_issues']}")
    return 0


def cmd_why(args: argparse.Namespace) -> int:
    """Provenance walk: where exactly did one number come from?"""
    conn = db.connect(readonly=True)
    rows = conn.execute(
        "SELECT o.obs_date, o.point_key, o.revision, o.status, o.value_text, o.value_raw,"
        "       o.known_from_utc, o.known_to_utc, o.confirmations, o.row_locator,"
        "       o.blob_sha256, o.parser_version, f.url_redacted, f.http_status, f.finished_utc"
        "  FROM observation o"
        "  JOIN series s ON s.series_id = o.series_id"
        "  JOIN fetch f ON f.fetch_id = o.known_from_fetch"
        " WHERE s.series_key = ? AND o.obs_date = ?"
        " ORDER BY o.point_key, o.revision",
        (args.series, args.date),
    ).fetchall()
    conn.close()
    if not rows:
        print(f"no observation for {args.series} on {args.date}")
        return 1
    for row in rows:
        state = "current" if row["known_to_utc"] is None else f"superseded {row['known_to_utc']}"
        print(f"\n{args.series}  {row['obs_date']}"
              + (f"  [{row['point_key']}]" if row["point_key"] else ""))
        print(f"  value        {row['value_text']}   (raw {row['value_raw']!r})")
        print(f"  revision     {row['revision']}  status={row['status']}  {state}")
        print(f"  known from   {row['known_from_utc']}  confirmations={row['confirmations']}")
        print(f"  parsed by    parser v{row['parser_version']}  at {row['row_locator']}")
        print(f"  fetched      HTTP {row['http_status']}  {row['finished_utc']}")
        print(f"  url          {row['url_redacted']}")
        print(f"  payload      sha256 {row['blob_sha256']}")
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    from . import schedule_win
    times = schedule_win.parse_times(args.at)
    if args.action == "preview":
        # Show exactly what install would create, registering nothing.
        import shutil
        uv_exe = shutil.which("uv") or "<uv.exe not on PATH>"
        root = schedule_win.repo_root()
        command = schedule_win.scheduled_command()
        print(f"task    : {schedule_win.TASK_NAME}")
        print(f"triggers: {', '.join(f'{s:%H:%M}' for s in times)} daily")
        print(r"--- bin\ingest.cmd ---")
        print(schedule_win.render_cmd(uv_exe, root))
        print(r"--- bineedstock-task.xml ---")
        print(schedule_win.render_task_xml(times, Path(command[0]), arguments=command[1:],
                                          working_directory=root))
        return 0
    if args.action == "install":
        return schedule_win.install(times)
    if args.action == "status":
        return schedule_win.status()
    return schedule_win.remove()


def cmd_button(args: argparse.Namespace) -> int:
    """Write bin\\refresh.cmd — the launcher the catalogs' 更新價格 tab (and the
    原物料價格一鍵更新.xlsm button) Shells."""
    from . import schedule_win
    if args.action == "preview":
        import shutil
        uv_exe = shutil.which("uv") or "<uv.exe not on PATH>"
        print(r"--- bin\refresh.cmd ---")
        print(schedule_win.render_refresh_cmd(uv_exe, schedule_win.repo_root()))
        return 0
    cmd_path = schedule_win.write_refresh_artifact()
    docs = schedule_win.repo_root() / "docs"
    print(f"wrote {cmd_path}")
    workbooks = " 或 ".join(str(docs / f"{b.file_stem}.xlsm") for b in catalogs.BOOKS)
    print(f"開啟 {workbooks}，最左『更新價格』分頁點藍色格「▶ 更新最新價格」即可一鍵更新。")
    print(f"（{docs / '原物料價格一鍵更新.xlsm'} 的按鈕走同一個啟動器。首次開檔請點「啟用內容」；"
          "要一勞永逸，在 Excel 信任中心把 docs 資料夾加為信任位置。）")
    return 0


def cmd_sql(args: argparse.Namespace) -> int:
    """Read-only ad-hoc query — the deliberate replacement for the missing sqlite3.exe."""
    conn = db.connect(readonly=True)
    try:
        rows = conn.execute(args.query).fetchall()
    except sqlite3.Error as exc:
        print(f"sql error: {exc}", file=sys.stderr)
        return 2
    finally:
        conn.close()
    if not rows:
        print("(no rows)")
        return 0
    headers = rows[0].keys()
    widths = [max(len(h), max(len(str(r[h])) for r in rows)) for h in headers]
    print("  ".join(h.ljust(w) for h, w in zip(headers, widths, strict=True)))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        print("  ".join(str(row[h]).ljust(w) for h, w in zip(headers, widths, strict=True)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="feedstock",
                                     description="Local-first commodity price pipeline")
    from . import __version__

    parser.add_argument("--version", action="version", version=f"Feedstock {__version__}")
    parser.add_argument("--data-dir", help="use an explicit local database/settings directory")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create the data dir and apply migrations").set_defaults(func=cmd_init)
    sub.add_parser("doctor", help="pre-flight environment and config audit").set_defaults(func=cmd_doctor)

    ingest = sub.add_parser("ingest", help="fetch, parse and store")
    ingest.add_argument("--series", action="append", help="series key (repeatable); default all active")
    ingest.add_argument("--source", help="limit to one adapter, e.g. ppi_board")
    ingest.add_argument("--since", help="window start YYYY-MM-DD")
    ingest.add_argument("--until", help="window end YYYY-MM-DD")
    ingest.add_argument("--dry-run", action="store_true", help="fetch and parse, write nothing")
    ingest.add_argument("--delay-ms", type=int, default=150,
                        help="politeness gap between network hits (default 150); raise it "
                             "for bulk backfills of rate-limited hosts, e.g. 1500 for sci99")

    reparse = sub.add_parser("reparse",
                             help="re-parse archived payloads with current adapters (no network)")
    reparse.add_argument("--series", action="append", required=True,
                         help="series key (repeatable)")
    reparse.set_defaults(func=cmd_reparse)
    ingest.set_defaults(func=cmd_ingest)

    backfill = sub.add_parser("backfill", help="run a resumable, versioned history-recovery plan")
    backfill.add_argument("--plan", required=True, help="TOML recovery plan")
    backfill.add_argument("--check", action="store_true", help="validate and list jobs without writes")
    backfill.add_argument("--job", action="append", help="limit to job id (repeatable)")
    backfill.add_argument("--max-jobs", type=int, help="bound attempts; unfinished jobs remain pending")
    backfill.add_argument("--retry-completed", action="store_true", help="also revisit completed jobs")
    backfill.add_argument("--export", action="store_true", help="rebuild all seven price books after recovery")
    backfill.set_defaults(func=cmd_backfill)

    get = sub.add_parser("get", help="read stored values")
    get.add_argument("series")
    get.add_argument("--since")
    get.add_argument("--until")
    get.add_argument("--limit", type=int, default=30)
    get.add_argument("--no-usd", action="store_true",
                     help="hide the USD/MT column (shown by default for CNY/MT & JPY/MT)")
    get.set_defaults(func=cmd_get)

    export = sub.add_parser("export", help="regenerate the spot product catalog .xlsm")
    export.add_argument("--out", help="output path (default docs/petrochem-price.xlsm); "
                                      "a .xlsm target gets the 更新價格 tab + macro, .xlsx neither")
    export.add_argument("--out-dir", help="write all seven macro-free .xlsx books to this folder; --book limits scope")
    export.add_argument("--window", type=int, default=400,
                        help="daily-grid window in calendar days for the category sheets (default 400)")
    export.add_argument("--monthly", action="store_true",
                        help="one row per month (month-end) over the full span — the deep-history "
                             "view; writes to *-history.xlsx. --window still narrows it if given")
    export_book = export.add_mutually_exclusive_group()
    export_book.add_argument("--book", choices=[b.name for b in catalogs.BOOKS],
                             help="build one book's independent catalog by name; "
                                  "--grease/--coalchem below are the older aliases")
    export_book.add_argument("--grease", action="store_true",
                             help="alias for --book grease (docs/oleochem-price.xlsm)")
    export_book.add_argument("--coalchem", action="store_true",
                             help="alias for --book coalchem (docs/coalchem-price.xlsm)")
    export.set_defaults(func=cmd_export)

    refresh = sub.add_parser("refresh",
                             help="ingest the active series then rebuild all registered catalogs "
                                  "(what the Excel 更新 buttons run)")
    refresh_mode = refresh.add_mutually_exclusive_group()
    refresh_mode.add_argument("--daily", action="store_true", default=True,
                              help="routine update: check due daily and periodic references (default)")
    refresh_mode.add_argument("--full", dest="daily", action="store_false",
                              help="check every enabled series, bypassing recent successful checks")
    refresh.add_argument("--catalog", choices=[b.name for b in catalogs.BOOKS],
                         help="fetch only that workbook's series and rebuild only it (what the "
                              f"buttons inside each catalog run); default all {len(catalogs.BOOKS)} workbooks")
    refresh.add_argument("--window", type=int, default=400,
                         help="daily-grid window in calendar days (default 400)")
    refresh.set_defaults(func=cmd_refresh)

    sub.add_parser("status", help="per-series health").set_defaults(func=cmd_status)

    why = sub.add_parser("why", help="provenance for one number")
    why.add_argument("series")
    why.add_argument("date")
    why.set_defaults(func=cmd_why)

    sql = sub.add_parser("sql", help="read-only ad-hoc query")
    sql.add_argument("query")
    sql.set_defaults(func=cmd_sql)

    schedule = sub.add_parser("schedule", help="Windows Task Scheduler automation")
    schedule.add_argument("action", choices=["install", "status", "remove", "preview"])
    schedule.add_argument("--at", action="append", metavar="HH:MM",
                          help="trigger time, repeatable (default 07:00 11:00 15:00)")
    schedule.set_defaults(func=cmd_schedule)

    button = sub.add_parser("button",
                            help="write bin\\refresh.cmd — the launcher the catalogs' 更新價格 "
                                 "tab and the 原物料價格一鍵更新.xlsm button run")
    button.add_argument("action", choices=["install", "preview"])
    button.set_defaults(func=cmd_button)
    desktop = sub.add_parser("desktop-refresh", help="refresh the desktop app books (no macros)")
    desktop_mode = desktop.add_mutually_exclusive_group()
    desktop_mode.add_argument("--daily", action="store_true", default=None)
    desktop_mode.add_argument("--full", dest="daily", action="store_false")
    desktop.add_argument("--catalog", choices=[b.name for b in catalogs.BOOKS])
    desktop.add_argument("--out-dir")
    desktop.add_argument("--window", type=int, default=400)
    desktop.add_argument("--scheduled", action="store_true")
    desktop.set_defaults(func=cmd_desktop_refresh)
    seed = sub.add_parser("seed", help="pack, import or inspect a historical database seed")
    seed.add_argument("action", choices=["pack", "import", "info"])
    seed.add_argument("--source")
    seed.add_argument("--out-dir")
    seed.add_argument("--manifest")
    seed.add_argument("--for-distribution", action="store_true",
                      help="clear machine identifiers and diagnostic details in the seed copy")
    seed.set_defaults(func=cmd_seed)
    desktop_schedule = sub.add_parser("desktop-schedule", help="manage the desktop app background refresh")
    desktop_schedule.add_argument("action", choices=["install", "status", "remove", "preview"])
    desktop_schedule.add_argument("--at", action="append")
    desktop_schedule.add_argument("--owned-only", action="store_true")
    desktop_schedule.add_argument("--replace-existing", action="store_true",
                                  help="explicitly back up and replace a different installation's task")
    desktop_schedule.set_defaults(func=cmd_desktop_schedule)
    return parser


def _force_utf8_output() -> None:
    """Print UTF-8 regardless of the console code page.

    Every commodity name in this project is Chinese, and a Windows console defaulting to
    cp950 raises UnicodeEncodeError partway through a table — losing the output and the
    exit code. errors='replace' means an unmappable character degrades to a placeholder
    instead of killing the command.
    """
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError, OSError):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    if (sys.argv[1:] if argv is None else argv) == ["--_http-worker"]:
        from .transport import worker_main

        return worker_main()
    _force_utf8_output()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.data_dir:
        import os

        os.environ["FEEDSTOCK_DATA_DIR"] = str(Path(args.data_dir).expanduser().resolve())
    try:
        if args.command in {"init", "ingest", "refresh", "reparse"}:
            from .lock import IngestLock

            with IngestLock():
                if args.command != "init":
                    from . import seed

                    seed.ensure_database()
                return int(args.func(args))
        return int(args.func(args))
    except FeedstockError as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
