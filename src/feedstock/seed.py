"""Consistent, checksummed SQLite seeds, with safe first-run installation.

All database-writing callers must already hold ``IngestLock``. Seeds preserve the
complete database, including revisions and provenance; raw HTTP files are excluded.
Release preparation must separately review the source database for private content.
"""

from __future__ import annotations

import hashlib
import json
import lzma
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from . import db
from .errors import FeedstockError

MANIFEST_VERSION = 1
CHUNK_SIZE = 1024 * 1024
SPACE_MARGIN = 16 * 1024 * 1024
COUNT_TABLES = ("observation", "series", "series_version", "fetch", "blob", "parse_result")
DISTRIBUTION_FIELDS = {
    "run.host": "[redacted host]",
    "run.argv": "",
    "run.error": None,
    "run_series.error_msg": None,
    "fetch.error_detail": None,
    "parse_result.error_detail": None,
}


class SeedError(FeedstockError):
    """An invalid seed, unsupported schema, or safe installation failure."""


class SeedCancelled(FeedstockError):
    """Seed installation was cancelled; no partial database was installed."""


def _check_cancel(cancel) -> None:
    if cancel is not None:
        cancelled = cancel.is_set() if hasattr(cancel, "is_set") else cancel()
        if cancelled:
            raise SeedCancelled("已取消資料庫初始化。")


def _supported_schema() -> int:
    return max((int(p.name.split("_", 1)[0]) for p in db.migrations_dir().glob("*.sql")), default=0)


def _check_schema(version: int) -> None:
    supported = _supported_schema()
    if version > supported:
        raise SeedError(f"資料庫版本 {version} 較此程式支援的 {supported} 新，請更新程式。")


def _readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def _space(directory: Path, needed: int) -> None:
    free = shutil.disk_usage(directory).free
    if free < needed:
        raise SeedError(f"磁碟空間不足：需要至少 {needed:,} bytes，目前可用 {free:,} bytes。")


def _digest(path: Path, cancel=None) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while chunk := handle.read(CHUNK_SIZE):
            _check_cancel(cancel)
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _inspect(path: Path, *, cancel=None) -> tuple[int, dict[str, int]]:
    _check_cancel(cancel)
    try:
        with closing(_readonly(path)) as conn:
            if cancel is not None:
                conn.set_progress_handler(lambda: _cancel_flag(cancel), 10000)
            for pragma in ("quick_check", "integrity_check"):
                result = conn.execute(f"PRAGMA {pragma}").fetchall()
                if result != [("ok",)]:
                    raise SeedError(f"資料庫 {pragma} 未通過：{result[:3]}")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            _check_schema(version)
            counts = {
                table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in COUNT_TABLES
            }
            return version, counts
    except sqlite3.Error as exc:
        _check_cancel(cancel)
        raise SeedError(f"無法驗證種子資料庫：{exc}") from exc


def _cancel_flag(cancel) -> int:
    return int(cancel.is_set() if hasattr(cancel, "is_set") else cancel())


def _backup(source: Path, target: Path, cancel=None) -> None:
    def progress(status, remaining, total):
        _check_cancel(cancel)

    with closing(_readonly(source)) as origin, closing(sqlite3.connect(target)) as dest:
        origin.backup(dest, pages=256, progress=progress)
        dest.execute("PRAGMA journal_mode=DELETE")


def _source_commit() -> str:
    from .paths import resource_root

    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=resource_root(), capture_output=True,
            text=True, timeout=5, check=False,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}),
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    value = result.stdout.strip()
    return value if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40,64}", value) else "unknown"


def _redact_distribution(snapshot: Path) -> dict[str, int]:
    """Remove local diagnostics only from the consistent, private staging snapshot.

    Prices, revisions, configuration, request URLs/hashes, source hosts and error
    categories remain intact. Clearing diagnostics also removes private paths and
    credentials embedded in tracebacks without trying to recognize every spelling.
    """
    redactions = {}
    with closing(sqlite3.connect(snapshot)) as conn:
        conn.execute("PRAGMA secure_delete=ON")
        with conn:
            for field, replacement in DISTRIBUTION_FIELDS.items():
                table, column = field.split(".")
                count = conn.execute(
                    f"UPDATE {table} SET {column}=? WHERE {column} IS NOT ?",
                    (replacement, replacement),
                ).rowcount
                redactions[field] = count
            conn.execute(
                "INSERT OR REPLACE INTO schema_meta(key,value) VALUES('distribution_redactions',?)",
                (json.dumps(redactions, sort_keys=True),),
            )
        # Backup includes free pages. Rebuild them away so previously deleted private
        # diagnostics cannot survive as recoverable bytes inside the distributed seed.
        conn.execute("VACUUM")
    return redactions


