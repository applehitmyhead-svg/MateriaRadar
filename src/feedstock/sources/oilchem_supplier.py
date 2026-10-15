"""Dated T700/12K producer offers disclosed in OilChem's public listing."""
from __future__ import annotations

import json
import math
import re
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ZONE = ZoneInfo("Asia/Shanghai")
_TITLE = "[碳纤维]：国泰大成碳纤维价格快讯"
_PATH = re.compile(r"/(\d{2})-(\d{2})(\d{2})-\d{2}-[a-fA-F0-9]{16}\.html")
_HEADER = re.compile(r"隆众资讯(\d{1,2})月(\d{1,2})日报道：山东国泰大成科技有限公司")
_QUOTE = re.compile(r"T700(?:-|/|／)?12K报(?:盘|价)?(\d+(?:\.\d+)?)元/(?:公斤|千克)含税出厂")
_NO_QUOTE = re.compile(r"T700(?:-|/|／)?12K暂不对外报价")


def _listing(response):
    try:
        data = json.loads(response.body)
        payload = data["response"]
        rows, total = payload["list"], int(payload["total"])
        page, size, pages = (int(payload[k]) for k in ("pageNum", "pageSize", "pages"))
        expected_pages = max(1, math.ceil(total / 20))
        if (str(data["status"]) != "200" or not isinstance(rows, list) or total < 0
                or size != 20 or not 1 <= page <= expected_pages
                or pages not in ({0, 1} if total == 0 else {expected_pages})
                or len(rows) != min(20, max(0, total - (page-1)*20))):
            raise ValueError("invalid status or truncated pagination")
        return rows, total, page, expected_pages
    except (ValueError, KeyError, TypeError) as exc:
        raise ParseError("Invalid public supplier listing or truncated pagination") from exc


class OilchemSupplier:
    name = "oilchem_supplier"
    # 2: exact historical T700-12K spellings, explicit no-offer days and pagination.
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig):
        self.series_key, self.cfg = series_key, cfg

    @staticmethod
    def _request(start, stop):
        params = {"pageNum": 1, "pageSize": 20, "title": "国泰大成碳纤维价格快讯",
                  "siteId": "1", "channelId": "4754", "columnId": "35183",
                  "recommendColumnId": "35183",
                  "startPublishTime": int(datetime.combine(start, time.min, _ZONE).timestamp()*1000),
                  "endPublishTime": int(datetime.combine(stop, time.max, _ZONE).timestamp()*1000)}
        return Request(f"oilchem-supplier:{start}:{stop}",
            "https://list.oilchem.net/column-list/articles?" + urlencode(params),
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://list.oilchem.net/4754/35183/"},
            cacheable=False)

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        # Deep history uses the provider's explicit page count instead of hundreds
        # of mostly empty calendar windows. Short incremental requests stay small.
        if (window.end - window.start).days > 180:
            return [self._request(window.start, window.end)]
        requests = []
        start = window.start
        while start <= window.end:
            stop = min(start + timedelta(days=12), window.end)
            requests.append(self._request(start, stop))
            start = stop + timedelta(days=1)
        return requests

    def follow(self, response: Response, window: Window, cfg: SourceConfig):
        _, _, page, pages = _listing(response)
        if page != 1 or pages == 1:
            return []
        if pages > 400:
            raise ParseError("Supplier archive exceeds bounded pagination")
        parts = urlsplit(response.request.url)
        if parts.scheme != "https" or parts.netloc != "list.oilchem.net" or parts.path != "/column-list/articles":
            raise ParseError("Unexpected supplier listing endpoint")
        query = {key: values[0] for key, values in parse_qs(parts.query).items()}
        requests = []
        for number in range(2, pages + 1):
            query["pageNum"] = number
            requests.append(replace(response.request,
                request_key=f"{response.request.request_key}:page={number}",
                url="https://list.oilchem.net/column-list/articles?"+urlencode(query)))
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        rows, _, _, _ = _listing(response)
        observations = {}
        for row in rows:
            try:
                if row["title"] != _TITLE:
                    raise ValueError("wrong supplier title")
                url = str(row["url"])
                parts = urlsplit(url)
                match = _PATH.fullmatch(parts.path)
                if parts.scheme != "https" or parts.netloc != "www.oilchem.net" or not match or parts.query or parts.fragment:
                    raise ValueError("unexpected public article URL")
                url_day = date(2000+int(match[1]), int(match[2]), int(match[3]))
                published = datetime.fromtimestamp(int(row["publishTime"])/1000, _ZONE).date()
                # URL names can be allocated the previous day. Observation dates
                # require agreement between the provider's publication timestamp
                # and the explicit month/day in its quote, never the filename alone.
                if not url_day <= published <= url_day + timedelta(days=1):
                    raise ValueError("URL and publication dates disagree")
                day = published
                text = re.sub(r"\s+", "", row["contentWithOutHtmlTag"])
                header = _HEADER.match(text)
                if header is None or (int(header[1]), int(header[2])) != (day.month, day.day):
                    raise ValueError("supplier or quote and publication dates disagree")
                quotes = list(_QUOTE.finditer(text[header.end():]))
                no_quote = _NO_QUOTE.search(text[header.end():])
                if not quotes and no_quote:
                    value, raw, status, basis = None, no_quote[0], "no_quote", "no-quote"
                elif len(quotes) == 1 and no_quote is None:
                    raw, status, basis = quotes[0][1], "ok", "VAT-included;EXW"
                    value = Decimal(raw)
                    if not value.is_finite() or value <= 0:
                        raise ValueError("nonpositive/nonfinite price")
                else:
                    raise ValueError("complete T700/12K price/unit/basis missing, masked or ambiguous")
                article_id = int(row["articleId"])
                if article_id <= 0:
                    raise ValueError("invalid article identity")
            except (KeyError, ValueError, TypeError, OverflowError, OSError) as exc:
                raise ParseError(f"Invalid public T700/12K supplier offer: {exc}") from exc
            if not window.start <= day <= window.end:
                continue
            if day in observations:
                raise ParseError("Duplicate dated supplier offers; review required")
            observations[day] = Obs(day, value, raw, status=status, unit="CNY/kg", currency="CNY",
                locator=f"public-list:article={article_id};T700/12K;{basis};url={url}")
        points = tuple(observations[d] for d in sorted(observations))
        return ParsedBatch(points, tuple(Coverage(p.obs_date, p.obs_date, basis="payload") for p in points))
