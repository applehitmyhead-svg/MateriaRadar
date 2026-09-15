"""Shared fixtures.

The database fixture points FEEDSTOCK_DATA_DIR at a tmp_path, so tests can never touch
the real price history.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest

from feedstock import db
from feedstock.model import Request, Response, SourceConfig

FIXTURES = Path(__file__).parent / "fixtures"


@contextmanager
def load_workbook_vba(path):
    """`openpyxl.load_workbook(path, keep_vba=True)` as a context manager that actually
    closes everything: `Workbook.close()` only closes `self._archive` (read-only/write-only
    streaming modes), never `wb.vba_archive` — and `keep_vba=True` always sets that to a
    fresh `ZipFile(BytesIO(), 'a', ...)` (openpyxl reader/excel.py), a write-mode archive
    that is never closed by openpyxl itself. Left open, its __del__ fires at some later,
    unrelated GC pass and raises 'I/O operation on closed file' as an unraisable exception
    (pytest surfaces it as PytestUnraisableExceptionWarning on whatever test happens to be
    running then). Close both explicitly here, right when the caller is done with it."""
    from openpyxl import load_workbook
    wb = load_workbook(path, keep_vba=True)
    try:
        yield wb
    finally:
        if wb.vba_archive is not None:
            wb.vba_archive.close()
        wb.close()


@pytest.fixture
def data_dir(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("FEEDSTOCK_DATA_DIR", str(tmp_path))
    (tmp_path / "raw").mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def conn(data_dir) -> sqlite3.Connection:
    connection = db.connect(data_dir / "test.db")
    db.migrate(connection)
    yield connection
    connection.close()


def load_fixture(name: str) -> bytes:
    path = FIXTURES / name
    if not path.exists():
        pytest.skip(f"fixture {name} not captured")
    return path.read_bytes()


def make_response(body: bytes, *, url: str = "https://example.test/x",
                  finished: datetime | None = None,
                  request_key: str = "test") -> Response:
    """Build a Response around fixture bytes, exactly as the engine would."""
    from feedstock.archive import sha256_of
    request = Request(request_key=request_key, url=url)
    return Response(
        request=request, status=200, headers={}, body=body, sha256=sha256_of(body),
        finished_utc=finished or datetime(2026, 8, 26, 12, 0, tzinfo=UTC),
    )


def cfg(**kwargs) -> SourceConfig:
    return SourceConfig(kwargs)
