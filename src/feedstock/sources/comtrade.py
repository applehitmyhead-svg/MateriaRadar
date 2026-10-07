"""UN Comtrade — customs unit values for products with no published spot price.

For commodities like linear alkylbenzene (LAB, HS 381700) the only reliable free price
signal is customs data: declared trade value ÷ declared net weight. Following the user's
trade practice, small flows are excluded — tiny shipments are samples or misdeclared
goods and their unit values are noise — so only partner flows of at least
`min_shipment_kg` (default 20 000 kg) enter the aggregate.

  https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS
      ?reporterCode=&period=&cmdCode=&flowCode=

The public preview endpoint needs no key. Availability differs by reporter: Korea
publishes monthly, China annual-only, Indonesia patchily — a period with no rows is an
empty batch (late filing is normal), not an error.

MIRROR MODE (config `partner` instead of `reporter`): some economies are not UN Comtrade
reporters at all — Taiwan files nothing (it appears only as partner code 490, "Other
Asia, nes"). For those, query by the FIXED partner and let the varying dimension be the
reporters: `?partnerCode=490&flowCode=M` returns every country's IMPORTS from Taiwan, and
their weighted unit values proxy Taiwan's export price. The basis differs — mirror unit
values are the importers' CIF, a little above a true FOB export price — so a mirror series
must be labelled as such. Partner-keyed responses arrive pre-split on THREE overlapping axes at once — mode of
transport (motCode), customs procedure (customsCode), and second partner (partner2Code) —
so one counterparty shows up as many rows whose sub-totals overlap. The single grand-total
row is the one at motCode=0 AND customsCode='C00' AND partner2Code=0; taking only that
slice yields exactly one row per counterparty. Reporter-keyed responses already come
pre-aggregated to that same slice (one row per partner), so the one filter is correct for
both and changes nothing for the reporter series.

One observation per period: value = weight-weighted mean unit price (USD/MT) over
qualifying partner flows, high/low = the extreme partner unit prices, value_raw =
"<kt>kt/n=<flows>". Monthly periods anchor to the first of the month with point_key
YYYY-MM; annual to Jan 1 with point_key YYYY.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_FLOWS = {"import": "M", "export": "X"}

# Counterparty allowlists for the `region` filter. A mirror CIF is only comparable when its
# destinations share a logistics structure: LAB into Europe moves in ISO tanks whose freight
# carries a tank-rental component, so European CIF cannot be undone to FOB by an ocean-freight
# figure and does not sit on the same basis as short-haul Asian trade. Restricting a mirror to
# Asian destinations keeps the CIF cohort comparable (user's trade practice, 2026-08). Comtrade
# reporter/partner codes (M49 with Comtrade's India=699 variant alongside 356).
_REGIONS = {
    "asia": frozenset({
        4, 50, 64, 96, 116, 156, 344, 446, 158, 356, 699, 360, 364, 368, 376, 392, 400, 398,
        408, 410, 414, 417, 418, 422, 458, 462, 496, 104, 524, 512, 586, 608, 634, 682, 702,
        144, 760, 762, 764, 626, 795, 784, 860, 704, 887, 490,
    }),
}


class Comtrade:
    """Customs unit-value series from UN Comtrade's free preview API."""

    name = "comtrade"
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        reporter = cfg.get("reporter")           # 156 China · 410 Korea · 360 Indonesia
        partner = cfg.get("partner")             # mirror mode: 490 = Taiwan (Other Asia)
        if (reporter is None) == (partner is None):
            raise ParseError(f"{self.series_key}: set exactly one of 'reporter' or 'partner'")
        # Which side is fixed decides which query parameter carries the code; the varying
        # side is what the parser aggregates over.
        fixed = ("partnerCode", int(partner)) if reporter is None else ("reporterCode", int(reporter))
        cmd = str(cfg["hs"])                     # '381700'
        flow = _FLOWS.get(str(cfg.get("flow", "import")))
        if flow is None:
            raise ParseError(f"{self.series_key}: flow must be 'import' or 'export'")
        freq = str(cfg.get("freq", "M")).upper()
        if freq not in {"M", "A"}:
            raise ParseError(f"{self.series_key}: freq must be 'M' or 'A'")

        periods: list[str] = []
        if freq == "A":
            # Annual filings lag ~1 year; do not request the current year.
            periods = [str(y) for y in range(window.start.year, window.end.year)]
        else:
            cursor = window.start.replace(day=1)
            last = window.end.replace(day=1)
            while cursor < last:                 # current month can never be filed yet
                periods.append(f"{cursor.year:04d}{cursor.month:02d}")
                cursor = (cursor.replace(year=cursor.year + 1, month=1)
                          if cursor.month == 12 else cursor.replace(month=cursor.month + 1))

        param, code = fixed
        return [Request(
            request_key=f"comtrade:{param}={code}:{flow}:{cmd}:{freq}:{period}",
            url=(f"https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS"
                 f"?{param}={code}&period={period}&cmdCode={cmd}&flowCode={flow}"
                 "&motCode=0&customsCode=C00&partner2Code=0&maxRecords=500"),
            label=f"{code}-{flow}-{period}", cacheable=True,
        ) for period in periods]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"), parse_float=Decimal)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None
        if not isinstance(payload, dict):
            raise ParseError("Comtrade response must be an object")
        if payload.get("error"):
            raise ParseError(f"{self.series_key}: Comtrade error {payload['error']!r}")
        rows = payload.get("data")
        if rows is None:
            raise ParseError(f"{self.series_key}: no 'data' array "
                             f"(keys: {sorted(payload)[:6]})")
        if not rows:
            return ParsedBatch(())               # period not filed yet — history, not error
        if not isinstance(rows, list) or len(rows) >= 500:
            raise ParseError("Comtrade preview may be truncated; no partial unit value calculated")
        if payload.get("count") is not None and int(payload["count"]) != len(rows):
            raise ParseError("Comtrade row count differs from the returned dataset")

        period = str(rows[0].get("period", ""))
        obs_date, point_key = self._period(period)

        if not window.start <= obs_date <= window.end:
            return ParsedBatch(())
        min_kg = Decimal(str(cfg.get("min_shipment_kg", 20000)))
        # The counterparty is the side that varies: for a mirror (fixed partner) it is the
        # reporter (importing country); for a reporter series it is the partner (destination).
        counterparty_key = "reporterCode" if cfg.get("partner") is not None else "partnerCode"
        region = cfg.get("region")
        if region is not None and region not in _REGIONS:
            raise ParseError(f"{self.series_key}: unknown region {region!r} "
                             f"(known: {sorted(_REGIONS)})")
        allowed = _REGIONS.get(region) if region else None

        flows, seen = [], set()
        for row in rows:
            if not isinstance(row, dict) or str(row.get("period", "")) != period:
                raise ParseError("Comtrade response mixes different periods")
            fixed_key = "partnerCode" if cfg.get("partner") is not None else "reporterCode"
            if int(row.get(fixed_key, -1)) != int(cfg.get("partner") if fixed_key == "partnerCode" else cfg.get("reporter")):
                raise ParseError("Comtrade response does not match the fixed trade area")
            if row.get("cmdCode") is not None and str(row["cmdCode"]) != str(cfg["hs"]):
                raise ParseError("Comtrade commodity differs from the requested HS code")
            if row.get("flowCode") is not None and row["flowCode"] != _FLOWS[str(cfg.get("flow", "import"))]:
                raise ParseError("Comtrade trade direction differs from the requested flow")
            # A "World" total on either axis is the sum we rebuild ourselves.
            if not row.get("partnerCode") or not row.get("reporterCode"):
                continue
            if allowed is not None and int(row.get(counterparty_key, 0)) not in allowed:
                continue                          # region filter: drop non-cohort destinations
            # Keep only the grand-total slice per counterparty. Partner-keyed (mirror)
            # responses repeat each counterparty across motCode / customsCode / partner2Code
            # sub-totals that overlap; the total row is 0 / 'C00' / 0. Reporter-keyed rows
            # are already all on this slice, so this drops nothing from them.
            if (row.get("motCode") or 0) != 0:
                continue
            if row.get("customsCode", "C00") != "C00":
                continue
            if (row.get("partner2Code") or 0) != 0:
                continue
            identity = (row["reporterCode"], row["partnerCode"], period)
            if identity in seen:
                raise ParseError("Comtrade returned duplicate total rows for a counterparty")
            seen.add(identity)
            try:
                weight = Decimal(str(row.get("netWgt") or 0))
                value = Decimal(str(row.get("primaryValue") or 0))
            except InvalidOperation:
                raise ParseError("Comtrade invalid trade value or net weight") from None
            if not weight.is_finite() or not value.is_finite() or weight < 0 or value < 0:
                raise ParseError("Comtrade non-finite or negative trade value/weight")
            if weight >= min_kg and value > 0:
                flows.append((weight, value))

        if not flows:
            # Rows existed but every flow was sub-threshold: a real no-price period.
            obs = Obs(obs_date, None, f"n=0/min={min_kg:g}kg", point_key=point_key,
                      status="no_quote", locator=f"comtrade[{period}]")
            return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

        total_weight = sum(w for w, _ in flows)
        total_value = sum(v for _, v in flows)
        unit_prices = sorted(v / w * 1000 for w, v in flows)
        quantum = Decimal("0.01")
        weighted = (total_value / total_weight * 1000).quantize(quantum, rounding=ROUND_HALF_UP)

        obs = Obs(
            obs_date, weighted,
            value_raw=f"{total_weight / 1000000:.2f}kt/n={len(flows)}",
            point_key=point_key,
            high=unit_prices[-1].quantize(quantum, rounding=ROUND_HALF_UP),
            low=unit_prices[0].quantize(quantum, rounding=ROUND_HALF_UP),
            unit="USD/MT", currency="USD",
            locator=f"comtrade[{period}]; HS={cfg['hs']}; flow={cfg.get('flow', 'import')}; "
                    f"basis={'CIF' if cfg.get('flow', 'import') == 'import' else 'FOB'}; "
                    f"USD={total_value}; net_kg={total_weight}; partners={len(flows)}",
        )
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

    @staticmethod
    def _period(period: str) -> tuple[date, str]:
        if len(period) == 6 and period.isdigit():
            year, month = int(period[:4]), int(period[4:])
            return date(year, month, 1), f"{year:04d}-{month:02d}"
        if len(period) == 4 and period.isdigit():
            # Annual series carry one point per year; Jan 1 with an empty point_key is
            # unambiguous within the series and stays inside the schema's key grammar.
            return date(int(period), 1, 1), ""
        raise ParseError(f"unexpected Comtrade period {period!r}")
