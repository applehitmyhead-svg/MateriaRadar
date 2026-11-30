"""Public OilChem daily bulletin: anonymous listings, explicit quote dates and units.

The dedicated Asian-ethylene assessment is subscriber-only. OilChem's public
styrene morning bulletin independently includes a CFR Northeast Asia ethylene
row with two dated columns. Read those dates, never shift a publication date or
manufacture holiday prices. Articles are followed only on their public host.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ZONE = ZoneInfo("Asia/Shanghai")
_TITLE = re.compile(r"苯乙烯市场早间提示[（(](\d{8})[）)]")
_ARTICLE = re.compile(r"/\d{2}-\d{4}-\d{2}-[0-9a-fA-F]{16}\.html")
_DAY = re.compile(r"(\d{1,2})月(\d{1,2})日")
_NUMBER = re.compile(r"(\d+(?:\.\d+)?)(?:[-－—](\d+(?:\.\d+)?))?")
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9"}


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.rows, self.cells, self.parts = [], None, None, None
        self.text = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.depth += 1
            if self.depth == 1:
                self.rows = []
        elif self.depth == 1 and tag == "tr":
            self.cells = []
        elif self.depth == 1 and tag in {"td", "th"}:
            self.parts = []

    def handle_data(self, text):
        self.text.append(text)
        if self.parts is not None:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if self.depth == 1 and tag in {"td", "th"} and self.parts is not None:
            if self.cells is not None:
                self.cells.append(re.sub(r"\s+", "", "".join(self.parts)))
            self.parts = None
        elif self.depth == 1 and tag == "tr" and self.cells is not None:
            self.rows.append(self.cells)
            self.cells = None
        elif tag == "table":
            if self.depth == 1:
                self.tables.append(self.rows)
                self.rows = None
            self.depth = max(0, self.depth - 1)


class OilchemPublicDaily:
    name = "oilchem_public_daily"
    parser_version = "4"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key, self.cfg = series_key, cfg
        market = cfg.get("market", "ethylene_nea")
        if market == "benzene_fob_korea":
            self.title = re.compile(r"纯苯(?:早间提示|一周前瞻)[（(](\d{8})[）)]")
            self.search_title, self.channel = "纯苯", "1"
            self.row_prefix, self.product_marker = ["FOB韩国"], "FOB韩国"
            self.unit_pattern = r"FOB韩国(?:、CFR中国)?纯苯[：:]美元[/／]吨"
        elif market == "ethylene_nea":
            self.title, self.search_title, self.channel = _TITLE, "苯乙烯市场早间提示", "135"
            self.row_prefix, self.product_marker = ["乙烯", "CFR东北亚"], "乙烯"
            self.unit_pattern = r"CFR东北(?:亚)?乙烯[：:]美元[/／]吨"
        else:
            raise ParseError(f"{series_key}: unsupported public bulletin market")

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        requests = []
        start, end = window.start, window.end + timedelta(days=1)
        # At most thirteen daily bulletins per twenty-row listing. Pagination
        # overflow is an explicit error instead of an unnoticed history gap.
        while start <= end:
            stop = min(start + timedelta(days=12), end)
            params = {
                "pageNum": 1, "pageSize": 20, "title": self.search_title,
                "siteId": "1", "channelId": self.channel, "columnId": "9", "recommendColumnId": "9",
                "startPublishTime": int(datetime.combine(start, time.min, _ZONE).timestamp() * 1000),
                "endPublishTime": int(datetime.combine(stop, time.max, _ZONE).timestamp() * 1000),
            }
            requests.append(Request(
                f"oilchem-daily:list:{start}:{stop}",
                "https://list.oilchem.net/column-list/articles?" + urlencode(params),
                headers={**_HEADERS, "Referer": f"https://list.oilchem.net/{self.channel}/9/"},
                label=f"oilchem-daily-list-{start}", cacheable=False,
            ))
            start = stop + timedelta(days=1)
        return requests

    def _listing(self, response):
        try:
            data = json.loads(response.body)
            payload = data["response"]
            rows, total = payload["list"], int(payload["total"])
            page = int(payload["pageNum"])
            if (str(data["status"]) != "200" or not isinstance(rows, list) or page != 1
                    or total < 0 or total != len(rows)):
                raise ValueError("invalid status, rows, or truncated pagination")
            return rows
        except (ValueError, KeyError, TypeError) as exc:
            raise ParseError(f"{self.series_key}: invalid public listing: {exc}") from exc

    def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("oilchem-daily:list:"):
            return []
        articles = {}
        for row in self._listing(response):
            if not isinstance(row, dict):
                raise ParseError(f"{self.series_key}: malformed article row")
            match = self.title.search(str(row.get("title", "")))
            if not match:
                raise ParseError(f"{self.series_key}: unexpected bulletin title")
            try:
                published = datetime.strptime(match[1], "%Y%m%d").date()
                article_id = int(row["articleId"])
            except (ValueError, KeyError, TypeError) as exc:
                raise ParseError(f"{self.series_key}: invalid bulletin identity") from exc
            url = str(row.get("url", ""))
            parts = urlsplit(url)
            if (parts.scheme != "https" or parts.netloc != "www.oilchem.net"
                    or not _ARTICLE.fullmatch(parts.path) or parts.query or parts.fragment):
                raise ParseError(f"{self.series_key}: unexpected public article URL")
            if not (window.start <= published <= window.end + timedelta(days=1)):
                continue
            key = f"oilchem-daily:article:{published}:{article_id}"
            articles[key] = (published, article_id, Request(
                key, url, headers=dict(_HEADERS), label=f"oilchem-daily-{published}",
                # Public bodies can be revised; normal conditional GET/replay applies.
                cacheable=True))
        return [item[2] for item in sorted(articles.values(), key=lambda item: item[:2])]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        key = response.request.request_key
        if key.startswith("oilchem-daily:list:"):
            self._listing(response)
            return ParsedBatch(())
        try:
            published = date.fromisoformat(key.split(":")[2])
            raw = response.body.decode("utf-8")
        except (ValueError, IndexError, UnicodeError) as exc:
            raise ParseError(f"{self.series_key}: invalid bulletin response") from exc
        title = self.title.search(raw)
        if title is None or title[1] != published.strftime("%Y%m%d"):
            raise ParseError(f"{self.series_key}: public bulletin identity changed")
        tables = _Tables()
        tables.feed(raw)
        text = re.sub(r"\s+", "", "".join(tables.text))
        public_bulletin = all(marker in text for marker in
                              ("一、关注点", "二、价格表单", "三、行情展望"))
        exact_row = any(row[:len(self.row_prefix)] == self.row_prefix
                        for rows in tables.tables for row in rows)
        if not exact_row:
            omitted = public_bulletin and not any(row and row[0] == self.product_marker
                                                  for rows in tables.tables for row in rows)
            if omitted:
                return ParsedBatch((), warnings=(f"{key}: bulletin did not publish the configured market row",))
            raise ParseError(f"{self.series_key}: exact configured market row missing")
        if not re.search(self.unit_pattern, text):
            if public_bulletin and not re.search(self.unit_pattern.replace("美元", "元"), text):
                return ParsedBatch((), warnings=(f"{key}: market unit is not explicitly published",))
            raise ParseError(f"{self.series_key}: public USD/MT quote is missing or locked")
        observations = {}
        warnings = []
        found_row = False
        for table_index, rows in enumerate(tables.tables):
            for row_index, header in enumerate(rows):
                dated = [(i, _DAY.fullmatch(cell)) for i, cell in enumerate(header)]
                dated = [(i, match) for i, match in dated if match]
                if not dated:
                    continue
                for price_row in rows[row_index + 1:]:
                    if price_row[:2] == ["产品", "区域"]:
                        break
                    if len(price_row) < len(self.row_prefix) or price_row[:len(self.row_prefix)] != self.row_prefix:
                        continue
                    found_row = True
                    for column, day_match in dated:
                        if column >= len(price_row):
                            raise ParseError(f"{self.series_key}: missing dated price cell")
                        obs_date = self._quote_date(day_match, published)
                        value_raw = price_row[column]
                        # Repeated weekend prices, holidays and missing assessments
                        # are not new daily observations. Do not guess a typo's date.
                        if obs_date.weekday() >= 5 or not window.start <= obs_date <= window.end:
                            continue
                        if (published - obs_date).days > 31:
                            warnings.append(f"{key}: implausible header {header[column]!r}; column skipped")
                            continue
                        if value_raw in {"休市", "--", "—", "未报价", "暂无报价", "暂停报价"} or (
                                value_raw == "" and public_bulletin):
                            warnings.append(f"{key}: {obs_date}: {value_raw}; no numeric assessment")
                            continue
                        value, low, high = self._price(value_raw)
                        if obs_date in observations:
                            raise ParseError(f"{self.series_key}: duplicate dated market row")
                        observations[obs_date] = Obs(
                            obs_date, value, value_raw, low=low, high=high,
                            unit="USD/MT", currency="USD",
                            locator=f"{key}:table={table_index}:row={row_index+1}:column={column}",
                        )
        if not found_row:
            raise ParseError(f"{self.series_key}: exact configured market row missing")
        points = tuple(observations[day] for day in sorted(observations))
        return ParsedBatch(points, tuple(Coverage(point.obs_date, point.obs_date) for point in points),
                           tuple(warnings))

    def _quote_date(self, match, published):
        try:
            month, day = int(match[1]), int(match[2])
            result = date(published.year, month, day)
            if result > published:
                result = date(published.year - 1, month, day)
            return result
        except ValueError as exc:
            raise ParseError(f"{self.series_key}: invalid dated quote: {exc}") from exc

    def _price(self, raw):
        match = _NUMBER.fullmatch(raw.replace(",", ""))
        if match is None:
            raise ParseError(f"{self.series_key}: numeric price missing or masked: {raw!r}")
        try:
            low = Decimal(match[1])
            high = Decimal(match[2]) if match[2] else low
            if not low.is_finite() or low <= 0 or high < low:
                raise InvalidOperation
            return (low + high) / 2, low, high
        except InvalidOperation as exc:
            raise ParseError(f"{self.series_key}: invalid price range {raw!r}") from exc
