"""CPC's public industrial LPG unchanged-price announcements.

This is an ADJUSTMENT event stream, never a commodity price. A zero confirms only
the announced effective date through that month's end. The exporter combines it
with separately archived industrial propane/butane/mixed-LPG repricing history.
It must not infer missing months or manufacture daily observations.

The official news listing includes the full article body and the original article
URL. Reading the latest 200-item page discovers new announcements automatically;
older listing pages are followed only when needed for the requested history.
"""

from __future__ import annotations

import calendar
import html
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urljoin, urlsplit

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_BASE = "https://www.cpc.com.tw/"
_LIST = _BASE + "News.aspx?n=28&sms=8920"
_TABLE = re.compile(r"<table\b[^>]*>.*?</table>", re.S | re.I)
_ROW = re.compile(r"<tr\b[^>]*>.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[hd]\b[^>]*>(.*?)</t[hd]>", re.S | re.I)
_LINK = re.compile(r"\bhref\s*=\s*['\"]([^'\"]+)['\"]", re.I)
_MONTH = re.compile(r"(?P<year>\d{3,4})年(?P<month>\d{1,2})月份?(?:液化石油氣|國內氣價)")
_PRODUCTS = r"工業用丙烷、丁烷(?:、|及)混合丙丁烷(?:及車用液化石油氣)?價格"
_UNCHANGED = re.compile(_PRODUCTS + r"(?:皆|均)?不(?:予)?調整")
_NOT_RAISED = re.compile(_PRODUCTS + r"(?:皆|均)?不調漲")
_ADJUSTED = re.compile(_PRODUCTS + r"每公斤(?:各)?調[漲降]\d")
_EXPLICIT_DATE = re.compile(
    r"自(?:(?P<year>\d{3,4})年)?(?P<month>\d{1,2})月(?P<day>\d{1,2})日"
    r"(?:凌晨)?(?:零時|0時)起"
)
_RELATIVE_DATE = re.compile(r"自(?P<when>明|今)(?:[（(](?P<day>\d{1,2})[）)])?日"
                            r"(?:凌晨)?(?:零時|0時)起")
_LPG_DAY = re.compile(r"^(?P<day>\d{1,2})日(?:凌晨)?(?:零時|0時)起，"
                      r"(?P<month>\d{1,2})月份家庭用液化石油氣")


def _text(value: str) -> str:
    value = re.sub(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", "", value,
                   flags=re.S | re.I)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", value)))


def _year(raw: str) -> int:
    year = int(raw)
    return year + 1911 if year < 1911 else year


def _request(page: int) -> Request:
    return Request(f"cpc-lpg:news:{page}", f"{_LIST}&page={page}&PageSize=200",
                   headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"},
                   label=f"cpc-lpg-news-{page}", cacheable=False)


def _rows(body: bytes) -> list[tuple[str, date, str, str]]:
    text = body.decode("utf-8", errors="replace")
    table = next((t for t in _TABLE.findall(text)
                  if all(h in _text(t) for h in ("主題", "上版日期", "內容"))), None)
    if table is None:
        raise ParseError("cpc_lpg_notice: official news table missing — page shape changed")
    rows = []
    for row in _ROW.findall(table):
        cells = _CELL.findall(row)
        if not cells or _text(cells[0]) == "主題":
            continue
        if len(cells) != 3:
            raise ParseError("cpc_lpg_notice: expected title, publication date and full body")
        title, raw_date, content = map(_text, cells)
        try:
            y, m, d = raw_date.split("-")
            published = date(_year(y), int(m), int(d))
        except ValueError:
            raise ParseError(f"cpc_lpg_notice: invalid publication date {raw_date!r}") from None
        link = _LINK.search(cells[0])
        if link is None:
            raise ParseError("cpc_lpg_notice: article link missing")
        url = urljoin(_BASE, html.unescape(link.group(1)))
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "www.cpc.com.tw" \
                or parts.path.lower() != "/news_content.aspx":
            raise ParseError("cpc_lpg_notice: unexpected article URL")
        rows.append((title, published, content, url))
    if not rows:
        raise ParseError("cpc_lpg_notice: news table unexpectedly has no dated articles")
    return rows


