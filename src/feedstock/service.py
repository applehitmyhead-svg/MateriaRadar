"""Desktop jobs shared by the GUI, headless CLI and OS scheduler."""

from __future__ import annotations

import contextlib
import os
import sqlite3
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from threading import Event

from . import catalogs, clock, config, db, paths, refresh_policy
from .engine import Engine, RunOutcome
from .errors import ConfigError
from .lock import BusyError, IngestLock
from .transport import Transport


@dataclass
class JobResult:
    status: str
    outputs: list[Path] = field(default_factory=list)
    failed: int = 0
    pending: list[Path] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return {"success": 0, "skipped": 0, "cancelled": 130}.get(self.status, 1)


def make_engine(conn, cfg, *, delay_ms: int = 150) -> Engine:
    kwargs = {"timeout": float(cfg.settings.get("timeout_seconds", 30)),
              "max_attempts": int(cfg.settings.get("max_attempts", 3))}
    for key in ("user_agent", "relaxed_tls_hosts"):
        if value := cfg.settings.get(key):
            kwargs[key] = value
    return Engine(conn, cfg, transport=Transport(**kwargs), secrets=config.load_secrets(),
                  request_delay_ms=delay_ms)


def ingest_specs(cfg, catalog: str | None, daily: bool):
    return refresh_policy.plan(cfg, catalog, full=not daily).specs


def export_books(conn, *, out_dir: Path | None = None, catalog: str | None = None,
                 out_path: Path | None = None, window_days: int = 400, monthly: bool = False,
                 legacy: bool = False, emit: Callable[[str], None] = print,
                 cancel: Event | None = None,
                 on_progress: Callable[[int, int], None] | None = None,
                 on_excel_locked: Callable[[Path], bool] | None = None) -> JobResult:
    if out_path is not None and catalog is None:
        raise ConfigError("a single output path requires a catalog")
    scopes = [catalogs.book(catalog)] if catalog else catalogs.BOOKS
    if cancel and cancel.is_set():
        return JobResult("cancelled")
    targets = []
    for scope in scopes:
        if out_path is not None:
            target = out_path
        elif legacy:
            target = paths.book_output(scope.name, monthly=monthly)
        else:
            folder = out_dir or paths.default_output_dir()
            target = folder / f"{scope.label}{'-history' if monthly else ''}.xlsx"
        target = target.expanduser().resolve()
        if target.suffix.lower() not in {".xlsx", ".xlsm"}:
            raise ConfigError("output must end in .xlsx or .xlsm")
        targets.append((scope, target))
    if catalog is None and not monthly:
        from .market_export import SUMMARY_NAME
        scope = catalogs.BookScope("summary", "跨產業總表", "market-summary")
        targets.append((scope, targets[0][1].parent / SUMMARY_NAME))
    if on_progress:
        on_progress(0, len(targets))
    try:
        with contextlib.ExitStack() as locks:
            # One snapshot spans all books. Per-file locks alone let a slower, older
            # snapshot overwrite newer books between files. Every single/all-book
            # entry point shares these directory locks, acquired before reading data.
            # Never wait and resume a stale snapshot after another export finishes.
            for directory in sorted({target.parent for _, target in targets}):
                directory.mkdir(parents=True, exist_ok=True)
                locks.enter_context(IngestLock(directory / ".feedstock-export.lock"))
            own_snapshot = not conn.in_transaction
            if own_snapshot:
                conn.execute("BEGIN")
            try:
                return _export_targets(conn, targets, window_days=window_days, monthly=monthly,
                                       emit=emit, cancel=cancel, on_progress=on_progress,
                                       on_excel_locked=on_excel_locked)
            finally:
                if own_snapshot:
                    conn.rollback()
    except BusyError:
        emit("另一個活頁簿匯出正在執行；本次所有表格均待重建，請稍後重新匯出。")
        if on_progress:
            on_progress(len(targets), len(targets))
        return JobResult("partial", failed=len(targets), pending=[p for _, p in targets])


def _replace_export(temporary, target, *, cancel, emit, on_excel_locked) -> bool:
    while True:
        if checkpoint := getattr(cancel, "checkpoint", None):
            checkpoint()
        if cancel and cancel.is_set():
            return False
        try:
            os.replace(temporary, target)
            return True
        except PermissionError:
            if on_excel_locked is None:
                raise
            emit(f"等待手動關閉 Excel 活頁簿：{target}")
            if not on_excel_locked(target):
                return False


