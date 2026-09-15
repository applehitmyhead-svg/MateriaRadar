"""台灣中油 CPC official price history — vipmbr.cpc.com.tw, one product page.

The state oil company publishes each product's full repricing history on a single ASPX
page embedded as an iframe under cpc.com.tw/cp.aspx. A plain GET returns the whole table
(no ViewState POST): the jet page (航空燃油 JET A-1, cp.aspx?n=94) carries one row per
official price change back to 1997-12, with two columns —

    調價日期 | 航空燃油牌價_國內線(元/公升) | 航空燃油牌價_國際線(U.S. Dollars Per Liter)

國內線 is the domestic-flight list price in TWD/L (Taiwan duty/levies in); 國際線 is the
tax-free international-flight price in USD/L (import-parity, comparable to the regional jet
markers). `column` selects which; the USD international column is USD-native so it converts
to USD/MT by a density factor only (0.798 kg/L, the same BP basis as the EIA Gulf jet
column: 1 MT ≈ 1252.87 L), no FX join.

Repricing is event-based (usually monthly on the 1st, but CPC moves when it moves), so each
row's 調價日期 is the obs_date and point_key stays '' — the catalog forward-fills it to the
standing list price. Rows missing the selected column (early years carry only one) are
skipped, not zero-filled.

Other CPC history pages (汽柴油/漁船油/燃料油 showhistoryprice_oil.aspx, 海運油/船用燃油
showhistoryprice_d2.aspx, LPG showhistoryprice_r1.aspx) carry several products per page as
named columns rather than the JET page's fixed domestic/international pair. `header` selects
one of those columns by its exact header-row text (mutually exclusive with `column`): the
header row is the one whose first cell is 調價日期, and the matching column's index is read
off it. A discontinued grade shows as a blank or "0" cell in some years — skipped, not
zero-filled, same as a missing `column` cell.

Config:
    page_url   the history iframe URL (default the JET A-1 page, lowercase to skip a 301)
    column     "international" (USD/L, default) | "domestic" (TWD/L)
    header     exact header-cell text selecting a column on a multi-product page instead

Verified live 2026-08-31: international column 344 points 1998-01→2026-08, latest
2026-08-01 = 0.9282 USD/L (≈ $1,163/MT), squarely within the catalog jet band.
"""

from __future__ import annotations

import html
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_DEFAULT_URL = "https://vipmbr.cpc.com.tw/mbwebs/showhistoryprice_j.aspx"
_HEADERS = {
    "Referer": "https://www.cpc.com.tw/cp.aspx?n=94",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
}
_COLUMN = {"domestic": 1, "international": 2}      # cell index after 調價日期
_ROW = re.compile(r"<tr.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[hd][^>]*>(.*?)</t[hd]>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")


def _first_cell(row: str) -> str:
    cells = _CELL.findall(row)
    return re.sub(r"\s+", "", _TAG.sub("", html.unescape(cells[0]))) if cells else ""


class CpcPrice:
    """One 台灣中油 product-history page column as an event-dated price series."""

    name = "cpc_price"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        if cfg.get("header") is not None:
            if cfg.get("column") is not None:
                raise ParseError(f"{self.series_key}: header and column are mutually exclusive")
        elif str(cfg.get("column", "international")) not in _COLUMN:
            raise ParseError(f"{self.series_key}: column must be one of {sorted(_COLUMN)}")
        url = str(cfg.get("page_url", _DEFAULT_URL))
        return [Request(request_key=f"cpc:{url}", url=url, headers=dict(_HEADERS),
                        label=self.series_key, cacheable=False)]

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        body = response.body.decode("utf-8", errors="replace")
        table = next((t for t in re.findall(r"<table.*?</table>", body, re.S | re.I)
                      if "調價日期" in t), None)
        if table is None:
            raise ParseError(f"{self.series_key}: no 調價日期 history table in "
                             f"{len(response.body)} bytes — page shape changed")

        header = cfg.get("header")
        if header is not None:
            rows = _ROW.findall(table)
            header_row = next((r for r in rows if _first_cell(r) == "調價日期"), None)
            if header_row is None:
                raise ParseError(f"{self.series_key}: no 調價日期 header row — page shape changed")
            header_cells = [re.sub(r"\s+", "", _TAG.sub("", html.unescape(c)))
                            for c in _CELL.findall(header_row)]
            try:
                col = header_cells.index(str(header))
            except ValueError:
                raise ParseError(
                    f"{self.series_key}: header {header!r} not found among {header_cells}") from None
        else:
            col = _COLUMN[str(cfg.get("column", "international"))]
        decimals = int(cfg.get("decimals", 4))
        quantum = Decimal(1).scaleb(-decimals)
        unit = str(cfg.get("unit", "USD/L"))
        currency = str(cfg.get("currency", "USD"))

        observations: list[Obs] = []
        for row in _ROW.findall(table):
            cells = [re.sub(r"\s+", "", _TAG.sub("", html.unescape(c)))
                     for c in _CELL.findall(row)]
            if len(cells) <= col:
                continue
            try:
                y, m, d = (int(x) for x in cells[0].split("/"))
                obs_date = date(y, m, d)
            except ValueError:
                continue                                   # the header row / a stray cell
            raw = cells[col]
            if not raw or (header is not None and raw == "0"):
                continue                                   # blank, or "0" marking a
                                                            # discontinued grade (header pages)
            try:
                value = Decimal(raw).quantize(quantum)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: unparseable price {raw!r} "
                                 f"on {obs_date}") from None
            observations.append(Obs(obs_date, value, raw, unit=unit, currency=currency,
                                    locator=f"cpc:{obs_date.isoformat()}"))

        if not observations:
            raise ParseError(f"{self.series_key}: history table parsed to zero rows "
                             f"— column {col} shape changed")
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
