"""Mysteel nenghua daily 早间提示 — config-driven two-hop (listing → article) harvest.

Sibling of [mysteel_nenghua] (which is jet-fuel-specific and monthly). The 能化 channel
republishes each product's daily 早间提示 free, and a benzene tip carries the 外盘 assessment
verbatim — "外盘纯苯：FOB韩国跌36至991美元/吨，CFR中国…" — so one config yields a DAILY
FOB-Korea benzene series reaching back through the listing archive, which the rolling
[mysteel_hot] page (only ~5 recent days) cannot. This one adapter serves both the history
(deep listing pages on a wide window) and the forward daily (page 1 on a short window).

Two hops, still pure: plan() requests the LISTING pages (stable URLs); follow() derives the
article requests from anchors whose collapsed title matches `title_regex` (which must carry
a date), filtered to the window; parse() dispatches on request_key — listings to an empty
batch, articles to one daily observation (point_key='').

Config:
    list_url       listing template with {page}, e.g.
                   https://nenghua.mysteel.com/list/article/pa10153a040301aaaaa{page}.html
    title_regex    anchor-title pattern with (?P<ymd>\\d{8}) or (?P<y>)(?P<m>)(?P<d>) groups
    value_regex    one capture group: the price within the article
    archive_pages  listing pages to sweep on a deep window (default 20)
    page_span_days one page's rough calendar coverage; a window wider than this goes deep
                   (default 30)
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"}
_ANCHOR = re.compile(
    r'href="(https?://nenghua\.mysteel\.com/a/\d{8}/([0-9A-Fa-f]{16})\.html)"[^>]*>\s*([^<]+)')
_TAG = re.compile(r"<[^>]+>")


def _prev_business_day(d: date) -> date:
    """The trading day before d (skipping weekends). A 早间提示 published on trading day D
    reports the PREVIOUS session's 外盘 close, so its value belongs to the prior business day
    — dating it D would run one trading day late (holidays aside, which self-correct on the
    user's authoritative re-export)."""
    d -= timedelta(days=1)
    while d.weekday() >= 5:                # Sat=5, Sun=6
        d -= timedelta(days=1)
    return d


class MysteelTip:
    """One number quoted in a product's daily 早间提示, via listing → article."""

    name = "mysteel_tip"
    parser_version = "2"      # v2: prev_session dates the 外盘 tip to the prior business day

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        list_url = str(cfg["list_url"])
        if "{page}" not in list_url:
            raise ParseError(f"{self.series_key}: list_url must contain {{page}}")
        span = int(cfg.get("page_span_days", 30))
        archive = int(cfg.get("archive_pages", 20))
        deep = window.start < window.end - timedelta(days=span)
        pages = range(1, archive + 1) if deep else (1,)
        return [Request(
            request_key=f"tip:list:{page}",
            url=list_url.format(page=page),
            headers=dict(_HEADERS), label=f"tip-list-{page}", cacheable=True,
        ) for page in pages]

    # ----------------------------------------------------------------- follow
    def follow(self, response: Response, window: Window,
               cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("tip:list:"):
            return []
        title_re = re.compile(str(cfg["title_regex"]))
        text = response.body.decode("utf-8", errors="replace")

        seen: set[str] = set()
        follow_ups: list[Request] = []
        for url, hex_id, raw_title in _ANCHOR.findall(text):
            title = re.sub(r"\s+", "", html.unescape(raw_title))
            match = title_re.search(title)
            if match is None:
                continue
            day = self._title_date(match)
            if day is None:
                continue
            if cfg.get("prev_session"):        # 外盘 早间提示: value is the prior session
                day = _prev_business_day(day)
            if not (window.start <= day <= window.end):
                continue
            if day.isoformat() in seen:
                continue                          # one tip per day; ignore re-lists
            seen.add(day.isoformat())
            follow_ups.append(Request(
                request_key=f"tip:art:{day.isoformat()}:{hex_id.upper()}",
                url=url, headers=dict(_HEADERS),
                label=f"tip-{day.isoformat()}", cacheable=True,
            ))
        return follow_ups

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        key = response.request.request_key
        if key.startswith("tip:list:"):
            return ParsedBatch(())            # listings only exist to be followed

        raw = response.body.decode("utf-8", errors="replace")
        text = re.sub(r"\s+", "", html.unescape(_TAG.sub(" ", raw)))
        value_re = re.compile(str(cfg["value_regex"]))
        match = value_re.search(text)
        if match is None:
            # A genuine tip whose 外盘 phrasing drifted: skip that one day rather than
            # aborting a multi-hundred-article backfill. A page with no 早间提示 marker at
            # all is a real break and must be loud.
            if "早间提示" not in text and "外盘" not in text:
                raise ParseError(f"{self.series_key}: {key}: not a tip article "
                                 f"({len(raw)} bytes) — listing/layout changed")
            return ParsedBatch((), warnings=(f"{key}: value_regex hit nothing",))
        try:
            value = Decimal(match.group(1).replace(",", ""))
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {key}: unparseable value "
                             f"{match.group(1)!r}") from None

        obs_date = date.fromisoformat(key.split(":")[2])
        obs = Obs(obs_date, value, match.group(1),
                  unit=str(cfg.get("unit", "USD/MT")),
                  currency=str(cfg.get("currency", "USD")), locator=key)
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _title_date(match: re.Match[str]) -> date | None:
        groups = match.groupdict()
        try:
            if groups.get("ymd"):
                ymd = groups["ymd"]
                return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
            return date(int(groups["y"]), int(groups["m"]), int(groups["d"]))
        except (ValueError, KeyError, TypeError):
            return None
