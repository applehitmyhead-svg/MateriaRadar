"""Sina Finance futures daily k-line — the free JSON road to DCE/CZCE settlement history.

DCE (大连商品交易所) sits behind a 瑞数 bot-gate that rejects every non-browser fetch, so
its palm oil (p) and soybean oil (y) contracts — the daily Chinese reference prices for the
oleochemical feedstock chain — cannot be read from the exchange itself. Sina's finance
portal republishes every Chinese futures contract's daily bars through one keyless JSONP
endpoint, complete back to listing (p: 2007-10-29 →). One fetch returns the symbol's whole
daily history (~550 KB), from which this adapter keeps the settlement ('s', the exchange's
official daily price) or the close ('c') for the dates inside the window.

Symbols: '<product>0' is Sina's main-contract continuous series (p0 palm oil, y0 soybean
oil, OI0 CZCE rapeseed oil); a dated contract (p2601) works the same way.

Verified 2026-09-02: p0 4,584 bars 2007-10-29→2026-09-01 (settle 10,293 CNY/MT on
2026-09-01); y0 and OI0 likewise. The payload is served as `charset=gbk` JavaScript, but
the wrapper and the JSON are plain ASCII.

Config:
    symbol  Sina symbol, e.g. "p0"
    field   "settle" (default) | "close" | "open" | "high" | "low"
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = ("https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20_x=/"
        "InnerFuturesNewService.getDailyKLine?symbol={symbol}")
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_FIELD_KEY = {"settle": "s", "close": "c", "open": "o", "high": "h", "low": "l"}


class SinaFutures:
    """One Chinese futures symbol's daily bars out of Sina's k-line JSONP feed."""

    name = "sina_futures"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        symbol = str(cfg["symbol"])
        return [Request(
            request_key=f"sina:kline:{symbol}",
            url=_URL.format(symbol=symbol),
            headers={"User-Agent": _UA, "Referer": "https://finance.sina.com.cn/",
                     "Accept": "*/*"},
            label=f"sina-{symbol}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        field = str(cfg.get("field", "settle"))
        key = _FIELD_KEY.get(field)
        if key is None:
            raise ParseError(f"{self.series_key}: unknown field {field!r} "
                             f"(known: {sorted(_FIELD_KEY)})")
        text = response.body.decode("utf-8", errors="replace")
        start, end = text.find("["), text.rfind("]")
        if start < 0 or end < start:
            raise ParseError(f"{self.series_key}: response carries no JSON array "
                             f"({len(text)} chars: {text[:80]!r})")
        try:
            rows = json.loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ParseError(f"{self.series_key}: bad JSON in JSONP payload: {exc}") from None
        if not isinstance(rows, list) or not rows:
            raise ParseError(f"{self.series_key}: empty k-line array — symbol "
                             f"{cfg.get('symbol')!r} unknown to Sina?")

        observations: list[Obs] = []
        for index, row in enumerate(rows):
            try:
                obs_date = date.fromisoformat(str(row["d"]))
            except (KeyError, TypeError, ValueError):
                raise ParseError(f"{self.series_key}: bar[{index}] has no valid date "
                                 f"({row!r})") from None
            if not (window.start <= obs_date <= window.end):
                continue
            raw = str(row.get(key, "")).strip()
            if not raw:
                continue
            try:
                value = Decimal(raw)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: bar[{index}] unparseable {field} "
                                 f"{raw!r}") from None
            if value == 0:
                continue                          # a bar with no settlement is not a price
            observations.append(Obs(
                obs_date, value, raw,
                unit=str(cfg.get("unit", "CNY/MT")),
                currency=str(cfg.get("currency", "CNY")),
                locator=f"$[{index}].{key}"))

        if not observations:
            return ParsedBatch(())                # window before listing: nothing, not error
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