def pack(source: Path, out_dir: Path, *, for_distribution: bool = False) -> Path:
    """Write a seed; optional distribution cleanup never changes the source DB."""
    if type(for_distribution) is not bool:
        raise SeedError("for_distribution 必須是布林值。")
    source, out_dir = Path(source), Path(out_dir)
    if not source.is_file():
        raise SeedError(f"找不到來源資料庫：{source}")
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        raise SeedError("種子目錄已有 manifest.json，請使用新的輸出目錄。")
    with closing(_readonly(source)) as conn:
        pages = conn.execute("PRAGMA page_count").fetchone()[0]
        page_size = conn.execute("PRAGMA page_size").fetchone()[0]
        _check_schema(conn.execute("PRAGMA user_version").fetchone()[0])
    # VACUUM may need up to two additional database sizes beside the staging DB.
    _space(out_dir, pages * page_size * (3 if for_distribution else 2) + SPACE_MARGIN)
    seed_id = uuid.uuid4().hex
    compressed = out_dir / f"feedstock-{seed_id}.db.xz"
    try:
        with tempfile.TemporaryDirectory(prefix=".seed-pack-", dir=out_dir) as work:
            snapshot = Path(work) / "snapshot.db"
            _backup(source, snapshot)
            redactions = _redact_distribution(snapshot) if for_distribution else {}
            schema, counts = _inspect(snapshot)
            raw_sha, raw_size = _digest(snapshot)
            with snapshot.open("rb") as origin, lzma.open(compressed, "xb", preset=6) as dest:
                shutil.copyfileobj(origin, dest, CHUNK_SIZE)
            compressed_sha, compressed_size = _digest(compressed)
            manifest = {
                "manifest_version": MANIFEST_VERSION,
                "seed_id": seed_id,
                "source_commit": _source_commit(),
                "created_utc": datetime.now(UTC).isoformat(),
                "schema_version": schema,
                "counts": counts,
                "compression": "xz",
                "filename": compressed.name,
                "compressed_sha256": compressed_sha,
                "compressed_size": compressed_size,
                "raw_sha256": raw_sha,
                "raw_size": raw_size,
                "raw_included": False,
                "for_distribution": for_distribution,
                "distribution_redactions": redactions,
            }
            pending_manifest = Path(work) / "manifest.json"
            with pending_manifest.open("x", encoding="utf-8") as handle:
                json.dump(manifest, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            _install(pending_manifest, manifest_path)
        return manifest_path
    except BaseException:
        compressed.unlink(missing_ok=True)
        raise


def _manifest(path: Path) -> tuple[dict, Path]:
    try:
        if path.stat().st_size > 128 * 1024:
            raise SeedError("種子 manifest 過大。")
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("manifest must be an object")
        if type(value.get("manifest_version")) is not int or value["manifest_version"] != MANIFEST_VERSION:
            raise ValueError("unsupported manifest_version")
        if value.get("compression") != "xz" or value.get("raw_included") is not False:
            raise ValueError("compression/raw_included mismatch")
        # Older manifests omit these optional fields. New distribution manifests must
        # record exactly which diagnostic fields were cleared and their affected rows.
        distribution = value.get("for_distribution", False)
        redactions = value.get("distribution_redactions", {})
        if type(distribution) is not bool or not isinstance(redactions, dict):
            raise ValueError("invalid distribution metadata")
        if set(redactions) != (set(DISTRIBUTION_FIELDS) if distribution else set()):
            raise ValueError("invalid distribution_redactions fields")
        if any(type(count) is not int or count < 0 for count in redactions.values()):
            raise ValueError("invalid distribution_redactions counts")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", str(value.get("seed_id", ""))):
            raise ValueError("invalid seed_id")
        commit = value.get("source_commit", "")
        if commit != "unknown" and not re.fullmatch(r"[0-9a-f]{40,64}", str(commit)):
            raise ValueError("invalid source_commit")
        created = datetime.fromisoformat(value["created_utc"])
        if created.tzinfo is None:
            raise ValueError("created_utc must include a time zone")
        for key in ("compressed_size", "raw_size", "schema_version"):
            if type(value.get(key)) is not int or value[key] < (0 if key == "schema_version" else 1):
                raise ValueError(f"invalid {key}")
        for key in ("compressed_sha256", "raw_sha256"):
            if not re.fullmatch(r"[0-9a-f]{64}", str(value.get(key, ""))):
                raise ValueError(f"invalid {key}")
        counts = value.get("counts")
        if not isinstance(counts, dict) or set(counts) != set(COUNT_TABLES):
            raise ValueError("invalid counts")
        if any(type(count) is not int or count < 0 for count in counts.values()):
            raise ValueError("invalid counts")
        filename = value["filename"]
        if not isinstance(filename, str) or not filename.endswith(".db.xz"):
            raise ValueError("invalid filename")
        if "/" in filename or "\\" in filename or ":" in filename or Path(filename).name != filename:
            raise ValueError("filename must remain inside seed directory")
        compressed = path.parent / filename
        if compressed.resolve().parent != path.parent.resolve():
            raise ValueError("seed filename escapes its directory")
        _check_schema(value["schema_version"])
        return value, compressed
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SeedError(f"無效的種子 manifest：{exc}") from exc


def _remove_temporary(path: Path) -> None:
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def _migrate_temporary(path: Path, cancel=None) -> None:
    _check_cancel(cancel)
    try:
        with closing(db.connect(path)) as conn:
            if cancel is not None:
                conn.set_progress_handler(lambda: _cancel_flag(cancel), 10000)
            db.migrate(conn)
            _check_cancel(cancel)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("PRAGMA journal_mode=DELETE")
    except sqlite3.Error as exc:
        _check_cancel(cancel)
        raise SeedError(f"資料庫升級失敗：{exc}") from exc


def _install(temporary: Path, target: Path) -> None:
    """Atomically expose a complete file, refusing a concurrent existing target."""
    try:
        if os.name == "nt":
            # Windows rename refuses existing targets; POSIX rename would clobber.
            os.rename(temporary, target)
        else:
            os.link(temporary, target)
            temporary.unlink()
    except FileExistsError as exc:
        raise SeedError("資料庫已存在，種子不會覆蓋既有資料。") from exc


def import_seed(manifest_path: Path, target: Path, *, cancel=None, emit=print) -> Path:
    """Verify, decompress, migrate, and atomically install a previously absent DB."""
    target = Path(target)
    _check_cancel(cancel)
    if target.exists():
        raise SeedError("資料庫已存在，種子不會覆蓋既有資料。")
    manifest, compressed = _manifest(Path(manifest_path))
    target.parent.mkdir(parents=True, exist_ok=True)
    _space(target.parent, manifest["raw_size"] * 2 + SPACE_MARGIN)
    temporary = target.parent / f".{target.name}.seed-{uuid.uuid4().hex}.tmp"
    try:
        emit("驗證種子資料…")
        compressed_sha, compressed_size = _digest(compressed, cancel)
        if (compressed_sha, compressed_size) != (manifest["compressed_sha256"], manifest["compressed_size"]):
            raise SeedError("種子壓縮檔的 SHA-256 或大小不符。")
        emit("匯入完整價格歷史…")
        raw_sha = hashlib.sha256()
        raw_size = 0
        with lzma.open(compressed, "rb") as origin, temporary.open("xb") as dest:
            while chunk := origin.read(CHUNK_SIZE):
                _check_cancel(cancel)
                raw_size += len(chunk)
                if raw_size > manifest["raw_size"]:
                    raise SeedError("種子解壓大小超過 manifest。")
                raw_sha.update(chunk)
                dest.write(chunk)
            dest.flush()
            os.fsync(dest.fileno())
        if (raw_sha.hexdigest(), raw_size) != (manifest["raw_sha256"], manifest["raw_size"]):
            raise SeedError("種子資料庫的 SHA-256 或大小不符。")
        schema, counts = _inspect(temporary, cancel=cancel)
        if schema != manifest["schema_version"] or counts != manifest["counts"]:
            raise SeedError("種子資料庫的 schema 或筆數不符。")
        _migrate_temporary(temporary, cancel)
        with closing(sqlite3.connect(temporary)) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO schema_meta(key,value) VALUES(?,?)",
                [("imported_seed_id", manifest["seed_id"]),
                 ("imported_seed_raw_included", "false")],
            )
            conn.commit()
        _inspect(temporary, cancel=cancel)
        _check_cancel(cancel)
        _install(temporary, target)
        emit("價格歷史匯入完成；此種子不含歷史原始 HTTP 回應。")
        return target
    except (OSError, EOFError, lzma.LZMAError, sqlite3.Error) as exc:
        _check_cancel(cancel)
        raise SeedError(f"種子匯入失敗：{exc}") from exc
    finally:
        _remove_temporary(temporary)


