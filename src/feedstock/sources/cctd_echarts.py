"""中国煤炭市场网 (CCTD, cctd.com.cn) homepage chart feed — 環渤海動力煤价格指数 series.

CCTD's homepage renders a chart of the 環渤海地区 5500 kcal 動力煤 (thermal coal) spot
price and, where quoted, the DCE 動力煤期貨 settlement, from one anonymous JSON endpoint
that returns the WHOLE history in a single request — 1,755 trading days
2018-08-01 → 2026-09-04 verified live 2026-09-05:

    GET /Echarts/data/HBHCKJ_DLMQH.php
    -> [{"name":"2018-08-01","age":"607","product":"585"}, …,
        {"name":"2026-09-04","age":"941","product":"~"}]

`age` is the 環渤海 5500 現貨 (元/吨); `product` is the futures settlement and is sparse
(most days carry `"~"`, meaning no contract quoted that day). The response declares
`charset=GBK` but the payload itself is ASCII JSON, so UTF-8 decoding is tried first and
GBK only as a fallback for a body that turns out not to be valid UTF-8.

One request returns the entire series every run (cheap, and the only way to see a late
revision to a recent day — mirrors sina_futures, which re-fetches its whole k-line rather
than trusting a cursor to have seen the final number).

Config:
    endpoint      URL path, default "/Echarts/data/HBHCKJ_DLMQH.php"
    field         "age" (現貨, default) | "product" (期貨結算, sparse)
    label         optional request label
    on_duplicate  "error" (default) | "last_wins" — two rows for the same obs_date
"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_HOST = "https://www.cctd.com.cn"
_DEFAULT_ENDPOINT = "/Echarts/data/HBHCKJ_DLMQH.php"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_NUMERIC = re.compile(r"^\d+(?:\.\d+)?$")


class CctdEcharts:
    """One field (age|product) of CCTD's 環渤海 5500 動力煤 homepage chart feed."""

    name = "cctd_echarts"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        endpoint = str(cfg.get("endpoint", _DEFAULT_ENDPOINT))
        field = str(cfg.get("field", "age"))
        url = f"{_HOST}{endpoint}"
        headers = {"User-Agent": _UA, "Referer": f"{_HOST}/", "Accept": "application/json, */*"}
        return [Request(
            request_key=f"cctd:{field}", url=url, headers=headers,
            label=str(cfg.get("label", "cctd-hbhckj")), cacheable=True)]

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        field = str(cfg.get("field", "age"))
        if field not in ("age", "product"):
            raise ParseError(f"{self.series_key}: unknown field {field!r} "
                             f"(known: 'age', 'product')")
        try:
            text = response.body.decode("utf-8")
        except UnicodeDecodeError:
            text = response.body.decode("gbk", errors="replace")
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ParseError(f"{self.series_key}: response is not JSON "
                             f"({len(response.body)} bytes): {exc}") from None
        if not isinstance(rows, list) or not rows:
            raise ParseError(f"{self.series_key}: empty/invalid CCTD payload "
                             f"({len(response.body)} bytes)")

        unit, currency = str(cfg.get("unit", "CNY/MT")), str(cfg.get("currency", "CNY"))
        on_duplicate = str(cfg.get("on_duplicate", "error"))
        observations: list[Obs] = []
        seen: set[date] = set()
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ParseError(f"{self.series_key}: row[{i}] is not an object ({row!r})")
            try:
                obs_date = date.fromisoformat(str(row["name"]))
            except (KeyError, ValueError, TypeError):
                raise ParseError(f"{self.series_key}: row[{i}] has no valid date "
                                 f"({row!r})") from None
            if not (window.start <= obs_date <= window.end):
                continue
            raw = str(row.get(field, "")).strip()
            if not raw or raw == "~" or not _NUMERIC.match(raw):
                continue                  # "~" (or any non-numeric marker) means no quote
            try:
                value = Decimal(raw)
            except InvalidOperation:
                continue
            if obs_date in seen:
                if on_duplicate != "last_wins":
                    raise ParseError(f"{self.series_key}: row[{i}]: duplicate obs_date "
                                     f"{obs_date} for field {field!r}")
                observations = [o for o in observations if o.obs_date != obs_date]
            seen.add(obs_date)
            observations.append(Obs(
                obs_date, value, raw, unit=unit, currency=currency,
                locator=f"$[{i}].{field}"))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
