"""前瞻数据库 (d.qianzhan.com) — a monthly series embedded verbatim in page JS.

qianzhan's chart pages carry the FULL series as `var datas = [['2016.03.01',2588.00],...]`
in inline JS; rows inside the paywall window are zeroed (0.00) rather than omitted, so
the free part is machine-readable with one anonymous GET. Used for the NDRC-labelled
国内航空煤油出厂价(含税) archive: real values 2005-03 → 2017-11 (the free window rolls
forward ~a month per month), 0.00 afterwards. Verified 2026-08-28 against an independent
source: 2016-03 = 2,588 元/吨 quoted verbatim by 报告大厅.

Zero rows are DROPPED, not stored as no_quote: a 0.00 here means "paywalled", not
"no price existed" — recording it would assert knowledge we don't have.

Config:
    page_id   the hex id in /xdata/details/{page_id}.html
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ROW = re.compile(r"\['(\d{4})\.(\d{2})\.(\d{2})',\s*([\d.]+)\]")
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


class QianzhanXdata:
    """One qianzhan chart page's embedded monthly series (free window only)."""

    name = "qianzhan_xdata"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        page_id = str(cfg["page_id"])
        return [Request(
            request_key=f"qianzhan:{page_id}",
            url=f"https://d.qianzhan.com/xdata/details/{page_id}.html",
            headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            label=f"qz-{page_id}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        text = response.body.decode("utf-8", errors="replace")
        rows = _ROW.findall(text)
        if not rows:
            raise ParseError(f"{self.series_key}: no embedded datas rows "
                             f"({len(response.body)} bytes) — page layout changed")
        observations: list[Obs] = []
        for index, (year, month, day, raw) in enumerate(rows):
            try:
                value = Decimal(raw)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: datas[{index}]: "
                                 f"unparseable value {raw!r}") from None
            if value == 0:
                continue                    # paywalled row, not an observed zero price
            obs_date = date(int(year), int(month), int(day))
            observations.append(Obs(
                obs_date, value, raw, point_key=f"{obs_date.year:04d}-{obs_date.month:02d}",
                unit=str(cfg.get("unit", "CNY/MT")), currency=str(cfg.get("currency", "CNY")),
                locator=f"datas[{index}]"))
        if not observations:
            raise ParseError(f"{self.series_key}: every row zeroed — free window closed")
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
