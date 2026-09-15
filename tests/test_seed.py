"""Seed verification and failure paths use only temporary, isolated databases."""

from __future__ import annotations

import hashlib
import json
import lzma
import shutil
import sqlite3
import threading
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from feedstock import db, fold, paths, seed
from feedstock.model import Obs


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "來源 有空白.db"
    with closing(db.connect(path)) as conn:
        db.migrate(conn)
        conn.execute(
            "INSERT INTO series(series_key, source_type, created_utc)"
            " VALUES('test.price','test','2026-01-01T00:00:00.000Z')"
        )
        # Preserve arbitrary historical tables as well as the manifest's counted tables.
        conn.execute("CREATE TABLE historical_audit(revision INTEGER, value TEXT)")
        conn.executemany("INSERT INTO historical_audit VALUES(?,?)", [(0, "1.2"), (1, "1.3")])
    return path


@pytest.fixture
def manifest(source, tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "_source_commit", lambda: "a" * 40)
    return seed.pack(source, tmp_path / "種子 封裝")


def _edit_manifest(path, **changes):
    value = json.loads(path.read_text(encoding="utf-8"))
    value.update(changes)
    path.write_text(json.dumps(value), encoding="utf-8")
    return value


def _assert_no_partial(target):
    assert not target.exists()
    assert not list(target.parent.glob(f".{target.name}.*"))


def test_roundtrip_preserves_snapshot_and_source(manifest, source, tmp_path):
    original = source.read_bytes()
    target = tmp_path / "輸出 資料" / "feedstock.db"
    value = json.loads(manifest.read_text(encoding="utf-8"))
    assert value["raw_included"] is False
    assert value["counts"]["series"] == 1
    assert value["source_commit"] == "a" * 40
    assert set(p.name for p in manifest.parent.iterdir()) == {"manifest.json", value["filename"]}
    assert seed.import_seed(manifest, target, emit=lambda _: None) == target
    with closing(db.connect(target, readonly=True)) as conn:
        assert [tuple(row) for row in conn.execute("SELECT * FROM historical_audit")] == [(0, "1.2"), (1, "1.3")]
        assert conn.execute("SELECT COUNT(*) FROM series").fetchone()[0] == 1
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT value FROM schema_meta WHERE key='imported_seed_id'").fetchone()[0] == value["seed_id"]
        assert conn.execute("SELECT value FROM schema_meta WHERE key='imported_seed_raw_included'").fetchone()[0] == "false"
    assert source.read_bytes() == original


def test_pack_includes_committed_wal_data(source, tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "_source_commit", lambda: "unknown")
    with closing(db.connect(source)) as writer:
        writer.execute("INSERT INTO historical_audit VALUES(2,'1.4')")
        assert Path(str(source) + "-wal").stat().st_size > 0
        manifest = seed.pack(source, tmp_path / "live-seed")
    target = tmp_path / "target.db"
    seed.import_seed(manifest, target, emit=lambda _: None)
    with closing(db.connect(target, readonly=True)) as conn:
        assert conn.execute("SELECT MAX(revision) FROM historical_audit").fetchone()[0] == 2


@pytest.mark.parametrize("key,value", [
    ("filename", "../escape.db.xz"), ("filename", "..\\escape.db.xz"),
    ("filename", "C:escape.db.xz"), ("compressed_sha256", "bad"),
    ("manifest_version", True), ("raw_size", -1), ("raw_included", True),
    ("schema_version", 9999), ("counts", {}),
])
def test_bad_manifest_cannot_create_database(manifest, tmp_path, key, value):
    _edit_manifest(manifest, **{key: value})
    target = tmp_path / "rejected.db"
    with pytest.raises(seed.SeedError):
        seed.import_seed(manifest, target, emit=lambda _: None)
    _assert_no_partial(target)


def test_compressed_tamper_is_rejected(manifest, tmp_path):
    value = json.loads(manifest.read_text(encoding="utf-8"))
    compressed = manifest.parent / value["filename"]
    with compressed.open("ab") as handle:
        handle.write(b"tampered")
    target = tmp_path / "target.db"
    with pytest.raises(seed.SeedError, match="SHA-256"):
        seed.import_seed(manifest, target, emit=lambda _: None)
    _assert_no_partial(target)


