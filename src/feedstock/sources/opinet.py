"""Korea Opinet 오피넷 (opinet.co.kr) — Korea National Oil Corporation.

Korea's official fuel price service. Two things here are useful: the international crude
assessments Korea prices against (Dubai above all), and Korean domestic pump prices.

  GET https://www.opinet.co.kr/api/{endpoint}.do?out=json&code={KEY}

**This source needs a free API key that only you can obtain.** Register at
https://www.opinet.co.kr (오피넷 → 오픈API) and put the key in secrets.toml:

    opinet_key = "F1234567890"

Without it every endpoint answers 200 with an empty `{"RESULT":{"OIL":[]}}`, so a
keyless run is not an error the engine can distinguish from a quiet day — which is why
these series ship `active = false` and `doctor` will tell you they are dormant. The key
travels as a query parameter because that is the only form the API accepts; the engine
redacts it from stored URLs so it never lands in the audit trail.

Because the key could not be exercised here, this adapter is written against Opinet's
documented response envelope and verified only against the empty-result shape the live
service returns without a key. Treat the first real run as the true test.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

# endpoint -> (date field, default value field)
_ENDPOINTS = {
    "oilPriceInfo": ("DATE", "PRICE"),      # 국내 유가 (domestic, by product)
    "avgAllPrice": ("DATE", "PRICE"),       # 전국 평균 (national average)
    "avgRecentPrice": ("DATE", "PRICE"),    # 최근 평균 (recent daily average)
}


class Opinet:
    """Reads one product's price series out of an Opinet API response."""

    name = "opinet"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        endpoint = str(cfg.get("endpoint", "avgRecentPrice"))
        if endpoint not in _ENDPOINTS:
            raise ParseError(f"{self.series_key}: unknown endpoint {endpoint!r}; "
                             f"expected one of {sorted(_ENDPOINTS)}")
        key = cfg.secret("opinet_key")
        params = ["out=json", f"code={key}"]
        if product := cfg.get("prodcd"):
            params.append(f"prodcd={product}")
        if area := cfg.get("area"):
            params.append(f"area={area}")
        return [Request(
            request_key=f"opinet:{endpoint}:{cfg.get('prodcd', 'all')}",
            url=f"https://www.opinet.co.kr/api/{endpoint}.do?" + "&".join(params),
            label=endpoint,
            cacheable=False,          # the URL carries the key; do not cache it as a cursor
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None

        result = payload.get("RESULT")
        if not isinstance(result, dict):
            raise ParseError(f"{self.series_key}: no RESULT object "
                             f"(keys: {sorted(payload)[:6]})")
        rows = result.get("OIL")
        if rows is None:
            raise ParseError(f"{self.series_key}: no OIL array in RESULT "
                             f"(keys: {sorted(result)})")
        if not rows:
            # The keyless / unauthorised shape. Say so plainly rather than reporting a
            # quiet day, which would look identical in the run ledger.
            raise ParseError(
                f"{self.series_key}: Opinet returned no rows. The API answers with an "
                f"empty OIL array when the key is missing, wrong, or not yet approved — "
                f"check opinet_key in secrets.toml."
            )

        endpoint = str(cfg.get("endpoint", "avgRecentPrice"))
        date_field, default_value = _ENDPOINTS[endpoint]
        value_field = str(cfg.get("field", default_value))

        observations: list[Obs] = []
        seen: set[str] = set()
        for index, row in enumerate(rows):
            if date_field not in row:
                raise ParseError(f"{self.series_key}: row {index} has no {date_field!r}; "
                                 f"present: {sorted(row)}")
            obs_date = self._date(str(row[date_field]))
            if obs_date.isoformat() in seen:
                if cfg.get("on_duplicate", "error") == "error":
                    raise ParseError(f"{self.series_key}: duplicate date {obs_date}")
                observations = [o for o in observations if o.obs_date != obs_date]
            seen.add(obs_date.isoformat())

            raw = row.get(value_field)
            locator = f"$.RESULT.OIL[{index}].{value_field}"
            if raw is None or str(raw).strip() in {"", "-"}:
                observations.append(Obs(obs_date, None, "", status="no_quote",
                                        locator=locator))
                continue
            try:
                value = Decimal(str(raw).replace(",", ""))
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: row {index}: unparseable "
                                 f"{value_field}={raw!r}") from None
            # Left blank so the row inherits the series' declared unit and currency;
            # the payload asserts neither.
            observations.append(Obs(obs_date, value, str(raw), locator=locator))

        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    @staticmethod
    def _date(raw: str) -> date:
        """Opinet dates are 'YYYYMMDD'."""
        text = raw.strip()
        if len(text) != 8 or not text.isdigit():
            raise ParseError(f"unexpected Opinet date {raw!r}; expected YYYYMMDD")
        try:
            return date(int(text[:4]), int(text[4:6]), int(text[6:]))
        except ValueError:
            raise ParseError(f"invalid Opinet date {raw!r}") from None
