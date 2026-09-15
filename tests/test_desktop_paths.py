"""Bundle resources and user data/output paths must remain separate."""

from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from feedstock import config, db, paths, settings
from feedstock.errors import ConfigError


def test_developer_resources_and_legacy_outputs(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    root = Path(__file__).resolve().parents[1]
    assert paths.resource_root() == root
    assert paths.book_output("petrochem") == root / "docs" / "petrochem-price.xlsm"
    assert paths.book_output("grease", monthly=True) == root / "docs" / "oleochem-price-history.xlsx"
    assert config.config_path() == root / "feedstock.toml"
    assert paths.secrets_path() == root / "secrets.toml"


def test_frozen_resources_and_user_output_are_independent(data_dir, tmp_path, monkeypatch):
    bundle = tmp_path / "唯讀 程式包"
    output = tmp_path / "使用者 表格"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    monkeypatch.setattr(settings, "load", lambda: settings.Settings(output_dir=str(output)))
    assert paths.resource_root() == bundle
    assert config.config_path() == bundle / "feedstock.toml"
    assert paths.secrets_path() == data_dir / "secrets.toml"
    assert db.db_path() == data_dir / "feedstock.db"
    assert paths.book_output("chloralkali") == output / "氯鹼氟矽.xlsx"
    assert paths.book_output("grease", monthly=True) == output / "油脂化工-history.xlsx"
    assert not bundle.exists(), "resolving a path must never write to the install directory"


def test_data_override_resolves_relative_paths(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", "含空白 路徑")
    assert paths.data_dir() == tmp_path / "含空白 路徑"


def test_data_override_expands_home_directory(monkeypatch):
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", "~/Feedstock 測試")
    assert paths.data_dir() == (Path.home() / "Feedstock 測試").resolve()


def test_mac_default_data_and_documents_are_per_user(tmp_path, monkeypatch):
    monkeypatch.delenv("FEEDSTOCK_DATA_DIR", raising=False)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert paths.data_dir() == tmp_path / "Library" / "Application Support" / "Feedstock"
    assert paths.default_output_dir() == tmp_path / "Documents" / "原物料價格"


def test_windows_data_uses_localappdata(tmp_path, monkeypatch):
    monkeypatch.delenv("FEEDSTOCK_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local App Data"))
    monkeypatch.setattr(sys, "platform", "win32")
    assert paths.data_dir() == tmp_path / "Local App Data" / "Feedstock"


def test_windows_documents_honors_redirected_known_folder(tmp_path, monkeypatch):
    class RegistryKey:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    redirected = tmp_path / "已重新導向 Documents"
    registry = SimpleNamespace(
        HKEY_CURRENT_USER=1, OpenKey=lambda *args: RegistryKey(),
        QueryValueEx=lambda *args: (str(redirected), 1),
    )
    monkeypatch.setitem(sys.modules, "winreg", registry)
    monkeypatch.setattr(sys, "platform", "win32")
    assert paths.default_output_dir() == redirected / "原物料價格"


def test_readonly_database_uri_handles_hash_percent_and_chinese(tmp_path):
    target = tmp_path / "中文 #100% 空白.db"
    with closing(db.connect(target)) as conn:
        conn.execute("CREATE TABLE data(value)")
        conn.execute("INSERT INTO data VALUES('價格歷史')")
    with closing(db.connect(target, readonly=True)) as conn:
        assert conn.execute("SELECT value FROM data").fetchone()[0] == "價格歷史"
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("INSERT INTO data VALUES('unexpected')")


@pytest.mark.parametrize("readonly", [False, True])
def test_connect_rejects_newer_database_before_changing_journal_mode(tmp_path, readonly):
    target = tmp_path / "newer.db"
    with closing(sqlite3.connect(target)) as conn:
        conn.execute("PRAGMA user_version=9999")
    original = target.read_bytes()
    with pytest.raises(ConfigError, match="newer"):
        db.connect(target, readonly=readonly)
    assert target.read_bytes() == original
    assert not Path(str(target) + "-wal").exists()


@pytest.mark.parametrize("platform,command", [("darwin", "open"), ("linux", "xdg-open")])
def test_open_folder_uses_argument_vector_without_shell(tmp_path, monkeypatch, platform, command):
    observed = []
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(paths.subprocess, "Popen", lambda args: observed.append(args))
    path = tmp_path / "中文 folder & characters"
    paths.open_path(path)
    assert observed == [[command, str(path.resolve())]]


@pytest.mark.skipif(os.name != "nt", reason="Windows os.startfile API")
def test_windows_open_folder_uses_native_association(tmp_path, monkeypatch):
    observed = []
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(os, "startfile", observed.append)
    paths.open_path(tmp_path)
    assert observed == [str(tmp_path.resolve())]
