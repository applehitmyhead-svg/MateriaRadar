"""生意社 industry-channel enterprise quote streams (报价中心 channel pages).

Some commodities have no 生意社 benchmark (no board row, no vane page, no chart feed) but
DO have an industry channel whose /price/ page lists enterprise quotes — several suppliers
a day with brand, spec, price and publish date. 氯化石蜡 (wax.100ppi.com) is the first.

One series aggregates one spec-filtered quote stream per day:
  value = MEDIAN of that day's matching quotes, high/low = max/min, value_raw = "n=<count>".
The aggregation is deterministic over a single payload's provider-asserted numbers, so it
folds and hashes like any other observation; the individual quotes remain recoverable from
the archived page bytes.

This is a QUOTE stream, not an assessment: several suppliers' asking prices, not a PRA's
considered number. The series should be read with that provenance in mind.
"""

from __future__ import annotations

import html
import re
import statistics
from datetime import date
from decimal import Decimal

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ROW = re.compile(r"<tr.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_PRICE = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*元/吨")
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


class PpiQuotes:
    """Median/high/low of one 生意社 channel's daily enterprise quotes."""

    name = "ppi_quotes"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        """One request: the channel's quote page. It holds the most recent days only, so
        history simply accumulates from the day the series is configured."""
        url = str(cfg["channel_url"])
        return [Request(request_key=f"ppiq:{url}", url=url, label="quotes", cacheable=True)]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        text = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        rows = _ROW.findall(text)
        if not rows:
            raise ParseError(f"{self.series_key}: no <tr> rows on the quote page")

        spec_filter = re.compile(str(cfg.get("quote_filter", "")))
        quotes: dict[date, list[Decimal]] = {}
        for row in rows:
            cells = [re.sub(r"\s+", " ", html.unescape(_TAG.sub(" ", c))).strip()
                     for c in _CELL.findall(row)]
            if len(cells) < 3:
                continue
            joined = " ".join(cells)
            price_match = _PRICE.search(joined)
            date_match = _DATE.search(joined)
            if not price_match or not date_match:
                continue                      # header or navigation row
            if spec_filter.pattern and not spec_filter.search(joined):
                continue
            day = date(int(date_match.group(1)), int(date_match.group(2)),
                       int(date_match.group(3)))
            quotes.setdefault(day, []).append(
                Decimal(price_match.group(1).replace(",", "")))

        if not quotes:
            raise ParseError(
                f"{self.series_key}: quote page yielded no rows matching "
                f"{cfg.get('quote_filter', '')!r} — page layout may have changed")

        observations = []
        for day in sorted(quotes):
            values = sorted(quotes[day])
            observations.append(Obs(
                day,
                Decimal(str(statistics.median(values))),
                value_raw=f"n={len(values)}",
                high=values[-1], low=values[0],
                locator=f"quotes[{day.isoformat()}]",
            ))
        days = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(days), max(days), basis="payload"),))
