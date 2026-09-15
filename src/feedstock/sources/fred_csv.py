"""FRED (St. Louis Fed) CSV series — free, no key, and the clean route to EIA petroleum
spot prices that have no futures contract.

  https://fred.stlouisfed.org/graph/fredgraph.csv?id={SERIES}&cosd={start}&coed={end}

The CSV is two columns: `observation_date,{SERIES}` then `YYYY-MM-DD,value` rows, with `.`
for a missing day. DJFUELUSGULF is EIA's U.S. Gulf Coast kerosene-type jet fuel spot (USD/gal,
daily since 1990) — our kerosene / jet-fuel benchmark. The endpoint takes cosd/coed so a
backfill and a daily run share one code path.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window


class FredCsv:
    """One FRED series' daily observations from the public fredgraph.csv endpoint."""

    name = "fred_csv"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        fid = str(cfg["fred_id"])
        url = (f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={fid}"
               f"&cosd={window.start.isoformat()}&coed={window.end.isoformat()}")
        # FRED resets/stalls connections carrying a browser User-Agent (bot heuristic) but
        # serves a plain client fine — override the engine's default UA with a curl-style one.
        return [Request(request_key=f"fred:{fid}", url=url, label=fid, cacheable=False,
                        headers={"User-Agent": "curl/8.4.0", "Accept": "text/csv, */*"})]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        text = response.body.decode("utf-8", errors="replace")
        lines = text.splitlines()
        if not lines or "," not in lines[0] or not lines[0].lower().startswith("observation_date"):
            raise ParseError(f"{self.series_key}: not a FRED CSV "
                             f"(first line {lines[0][:40] if lines else '<empty>'!r})")
        unit, currency = cfg.get("unit", ""), cfg.get("currency", "USD")
        observations = []
        for line in lines[1:]:
            line = line.strip()
            if not line:
                continue
            day_text, _, value_text = line.partition(",")
            try:
                obs_date = date.fromisoformat(day_text)
            except ValueError:
                raise ParseError(f"{self.series_key}: bad date {day_text!r}") from None
            if value_text in (".", ""):
                observations.append(Obs(obs_date, None, "", status="no_quote",
                                        locator=f"fred[{day_text}]"))
                continue
            try:
                value = Decimal(value_text)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: bad value {value_text!r} "
                                 f"on {day_text}") from None
            observations.append(Obs(obs_date, value, value_text, unit=unit, currency=currency,
                                    locator=f"fred[{day_text}]"))
        if not observations:
            return ParsedBatch(())
        days = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(days), max(days), basis="payload"),))