def _export_targets(conn, targets, *, window_days, monthly, emit, cancel, on_progress=None,
                    on_excel_locked=None) -> JobResult:
    from . import export
    from .market import MarketData
    from .market_export import build_summary
    from .market_settings import atomic_json

    result = JobResult("success")
    data = MarketData(conn)
    for index, (scope, target) in enumerate(targets, 1):
        if checkpoint := getattr(cancel, "checkpoint", None):
            checkpoint()
        if cancel and cancel.is_set():
            result.status = "cancelled"
            break
        temporary = None
        try:
            with IngestLock(target.with_name(f".{target.name}.lock")):
                descriptor, filename = tempfile.mkstemp(prefix=f".{target.stem}-",
                                                        suffix=target.suffix, dir=target.parent)
                os.close(descriptor)
                temporary = Path(filename)
                if scope.name == "summary":
                    build_summary(data, temporary, window_days=400)
                else:
                    builder = (export.build_catalog if scope.name == "petrochem"
                               else getattr(export, f"build_{scope.name}_catalog"))
                    builder(conn, temporary, window_days=window_days, monthly=monthly, market_data=data)
                with zipfile.ZipFile(temporary) as archive:
                    required = {"[Content_Types].xml", "xl/workbook.xml"}
                    if not required.issubset(archive.namelist()) or archive.testzip() is not None:
                        raise ConfigError(f"{scope.label} 活頁簿驗證失敗，原檔已保留。")
                    if target.suffix.lower() == ".xlsx" and "xl/vbaProject.bin" in archive.namelist():
                        raise ConfigError("無巨集活頁簿意外包含 VBA，原檔已保留。")
                if cancel and cancel.is_set():
                    result.status = "cancelled"
                    break
                if not _replace_export(temporary, target, cancel=cancel, emit=emit,
                                       on_excel_locked=on_excel_locked):
                    result.status = "cancelled"
                    break
                result.outputs.append(target)
                emit(f"已產出 {scope.label}：{target}")
        except zipfile.BadZipFile as exc:
            raise ConfigError(f"{scope.label} 活頁簿損壞，原檔已保留。") from exc
        except (PermissionError, BusyError) as exc:
            result.failed += 1
            result.pending.append(target)
            result.status = "partial"
            emit(f"{scope.label} 待重建：請關閉該 Excel 檔後重試。原檔已保留。({exc})")
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        if on_progress:
            on_progress(index, len(targets))
    if result.status == "cancelled":
        result.pending = [path for _, path in targets if path not in result.outputs]
    for directory in {path.parent for _, path in targets}:
        atomic_json(directory / "feedstock-export-status.json", {
            "snapshot_id": data.snapshot_id, "status": result.status,
            "outputs": [str(p) for p in result.outputs], "pending": [str(p) for p in result.pending],
        })
    return result


