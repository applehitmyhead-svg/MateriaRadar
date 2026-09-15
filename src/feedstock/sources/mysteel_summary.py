"""Mysteel 我的钢铁网 hot-page 今日价格 table — one product's current market price from a
multi-product daily table.

Unlike the dated producer bulletins the `mysteel_hot` adapter reads, an energy "价格趋势"
page (e.g. 航空煤油, hot_id 1607716) carries a `today-tab` table whose rows are `<li>` items,
each dated in its own t5 cell (month-day only):

    <li code="ID01024216"><span class="t1">航空煤油</span><span class="t2">-</span>
      <div class="t3"><span class="zs-raise">7561</span></div>
      <div class="t4"><span class="zs-raise">0</span></div>
      <span class="t5">08-26</span> ...

One observation per fetch: the configured `product`'s price, dated by ITS OWN row. The
year is the fetch date's (Asia/Shanghai), rolled back one year when the month-day lies
after the fetch date (a 12-31 row fetched on 01-02). Strict — a missing row, price or
date raises rather than reporting nothing.

v1 dated the snapshot from a `汇总表（YYYYMMDD）` fragment, which turned out to be a news
headline in the page's article list, not a table header: the day the headlines switched to
`价格汇总（…）` (2026-09-01) every fetch failed, and the date had only ever been right by
coincidence. v2 reads the row's t5 cell, the one date that belongs to the price.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
              "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")
_SHANGHAI = ZoneInfo("Asia/Shanghai")


def _product_row(raw: str, product: str) -> str | None:
    """The `<li>…</li>` whose t1 cell is exactly `product` (the live page pretty-prints, so
    whitespace between tags is free); None when no such row exists."""
    pattern = (r"<li\b(?:(?!</li>).)*?class=\"t1\">\s*" + re.escape(product)
               + r"\s*</span>(?:(?!</li>).)*?</li>")
    match = re.search(pattern, raw, re.S)
    return match.group(0) if match else None


class MysteelSummary:
    """One product's current price out of a Mysteel hot-page 今日价格 table."""

    name = "mysteel_summary"
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        hot_id = int(cfg["hot_id"])
        return [Request(
            request_key=f"mysteel:summary:{hot_id}",
            url=f"https://m.mysteel.com/hot/{hot_id}.html",
            headers={"User-Agent": _MOBILE_UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            label=f"sum{hot_id}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        raw = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        product = str(cfg["product"])

        row = _product_row(raw, product)
        if row is None:
            raise ParseError(f"{self.series_key}: product {product!r} not in the 今日价格 table")

        price_match = re.search(r'class="t3">\s*<span[^>]*>\s*([\d.]+)', row, re.S)
        if price_match is None:
            raise ParseError(f"{self.series_key}: no price in the {product!r} row")
        try:
            value = Decimal(price_match.group(1))
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: unparseable price "
                             f"{price_match.group(1)!r}") from None

        date_match = re.search(r'class="t5">\s*(\d{2})-(\d{2})\s*<', row)
        if date_match is None:
            raise ParseError(f"{self.series_key}: no MM-DD date in the {product!r} row")
        fetched = response.finished_utc.astimezone(_SHANGHAI).date()
        month, day = int(date_match.group(1)), int(date_match.group(2))
        try:
            obs_date = date(fetched.year, month, day)
            if obs_date > fetched:                      # a December row read in January
                obs_date = date(fetched.year - 1, month, day)
        except ValueError:
            raise ParseError(f"{self.series_key}: bad row date "
                             f"{date_match.group(0)!r}") from None

        obs = Obs(obs_date, value, price_match.group(1),
                  locator=f"summary:{product}:{obs_date.isoformat()}")
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))
