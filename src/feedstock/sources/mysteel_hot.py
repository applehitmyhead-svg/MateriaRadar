"""Mysteel 我的钢铁网 mobile "hot" aggregation pages — text-quoted market averages.

Some commodities (liquid/normal paraffin 液蜡 first among them) have no structured free
quote anywhere, but Mysteel — 上海钢联, the PRA that owns 隆众 — publishes a daily
"全国主要城市液蜡价格汇总" whose commentary carries the assessed averages verbatim:

    全馏分液体石蜡1#市场均价上调至8480元/吨；全馏分液体石蜡2#市场均价上调至8297元/吨...

The DESKTOP site rejects plain HTTP clients, but the mobile hot pages
(m.mysteel.com/hot/{id}.html) serve those summaries inline to a mobile User-Agent — the
adapter pins an iPhone UA on its own requests for exactly that reason.

This is TEXT extraction and therefore the most fragile adapter in the project: a change
of phrasing breaks it. It compensates by being strict — a value pattern that stops
matching raises loudly rather than quietly reporting nothing, and conflicting duplicate
quotes for one date are an error, not a shrug. Each fetch yields only the summaries
currently on the page (~5-8 recent days); history accumulates from the day the series is
configured.

Config:
    hot_id         the numeric page id, e.g. 1602120 (今日液蜡价格)
    title_regex    must contain (?P<y>) (?P<m>) (?P<d>) groups locating one summary
    value_regex    one capture group: the price for THIS series within a summary block
    intermittent   true for auction-cycle / 检修 producers (frequency "I"): a producer
                   that goes quiet for days at a time issues no 快讯 those days, so a
                   MISSING title on an otherwise-live hot page is a no-quote day, not a
                   layout break. Off (default) keeps the strict behaviour that the daily
                   national summaries rely on to surface a real phrasing change.
"""

from __future__ import annotations

import html
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window
from .mysteel_tip import _prev_business_day

_TAG = re.compile(r"<[^>]+>")
_MOBILE_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
              "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 "
              "Safari/604.1")
_HOT_PAGE_MARKER = "我的钢铁网"


def _is_live_hot_page(text: str) -> bool:
    """A genuine wax hot page (so a missing title is a quiet producer, not a blocked
    fetch or a dead layout): the Mysteel brand plus the 液蜡/石蜡 breadcrumb, with enough
    body that it is not an anti-bot stub or error page."""
    return (len(text) > 3000 and _HOT_PAGE_MARKER in text
            and ("液蜡" in text or "石蜡" in text))


class MysteelHot:
    """One assessed average out of a Mysteel hot page's daily summary texts."""

    name = "mysteel_hot"
    parser_version = "4"      # v4: explicit, exact-product no-quote notices

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        hot_id = int(cfg["hot_id"])
        return [Request(
            request_key=f"mysteel:hot:{hot_id}",
            url=f"https://m.mysteel.com/hot/{hot_id}.html",
            headers={"User-Agent": _MOBILE_UA, "Accept-Language": "zh-CN,zh;q=0.9"},
            label=f"hot{hot_id}", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        raw = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        # Titles arrive minced by <em class='keyword'> highlighting; strip tags first.
        text = html.unescape(_TAG.sub("", raw))
        text = re.sub(r"[ \t\r\n]+", " ", text)

        title_re = re.compile(str(cfg.get(
            "title_regex",
            r"(?P<y>\d{4})年(?P<m>\d{1,2})月(?P<d>\d{1,2})日全国主要城市液蜡价格汇总")))
        value_re = re.compile(str(cfg["value_regex"]))
        no_quote_re = re.compile(str(cfg["no_quote_regex"])) if cfg.get("no_quote_regex") else None

        titles = list(title_re.finditer(text))
        if not titles:
            if cfg.get("intermittent") and _is_live_hot_page(text):
                # An auction-cycle / 检修 producer simply issued no 快讯 today: the page
                # is live, this series just has nothing to report. Not a layout break.
                return ParsedBatch(())
            raise ParseError(
                f"{self.series_key}: no summary titles match on the hot page — layout "
                f"or phrasing changed ({len(text)} chars scanned)")

        seen: dict[date, Decimal | None] = {}
        raw_values: dict[date, str] = {}
        for index, match in enumerate(titles):
            block_end = titles[index + 1].start() if index + 1 < len(titles) else \
                min(len(text), match.end() + 600)
            block = text[match.end():block_end]
            value_match = value_re.search(block)
            no_quote = no_quote_re.search(block) if no_quote_re else None
            if no_quote and (value_match is None or no_quote.start() < value_match.start()):
                value_match = None
            elif value_match:
                no_quote = None
            if value_match is None and no_quote is None:
                continue        # a title without commentary (bare link in a sidebar)
            try:
                groups = match.groupdict()
                if groups.get("y"):
                    year = int(groups["y"])
                else:
                    # Producer bulletins print "8月24日报道" with no year. Infer it from
                    # the fetch instant (knowledge time, NOT the wall clock): a month more
                    # than one ahead of the fetch month belongs to the previous year.
                    fetched = response.finished_utc.date()
                    year = fetched.year
                    if int(groups["m"]) > fetched.month + 1:
                        year -= 1
                obs_date = date(year, int(groups["m"]), int(groups["d"]))
            except ValueError:
                raise ParseError(f"{self.series_key}: bad summary date "
                                 f"{match.group(0)!r}") from None
            if cfg.get("prev_session"):
                # 外盘 早间提示(D) reports the D-1 session's close — date it a business day back.
                obs_date = _prev_business_day(obs_date)
            try:
                value = Decimal(value_match.group(1).replace(",", "")) if value_match else None
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: unparseable value "
                                 f"{value_match.group(1)!r} on {obs_date}") from None
            if obs_date in seen:
                if seen[obs_date] != value:
                    # The same day's summary quoted twice with different numbers is a
                    # parse landmine, never something to average away.
                    raise ParseError(f"{self.series_key}: conflicting values for "
                                     f"{obs_date}: {seen[obs_date]} vs {value}")
                continue
            seen[obs_date] = value
            raw_values[obs_date] = value_match.group(1) if value_match else no_quote.group(0)

        if not seen:
            raise ParseError(
                f"{self.series_key}: titles matched but value_regex "
                f"{value_re.pattern!r} hit nothing — phrasing changed")

        observations = tuple(
            Obs(day, seen[day], raw_values[day], status="ok" if seen[day] is not None else "no_quote",
                locator=f"hot:{day.isoformat()}")
            for day in sorted(seen))
        days = [o.obs_date for o in observations]
        return ParsedBatch(observations,
                           (Coverage(min(days), max(days), basis="payload"),))
