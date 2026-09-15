"""商务部 MOFCOM 国际商品报价 — price.mofcom.gov.cn, one seqno's daily FOB series.

The Ministry of Commerce publishes a FREE daily international commodity price board — a whole
Singapore/Japan FOB energy suite in USD: 航空煤油（新）新加坡市场FOB价 美元/桶 (seqno 191),
汽油95无铅 (190), 石脑油（新）(194), 高硫燃料油 180/380 新加坡FOB 美元/吨 (195/196),
柴油/航煤（日）日本C&F (189/192)… An anonymous JSON POST — no login, cookie or referer —
business-daily with a ~2-3 business-day reporting lag, back ~7 years. A government-agency PRA
feed (its OWN assessment, ~$0.6/bbl off the paid 隆众 export but at the same level), and free —
the scrapable anchor for a Singapore FOB the paid PRAs otherwise gate. Verified live 2026-09-02:
seqno 191 = 航空煤油 新加坡FOB 147.35 美元/桶 on 2026-08-28 (隆众 same day 146.75).

POST /datamofcom/front/price/pricequotation/priceQueryList (form-encoded):
    seqno=<id>&startTime=<YYYY-MM-DD>&endTime=<YYYY-MM-DD>&pageNumber=1&pageSize=<n>
returns {"total":N,"maxPageNum":..,"rows":[{"yyyy","mm","dd","price","unit","prod_name",
"prod_spec","region"},...]} newest-first. Blank start/end = newest page. The row's own `unit`
sets the stored unit (美元/桶→USD/bbl, 美元/吨→USD/MT); the catalog PROXY factor makes USD/MT.

Config:
    seqno   the board id, e.g. "191" (航空煤油（新）新加坡市场FOB价)
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://price.mofcom.gov.cn/datamofcom/front/price/pricequotation/priceQueryList"
_HEADERS = {
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/javascript, */*; q=0.01",
}
_UNIT = {"美元/桶": "USD/bbl", "美元/吨": "USD/MT", "美分/加仑": "UScent/gal",
         "美分/千克": "UScent/kg"}       # SGX rubber boards (175/176): ×10 → USD/MT


class MofcomIntlPrice:
    """One MOFCOM 国际商品报价 board (seqno) as a business-daily USD price series."""

    name = "mofcom_intl_price"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        seqno = str(cfg["seqno"]).strip()
        if not seqno.isdigit():
            raise ParseError(f"{self.series_key}: seqno must be numeric, got {seqno!r}")
        # The startTime/endTime params silently return zero rows (verified 2026-09-02); blank
        # start/end give newest-first, so size pageSize to the window and filter in parse().
        page_size = min(9000, (window.end - window.start).days + 15)
        body = (f"seqno={seqno}&startTime=&endTime=&pageNumber=1"
                f"&pageSize={page_size}").encode("ascii")
        return [Request(request_key=f"mofcom:{seqno}", url=_URL, method="POST", body=body,
                        headers=dict(_HEADERS), label=f"mofcom-{seqno}", cacheable=False)]

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON "
                             f"({len(response.body)} bytes): {exc}") from None
        rows = payload.get("rows")
        if rows is None:
            raise ParseError(f"{self.series_key}: JSON has no 'rows' (keys {sorted(payload)[:8]})")
        # A finite result that returned no rows for a real window is a genuine gap, not an error.
        seqno = str(cfg["seqno"]).strip()
        decimals = int(cfg.get("decimals", 2))
        quantum = Decimal(1).scaleb(-decimals)

        observations: list[Obs] = []
        for i, row in enumerate(rows):
            try:
                obs_date = date(int(row["yyyy"]), int(row["mm"]), int(row["dd"]))
            except (KeyError, ValueError, TypeError):
                raise ParseError(f"{self.series_key}: unparseable date in row {i}: "
                                 f"{ {k: row.get(k) for k in ('yyyy', 'mm', 'dd')} }") from None
            if not (window.start <= obs_date <= window.end):
                continue                          # newest-first page can overshoot the window
            price = row.get("price")
            if price in (None, "", "-"):
                continue
            unit = str(row.get("unit", "")).strip()
            unit = _UNIT.get(unit, unit)
            try:
                value = Decimal(str(price)).quantize(quantum)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: unparseable price {price!r} "
                                 f"on {obs_date}") from None
            observations.append(Obs(obs_date, value, str(price), unit=unit, currency="USD",
                                    locator=f"mofcom:{seqno}:{obs_date.isoformat()}"))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