@pytest.mark.parametrize("change", ["raw_hash", "raw_size", "counts", "invalid_sqlite"])
def test_inner_validation_rejects_bad_payload(manifest, tmp_path, change):
    value = json.loads(manifest.read_text(encoding="utf-8"))
    if change == "raw_hash":
        _edit_manifest(manifest, raw_sha256="0" * 64)
    elif change == "raw_size":
        _edit_manifest(manifest, raw_size=1)
    elif change == "counts":
        value["counts"]["series"] += 1
        _edit_manifest(manifest, counts=value["counts"])
    else:
        raw = b"this is not a SQLite database"
        compressed = lzma.compress(raw)
        (manifest.parent / value["filename"]).write_bytes(compressed)
        _edit_manifest(manifest, raw_sha256=hashlib.sha256(raw).hexdigest(), raw_size=len(raw),
                       compressed_sha256=hashlib.sha256(compressed).hexdigest(), compressed_size=len(compressed))
    target = tmp_path / "target.db"
    with pytest.raises(seed.SeedError):
        seed.import_seed(manifest, target, emit=lambda _: None)
    _assert_no_partial(target)


def test_existing_database_never_overwritten(manifest, source):
    original = source.read_bytes()
    with pytest.raises(seed.SeedError, match="不會覆蓋"):
        seed.import_seed(manifest, source, emit=lambda _: None)
    assert source.read_bytes() == original


def test_database_created_during_import_is_not_overwritten(manifest, tmp_path):
    target = tmp_path / "target.db"

    def competing_writer(message):
        if "匯入完整" in message:
            target.write_bytes(b"another writer's database")

    with pytest.raises(seed.SeedError, match="不會覆蓋"):
        seed.import_seed(manifest, target, emit=competing_writer)
    assert target.read_bytes() == b"another writer's database"
    assert not list(target.parent.glob(f".{target.name}.*"))


