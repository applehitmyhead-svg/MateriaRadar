"""Folding parsed observations into the bitemporal store.

This is the most correctness-critical module in the project, for one reason: if a provider
restates a price and we overwrite the old row, the fact that we ever believed the old
number is gone forever. No later fix recovers it. So nothing here ever updates a value in
place — a restatement closes the old interval and appends a new revision.

Two rules carry the design:

  KNOWLEDGE TIME COMES FROM THE FETCH ROW, never from datetime.now(). That is what makes
  `reparse` reproduce history instead of rewriting it, and what makes the as-of query
  honest.

  content_hash covers PROVIDER-ASSERTED FIELDS ONLY. Anything we compute — quality flags,
  validation verdicts, neighbour-derived state — is excluded. Hashing computed state means
  a restatement of Tuesday can flip Wednesday's flag, change Wednesday's hash, and
  manufacture a phantom revision out of byte-identical provider data.
"""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation

from . import clock
from .model import Obs

# Distinct from the empty string, so NULL and '' can never collide in the hash preimage.
_NULL = "\x00<null>\x00"


@dataclass(slots=True)
class FoldStats:
    new: int = 0
    revised: int = 0
    unchanged: int = 0
    rejected: int = 0

    def __str__(self) -> str:
        return f"new={self.new} revised={self.revised} unchanged={self.unchanged}"


def canonical_decimal(value: Decimal | None, decimals: int) -> str:
    """Quantize to the series' declared precision so 1234.50 and 1234.5 hash identically.

    Float formatting differences must never be able to invent a revision.
    """
    if value is None:
        return _NULL
    try:
        quantized = value.quantize(Decimal(1).scaleb(-decimals))
    except InvalidOperation:
        quantized = value
    text = format(quantized.normalize(), "f")
    return "-0" if text == "-0" else text


def content_hash(*, series_key: str, obs: Obs, unit: str, currency: str, decimals: int) -> str:
    """sha256 over provider-asserted fields only.

    Note `status` here is the PROVIDER's status ('ok' / 'no_quote'). 'withdrawn' is
    inferred by us and is deliberately not part of the preimage.
    """
    parts = [
        series_key,
        obs.obs_date.isoformat(),
        obs.point_key,
        canonical_decimal(obs.value, decimals),
        canonical_decimal(obs.high, decimals),
        canonical_decimal(obs.low, decimals),
        unit,
        currency,
        obs.status,
    ]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


def apply_batch(
    conn: sqlite3.Connection,
    *,
    series_id: int,
    series_key: str,
    sv_id: int,
    unit: str,
    currency: str,
    decimals: int,
    parser_version: str,
    observations: list[Obs],
    fetch_id: int,
    knowledge_utc: datetime,
    blob_sha256: str | None,
    on_duplicate: str = "error",
) -> FoldStats:
    """Fold one payload's observations into `observation`.

    Caller owns the transaction so a whole series commits or rolls back as a unit.
    """
    stats = FoldStats()
    known = clock.ts(knowledge_utc)

    for obs in observations:
        digest = content_hash(
            series_key=series_key, obs=obs,
            unit=obs.unit or unit, currency=obs.currency or currency, decimals=decimals,
        )
        open_row = conn.execute(
            "SELECT obs_id, revision, content_hash, confirmations FROM observation"
            "  WHERE series_id = ? AND obs_date = ? AND point_key = ? AND known_to_utc IS NULL",
            (series_id, obs.obs_date.isoformat(), obs.point_key),
        ).fetchone()

        if open_row is not None and open_row["content_hash"] == digest:
            # Byte-identical restatement of what we already believe: confirm, don't revise.
            conn.execute(
                "UPDATE observation SET confirmations = confirmations + 1, last_confirmed_utc = ?"
                "  WHERE obs_id = ?",
                (known, open_row["obs_id"]),
            )
            stats.unchanged += 1
            continue

        if open_row is not None:
            # A genuine restatement. Close the old interval; never touch its value.
            conn.execute(
                "UPDATE observation SET known_to_utc = ?, known_to_fetch = ? WHERE obs_id = ?",
                (known, fetch_id, open_row["obs_id"]),
            )

        # Next revision from MAX, not from open.revision + 1: self-healing if a chain was
        # ever damaged by an ad-hoc fix or a restored partial backup.
        next_revision = conn.execute(
            "SELECT COALESCE(MAX(revision), -1) + 1 FROM observation"
            "  WHERE series_id = ? AND obs_date = ? AND point_key = ?",
            (series_id, obs.obs_date.isoformat(), obs.point_key),
        ).fetchone()[0]

        value_text = canonical_decimal(obs.value, decimals) if obs.value is not None else None
        conn.execute(
            "INSERT INTO observation("
            " series_id, sv_id, obs_date, point_key, revision, status, value_text, value_num,"
            " high_text, low_text, value_raw, content_hash, known_from_utc, known_from_fetch,"
            " last_confirmed_utc, confirmations, observed_utc, row_locator, blob_sha256,"
            " parser_version)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?,?,?)",
            (
                series_id, sv_id, obs.obs_date.isoformat(), obs.point_key, next_revision,
                obs.status, value_text,
                float(obs.value) if obs.value is not None else None,
                canonical_decimal(obs.high, decimals) if obs.high is not None else None,
                canonical_decimal(obs.low, decimals) if obs.low is not None else None,
                obs.value_raw, digest, known, fetch_id, known,
                clock.ts(obs.observed_utc) if obs.observed_utc else None,
                obs.locator, blob_sha256, parser_version,
            ),
        )
        if open_row is not None:
            stats.revised += 1
        else:
            stats.new += 1

    return stats
