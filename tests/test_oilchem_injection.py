"""The developer's paid-export import obeys the same writer lock as the app."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from openpyxl import Workbook

from feedstock import config, db
from feedstock.lock import BusyError, IngestLock


@pytest.fixture
def injection(data_dir, monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts" / "inject_oilchem_export.py"
    spec = importlib.util.spec_from_file_location("test_oilchem_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = data_dir / "user export.xlsx"
    wb = Workbook()
    wb.active.title = "日价格"
    wb.active.append(["数据日期", "主流价", "单位"])
    wb.active.append(["2026-01-02", 1234.5, "美元/吨"])
    wb.save(source)
    wb.close()
    series = config.SeriesSpec(
        key="test.inject", source="ppi_board", display_name="Test", unit="USD/MT",
        currency="USD", quantity_unit="MT", tz="UTC", frequency="B", decimals=2,
        price_type="assessment", active=True, lookback_days=3, adapter_config={},
    )
    monkeypatch.setattr(module.config_mod, "load", lambda: config.Config([series], {}))
    monkeypatch.setattr(sys, "argv", [str(path), str(source), series.key])
    db.init()
    return module


def test_import_refuses_to_connect_while_app_writer_is_active(injection, monkeypatch):
    monkeypatch.setattr(injection.db, "connect", lambda: pytest.fail("busy writer must not connect"))
    with IngestLock(), pytest.raises(BusyError):
        injection.main()


@pytest.mark.parametrize("fail", [False, True])
def test_import_commits_or_rolls_back_then_closes_and_unlocks(injection, monkeypatch, fail):
    connections = []
    connect = db.connect

    def observed_connect(*args, **kwargs):
        conn = connect(*args, **kwargs)
        connections.append(conn)
        return conn

    monkeypatch.setattr(injection.db, "connect", observed_connect)
    if fail:
        def failed_fold(*args, **kwargs):
            raise RuntimeError("fold failed")

        monkeypatch.setattr(injection.fold, "apply_batch", failed_fold)
        with pytest.raises(RuntimeError, match="fold failed"):
            injection.main()
    else:
        assert injection.main() == 0
    assert len(connections) == 1
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connections[0].execute("SELECT 1")
    with IngestLock(), closing(connect(readonly=True)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == (0 if fail else 1)
        assert conn.execute("SELECT COUNT(*) FROM run").fetchone()[0] == (0 if fail else 1)
        if not fail:
            assert conn.execute("SELECT value_text FROM observation").fetchone()[0] == "1234.5"
