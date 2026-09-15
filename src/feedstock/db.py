"""SQLite connection handling, migrations, and the data directory.

Data lives OUTSIDE the repo (under %LOCALAPPDATA%) so a `git clean` can never destroy
price history and a paid provider's payloads are never committed.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from . import clock, paths
from .errors import ConfigError

SCHEMA_VERSION = 9


def data_dir() -> Path:
    """Where the database and the raw payload archive live.

    Override with FEEDSTOCK_DATA_DIR. Defaults under LOCALAPPDATA on Windows, which is
    deliberately not a synced folder — SQLite over OneDrive/Dropbox corrupts under WAL.
    """
    return paths.data_dir()


def db_path() -> Path:
    return data_dir() / "feedstock.db"


def connect(path: Path | None = None, *, readonly: bool = False) -> sqlite3.Connection:
    """Open a connection with the pragmas that make concurrent reads safe.

    user_version is NOT set here — it is persistent database state written only by
    migrate(). Stamping it on connect would re-apply migrations against a migrated DB.
    """
    target = path or db_path()
    if readonly:
        conn = sqlite3.connect(f"{target.resolve().as_uri()}?mode=ro", uri=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(target, isolation_level=None)
    conn.row_factory = sqlite3.Row
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    supported = max((int(p.name.split("_", 1)[0]) for p in migrations_dir().glob("*.sql")), default=0)
    if version > supported:
        conn.close()
        raise ConfigError(f"database schema v{version} is newer than supported v{supported}")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    if not readonly:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def migrations_dir() -> Path:
    """Migrations ship beside the package in the repo; fall back to the installed copy."""
    here = Path(__file__).resolve()
    for candidate in (paths.resource_root() / "migrations", here.parent / "migrations"):
        if candidate.is_dir():
            return candidate
    raise ConfigError("cannot locate migrations/ directory")


def migrate(conn: sqlite3.Connection) -> int:
    """Apply pending migrations in order. Returns the resulting schema version."""
    current = conn.execute("PRAGMA user_version").fetchone()[0]
    files = sorted(migrations_dir().glob("*.sql"))
    latest = max((int(p.name.split("_", 1)[0]) for p in files), default=0)
    if current > latest:
        raise ConfigError(f"database schema v{current} is newer than this app supports (v{latest})")
    pending = [p for p in files if int(p.name.split("_", 1)[0]) > current]
    if not pending:
        return current
    # executescript commits an existing transaction first. Put BEGIN inside the script
    # and leave COMMIT to us so a failed later migration rolls back the entire upgrade.
    sql = "BEGIN IMMEDIATE;\n" + "\n".join(p.read_text(encoding="utf-8") for p in pending)
    try:
        conn.executescript(sql)
        conn.execute(f"PRAGMA user_version = {latest}")
        conn.execute("INSERT OR REPLACE INTO schema_meta(key, value) VALUES('migrated_utc', ?)",
                     (clock.ts(),))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    return latest


def init() -> Path:
    """Create the data dir and bring the schema up to date. Idempotent."""
    target = db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    (data_dir() / "raw").mkdir(parents=True, exist_ok=True)
    conn = connect(target)
    try:
        migrate(conn)
    finally:
        conn.close()
    return target
