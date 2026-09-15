"""Mysteel hot-page single-quote snapshot — one value_regex match, dated by the fetch day.

For a commodity with no board and no dated bulletin — ethylene is the case: China's ethylene
is pipeline-captive with no liquid domestic spot, so 生意社 carries no board and the only free
number is a merchant "主流报价" range buried in a Mysteel commentary page. This adapter pulls
that one figure: strip tags, apply `value_regex` (one capture group, or two for a low-high
range whose MIDPOINT is taken), and stamp it with the knowledge day (`response.finished_utc`,
never the wall clock). History accumulates one point per daily fetch.

Fragile by nature (a phrasing change breaks it) and therefore strict — no match raises rather
than reporting nothing, so a break shows up as a failed series, never a silently wrong price.
The `value_regex` is written to catch the ACTUAL quote ("乙烯主流报价8200-8400元/吨") and not a
forecast ("...报价或涨至7600-8000") by anchoring a digit straight after 报价.

Config:
    hot_id       numeric page id, e.g. 1601294 (乙烯现货报价)
    value_regex  1 group = the price; 2 groups = low-high range, midpoint taken
"""

from __future__ import annotations

import html
import re
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_TAG = re.compile(r"<[^>]+>")
_MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
              "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1")


class MysteelQuote:
    """One assessed/merchant quote from a Mysteel hot page, dated by the fetch day."""

    name = "mysteel_quote"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        hot_id = int(cfg["hot_id"])
        return [Request(
            request_key=f"mysteel:quote:{hot_id}",
            url=f"https://m.mysteel.com/hot/{hot_id}.html",
            headers={"User-Agent": _MOBILE_UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            label=f"q{hot_id}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        raw = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        text = re.sub(r"[ \t\r\n]+", " ", html.unescape(_TAG.sub("", raw)))
        value_re = re.compile(str(cfg["value_regex"]))

        match = value_re.search(text)
        if match is None:
            raise ParseError(f"{self.series_key}: value_regex {value_re.pattern!r} "
                             f"matched nothing — page phrasing changed ({len(text)} chars)")
        try:
            nums = [Decimal(g.replace(",", "")) for g in match.groups() if g]
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: unparseable number in "
                             f"{match.group(0)!r}") from None
        if not nums:
            raise ParseError(f"{self.series_key}: value_regex has no capture group")
        value = sum(nums) / len(nums)                       # midpoint of a low-high range

        obs_date = response.finished_utc.date()             # knowledge day
        raw_text = "-".join(str(n) for n in nums) if len(nums) > 1 else str(nums[0])
        obs = Obs(obs_date, value, raw_text, locator=f"quote:{obs_date.isoformat()}")
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))
