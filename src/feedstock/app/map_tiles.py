"""Visible map tiles only; no address lookups, bulk fetching or alternate network path."""
from __future__ import annotations

import io
import sqlite3
import struct
import time
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

from .. import __version__
from ..errors import FetchError
from ..network import web_opener

LAYERS = {"street": "https://tile.openstreetmap.org", "sea": "https://tiles.openseamap.org/seamark"}
USER_AGENT = f"MateriaRadar/{__version__} (+https://github.com/applehitmyhead-svg/MateriaRadar-Updates)"
MAX_TILE = 512 * 1024


def validate_png(body):
    if (len(body) > MAX_TILE or len(body) < 33 or not body.startswith(b"\x89PNG\r\n\x1a\n")
            or body[12:16] != b"IHDR" or struct.unpack(">II", body[16:24]) != (256, 256)):
        raise ValueError("Invalid map tile")
    from PIL import Image

    with Image.open(io.BytesIO(body), formats=("PNG",)) as img:
        img.verify()


def expiry(headers, now):
    control = headers.get("Cache-Control", "").lower()
    for directive in control.split(","):
        k, _, v = directive.strip().partition("=")
        if k == "max-age" and v.strip('"').isdigit():
            return now + min(365 * 86400, int(v.strip('"')))
    if value := headers.get("Expires"):
        try:
            return parsedate_to_datetime(value).timestamp()
        except (TypeError, ValueError, OverflowError):
            pass
    return now + 7 * 86400


class TileStore:
    """Owned by one background thread per map; the disk cache is shared between sessions."""

    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(folder / "map-tiles.sqlite3", timeout=2)
        self.db.execute("CREATE TABLE IF NOT EXISTS tile (id TEXT PRIMARY KEY, valid REAL, etag TEXT, modified TEXT, body BLOB)")
        self.opener = web_opener()
        self.writes = 0

    def close(self):
        self.db.close()

    def fetch(self, key):
        layer, z, x, y = key
        if layer not in LAYERS or not 0 <= z <= 19 or not 0 <= x < 2**z or not 0 <= y < 2**z:
            raise ValueError("Invalid map tile coordinates")
        ident = f"{layer}/{z}/{x}/{y}"
        old = self.db.execute("SELECT valid,etag,modified,body FROM tile WHERE id=?", (ident,)).fetchone()
        now = time.time()
        if old and old[0] > now:
            return old[3]
        headers = {"User-Agent": USER_AGENT, "Accept": "image/png"}
        if old:
            if old[1]:
                headers["If-None-Match"] = old[1]
            if old[2]:
                headers["If-Modified-Since"] = old[2]
        request = Request(f"{LAYERS[layer]}/{z}/{x}/{y}.png", headers=headers)
        try:
            with self.opener.open(request, timeout=5) as response:
                body = response.read(MAX_TILE + 1)
                validate_png(body)
                meta = response.headers
        except HTTPError as error:
            with error:
                if error.code == 304 and old:
                    body, meta = old[3], error.headers
                elif error.code == 404 and layer == "sea":
                    body, meta = b"", error.headers
                elif old:
                    return old[3]
                else:
                    raise
        except (FetchError, OSError, ValueError):
            if old:
                return old[3]
            raise
        if "no-store" in meta.get("Cache-Control", "").lower():
            with self.db:
                self.db.execute("DELETE FROM tile WHERE id=?", (ident,))
        else:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO tile VALUES (?,?,?,?,?)",
                                (ident, expiry(meta, now), meta.get("ETag") or (old[1] if old else ""),
                                 meta.get("Last-Modified") or (old[2] if old else ""), body))
                self.writes += 1
                if self.writes % 32 == 0:
                    self.db.execute("DELETE FROM tile WHERE id IN (SELECT id FROM tile ORDER BY valid DESC LIMIT -1 OFFSET 4096)")
        return body
