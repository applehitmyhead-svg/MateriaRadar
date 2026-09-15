"""GIMNI open price feed — one slug of gimni.org's CC-BY JSON observations file.

GIMNI (the Indonesian Vegetable Oil Industry Association) republishes, as a single keyless
CC-BY-4.0 JSON, the official Kemendag "Harga Referensi CPO" — Indonesia's monthly CPO
reference price (US$/MT) that sets the palm export levy. That is the ORIGIN FOB anchor for
the world's #1 palm producer, sitting upstream of the World Bank NW-Europe CIF benchmark.
The same file also carries the export duty/levy and daily Bappebti/ICDX spot slugs; this
adapter takes exactly one, selected by `slug`.

Verified 2026-08-28: slug 'cpo-hr' = 74 monthly points 2022-01→2026-08 (2026-08 = 996.52,
2025-08 = 910.91 US$/MT), cross-checked against the Kemendag press releases.

Config:
    url      the observations JSON, e.g. https://gimni.org/harga-cpo/data.json
    slug     which series to keep, e.g. "cpo-hr"
    monthly  true → point_key is YYYY-MM (a monthly reference); default keys by day only
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_UA = "curl/8.4.0"


class GimniJson:
    """One slug of the GIMNI observations feed."""

    name = "gimni_json"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        url = str(cfg["url"])
        return [Request(
            request_key=f"gimni:{cfg['slug']}",
            url=url, headers={"User-Agent": _UA, "Accept": "application/json"},
            label=f"gimni-{cfg['slug']}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None
        rows = payload.get("observations")
        if rows is None:
            raise ParseError(f"{self.series_key}: no 'observations' array "
                             f"(keys: {sorted(payload)[:6]})")
        want = str(cfg["slug"])
        monthly = bool(cfg.get("monthly", False))

        observations: list[Obs] = []
        for index, row in enumerate(rows):
            if row.get("slug") != want:
                continue
            raw = row.get("value")
            if raw is None or raw == "":
                continue
            try:
                obs_date = date.fromisoformat(str(row["date"])[:10])
            except (KeyError, ValueError):
                raise ParseError(f"{self.series_key}: obs[{index}] has no valid date "
                                 f"({row.get('date')!r})") from None
            try:
                value = Decimal(str(raw))
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: obs[{index}] unparseable value "
                                 f"{raw!r}") from None
            point_key = f"{obs_date.year:04d}-{obs_date.month:02d}" if monthly else ""
            observations.append(Obs(
                obs_date, value, str(raw), point_key=point_key,
                unit=str(cfg.get("unit", "USD/MT")),
                currency=str(cfg.get("currency", "USD")),
                locator=f"gimni:{want}[{index}]"))

        if not observations:
            raise ParseError(f"{self.series_key}: slug {want!r} matched no rows "
                             f"— feed schema changed ({len(rows)} observations)")
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
