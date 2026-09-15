"""Japan e-Stat 品別国別表 (national commodity × country trade) — one HS-9 line per series.

Distinct from estat_customs (税関別品別国別表, per-customs-district): this is the NATIONAL
by-country table, whose 9-digit HS lines split what UN HS6 blurs. It carries the clean
light-vs-heavy n-paraffin cut Korea and Taiwan cannot isolate at that granularity:
  271019142  Normal paraffins (≥95% straight-chain) — LIGHT / LAB-feedstock C10-13 (輕蠟)
  271019193  Liquid paraffin                        — HEAVY / white-oil (重蠟/白油)
Both live in the '5部 25-27類' file, so one statInfId per year serves both (shared download).

Row layout (Shift-JIS CSV, header 'Exp or Imp,Year,HS,Country,Unit1,Unit2,Quantity1-Year,
Quantity2-Year,Value-Year,Quantity1-Jan,Quantity2-Jan,Value-Jan,...'): filter by flow
(Exp or Imp: 1=export, 2=import) and HS (quoted, e.g. '271019142'), then AGGREGATE over
every country row. For calendar month m (1..12) the weight (KG) is at index 7+3*m and the
value (千円) at 8+3*m. Unit value = Σvalue·1e6 / Σweight (JPY/MT), matching estat_customs.
A month below min_shipment_kg is no_quote — a thin specialty flow is not a market price.

The year comes from the request the adapter planned (the ids map), never the wall clock.
statInfId is opaque per e-Stat release and harvested into the config `ids` table.

Config:
    hs             9-digit HS, e.g. "271019142"
    flow           "import" | "export"
    ids            {year: statInfId}
    min_shipment_kg  months below this are no_quote (default 20000)
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_FLOW_CODE = {"export": "1", "import": "2"}
_URL = "https://www.e-stat.go.jp/stat-search/file-download?statInfId={sid}&fileKind=1"


class EstatHinbetsu:
    """One HS-9 national by-country trade line, one year-file per request."""

    name = "estat_hinbetsu"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        if cfg["flow"] not in _FLOW_CODE:
            raise ParseError(f"{self.series_key}: flow must be import|export")
        ids = cfg["ids"]
        requests: list[Request] = []
        for year in range(window.start.year, window.end.year + 1):
            sid = ids.get(str(year)) or ids.get(year)
            if not sid:
                continue                          # unharvested year — skip, not an error
            requests.append(Request(
                request_key=f"estat_hin:{cfg['hs']}:{year}",
                url=_URL.format(sid=sid), label=f"hin-{cfg['hs']}-{year}", cacheable=True,
            ))
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        text = response.body.decode(cfg.get("encoding", "shift_jis"), errors="replace")
        rows = [line.split(",") for line in text.splitlines() if line.strip()]
        if not rows or rows[0][0].strip() != "Exp or Imp":
            raise ParseError(f"{self.series_key}: not a 品別国別表 CSV "
                             f"(first cell {rows[0][0] if rows else '∅'!r})")

        want_flow = _FLOW_CODE[cfg["flow"]]
        want_hs = str(cfg["hs"])
        min_kg = Decimal(str(cfg.get("min_shipment_kg", 20000)))
        decimals = int(cfg.get("decimals", 0))
        quantum = Decimal(1).scaleb(-decimals)

        # (year, month) -> [Σweight_kg, Σvalue_thousandJPY]
        monthly: dict[tuple[int, int], list[Decimal]] = {}
        for cells in rows[1:]:
            if len(cells) < 45 or cells[0].strip() != want_flow:
                continue
            if cells[2].strip().strip("'") != want_hs:
                continue
            year = int(cells[1])
            for month in range(1, 13):
                weight = self._num(cells[7 + 3 * month], f"{year}-{month:02d} qty")
                value = self._num(cells[8 + 3 * month], f"{year}-{month:02d} val")
                if weight == 0 and value == 0:
                    continue
                agg = monthly.setdefault((year, month), [Decimal(0), Decimal(0)])
                agg[0] += weight
                agg[1] += value

        observations: list[Obs] = []
        for (year, month), (kg, val) in sorted(monthly.items()):
            obs_date = date(year, month, 1)
            point_key = f"{year:04d}-{month:02d}"
            locator = f"estat_hin:{point_key}"
            if kg < min_kg or val == 0:
                observations.append(Obs(obs_date, None, f"{kg}kg", point_key=point_key,
                                        status="no_quote", locator=locator))
                continue
            unit_value = (val * 1_000_000 / kg).quantize(quantum)
            observations.append(Obs(
                obs_date, unit_value, f"{kg / 1000:.1f}t", point_key=point_key,
                unit="JPY/MT", currency="JPY", locator=locator))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    def _num(self, raw: str, locator: str) -> Decimal:
        text = raw.strip().replace(",", "")
        if not text or text == "-":
            return Decimal(0)
        try:
            return Decimal(text)
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {locator}: unparseable {raw!r}") from None