def test_disk_space_failure_before_unpacking(manifest, tmp_path, monkeypatch):
    monkeypatch.setattr(seed.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    target = tmp_path / "target.db"
    with pytest.raises(seed.SeedError, match="磁碟空間不足"):
        seed.import_seed(manifest, target, emit=lambda _: None)
    _assert_no_partial(target)


def test_cancellation_during_decompression_removes_partial(manifest, tmp_path):
    cancel = threading.Event()
    target = tmp_path / "target.db"

    def emit(message):
        if "匯入完整" in message:
            cancel.set()

    with pytest.raises(seed.SeedCancelled):
        seed.import_seed(manifest, target, cancel=cancel, emit=emit)
    _assert_no_partial(target)


def test_migration_failure_does_not_install_seed(manifest, tmp_path, monkeypatch):
    def fail(conn):
        conn.execute("CREATE TABLE partial_upgrade(a)")
        raise sqlite3.OperationalError("bad migration")

    monkeypatch.setattr(db, "migrate", fail)
    target = tmp_path / "target.db"
    with pytest.raises(seed.SeedError, match="升級失敗"):
        seed.import_seed(manifest, target, emit=lambda _: None)
    _assert_no_partial(target)


def test_ensure_uses_bundled_seed_once(manifest, data_dir, monkeypatch):
    resources = manifest.parent.parent / "resources"
    resources.mkdir()
    manifest.parent.rename(resources / "seed")
    monkeypatch.setattr(paths, "resource_root", lambda: resources)
    original_migrations = Path(__file__).resolve().parents[1] / "migrations"
    monkeypatch.setattr(db, "migrations_dir", lambda: original_migrations)
    target = seed.ensure_database(emit=lambda _: None)
    assert target == data_dir / "feedstock.db"
    with closing(db.connect(target)) as conn:
        conn.execute("INSERT INTO historical_audit VALUES(3,'user data')")
    seed.ensure_database(emit=lambda _: None)
    with closing(db.connect(target, readonly=True)) as conn:
        assert conn.execute("SELECT value FROM historical_audit WHERE revision=3").fetchone()[0] == "user data"


def test_newer_existing_database_is_not_modified(data_dir):
    target = data_dir / "feedstock.db"
    with closing(sqlite3.connect(target)) as conn:
        conn.execute("PRAGMA user_version=9999")
    before = target.read_bytes()
    with pytest.raises(seed.SeedError, match="請更新程式"):
        seed.ensure_database(emit=lambda _: None)
    assert target.read_bytes() == before
    assert not list(data_dir.glob("*.pre-*.db"))


def test_existing_failed_upgrade_keeps_database_and_backup(data_dir, tmp_path, monkeypatch):
    migrations = tmp_path / "migrations"
    migrations.mkdir()
    (migrations / "001_old.sql").write_text("CREATE TABLE schema_meta(key TEXT PRIMARY KEY, value TEXT);", encoding="utf-8")
    monkeypatch.setattr(db, "migrations_dir", lambda: migrations)
    target = db.init()
    with closing(db.connect(target)) as conn:
        conn.execute("INSERT INTO schema_meta VALUES('valuable','history')")
    (migrations / "002_broken.sql").write_text("CREATE TABLE partial_upgrade(a); INVALID SQL;", encoding="utf-8")
    with pytest.raises(seed.SeedError, match="升級前備份"):
        seed.ensure_database(emit=lambda _: None)
    backups = list(data_dir.glob("*.pre-v1-*.db"))
    assert len(backups) == 1
    for path in (target, backups[0]):
        with closing(db.connect(path, readonly=True)) as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
            assert conn.execute("SELECT value FROM schema_meta WHERE key='valuable'").fetchone()[0] == "history"
            assert not conn.execute("SELECT name FROM sqlite_master WHERE name='partial_upgrade'").fetchall()


def test_existing_upgrade_preserves_history_and_prior_snapshot(source, data_dir, monkeypatch):
    target = data_dir / "feedstock.db"
    shutil.copy2(source, target)
    with closing(db.connect(target, readonly=True)) as conn:
        old_version = conn.execute("PRAGMA user_version").fetchone()[0]
    migrations = data_dir / "new-migrations"
    migrations.mkdir()
    new_version = old_version + 1
    (migrations / f"{new_version:03d}_upgrade.sql").write_text("CREATE TABLE new_feature(value);", encoding="utf-8")
    monkeypatch.setattr(db, "migrations_dir", lambda: migrations)
    assert seed.ensure_database(emit=lambda _: None) == target
    backups = list(data_dir.glob(f"*.pre-v{old_version}-*.db"))
    assert len(backups) == 1
    for path, expected_version in ((target, new_version), (backups[0], old_version)):
        with closing(db.connect(path, readonly=True)) as conn:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == expected_version
            assert conn.execute("SELECT COUNT(*) FROM historical_audit").fetchone()[0] == 2
    seed.ensure_database(emit=lambda _: None)
    assert len(list(data_dir.glob("*.pre-*.db"))) == 1


def test_first_run_failure_does_not_leave_empty_database(data_dir, monkeypatch):
    def fail(conn):
        raise sqlite3.OperationalError("broken init")

    monkeypatch.setattr(db, "migrate", fail)
    with pytest.raises(seed.SeedError, match="升級失敗"):
        seed.ensure_database(emit=lambda _: None)
    _assert_no_partial(db.db_path())


def test_distribution_pack_redacts_only_snapshot_and_purges_deleted_bytes(source, tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "_source_commit", lambda: "a" * 40)
    private = "PRIVATE-HOST-AND-PATH-SENTINEL-94723"
    stamp = "2026-01-01T00:00:00.000Z"
    cfg = '{"commodity":"硅","regex":"/retained/source/pattern"}'
    digest = hashlib.sha256(b"preserved provider payload").hexdigest()
    with closing(db.connect(source)) as conn:
        conn.execute("PRAGMA secure_delete=OFF")
        conn.execute("CREATE TABLE discarded_diagnostic(value)")
        conn.execute("INSERT INTO discarded_diagnostic VALUES(?)", (private * 10000,))
        conn.execute("DROP TABLE discarded_diagnostic")
        conn.execute(
            "INSERT INTO series_version(series_id,version,unit,currency,tz,frequency,"
            "config_json,config_hash,valid_from_utc) VALUES(1,1,'USD/MT','USD','UTC','B',?,?,?)",
            (cfg, hashlib.sha256(cfg.encode()).hexdigest(), stamp),
        )
        conn.execute(
            "INSERT INTO run(mode,trigger,started_utc,status,argv,host,pid,code_version,error)"
            " VALUES('ingest','cli',?,'partial',?,?,1,'test',?)", (stamp, private, private, private),
        )
        conn.execute("INSERT INTO blob VALUES(?,26,26,?,'text/plain',?)", (digest, f"raw/{digest[:2]}/{digest}.bin.gz", stamp))
        for index, value in enumerate(("1200", "1210"), 1):
            conn.execute(
                "INSERT INTO fetch(run_id,series_id,sv_id,request_key,window_start,window_end,"
                "host,url_redacted,started_utc,finished_utc,outcome,sha256,error_kind,error_detail)"
                " VALUES(1,1,1,?,'2026-01-01','2026-01-01','prices.example',?,?,?,'ok',?,'sample',?)",
                (f"request-{index}", f"https://prices.example/quote/{index}", stamp, stamp, digest, private),
            )
            fold.apply_batch(
                conn, series_id=1, series_key="test.price", sv_id=1,
                unit="USD/MT", currency="USD", decimals=2, parser_version="1",
                observations=[Obs(date(2026, 1, 1), Decimal(value))], fetch_id=index,
                knowledge_utc=datetime(2026, 1, index, tzinfo=UTC), blob_sha256=digest,
            )
        conn.execute("INSERT INTO run_series(run_id,series_id,status,error_type,error_msg) VALUES(1,1,'failed','ParseError',?)", (private,))
        conn.execute("INSERT INTO parse_result(fetch_id,series_id,parser_version,ok,error_kind,error_detail,parsed_utc) VALUES(1,1,'1',0,'format',?,?)", (private, stamp))
        protected = {}
        for table in ("series", "series_version", "observation", "blob", "fetch", "parse_result", "run_series"):
            columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")
                       if f"{table}.{row[1]}" not in seed.DISTRIBUTION_FIELDS]
            query = f"SELECT {','.join(columns)} FROM {table}"
            protected[query] = [tuple(row) for row in conn.execute(query)]
    original = source.read_bytes()
    assert private.encode() in original
    manifest = seed.pack(source, tmp_path / "distribution", for_distribution=True)
    assert source.read_bytes() == original
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    expected = {"run.host": 1, "run.argv": 1, "run.error": 1,
                "run_series.error_msg": 1, "fetch.error_detail": 2, "parse_result.error_detail": 1}
    assert meta["for_distribution"] is True
    assert meta["distribution_redactions"] == expected
    assert meta["counts"]["observation"] == 2
    raw = lzma.decompress((manifest.parent / meta["filename"]).read_bytes())
    assert private.encode() not in raw, "old diagnostics must not survive in free pages"
    unpacked = tmp_path / "sanitized.db"
    unpacked.write_bytes(raw)
    with closing(db.connect(unpacked, readonly=True)) as conn:
        assert conn.execute("PRAGMA freelist_count").fetchone()[0] == 0
        assert json.loads(conn.execute("SELECT value FROM schema_meta WHERE key='distribution_redactions'").fetchone()[0]) == expected
        for field, replacement in seed.DISTRIBUTION_FIELDS.items():
            table, column = field.split(".")
            assert conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NOT ?", (replacement,)).fetchone()[0] == 0
        for query, values in protected.items():
            assert [tuple(row) for row in conn.execute(query)] == values


def test_default_pack_keeps_diagnostics(source, tmp_path, monkeypatch):
    monkeypatch.setattr(seed, "_source_commit", lambda: "unknown")
    with closing(db.connect(source)) as conn:
        conn.execute("INSERT INTO run(mode,trigger,started_utc,status,argv,host,pid,code_version) VALUES('ingest','cli','2026-01-01','ok','private argv','private host',1,'test')")
    manifest = seed.pack(source, tmp_path / "local-backup")
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    assert meta["for_distribution"] is False
    assert meta["distribution_redactions"] == {}
    assert b"private host" in lzma.decompress((manifest.parent / meta["filename"]).read_bytes())


@pytest.mark.parametrize("changes", [
    {"for_distribution": True},
    {"for_distribution": True, "distribution_redactions": {key: True for key in seed.DISTRIBUTION_FIELDS}},
    {"for_distribution": "true", "distribution_redactions": {}},
])
def test_invalid_distribution_metadata_is_rejected(manifest, tmp_path, changes):
    _edit_manifest(manifest, **changes)
    with pytest.raises(seed.SeedError, match="distribution"):
        seed.import_seed(manifest, tmp_path / "target.db", emit=lambda _: None)
