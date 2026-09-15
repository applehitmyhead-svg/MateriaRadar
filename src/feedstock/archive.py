"""Content-addressed store for raw provider payloads.

Every byte a provider ever sent is kept, gzipped, keyed by sha256. This is what makes a
parser bug non-fatal: providers who will not re-serve history cannot take data away from
us once it has been archived, and `reparse` can re-run today's parser over every payload
we have ever received.
"""

from __future__ import annotations

import gzip
import hashlib
import sqlite3
from pathlib import Path

from . import clock, db


def sha256_of(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _rel_path(digest: str) -> str:
    # Two-char fanout: 256 dirs keeps any single directory listable on Windows.
    return f"raw/{digest[:2]}/{digest}.bin.gz"


def store(conn: sqlite3.Connection, payload: bytes, *, media_type: str | None = None) -> str:
    """Archive a payload and return its sha256.

    Identical bytes archive once — providers re-serving the same file all week is the
    normal case, not an anomaly.
    """
    digest = sha256_of(payload)
    existing = conn.execute("SELECT sha256 FROM blob WHERE sha256 = ?", (digest,)).fetchone()
    rel = _rel_path(digest)
    absolute = db.data_dir() / rel
    if existing and absolute.exists():
        return digest

    absolute.parent.mkdir(parents=True, exist_ok=True)
    compressed = gzip.compress(payload, mtime=0)  # mtime=0 => byte-identical for identical input
    absolute.write_bytes(compressed)
    if not existing:
        conn.execute(
            "INSERT INTO blob(sha256, byte_len, stored_len, rel_path, media_type, first_seen_utc)"
            " VALUES(?,?,?,?,?,?)",
            (digest, len(payload), len(compressed), rel, media_type, clock.ts()),
        )
    return digest


def load(digest: str) -> bytes:
    """Read an archived payload back. Raises FileNotFoundError if the file is missing."""
    absolute = db.data_dir() / _rel_path(digest)
    return gzip.decompress(absolute.read_bytes())


def path_for(digest: str) -> Path:
    return db.data_dir() / _rel_path(digest)