def ensure_database(*, cancel=None, emit=print) -> Path:
    """Use existing history, import a bundled seed, or initialize a developer DB."""
    from .paths import resource_root

    _check_cancel(cancel)
    target = db.db_path()
    if target.exists():
        with closing(_readonly(target)) as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            _check_schema(version)
            size = conn.execute("PRAGMA page_count").fetchone()[0] * conn.execute("PRAGMA page_size").fetchone()[0]
        if version == _supported_schema():
            return target
        _space(target.parent, size * 2 + SPACE_MARGIN)
        backup = target.with_name(f"{target.stem}.pre-v{version}-{uuid.uuid4().hex}.db")
        try:
            _backup(target, backup, cancel)
        except BaseException:
            _remove_temporary(backup)
            raise
        emit(f"升級前一致備份：{backup}")
        try:
            _check_cancel(cancel)
            with closing(db.connect(target)) as conn:
                if cancel is not None:
                    conn.set_progress_handler(lambda: _cancel_flag(cancel), 10000)
                db.migrate(conn)
        except SeedCancelled:
            raise
        except Exception as exc:
            _check_cancel(cancel)
            raise SeedError(f"既有資料庫升級失敗，升級前備份保留於 {backup}：{exc}") from exc
        return target
    manifest = resource_root() / "seed" / "manifest.json"
    if manifest.is_file():
        return import_seed(manifest, target, cancel=cancel, emit=emit)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.parent / f".{target.name}.init-{uuid.uuid4().hex}.tmp"
    try:
        _migrate_temporary(temporary, cancel)
        _check_cancel(cancel)
        _install(temporary, target)
        return target
    finally:
        _remove_temporary(temporary)
