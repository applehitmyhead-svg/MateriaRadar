"""百川盈孚 (baiinfo.com) product page — the dated one-line daily comment as a price point.

baiinfo's product pages (e.g. /youzhihuagong/yingzhisuan 硬脂酸) are free and anonymous, and
each opens with a dated market comment — "百川盈孚提示： 9月2日，国内硬脂酸市场挺价运行，国产
一级硬脂酸市场参考均价在10100元/吨左右，较上一工作日持平。" — refreshed every business day.
The price tables and charts behind it are login-walled, so this adapter reads just that
sentence: the date from its head, the number (or the midpoint of a low-high range) from the
configured pattern. One observation per fetch, accumulated forward — the same forward-only
shape as the ICC weekly page. Covers the oleochemicals no free daily board carries
(硬脂酸, 脂肪醇, 皂粒, 脂肪胺, 月桂酸, 单甘酯, 油酸).

Verified 2026-09-02/03: 硬脂酸 10,100; 脂肪醇 C12-14 22,000-22,500; 皂粒 8,550; 脂肪胺
17,000-17,500; 月桂酸 17,900; 单甘酯 40型 10,000; 棕榈仁油酸 11,900-12,100 (CNY/MT).

Config:
    path         page path under https://www.baiinfo.com/, e.g. "youzhihuagong/yingzhisuan"
    value_regex  optional; 1 or 2 capture groups (low[, high]) applied to the lead sentence.
                 Default: the first "N元/吨" or "N-M元/吨" after the date.
"""

from __future__ import annotations

import html
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_SHANGHAI = ZoneInfo("Asia/Shanghai")
_LEAD = re.compile(r"百川盈孚提示[：:]\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日[，,]?\s*([^。]*)")
_DEFAULT_VALUE = re.compile(r"([\d,]{4,7})\s*(?:[-–~至]\s*([\d,]{4,7}))?\s*元\s*/?\s*吨")


class BaiinfoLead:
    """The dated daily comment on one baiinfo product page."""

    name = "baiinfo_lead"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        path = str(cfg["path"]).strip("/")
        return [Request(
            request_key=f"baiinfo:{path}", url=f"https://www.baiinfo.com/{path}",
            headers={"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            label=f"baiinfo-{path.rsplit('/', 1)[-1]}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        raw = response.body.decode("utf-8", errors="replace")
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>",
                                                        " ", raw, flags=re.S)))
        lead = _LEAD.search(text)
        if lead is None:
            raise ParseError(f"{self.series_key}: no dated 百川盈孚提示 lead on the page "
                             f"({len(raw)} bytes) — layout changed")
        fetched = response.finished_utc.astimezone(_SHANGHAI).date()
        year = int(lead.group(1)) if lead.group(1) else fetched.year
        try:
            obs_date = date(year, int(lead.group(2)), int(lead.group(3)))
        except ValueError:
            raise ParseError(f"{self.series_key}: bad lead date {lead.group(0)[:30]!r}") from None
        if not lead.group(1) and obs_date > fetched:       # a December lead read in January
            obs_date = date(year - 1, obs_date.month, obs_date.day)

        sentence = lead.group(4)
        pattern = re.compile(str(cfg["value_regex"])) if cfg.get("value_regex") else _DEFAULT_VALUE
        match = pattern.search(sentence)
        if match is None:
            raise ParseError(f"{self.series_key}: no price in lead {sentence[:80]!r}")
        try:
            low = Decimal(match.group(1).replace(",", ""))
            high = Decimal(match.group(2).replace(",", "")) if match.lastindex and match.lastindex >= 2 \
                and match.group(2) else None
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: unparseable price {match.group(0)!r}") from None
        value = (low + high) / 2 if high is not None else low
        raw_text = match.group(0).strip()
        if window.start <= obs_date <= window.end:
            obs = Obs(obs_date, value, raw_text, unit=str(cfg.get("unit", "CNY/MT")),
                      currency=str(cfg.get("currency", "CNY")), locator="lead:百川盈孚提示")
            return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))
        return ParsedBatch(())
