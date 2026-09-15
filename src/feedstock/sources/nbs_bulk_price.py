"""國家統計局 (NBS) 流通领域重要生产资料市场价格变动情况 — the 旬報 bulk-price bulletin.

Ten days at a time (上/中/下旬), the National Bureau of Statistics republishes a table of
~40 "important means of production" — coal, coke, methanol, benzene, LPG/LNG, sulfuric
acid, paraffin wax — each as ONE national average price for the 旬 just ended. It is a
free, anonymous, government-agency PRA-adjacent anchor for products the paid PRAs
otherwise gate, verified live 2026-09-05: 2026年8月下旬 gives 焦炭（准一级冶金焦） 1760.7
元/吨, 甲醇（优等品） 2873.2 元/吨.

Two hops, like cngold: plan() requests a run of index pages
(`https://www.stats.gov.cn/sj/zxfb/index.html`, `index_1.html`, …), each of which lists
~15-20 releases OF ALL KINDS (CPI, PMI, this bulletin, …) — three near-identical anchors
per release (desktop/tablet/mobile markup), all sharing one href. follow() keeps only the
anchors whose `title` names this bulletin (`YYYY年M月{上|中|下}旬流通领域重要生产资料市场
价格变动情况`), dedupes them by href, and — bounded by the window, with a margin for the
lag between a 旬's end and its publish date — turns each into one article request. parse()
dispatches on request_key: index pages parse to an empty batch (nothing to store directly);
articles are read for their own `<title>` (which restates the period) and their first
`<table>` (产品名称 | 单位 | 本期价格（元） | 比上期价格涨跌（元） | 涨跌幅（%）), matching
the configured `product` cell text (or one of `aliases`, for a cell whose wording changed
across years) and returning ONE observation dated at the period's end.

A product cell's text is split across markup in two different ways depending on the
release's vintage: newer pages wrap the whole cell (including the embedded number) in
one or more `<span>`s, while 2025-and-earlier pages leave the number as bare text BETWEEN
spans (`<span>山西优混（</span>5500<span>大卡）</span>`). A cell's text is therefore every
tag stripped from the whole cell, not a concatenation of `<span>` contents alone.

Deep backfill: the default `initial_pages` (70) reaches only ≈2022-03 on a single run
(index pages hold ~3 releases each); to actually walk that far back, ingest this source
once with an open-ended window, e.g. `feedstock ingest --series coal.cn.idx.<name>
--since 2022-01-01` (or a large `initial_days` in the series config) — a routine
incremental run afterwards uses `max_pages` and never re-walks the deep index. follow()
keeps a release once its href date is at or after `window.start` minus the publish-lag
margin, with NO upper bound, so an open-ended `--since` (not month-by-month chunks) is
what actually reaches the old releases parse() then filters by period end.

Config:
    product         exact 产品名称 cell text for this release, e.g. "焦炭（准一级冶金焦）"
    aliases         optional list of older cell texts for the same product, tried in order
                    after `product`
    initial_pages   index pages walked when window.start is old (default 70; index_60
                    reaches ≈2022-03, so 70 gives headroom)
    max_pages       index pages walked on a routine incremental run (default 2 — the
                    newest release is always on index.html)
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from decimal import Decimal

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_HOME = "https://www.stats.gov.cn/sj/zxfb/index.html"
_PAGE = "https://www.stats.gov.cn/sj/zxfb/index_{n}.html"
_BASE = "https://www.stats.gov.cn/sj/zxfb/"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_HEADERS = {"User-Agent": _UA, "Accept-Language": "zh-CN,zh;q=0.9"}

_TITLE_PERIOD = re.compile(
    r"(\d{4})年(\d{1,2})月(上|中|下)旬流通领域重要生产资料市场价格变动情况")
_ANCHOR_TAG = re.compile(r"<a\b[^>]*>", re.S)
_HREF = re.compile(r'href="([^"]+)"')
_TITLE_ATTR = re.compile(r"title=['\"]([^'\"]*)['\"]")
_HREF_ARTICLE = re.compile(r"\./(\d{6})/t(\d{8})_(\d+)\.html")
_ROW = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S)
_CELL = re.compile(r"<td\b[^>]*>(.*?)</td>", re.S)
_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"[\s　\xa0]+")
_PRICE = re.compile(r"^[\d,]+(?:\.\d+)?$")
_TABLE = re.compile(r"<table\b.*?</table>", re.S)

# The period's end can lag the bulletin's own publish date by up to ~13 days (下旬
# releases land a couple of days into the following month) — or, for a late-published
# release, by nearly a year (a 旬報 can be published almost a year after the 旬 it
# reports on). This margin only guards the LOWER bound of follow()'s href-date test; see
# follow() for why there is no upper bound.
_PUBLISH_MARGIN_DAYS = 20


def _period_end(year: int, month: int, period: str) -> date:
    if period == "上":
        return date(year, month, 10)
    if period == "中":
        return date(year, month, 20)
    return date(year, month, calendar.monthrange(year, month)[1])


def _cell_text(cell_html: str) -> str:
    # Some releases split a product's text across <span> runs WITH bare text between
    # them (e.g. "<span>山西优混（</span>5500<span>大卡）</span>"), so stripping every
    # tag over the whole cell — not just concatenating <span> contents — is the only
    # way that survives both markup variants.
    text = _TAG.sub("", cell_html).replace("&nbsp;", "")
    return _WS.sub("", text)


class NbsBulkPrice:
    """One product's 旬 average out of the NBS 流通领域重要生产资料 bulletin."""

    name = "nbs_bulk_price"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        initial_pages = int(cfg.get("initial_pages", 70))
        max_pages = int(cfg.get("max_pages", 2))
        # Roughly two months of releases live on index.html alone; anything older needs
        # the deep walk (mirrors cngold_price's horizon test).
        horizon = date.today() - timedelta(days=75)
        n_pages = initial_pages if window.start < horizon else max_pages
        requests = []
        for n in range(n_pages):
            url = _HOME if n == 0 else _PAGE.format(n=n)
            requests.append(Request(
                request_key=f"nbs:idx:{n}", url=url, headers=dict(_HEADERS),
                label=f"nbs-idx-{n}", cacheable=True))
        return requests

    # ----------------------------------------------------------------- follow
    def follow(self, response: Response, window: Window,
               cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("nbs:idx:"):
            return []
        text = response.body.decode("utf-8", errors="replace")
        wanted: dict[str, tuple[str, str, str]] = {}   # href -> (yyyymm, yyyymmdd, seq)
        for tag in _ANCHOR_TAG.findall(text):
            href_m, title_m = _HREF.search(tag), _TITLE_ATTR.search(tag)
            if not href_m or not title_m:
                continue
            if not _TITLE_PERIOD.fullmatch(title_m.group(1)):
                continue
            href = href_m.group(1)
            path_m = _HREF_ARTICLE.search(href)
            if not path_m:
                continue
            yyyymm, yyyymmdd, seq = path_m.groups()
            release_date = date(int(yyyymmdd[:4]), int(yyyymmdd[4:6]), int(yyyymmdd[6:8]))
            # Lower bound only: a release can be published up to ~11 months after the
            # 旬 it reports on (e.g. the 2022年3月上旬 release, published 2023-02-03), so
            # an upper bound on the PUBLISH date would silently drop it. parse() is what
            # decides relevance, from the period's own end date once the article is read.
            if release_date < window.start - timedelta(days=_PUBLISH_MARGIN_DAYS):
                continue
            wanted.setdefault(href, (yyyymm, yyyymmdd, seq))
        requests = []
        for yyyymm, yyyymmdd, seq in wanted.values():
            requests.append(Request(
                request_key=f"nbs:art:{yyyymmdd}_{seq}",
                url=f"{_BASE}{yyyymm}/t{yyyymmdd}_{seq}.html",
                headers=dict(_HEADERS), label=f"nbs-art-{yyyymmdd}", cacheable=True))
        return requests

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        key = response.request.request_key
        if key.startswith("nbs:idx:"):
            return ParsedBatch(())        # listings only exist to be followed

        text = response.body.decode("utf-8", errors="replace")
        period_m = _TITLE_PERIOD.search(text)
        if period_m is None:
            raise ParseError(f"{self.series_key}: {key}: no 旬報 title found "
                             f"({len(text)} bytes) — not a NBS bulletin article")
        year, month, period = int(period_m.group(1)), int(period_m.group(2)), period_m.group(3)
        obs_date = _period_end(year, month, period)
        if not (window.start <= obs_date <= window.end):
            return ParsedBatch(())        # article fetched only because of the publish-date margin

        table_m = _TABLE.search(text)
        table_text = table_m.group(0) if table_m else ""
        if not all(marker in table_text for marker in ("产品名称", "本期价格", "单位")):
            raise ParseError(f"{self.series_key}: {key}: no 产品名称/本期价格 table found "
                             f"— page structure changed")

        rows: dict[str, str] = {}
        for row_html in _ROW.findall(table_text):
            cells = [_cell_text(c) for c in _CELL.findall(row_html)]
            if len(cells) < 3 or not cells[0]:
                continue
            rows.setdefault(cells[0], cells[2])

        product = str(cfg["product"])
        candidates = [product, *[str(a) for a in cfg.get("aliases", ())]]
        raw_value = None
        matched_cell = None
        for name in candidates:
            if name in rows:
                raw_value = rows[name]
                matched_cell = name
                break
        if raw_value is None:
            return ParsedBatch(())        # the table parsed, but this product wasn't in it

        if not _PRICE.match(raw_value):
            raise ParseError(f"{self.series_key}: {key}: unparseable price {raw_value!r} "
                             f"for {product!r}")
        value = Decimal(raw_value.replace(",", ""))
        obs = Obs(obs_date, value, raw_value, unit=str(cfg.get("unit", "CNY/MT")),
                  currency=str(cfg.get("currency", "CNY")), locator=f"{key}#{matched_cell}")
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))
