"""Mysteel nenghua 官方航煤出厂价 — the first two-hop source (listing → article).

Since the 2015-02 pricing reform the official China jet fuel ex-factory price is issued
as monthly Sinopec/PetroChina settlement notices. 隆众资讯 transcribes the notice text
verbatim and Mysteel's nenghua channel republishes it free — the article IS the official
number, not a PRA assessment (cross-checked: 2026-07 中石化 9738→8030 identical in 界面新闻).

Two hops, still pure: plan() requests the LISTING pages (stable URLs); the engine then
calls follow() on each listing response, which derives the article requests from the
anchors — title pattern `YYYY年M月中石(化|油)航空煤油出厂价…` (plus mid-month `更新：`
variants), filtered to the configured company and the window's months, emitted oldest
first so a mid-month revision folds AFTER the original (a bitemporal revision, not a
conflict). parse() dispatches on request_key: listings parse to an empty batch, articles
to one monthly observation.

Value extraction (whitespace fully collapsed first — older articles space out 元 / 吨):
  sinopec     the 供中航油有限公司的3# clause, up to the next ；/。 — the effective price
              is the value after the LAST 调整为, else the 稳定在 value. Mid-month
              update articles chain phrasings («稳定在9802元/吨调整为11495元/吨»,
              2026-05 in the wild); taking the first branch silently keeps the OLD
              price, which is exactly the bug an independent verify pass caught.
  petrochina  供中航油…交销售分公司的含税出厂价格Y元/吨
A `<meta name="description">` fallback covers articles served with an empty body (a real
server quirk, seen 2026-08). An article that mentions 航空煤油出厂价 but yields no number
even from the meta parses to an empty batch — the price is unrecoverable from that copy,
and the twin company's article still carries the month. A page with no 航空煤油 at all
raises: that is a layout change, not a quirk.

Config:
    company   "sinopec" | "petrochina"

Listing depth: page 1 covers ~8 months; pages 2-6 reach back to 2023-09 (older pages
recycle current content — never planned). docs/jetfuel-cn-official.md maps the routes.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_LIST_URL = "https://nenghua.mysteel.com/list/article/pa7339a05030204,0509aaaaa{page}.html"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"}

_ANCHOR = re.compile(
    r'href="(https?://nenghua\.mysteel\.com/a/\d{8}/([0-9A-Fa-f]{16})\.html)"[^>]*>\s*([^<]+)')
_TITLE = re.compile(r"(?:更新[：:])?\s*(\d{4})年(\d{1,2})月中石(化|油)航空煤油出厂价")
_META_DESC = re.compile(r'<meta\s+name="description"\s+content="([^"]*)"', re.I)
_TAG = re.compile(r"<[^>]+>")

_COMPANY = {"sinopec": "化", "petrochina": "油"}
_SINOPEC_CLAUSE = re.compile(r"供中航油有限公司的3#航空煤油出厂价格([^；。;]*)")
_ADJUSTED_TO = re.compile(r"调整为([\d,]+)元")
_STEADY_AT = re.compile(r"稳定在([\d,]+)元")
_PETRO_VALUE = re.compile(r"供中航油.{0,50}?交销售分公司的含税出厂价格([\d,]+)元/吨")

ARCHIVE_PAGES = 6          # page 6 ends at 2023-09; deeper pages recycle current content
PAGE_SPAN_DAYS = 240       # one listing page covers roughly eight months


class MysteelNenghua:
    """One company's official monthly jet fuel ex-factory price, via listing → article."""

    name = "mysteel_nenghua"
    parser_version = "2"      # v2: LAST 调整为 wins over 稳定在 (hybrid update phrasing)

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        if cfg["company"] not in _COMPANY:
            raise ParseError(f"{self.series_key}: company must be sinopec|petrochina")
        deep = window.start < window.end - timedelta(days=PAGE_SPAN_DAYS)
        pages = range(1, ARCHIVE_PAGES + 1) if deep else (1,)
        return [Request(
            request_key=f"nh:list:{page}",
            url=_LIST_URL.format(page=page),
            headers=dict(_HEADERS), label=f"nh-list-{page}", cacheable=True,
        ) for page in pages]

    # ----------------------------------------------------------------- follow
    def follow(self, response: Response, window: Window,
               cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("nh:list:"):
            return []
        want = _COMPANY[cfg["company"]]
        month_lo = window.start.replace(day=1)
        text = response.body.decode("utf-8", errors="replace")

        follow_ups: list[Request] = []
        for url, hex_id, raw_title in _ANCHOR.findall(text):
            title = re.sub(r"\s+", "", html.unescape(raw_title))
            match = _TITLE.search(title)
            if match is None or match.group(3) != want:
                continue
            month = date(int(match.group(1)), int(match.group(2)), 1)
            if not (month_lo <= month <= window.end):
                continue
            follow_ups.append(Request(
                request_key=f"nh:art:{month.isoformat()[:7]}:{hex_id.upper()}",
                url=url, headers=dict(_HEADERS),
                label=f"nh-{month.isoformat()[:7]}", cacheable=True,
            ))
        # The listing runs newest-first; folding oldest-first makes a mid-month
        # 更新 article land AFTER the original — a revision, not a conflict.
        follow_ups.reverse()
        return follow_ups

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        key = response.request.request_key
        if key.startswith("nh:list:"):
            # Listings only exist to be followed — but a listing with no article anchors
            # at all is not "nothing new this month": since 2026-09-02 the desktop host
            # answers a 4.9 KB 「安全验证」 JS-challenge stub (HTTP 200) to non-browser
            # fetches, and swallowing that reported the series as ok with zero points.
            raw = response.body.decode("utf-8", errors="replace")
            if not _ANCHOR.search(raw):
                gate = "bot-gated 安全验证 stub" if "安全验证" in raw else "layout changed"
                raise ParseError(f"{self.series_key}: {key}: listing has no article links "
                                 f"— {gate} ({len(raw)} bytes)")
            return ParsedBatch(())

        raw = response.body.decode("utf-8", errors="replace")
        text = re.sub(r"\s+", "", html.unescape(_TAG.sub(" ", raw)))
        if meta := _META_DESC.search(raw):
            text += re.sub(r"\s+", "", html.unescape(meta.group(1)))
        if "航空煤油" not in text:
            raise ParseError(f"{self.series_key}: {key}: page has no 航空煤油 at all "
                             f"— layout changed ({len(raw)} bytes)")

        raw_value = self._extract(cfg["company"], text)
        if raw_value is None:
            # The known empty-body serving: the price is unrecoverable from this copy.
            return ParsedBatch(())
        try:
            value = Decimal(raw_value.replace(",", ""))
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {key}: unparseable value "
                             f"{raw_value!r}") from None

        obs_date = date.fromisoformat(key.split(":")[2] + "-01")
        obs = Obs(obs_date, value, raw_value,
                  point_key=key.split(":")[2],
                  unit=str(cfg.get("unit", "CNY/MT")),
                  currency=str(cfg.get("currency", "CNY")),
                  locator=key)
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _extract(company: str, text: str) -> str | None:
        """The effective price from collapsed article text, or None if unrecoverable.

        Sinopec: within the 供中航油 3# clause (up to the next ；/。), mid-month update
        articles CHAIN phrasings — «稳定在9802元/吨调整为11495元/吨» means the price
        MOVED to 11495. The last 调整为 therefore wins; 稳定在 counts only alone."""
        if company == "petrochina":
            match = _PETRO_VALUE.search(text)
            return match.group(1) if match else None
        clause = _SINOPEC_CLAUSE.search(text)
        if clause is None:
            return None
        segment = clause.group(1)
        if adjusted := _ADJUSTED_TO.findall(segment):
            return adjusted[-1]
        steady = _STEADY_AT.search(segment)
        return steady.group(1) if steady else None
