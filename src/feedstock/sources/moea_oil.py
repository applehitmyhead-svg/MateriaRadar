"""MOEA Taiwan 經濟部能源署 油價資訊管理與分析系統 (www2.moeaea.gov.tw/oil111).

Taiwan's official oil price system. It matters here for one series above all: **Dubai**,
the crude benchmark Asian term cargoes actually price against — free and official, where
Platts' Asian assessments are not.

Two datasets:
  crude  POST /oil111/CrudeOil/CrudeOil/load   WestT (WTI) · Dubit (Dubai) · Burant (Brent)
                                               · Trade (TWD/USD, from the central bank)
  cif    POST /oil111/CrudeOil/CIF/load        Taiwan's imported-crude landed cost:
                                               UnitUSD · UnitNTD · Quantity · CIFtotal · USDtoNTD

The site is ASP.NET Core and sets an XSRF-TOKEN cookie, but these endpoints accept an
anonymous POST with no cookie and no antiforgery header at all. `unit` must be the word
'day' or 'month' — passing a number returns HTTP 500, which is what makes this look
authenticated when it is not.

The endpoint IGNORES start/end and always serves its own trailing window (about 22
business days, or 30 months), so plan() issues exactly one request no matter how wide the
window is, and there is no backfill beyond what the provider chooses to serve. Its own
declared range is returned as payload coverage.

Missing values arrive as JSON null — Dubai has genuine gaps on Taiwanese holidays — and
become no_quote rather than being dropped.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_DATASETS = {
    "crude": ("CrudeOil/CrudeOil", {"WestT", "Dubit", "Burant", "Trade"}),
    "cif": ("CrudeOil/CIF", {"UnitUSD", "UnitNTD", "Quantity", "CIFtotal", "USDtoNTD"}),
}
_UNITS = {"day", "month"}


class MoeaOil:
    """Reads one column out of an MOEA oil dataset."""

    name = "moea_oil"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        dataset = str(cfg.get("dataset", "crude"))
        if dataset not in _DATASETS:
            raise ParseError(f"{self.series_key}: unknown dataset {dataset!r}; "
                             f"expected one of {sorted(_DATASETS)}")
        unit = str(cfg.get("unit_period", "day"))
        if unit not in _UNITS:
            raise ParseError(f"{self.series_key}: unsupported unit_period {unit!r}; "
                             f"expected one of {sorted(_UNITS)}")
        path = _DATASETS[dataset][0]
        # The window is deliberately unused: this endpoint serves a fixed trailing range
        # and silently ignores start/end, so pretending otherwise would be a lie.
        return [Request(
            request_key=f"moea:{dataset}:{unit}",
            url=f"https://www2.moeaea.gov.tw/oil111/{path}/load",
            method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded",
                     "X-Requested-With": "XMLHttpRequest"},
            body=f"unit={unit}".encode("ascii"),
            label=f"{dataset}-{unit}",
            cacheable=False,          # a POST; a stored ETag would be meaningless here
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None

        dataset = str(cfg.get("dataset", "crude"))
        if dataset not in _DATASETS:
            raise ParseError(f"{self.series_key}: unknown dataset {dataset!r}")
        _, known_fields = _DATASETS[dataset]
        field = str(cfg["field"])
        if field not in known_fields:
            raise ParseError(f"{self.series_key}: field {field!r} is not in the {dataset} "
                             f"dataset; expected one of {sorted(known_fields)}")

        data = payload.get("data")
        if not isinstance(data, dict):
            raise ParseError(f"{self.series_key}: payload has no 'data' object "
                             f"(res={payload.get('res')!r} msg={payload.get('msg')!r})")
        rows = data.get("crudeoil")
        if rows is None:
            raise ParseError(
                f"{self.series_key}: no 'crudeoil' array in data (keys: {sorted(data)}). "
                f"A numeric unit returns this shape — unit must be 'day' or 'month'."
            )
        if not rows:
            return ParsedBatch(())

        unit = str(cfg.get("unit_period", "day"))
        observations: list[Obs] = []
        seen: set[tuple[str, str]] = set()
        for index, row in enumerate(rows):
            raw_date = str(row.get("SurDate", "")).strip()
            if not raw_date:
                raise ParseError(f"{self.series_key}: row {index} has no SurDate")
            obs_date, point_key = self._period(raw_date, unit)
            key = (obs_date.isoformat(), point_key)
            if key in seen:
                if cfg.get("on_duplicate", "error") == "error":
                    raise ParseError(f"{self.series_key}: duplicate period {raw_date}")
                observations = [o for o in observations
                                if (o.obs_date, o.point_key) != (obs_date, point_key)]
            seen.add(key)

            if field not in row:
                raise ParseError(
                    f"{self.series_key}: row {index} ({raw_date}) has no {field!r}; "
                    f"present: {sorted(row)}")
            raw = row[field]
            locator = f"$.data.crudeoil[{index}].{field}"
            if raw is None or str(raw).strip() in {"", "N/A", "-"}:
                # Dubai is genuinely absent on some Taiwanese holidays.
                observations.append(Obs(obs_date, None, "" if raw is None else str(raw),
                                        point_key=point_key, status="no_quote",
                                        locator=locator))
                continue
            try:
                value = Decimal(str(raw).replace(",", ""))
            except InvalidOperation:
                raise ParseError(
                    f"{self.series_key}: row {index} ({raw_date}): unparseable {field}={raw!r}"
                ) from None
            # unit and currency are left blank so the row inherits the series' own
            # declaration. The payload states neither, and hard-coding USD here would
            # mislabel the TWD/USD rate that ships in the same response.
            observations.append(Obs(obs_date, value, str(raw), point_key=point_key,
                                    locator=locator))

        dates = [o.obs_date for o in observations]
        coverage = (Coverage(min(dates), max(dates), basis="payload"),) if dates else ()
        return ParsedBatch(tuple(observations), coverage)

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _period(raw: str, unit: str) -> tuple[date, str]:
        """'2026/08/25' -> (2026-08-25, ''); '2026/07' -> (2026-07-01, '2026-07').

        A monthly figure is anchored to the first of its month and carries the month in
        point_key, so it can never be mistaken for a daily observation on the 1st.
        """
        parts = raw.split("/")
        try:
            if unit == "day":
                if len(parts) != 3:
                    raise ValueError(f"expected YYYY/MM/DD, got {raw!r}")
                return date(int(parts[0]), int(parts[1]), int(parts[2])), ""
            if len(parts) != 2:
                raise ValueError(f"expected YYYY/MM, got {raw!r}")
            year, month = int(parts[0]), int(parts[1])
            return date(year, month, 1), f"{year:04d}-{month:02d}"
        except ValueError as exc:
            raise ParseError(f"unparseable SurDate {raw!r} for unit {unit!r}: {exc}") from None