def run_job(kind: str, *, catalog: str | None = None, out_dir: Path | None = None,
            daily: bool = True, window_days: int = 400, cancel: Event | None = None,
            emit: Callable[[str], None] = print, scheduled: bool = False,
            on_progress: Callable[[int, int], None] | None = None,
            rebuild_first: bool = False,
            on_excel_locked: Callable[[Path], bool] | None = None) -> JobResult:
    from . import seed, settings

    if kind not in {"init", "refresh", "export"}:
        raise ConfigError(f"unknown desktop job {kind!r}")
    if catalog:
        catalogs.book(catalog)
    folder = Path(out_dir or settings.load().output_dir or paths.default_output_dir())
    completed_sources: set[str] = set()
    source_count = 0
    export_count = 1 if catalog else len(catalogs.BOOKS) + 1
    pre_export_count = export_count if kind == "refresh" and rebuild_first else 0
    pre_export_done = 0
    pre_export_result = JobResult("success")

    def report(export_done=0):
        if on_progress:
            on_progress(len(completed_sources) + pre_export_done + export_done,
                        source_count + pre_export_count + export_count)

    try:
        # Initialisation and migration are also writers. A read-only export can release
        # this lock once initialisation finishes; its SQLite transaction is a snapshot.
        with IngestLock():
            if checkpoint := getattr(cancel, "checkpoint", None):
                checkpoint()
            seed.ensure_database(cancel=cancel, emit=emit)
            if cancel and cancel.is_set():
                return JobResult("cancelled")
            if kind == "init":
                return JobResult("success")
            if kind == "refresh":
                with contextlib.closing(db.connect()) as conn:
                    cfg = config.load()
                    selection = refresh_policy.plan(cfg, catalog, full=not daily)
                    specs = selection.specs
                    source_count = len(specs)
                    report()
                    if pre_export_count:
                        emit("偵測到 Excel 待重建，先使用既有價格重建報表，再更新價格。")

                        def pre_progress(done, total):
                            nonlocal pre_export_done
                            pre_export_done = done
                            report()

                        with contextlib.closing(db.connect(readonly=True)) as before_conn:
                            pre_export_result = export_books(
                                before_conn, out_dir=folder, catalog=catalog, window_days=window_days,
                                emit=emit, cancel=cancel, on_progress=pre_progress,
                                **({"on_excel_locked": on_excel_locked} if on_excel_locked else {}),
                            )
                        if pre_export_result.status == "cancelled":
                            return pre_export_result
                        pre_export_done = pre_export_count
                        if pre_export_result.pending:
                            emit("部分 Excel 仍被占用，原檔已保留；繼續更新價格，完成後再嘗試重建。")
                    emit(f"更新範圍：可用 {selection.total} 項，檢查 {len(specs)} 項，略過剛已成功檢查的 {selection.fresh} 項。")
                    emit(f"開始更新 {len(specs)} 個序列（{'日常更新' if daily else '完整更新'}）")

                    def progress(done, total, outcome):
                        if outcome.status == "deferred":
                            emit(f"[{done}/{total}] {outcome.key}：已暫緩，第一輪完成後重試。")
                            return
                        detail = outcome.error if outcome.status == "failed" else str(outcome.stats)
                        emit(f"[{done}/{total}] {outcome.key}: {outcome.status} {detail}")
                        if not (outcome.status == "skipped" and outcome.error == "cancelled"):
                            completed_sources.add(outcome.key)
                            report()

                    if specs:
                        emit("先完成第一輪，等待較久的來源會排到最後重試。")
                        control = {"checkpoint": checkpoint} if checkpoint else {}
                        outcome = make_engine(conn, cfg).ingest(
                            specs, progress=progress, cancel=cancel.is_set if cancel else None,
                            activity=lambda state: emit(state.message()),
                            retry_slow=True,
                            trigger="scheduler" if scheduled else "cli", **control)
                    else:
                        emit("來源尚未到檢查時間；沿用既有價格重建報表。")
                        outcome = RunOutcome(0, "ok")
                    if outcome.cancelled:
                        emit("已取消；已完成的價格仍保留。")
                        return JobResult("cancelled", outputs=pre_export_result.outputs,
                                         failed=len(outcome.failed), pending=pre_export_result.pending)
                    failures = len(outcome.failed)
                    emit(f"資料庫更新完成：{len(outcome.series)} 序列，{failures} 失敗。")
            else:
                failures = 0
        with contextlib.closing(db.connect(readonly=True)) as conn:
            conn.execute("BEGIN")
            result = export_books(conn, out_dir=folder, catalog=catalog,
                                  window_days=window_days, emit=emit, cancel=cancel,
                                  **({"on_progress": lambda done, total: report(done)} if on_progress else {}),
                                  **({"on_excel_locked": on_excel_locked} if on_excel_locked else {}))
            conn.rollback()
        result.failed += failures
        if result.failed and result.status == "success":
            result.status = "partial"
        emit({"success": "完成。", "partial": "部分完成，請查看失敗來源或待重建表格。",
              "cancelled": "已取消。"}.get(result.status, result.status))
        return result
    except BusyError:
        emit("另一個價格更新正在執行；這次工作已跳過。")
        return JobResult("skipped")
    except seed.SeedCancelled:
        return JobResult("cancelled")


def snapshot() -> dict:
    from .settings import load

    target = db.db_path()
    data = {"database_exists": target.is_file(), "latest_fetch": None, "latest_export": None,
            "seed_available": (paths.resource_root() / "seed" / "manifest.json").is_file()}
    if target.is_file():
        with contextlib.closing(db.connect(readonly=True)) as conn, contextlib.suppress(sqlite3.DatabaseError):
            data["latest_fetch"] = conn.execute(
                "SELECT MAX(finished_utc) FROM fetch WHERE outcome IN ('ok','not_modified')").fetchone()[0]
            # A full refresh is marked partial when even one source fails. Most series
            # can still have been checked successfully, so the last fully-ok run can be
            # days behind what users just updated. Show the newest successful active
            # series check instead; this is advanced only by the ingest engine.
            data["latest_successful_update"] = conn.execute(
                "SELECT MAX(last_success_utc) FROM series WHERE active=1").fetchone()[0]
    folder = Path(load().output_dir or paths.default_output_dir())
    files = [folder / f"{b.label}.xlsx" for b in catalogs.BOOKS]
    files.append(folder / "原物料價格總表.xlsx")
    try:
        import json
        data["pending"] = json.loads((folder / "feedstock-export-status.json").read_text(encoding="utf-8")).get("pending", [])
    except (OSError, ValueError):
        data["pending"] = []
    stamps = [p.stat().st_mtime for p in files if p.is_file()]
    if stamps:
        from datetime import UTC, datetime

        data["latest_export"] = clock.ts(datetime.fromtimestamp(min(stamps), UTC))
    return data
