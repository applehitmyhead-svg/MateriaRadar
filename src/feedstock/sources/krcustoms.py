"""Korea Customs Service trade statistics — tradedata.go.kr, HSK-10, monthly since 2000.

The 관세청 portal serves an anonymous JSON endpoint (no key, no cookie): POST
/cts/hmpg/retrieveTrade.do with form-encoded params returns monthly export/import weight
and value per 10-digit HSK code. Korea's 10-digit lines isolate products that UN Comtrade's
HS6 blurs into baskets — MTBE (2909192000), triethylene glycol (2909491000), butyl acrylate
(2916123000), kerosene-type jet fuel (2710192020), n-paraffin (2710192030)... — so one
national customs aggregate is a clean monthly unit-value series for exactly the commodities
the free Chinese boards cannot reach before 2023.

Verified live 2026-08-27: ethylene 2901210000 exports 2024-01 = 128,579 MT at $832/MT
(± the known CFR NEA level); depth confirmed back to 2000-01.

Unit economics: values arrive in USD THOUSANDS, weights in metric tons (ttwgTpcd=1000);
unit value = value*1000/weight. The month grid only contains months with trade; a thin
month (below `min_month_mt`) is recorded as no_quote so 200-ton noise never prints as a
price. The response's grand-total row (총계) is skipped.

Config:
    hsk           10-digit HSK code, e.g. "2901210000"
    flow          "export" | "import" | "auto" — auto takes whichever side moved more
                  tonnage that month (Korea flipped from MTBE exporter to importer in
                  2025-10 when refinery economics turned; a fixed side goes dark).
                  The chosen side is recorded in value_raw ("18,004t imp").
    min_month_mt  months with less weight than this are no_quote (default 100)

Windowing: the endpoint caps one by-item query at 5 years; plan() chunks the window into
calendar-aligned 5-year spans keyed by span start, so daily runs (short lookback) touch
only the current span and history spans stay cacheable.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://tradedata.go.kr/cts/hmpg/retrieveTrade.do"
_HEADERS = {
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://tradedata.go.kr/cts/index.do",
    "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/javascript, */*; q=0.01",
}
DATA_START = date(2000, 1, 1)     # portal serves monthly data from 2000-01
SPAN_YEARS = 5                    # the endpoint's own per-query window cap


class KrCustoms:
    """One HSK-10 code's monthly national unit value (USD/MT), export or import side."""

    name = "krcustoms"
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        hsk = str(cfg["hsk"])
        if len(hsk) != 10 or not hsk.isdigit():
            raise ParseError(f"{self.series_key}: hsk must be 10 digits, got {hsk!r}")
        if cfg["flow"] not in ("export", "import", "auto"):
            raise ParseError(f"{self.series_key}: flow must be export|import|auto")

        start = max(window.start, DATA_START)
        requests: list[Request] = []
        # Calendar-aligned 5-year spans (2000-2004, 2005-2009, ...): span identity never
        # shifts with the window, so history spans replay from cache / conditional GETs.
        span_first = start.year - (start.year - DATA_START.year) % SPAN_YEARS
        for year in range(span_first, window.end.year + 1, SPAN_YEARS):
            fr = max(date(year, 1, 1), DATA_START)
            to = min(date(year + SPAN_YEARS - 1, 12, 1), window.end.replace(day=1))
            if to < fr:
                continue
            body = (
                "tradeKind=ETS_MNK_1020000A&priodKind=MON"
                f"&priodFr={fr.year:04d}{fr.month:02d}&priodTo={to.year:04d}{to.month:02d}"
                "&statsBase=acptDd&ttwgTpcd=1000&selectPaging=1&showPagingLine=200"
                "&sortColumn=&sortOrder=&hsSgnGrpCol=HS10_SGN&hsSgnWhrCol=HS10_SGN"
                f"&hsSgn={hsk}&subHsSgn=N"
            ).encode("ascii")
            requests.append(Request(
                request_key=f"krc:{hsk}:{fr.year}",
                url=_URL, method="POST", body=body, headers=dict(_HEADERS),
                label=f"krc-{hsk}-{fr.year}", cacheable=True,
            ))
        return requests

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON "
                             f"({len(response.body)} bytes): {exc}") from None
        items = payload.get("items")
        if items is None:
            raise ParseError(f"{self.series_key}: JSON has no 'items' "
                             f"(keys: {sorted(payload)[:8]})")

        flow = cfg["flow"]
        min_mt = Decimal(str(cfg.get("min_month_mt", 100)))
        decimals = int(cfg.get("decimals", 2))
        quantum = Decimal(1).scaleb(-decimals)

        hsk = str(cfg["hsk"])
        observations: list[Obs] = []
        seen = set()
        for line, item in enumerate(items):
            title = str(item.get("priodTitle", "")).strip()
            if "총계" in title or "총계" in str(item.get("hsSgn", "")):
                continue                                   # the grand-total row
            row_hsk = str(item.get("hsSgn", "")).strip()
            if row_hsk != hsk:
                raise ParseError(f"{self.series_key}: row {line} carries hsSgn "
                                 f"{row_hsk!r}, expected {hsk!r} — query shape changed")
            try:
                year_s, month_s = title.split(".")
                obs_date = date(int(year_s), int(month_s), 1)
            except ValueError:
                raise ParseError(f"{self.series_key}: unparseable period "
                                 f"{title!r} at item {line}") from None
            point_key = f"{obs_date.year:04d}-{obs_date.month:02d}"
            if point_key in seen:
                raise ParseError("Korea Customs returned duplicate monthly totals")
            seen.add(point_key)
            locator = f"krc:{point_key}"

            sides = []
            for prefix, tag in (("exp", "exp"), ("imp", "imp")):
                if flow == "auto" or flow == {"exp": "export", "imp": "import"}[prefix]:
                    weight = self._num(item.get(f"{prefix}Ttwg"), f"item{line}.{prefix}Ttwg")
                    value_k = self._num(item.get(f"{prefix}UsdAmt"),
                                        f"item{line}.{prefix}UsdAmt")
                    sides.append((weight, value_k, tag))
            weight, value_k, tag = max(sides, key=lambda s: s[0])
            locator += (f"; HSK={hsk}; flow={'export' if tag == 'exp' else 'import'}; "
                        f"basis={'FOB' if tag == 'exp' else 'CIF'}; USD_thousand={value_k}; net_mt={weight}")
            raw = f"{weight}t {tag}" if flow == "auto" else f"{weight}t"

            if weight < min_mt or value_k == 0:
                observations.append(Obs(obs_date, None, raw, point_key=point_key,
                                        status="no_quote", locator=locator))
                continue
            unit_value = (value_k * 1000 / weight).quantize(quantum)
            observations.append(Obs(
                obs_date, unit_value, raw, point_key=point_key,
                unit="USD/MT", currency="USD", locator=locator))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    # ---------------------------------------------------------------- helpers
    def _num(self, raw: object, locator: str) -> Decimal:
        """Portal numbers are comma-grouped strings with padding; blank means zero."""
        text = str(raw or "").replace(",", "").strip()
        if not text:
            return Decimal(0)
        try:
            number = Decimal(text)
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {locator}: unparseable number "
                             f"{raw!r}") from None
        if not number.is_finite() or number < 0:
            raise ParseError("Korea Customs non-finite or negative trade value/weight")
        return number
