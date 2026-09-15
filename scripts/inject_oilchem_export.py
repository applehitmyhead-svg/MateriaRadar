"""One-off backfill: fold a user's own 隆众/oilchem 「国际价格」 daily export into a series.

The user exports one product's daily 主流价 from their OWN subscription's normal export button
and hands us the .xlsx; this injects those daily observations into the real DB via the engine's
own path (ensure_series + archive.store + fold.apply_batch), so provenance stays intact
(`feedstock why` works) and bitemporal supersession is safe. Their licensed data, their private
catalog — we never scrape or bypass the paywall. Header-driven (columns found by name), so it
handles export layouts that differ by product (e.g. jet adds a 规格 column, shifting positions).
The stored unit comes from the sheet's 单位 column (美元/吨→USD/MT, 美元/桶→USD/bbl, …); the
catalog's PROXY factor converts to USD/MT.

Run data operations through PowerShell and confirm db.db_path() before importing.
The shared OS lock excludes concurrent CLI, desktop, and scheduled writers.

    uv run --with openpyxl python scripts/inject_oilchem_export.py <export.xlsx> <series_key>
"""

from __future__ import annotations

import os
import socket
import sys
from contextlib import closing
from datetime import date
from decimal import Decimal

import openpyxl

from feedstock import archive, clock, db, fold
from feedstock import config as config_mod
from feedstock.engine import ensure_series
from feedstock.lock import IngestLock
from feedstock.model import Obs

_UNIT = {"美元/吨": "USD/MT", "美元/桶": "USD/bbl", "美元/加仑": "USD/gal",
         "美分/加仑": "UScent/gal", "美元/升": "USD/L"}


def parse_export(path: str) -> tuple[list[Obs], str]:
    wb = openpyxl.load_workbook(path, data_only=True)
    try:
        return _parse_sheet(wb["日价格"], path)
    finally:
        wb.close()


def _parse_sheet(ws, path: str) -> tuple[list[Obs], str]:
    hdr = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
    dcol, mcol, ucol = hdr["数据日期"], hdr["主流价"], hdr["单位"]
    out: list[Obs] = []
    units: set[str] = set()
    for r in range(2, ws.max_row + 1):
        d = ws.cell(r, dcol).value
        v = ws.cell(r, mcol).value
        if d is None or v in (None, "", "-"):
            continue
        raw_unit = str(ws.cell(r, ucol).value or "")
        unit = _UNIT.get(raw_unit, raw_unit)
        units.add(unit)
        ds = str(d)[:10].replace("/", "-")
        y, m, dd = (int(x) for x in ds.split("-"))
        out.append(Obs(date(y, m, dd), Decimal(str(v)), str(v),
                       unit=unit, currency="USD", locator=f"oilchem-export:{ds}"))
    if len(units) > 1:
        raise SystemExit(f"mixed units in {path}: {units} — export one product/unit at a time")
    out.sort(key=lambda o: o.obs_date)
    return out, next(iter(units), "")


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: inject_oilchem_export.py <export.xlsx> <series_key>", file=sys.stderr)
        return 2
    xlsx, key = sys.argv[1], sys.argv[2]
    observations, unit = parse_export(xlsx)
    if not observations:
        print("no priced rows in", xlsx, file=sys.stderr)
        return 2
    days = [o.obs_date for o in observations]

    cfg = config_mod.load()
    spec = cfg.by_key(key)
    decimals = int(getattr(spec, "decimals", 2) or 2)
    with open(xlsx, "rb") as fh:
        body = fh.read()

    with IngestLock(), closing(db.connect()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        series_id, sv_id = ensure_series(conn, spec)
        run_id = conn.execute(
            "INSERT INTO run(mode, trigger, started_utc, status, argv, host, pid, code_version)"
            " VALUES(?,?,?,?,?,?,?,?)",
            ("backfill", "cli", clock.ts(), "ok",
             f"inject_oilchem_export {os.path.basename(xlsx)} {key}",
             socket.gethostname(), os.getpid(), "oilchem-manual"),
        ).lastrowid
        digest = archive.store(
            conn, body,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        now = clock.ts()
        fetch_id = conn.execute(
            "INSERT INTO fetch("
            " run_id, series_id, sv_id, request_key, label, window_start, window_end, host,"
            " url_redacted, attempt, started_utc, finished_utc, latency_ms, http_status,"
            " outcome, sha256, etag, last_modified)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, series_id, sv_id, f"manual:oilchem:{key}", "oilchem-export",
             min(days).isoformat(), max(days).isoformat(), "user-export",
             f"manual://{os.path.basename(xlsx)}", 1, now, now, 0, 200, "ok", digest, None, None),
        ).lastrowid
        stats = fold.apply_batch(
            conn, series_id=series_id, series_key=key, sv_id=sv_id,
            unit=unit, currency="USD", decimals=decimals,
            parser_version="oilchem-manual-1", observations=observations,
            fetch_id=fetch_id, knowledge_utc=clock.now(), blob_sha256=digest,
        )
    print(f"{key}: {stats}  ({len(observations)} rows {min(days)}..{max(days)}, unit {unit})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
