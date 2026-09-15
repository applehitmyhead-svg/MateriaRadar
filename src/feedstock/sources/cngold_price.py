"""金投价格网 (jiage.cngold.org) daily commodity reference — a second two-hop source.

金投网's 价格频道 publishes ONE clean national reference per commodity per business day:
a single table row 产品名称 / 牌号规格 / 产品价格 / 价格单位. For 氯化石蜡 it reads
「氯化石蜡 | 类别:氯化石蜡-52;产品等级:优级品 | 5425.00 | （元/吨）」. This is the free
deep source that bridges the 生意社 月末基准价 (delisted from the free month board after
2024-08) forward — cngold covers 2023-10→today, so 生意社 basis (2019-2024) + cngold
makes a continuous national 52# reference. Unlike the trader-quote boards it is a single
tidy reference value, not a multi-vendor spread.

Two hops, still pure: plan() requests the section listing pages (newest first; page 1 is
the section root, page N≥2 is list_{id}_{N}.html). The engine calls follow() on each
listing, which parses the dated /c/ post links and — to stay bounded — emits ONE post
request per calendar month (the latest date of that month present on the page); the same
month reached from another page collapses on its request_key. parse() dispatches on
request_key: listings parse to an empty batch, posts to one daily observation whose date
comes from the /c/ URL and whose price is the 产品价格 cell of the grade-matching row.

Config:
    section      URL path segment, e.g. "lvhuashila" (氯化石蜡)
    list_id      numeric id in the paged list URL, e.g. "4423"
    grade_match  substring selecting the right table row, e.g. "氯化石蜡-52"
    product_match optional exact product cell; enables strict same-row product, grade,
                  price and CNY/MT unit checks instead of the legacy page-wide search
    grade_aliases exact reviewed grade-cell alternatives; requires product_match and
                  never broadens a grade by commodity name alone
    max_pages    cap on listing pages crawled (default 14 ≈ cngold's full ~3yr)
    title_match  substring the post's anchor text must contain (the product name, e.g. 丙烯腈):
                 the listing sidebar carries other commodities' posts for the same days
    daily        true → follow EVERY dated post in the window instead of one per month:
                 the daily-history mode used to backfill the 生意社 spines (2026-09-03,
                 20 petrochem sections), ~250 posts per product-year on a deep window and
                 the handful on page 1 on a routine short one.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from html import unescape

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ROOT = "https://jiage.cngold.org/{section}/"
_PAGED = "https://jiage.cngold.org/{section}/list_{list_id}_{page}.html"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"}

_POST_LINK = re.compile(
    r'href="(https://jiage\.cngold\.org/c/(\d{4}-\d{2}-\d{2})/c\d+\.html)"[^>]*>([^<]{0,120})')
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S)
_TAG = re.compile(r"<[^>]+>")
_PRICE = re.compile(r"^\d{2,7}(?:\.\d+)?$")
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
_ROW_CELL = re.compile(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", re.S | re.I)

PAGE_SPAN_DAYS = 90        # one listing page's main list covers roughly three months


class CngoldPrice:
    """One commodity's daily national reference price, via listing → post."""

    name = "cngold_price"
    parser_version = "3"          # 3: reviewed grade aliases require an exact same-row product

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        section, list_id = cfg["section"], str(cfg["list_id"])
        max_pages = int(cfg.get("max_pages", 14))
        # Deep when the window reaches further back than the section root covers — measured
        # from today, not from window.end, so a month-sized chunk far in the past (the
        # chunked retry pattern for cngold's flaky connections) still walks the listing
        # pages instead of only the root, which never lists those months.
        horizon = date.today() - timedelta(days=PAGE_SPAN_DAYS)
        deep = window.start < horizon or window.start < window.end - timedelta(days=PAGE_SPAN_DAYS)
        pages = range(1, max_pages + 1) if deep else (1,)
        requests: list[Request] = []
        for page in pages:
            url = (_ROOT.format(section=section) if page == 1
                   else _PAGED.format(section=section, list_id=list_id, page=page))
            requests.append(Request(
                request_key=f"cng:list:{section}:{page}", url=url,
                headers=dict(_HEADERS), label=f"cng-{section}-{page}", cacheable=True))
        return requests

    # ----------------------------------------------------------------- follow
    def follow(self, response: Response, window: Window,
               cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("cng:list:"):
            return []
        text = response.body.decode("utf-8", errors="replace")
        # The sidebar lists OTHER commodities' posts for the same days (铁矿石 on a 丙烯腈
        # page …); title_match keeps only anchors whose text names this product, so a
        # foreign post cannot claim the day's request_key.
        title_match = str(cfg.get("title_match", ""))
        links = [(url, day) for url, day, anchor in _POST_LINK.findall(text)
                 if not title_match or title_match in anchor]
        wanted: dict[str, str] = {}                     # day -> post url
        if cfg.get("daily"):
            # every dated post in the window; a day listed twice (main list + sidebar)
            # collapses on its request_key
            for url, day in links:
                if window.start.isoformat() <= day <= window.end.isoformat():
                    wanted.setdefault(day, url)
        else:
            # latest post URL per calendar month within the window (bounded fan-out)
            by_month: dict[str, tuple[str, str]] = {}
            for url, day in links:
                if not (window.start.isoformat() <= day <= window.end.isoformat()):
                    continue
                month = day[:7]
                if month not in by_month or day > by_month[month][0]:
                    by_month[month] = (day, url)
            wanted = {day: url for day, url in by_month.values()}
        return [Request(
            request_key=f"cng:post:{day}", url=url,
            headers=dict(_HEADERS), label=f"cng-{day}", cacheable=True)
            for day, url in sorted(wanted.items())]

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        key = response.request.request_key
        if key.startswith("cng:list:"):
            return ParsedBatch(())        # listings only exist to be followed

        raw = response.body.decode("utf-8", errors="replace")
        grade = str(cfg["grade_match"])
        if not any(marker in raw for marker in ("产品价格", "价格单位", "氯化石蜡", grade)):
            raise ParseError(f"{self.series_key}: {key}: not a cngold price post "
                             f"({len(raw)} bytes)")

        if cfg.get("product_match"):
            raw_value = self._row_price(raw, cfg)
        elif cfg.get("grade_aliases"):
            raise ParseError(f"{self.series_key}: grade_aliases requires product_match")
        else:
            cells = [re.sub(r"\s+", "", _TAG.sub("", c)) for c in _CELL.findall(raw)]
            raw_value = self._price_after(cells, grade)
        if raw_value is None:
            return ParsedBatch(())        # a day with no matching-grade row: no quote
        try:
            value = Decimal(raw_value)
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {key}: unparseable value "
                             f"{raw_value!r}") from None

        day = key.split(":")[2]
        obs_date = date.fromisoformat(day)   # a daily-dated value: obs_date is the day,
        obs = Obs(obs_date, value, raw_value, point_key="",   # point_key stays empty
                  unit=str(cfg.get("unit", "CNY/MT")),
                  currency=str(cfg.get("currency", "CNY")), locator=key)
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

    # ---------------------------------------------------------------- helpers
    def _row_price(self, raw: str, cfg: SourceConfig) -> str | None:
        """Only an exact reviewed product/grade row can provide its own price.

        MAP's pre-2025-12-23 specification spells out slurry process / powder /
        first grade / >=55%; the newer row abbreviates this as 55% powder. Both
        are explicitly configured, while granules, other assays and products are
        excluded. A missing price must not borrow another row's numeric value.
        """
        product = str(cfg["product_match"])
        aliases = cfg.get("grade_aliases", [])
        if not isinstance(aliases, list) or not all(isinstance(g, str) for g in aliases):
            raise ParseError(f"{self.series_key}: grade_aliases must be a list of strings")
        grades = {str(cfg["grade_match"]), *aliases}
        prices: set[str] = set()
        for row in _ROW.findall(raw):
            cells = [re.sub(r"\s+", "", unescape(_TAG.sub("", cell)))
                     for cell in _ROW_CELL.findall(row)]
            if len(cells) < 4 or cells[0] != product or cells[1] not in grades:
                continue
            if _PRICE.fullmatch(cells[2]) and cells[3].strip("（）()") == "元/吨":
                prices.add(cells[2])
        if len({Decimal(price) for price in prices}) > 1:
            raise ParseError(f"{self.series_key}: conflicting prices for the same product/grade")
        return min(prices) if prices else None

    @staticmethod
    def _price_after(cells: list[str], grade: str) -> str | None:
        """The 产品价格 cell of the row naming the wanted grade.

        The post's table is 产品名称 | 牌号规格(类别:氯化石蜡-52;…) | 产品价格 | 价格单位; the
        grade string lives in the 产品名称 or 牌号规格 cell (or the post title, which is also
        a table cell). The price is the numeric cell standing right before the 价格单位 cell
        (「（元/吨）」) — never merely the first numeric cell after the match: MIBK's 牌号规格
        is the bare purity "99.5", which is price-shaped and was taken as the price
        (parser_version 2, 2026-09-04). A row without a unit cell falls back to the first
        numeric cell after the match."""
        for i, cell in enumerate(cells):
            if grade in cell:
                rest = cells[i + 1:]
                for j, nxt in enumerate(rest[:-1]):
                    if _PRICE.match(nxt) and "元" in rest[j + 1]:
                        return nxt
                for nxt in rest:
                    if _PRICE.match(nxt):
                        return nxt
        return None
