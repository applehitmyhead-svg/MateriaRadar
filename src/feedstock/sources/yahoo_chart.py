"""Yahoo Finance chart API — international benchmarks, no key, no challenge.

  https://query1.finance.yahoo.com/v8/finance/chart/{SYMBOL}?interval=1d&range={range}

Symbols relevant here: CL=F WTI · BZ=F Brent · RB=F RBOB gasoline · HO=F ULSD ·
NG=F Henry Hub · EH=F ethanol.

Timestamps come back as UTC epochs, but a daily bar belongs to the exchange's own trading
day. We convert through the exchange timezone the payload itself reports, so a 20:30 UTC
close does not land on the following calendar date.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_FIELD_TO_QUOTE = {"close": "close", "open": "open", "high": "high", "low": "low"}


class YahooChart:
    """Reads one symbol's daily bars out of a Yahoo chart response."""

    name = "yahoo_chart"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        """One request covers the whole window.

        The endpoint takes period1/period2 epochs; we use them so a backfill and a daily
        run go down the identical code path.
        """
        symbol = cfg["symbol"]
        start = int(datetime.combine(window.start, datetime.min.time(), tzinfo=UTC).timestamp())
        end = int(datetime.combine(window.end, datetime.max.time(), tzinfo=UTC).timestamp())
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
               f"?interval=1d&period1={start}&period2={end}")
        return [Request(request_key=f"yahoo:{symbol}", url=url, label=symbol, cacheable=False)]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None

        chart = payload.get("chart") or {}
        if error := chart.get("error"):
            raise ParseError(f"{self.series_key}: Yahoo returned error {error}")
        results = chart.get("result") or []
        if not results:
            raise ParseError(f"{self.series_key}: chart.result is empty")

        result = results[0]
        meta = result.get("meta") or {}
        tz_name = meta.get("exchangeTimezoneName") or cfg.get("tz", "UTC")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            raise ParseError(f"{self.series_key}: unknown exchange timezone {tz_name!r}") from None

        stamps = result.get("timestamp") or []
        quote_blocks = (result.get("indicators") or {}).get("quote") or [{}]
        quote = quote_blocks[0]
        field = cfg.get("field", "close")
        if field not in _FIELD_TO_QUOTE:
            raise ParseError(f"{self.series_key}: unknown field {field!r}")
        values = quote.get(_FIELD_TO_QUOTE[field])
        if values is None:
            raise ParseError(f"{self.series_key}: no {field!r} array in payload")
        if len(values) != len(stamps):
            raise ParseError(
                f"{self.series_key}: {len(stamps)} timestamps but {len(values)} {field} values"
            )

        highs, lows = quote.get("high") or [], quote.get("low") or []
        currency = meta.get("currency") or cfg.get("currency", "USD")
        unit = cfg.get("unit", "")

        observations: list[Obs] = []
        seen: set[str] = set()
        for index, (stamp, value) in enumerate(zip(stamps, values, strict=True)):
            obs_date = datetime.fromtimestamp(stamp, tz).date()
            key = obs_date.isoformat()
            if key in seen:
                if cfg.get("on_duplicate", "error") == "error":
                    raise ParseError(f"{self.series_key}: duplicate bar for {obs_date}")
                observations = [o for o in observations if o.obs_date != obs_date]
            seen.add(key)

            if value is None:
                observations.append(Obs(obs_date, None, "", status="no_quote",
                                        locator=f"$.timestamp[{index}]"))
                continue
            observations.append(Obs(
                obs_date, self._dec(value), repr(value),
                high=self._dec(highs[index]) if index < len(highs) and highs[index] is not None else None,
                low=self._dec(lows[index]) if index < len(lows) and lows[index] is not None else None,
                unit=unit, currency=currency,
                observed_utc=datetime.fromtimestamp(stamp, UTC),
                locator=f"$.indicators.quote[0].{field}[{index}]",
            ))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    @staticmethod
    def _dec(value: float | int) -> Decimal:
        # repr() round-trips a float exactly; str(float) can lose the last digit.
        return Decimal(repr(float(value)))