class CpcLpgNotice:
    name = "cpc_lpg_notice"
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        return [_request(1)]

    def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]:
        if response.request.request_key != "cpc-lpg:news:1":
            return []
        rows = _rows(response.body)
        if min(row[1] for row in rows) <= window.start:
            return []
        # All links come from the fetched listing; never follow an external URL.
        pages = {1}
        for href in _LINK.findall(response.body.decode("utf-8", errors="replace")):
            parts = urlsplit(urljoin(_BASE, html.unescape(href)))
            query = parse_qs(parts.query)
            if parts.netloc == "www.cpc.com.tw" and parts.path.lower() == "/news.aspx" \
                    and query.get("n") == ["28"] and query.get("PageSize") == ["200"]:
                try:
                    pages.add(int(query.get("page", ["1"])[0]))
                except ValueError:
                    raise ParseError("cpc_lpg_notice: invalid listing page number") from None
        last = max(pages)
        limit = int(cfg.get("archive_pages", 12))
        if not 1 <= limit <= 12 or last > limit:
            raise ParseError("cpc_lpg_notice: history exceeds bounded archive_pages; "
                             "narrow the requested window or review listing pagination")
        return [_request(page) for page in range(2, last + 1)]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        observations: list[Obs] = []
        warnings: list[str] = []
        seen: set[tuple[date, str]] = set()
        for title, published, content, url in _rows(response.body):
            month_match = _MONTH.search(title)
            if month_match is None:
                continue
            try:
                year, month = _year(month_match["year"]), int(month_match["month"])
                first = date(year, month, 1)
                last = date(year, month, calendar.monthrange(year, month)[1])
            except ValueError:
                raise ParseError(f"cpc_lpg_notice: invalid announcement month: {title}") from None
            if last < window.start or first > window.end:
                continue
            unchanged = _UNCHANGED.search(content)
            basis = "explicit_unchanged"
            if unchanged is None:
                # Some 2023 notices say "not raised", which ALONE could include a
                # decrease. Require the same month's positive formula increase to
                # be explicitly absorbed by CPC, with no actual industrial change.
                not_raised = _NOT_RAISED.search(content)
                absorbed = re.search(
                    rf"{month_match['year']}年{month}月份?液化石油氣每公斤應調漲"
                    r"(?P<amount>\d+(?:\.\d+)?)元，為配合政府穩定物價措施，"
                    r"故價格不調漲，由台灣中油暫行吸收", content)
                if not_raised and absorbed and Decimal(absorbed["amount"]) > 0 \
                        and not _ADJUSTED.search(content):
                    unchanged = not_raised
                    basis = "announced_increase_absorbed"
            if unchanged is None:
                if _ADJUSTED.search(content):
                    warnings.append(f"{url}: actual price adjustment; use CPC price history")
                    continue
                raise ParseError(f"cpc_lpg_notice: industrial LPG decision not understood: {url}")
            # Read the effective date in the SAME announced sentence, not dates in
            # later policy/history paragraphs or the publication date itself.
            clause_start = max(content.rfind("。", 0, unchanged.start()),
                               content.rfind("；", 0, unchanged.start())) + 1
            clause = content[clause_start:unchanged.end()]
            explicit = _EXPLICIT_DATE.search(clause)
            relative = _RELATIVE_DATE.search(clause)
            lpg_day = _LPG_DAY.search(clause)
            try:
                if explicit:
                    effective = date(_year(explicit["year"]) if explicit["year"] else year,
                                     int(explicit["month"]), int(explicit["day"]))
                elif relative:
                    effective = published + timedelta(days=relative["when"] == "明")
                    if relative["day"] and effective.day != int(relative["day"]):
                        raise ValueError("relative day conflicts with publication date")
                elif lpg_day:
                    # Combined natural-gas/LPG releases have separate clauses:
                    # NG effective on the 1st; LPG explicitly effective on the 2nd.
                    effective = date(year, int(lpg_day["month"]), int(lpg_day["day"]))
                else:
                    raise ValueError("effective date is not explicit")
                if effective.year != year or effective.month != month or effective < published:
                    raise ValueError("effective date conflicts with announcement month/date")
            except ValueError as exc:
                raise ParseError(f"cpc_lpg_notice: {url}: {exc}") from None
            if not window.start <= effective <= window.end:
                continue
            point_key = first.strftime("%Y-%m")
            if (effective, point_key) in seen:
                raise ParseError(f"cpc_lpg_notice: duplicate monthly assertion on {effective}")
            seen.add((effective, point_key))
            locator = json.dumps({"event": "unchanged", "basis": basis, "source_url": url,
                                  "valid_through": last.isoformat()},
                                 sort_keys=True, separators=(",", ":"))
            observations.append(Obs(effective, Decimal("0"), "0（不調整）",
                                    point_key=point_key, unit="TWD/kg", currency="TWD",
                                    locator=locator))
        # The news list does not claim completeness of a commodity's price history.
        return ParsedBatch(tuple(observations),
                           (Coverage(window.start, window.end, basis="request"),),
                           tuple(warnings))
