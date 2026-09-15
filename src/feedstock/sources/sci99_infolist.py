"""卓创资讯 (sci99.com) product-page info columns — the anonymous searchInfoList API.

Every sci99 product page (oleo.sci99.com/product/glycerine …) fills its 卓创分析 / 最新动态
tabs from `POST /infocolumn/searchInfoList`, which is free, anonymous, paged 20 per page and
filterable by publish date. Each item carries a `summary` — the first ~200 characters of the
article — and for the daily 早间提示 that summary IS the price sentence:

    上一工作日，甘油价格续稳。工业级95%散水甘油华东市场主流意向成交价格在8350-8550元/吨，
    较上一工作日稳定；工业级99.5%散水甘油华东市场主流意向成交价格在8850-8950元/吨…
    工业级99.5%散水甘油华南市场…9000-9100元/吨…东南亚工业级99.5%及以上液袋甘油CIF中国
    主流意向成交价格在1140-1160美元/吨…

so one column yields several daily series (one config and one regex each) while the article
bodies stay behind the registration wall. The free archive reaches back about a year
(glycerol on 2026-09-03: 248 tips, 2025-09-03 → 2026-09-02).

A 早间提示 published on trading day D reports the PREVIOUS session ("上一工作日"), so the value
is dated D-1 business day, exactly as [mysteel_tip] does (`prev_session`, default on).
Ranges (8350-8550) become their midpoint; 卓创 writes the dash as -, — or －.

Config:
    product_id    sci99 product id (甘油 = 12581) — the page's navDictId / productId
    tag           the column tab id, e.g. Tf8c8a40b6c0243449efefb13babb5b65 (甘油 早间提示)
    value_regex   1 or 2 capture groups (low[, high]) applied to the normalised summary
    host          default https://oleo.sci99.com
    title_regex   default 早间提示（(?P<ymd>\\d{8})）
    search_key    optional server-side title filter (the page's search box), e.g. 外盘价格动态 —
                  needed on a busy column (市场快讯 mixes 10+ items a day) so a short window
                  still reaches the one daily item wanted
    prev_session  default true (早间提示 reports 上一工作日); false for same-day 市场动态/外盘 items
    product_name  optional, echoed to the API (cosmetic)
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window
from .mysteel_tip import _prev_business_day

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_DEFAULT_TITLE = r"早间提示（(?P<ymd>\d{8})）"
_DASHES = str.maketrans({"—": "-", "－": "-", "–": "-", "～": "-", "~": "-", "至": "-"})
PAGE_SIZE = 20            # fixed server-side; pageSize in the request is ignored
MAX_PAGES = 40


class Sci99Infolist:
    """One number from the daily summaries of one sci99 product column."""

    name = "sci99_infolist"
    # 2: shipped MDI title and KCl national-import wording fixes; reparse retains
    # the same location/grade/date basis and leaves port references separate.
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        product_id = str(cfg["product_id"]).strip()
        tag = str(cfg["tag"]).strip()
        if not product_id.isdigit() or not tag:
            raise ParseError(f"{self.series_key}: product_id must be numeric and tag non-empty")
        host = str(cfg.get("host", "https://oleo.sci99.com")).rstrip("/")
        # Tips lag the session by one business day; ask a little past the window's end.
        start, end = window.start.isoformat(), (window.end + timedelta(days=5)).isoformat()
        business_days = (window.end - window.start).days * 5 // 7 + 5
        pages = min(MAX_PAGES, math.ceil(business_days / PAGE_SIZE) + 1)
        headers = {"User-Agent": _UA, "Accept": "application/json, text/plain, */*",
                   "Content-Type": "application/json;charset=UTF-8",
                   "Referer": f"{host}/product/", "Origin": host}
        requests = []
        for page in range(1, pages + 1):
            body = json.dumps({
                "pageIndex": page, "searchKey": str(cfg.get("search_key", "")), "tag": tag,
                "recommend": "",
                "productId": product_id, "productName": str(cfg.get("product_name", "")),
                "startPubDate": start, "endPubDate": end, "excludeTopNewsIdList": [],
            }, ensure_ascii=False).encode("utf-8")
            requests.append(Request(
                request_key=f"sci99:{product_id}:{tag}:{start}:{end}:{page}",
                url=f"{host}/infocolumn/searchInfoList?rreaud=feedstock",
                method="POST", headers=headers, body=body,
                label=f"sci99-{product_id}-p{page}", cacheable=False,
            ))
        return requests

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ParseError(f"{self.series_key}: not JSON ({len(response.body)} bytes)") from None
        if str(data.get("code")) != "200":
            raise ParseError(f"{self.series_key}: sci99 code {data.get('code')!r} "
                             f"{data.get('message')!r}")
        items = (data.get("data") or {}).get("list") or []
        if not items:
            return ParsedBatch(())                     # a page past the end of the archive

        title_re = re.compile(str(cfg.get("title_regex", _DEFAULT_TITLE)))
        value_re = re.compile(str(cfg["value_regex"]))
        prev_session = bool(cfg.get("prev_session", True))
        unit, currency = str(cfg.get("unit", "CNY/MT")), str(cfg.get("currency", "CNY"))

        observations: dict[date, Obs] = {}
        warnings: list[str] = []
        titled = 0
        for item in items:
            title = re.sub(r"\s+", "", str(item.get("title", "")))
            match = title_re.search(title)
            if match is None:
                continue
            titled += 1
            tip_date = self._title_date(match)
            if tip_date is None:
                # date-less titles (华东地区阴离子表面活性剂市场价格动态): the publish stamp
                try:
                    tip_date = date.fromisoformat(str(item.get("pubDateDate", ""))[:10])
                except ValueError:
                    warnings.append(f"{title}: bad date")
                    continue
            ymd = tip_date.strftime("%Y%m%d")
            obs_date = _prev_business_day(tip_date) if prev_session else tip_date
            if not (window.start <= obs_date <= window.end) or obs_date in observations:
                continue
            summary = re.sub(r"\s+", "", str(item.get("summary") or "")).translate(_DASHES)
            found = value_re.search(summary)
            if found is None:
                warnings.append(f"{title}: value_regex hit nothing in {summary[:60]!r}")
                continue
            try:
                low = Decimal(found.group(1).replace(",", ""))
                high = (Decimal(found.group(2).replace(",", ""))
                        if found.lastindex and found.lastindex >= 2 and found.group(2) else None)
            except InvalidOperation:
                warnings.append(f"{title}: unparseable {found.group(0)!r}")
                continue
            value = (low + high) / 2 if high is not None else low
            observations[obs_date] = Obs(obs_date, value, found.group(0), unit=unit,
                                         currency=currency,
                                         locator=f"sci99:{item.get('id')}:{ymd}")
        if titled == 0:
            raise ParseError(f"{self.series_key}: none of {len(items)} items match title_regex "
                             f"— column/tag changed (first: {items[0].get('title')!r})")
        if not observations:
            return ParsedBatch((), warnings=tuple(warnings))
        dates = sorted(observations)
        return ParsedBatch(tuple(observations[d] for d in dates),
                           (Coverage(dates[0], dates[-1], basis="payload"),),
                           tuple(warnings))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _title_date(match: re.Match[str]) -> date | None:
        """(?P<ymd>YYYYMMDD) or (?P<y>)(?P<m>)(?P<d>) — the latter for weekly 周评 titles
        like 周评：…（20260821-0827）, where the price is as of the range END."""
        groups = match.groupdict()
        try:
            if groups.get("ymd"):
                ymd = groups["ymd"]
                return date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8]))
            return date(int(groups["y"]), int(groups["m"]), int(groups["d"]))
        except (ValueError, KeyError, TypeError):
            return None
