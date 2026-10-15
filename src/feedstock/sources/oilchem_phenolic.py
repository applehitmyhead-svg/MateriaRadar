"""Explicit 2123-solid Chengfeng offers from OilChem's public list.

Keep this VAT-inclusive producer reference independent from SCI's acceptance-bill
quote. Unlabelled thermoplastic/thermoset summaries are never substituted.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import urlencode, urlsplit

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request
from .oilchem_supplier import _PATH, _ZONE, OilchemSupplier, _listing

_TITLE = "[酚醛树脂]：任县成丰树脂厂酚醛树脂价格快讯"
_HEADER = re.compile(r"隆众资讯(\d{1,2})月(\d{1,2})日报道：(?:今日[，,])?任县成丰树脂厂酚醛树脂")
_PRICE = re.compile(r"2123固体酚醛树脂(?:执行|报价(?:在|为)?)(\d+(?:\.\d+)?)元/吨(?:袋装)?含税")


class OilchemPhenolic(OilchemSupplier):
    name = "oilchem_phenolic"
    parser_version = "1"

    @staticmethod
    def _request(start, stop):
        params = {"pageNum": 1, "pageSize": 20, "title": "任县成丰树脂厂酚醛树脂价格快讯",
                  "siteId": "1", "channelId": "234", "columnId": "17665",
                  "recommendColumnId": "17665",
                  "startPublishTime": int(datetime.combine(start, time.min, _ZONE).timestamp()*1000),
                  "endPublishTime": int(datetime.combine(stop, time.max, _ZONE).timestamp()*1000)}
        return Request(f"oilchem-phenolic:{start}:{stop}",
            "https://list.oilchem.net/column-list/articles?"+urlencode(params),
            headers={"User-Agent": "Mozilla/5.0", "Referer": "https://list.oilchem.net/234/17665/"},
            cacheable=False)

    def parse(self, response, window, cfg):
        rows, _, _, _ = _listing(response)
        points = {}
        for row in rows:
            try:
                if row['title'] != _TITLE:
                    raise ValueError('wrong producer title')
                url = str(row['url'])
                parts = urlsplit(url)
                path = _PATH.fullmatch(parts.path)
                if parts.scheme != 'https' or parts.netloc != 'www.oilchem.net' or not path or parts.query or parts.fragment:
                    raise ValueError('unexpected source URL')
                day = date(2000+int(path[1]), int(path[2]), int(path[3]))
                published = datetime.fromtimestamp(int(row['publishTime'])/1000, _ZONE).date()
                text = re.sub(r'\s+', '', row['contentWithOutHtmlTag'])
                head = _HEADER.match(text)
                if not day <= published <= day + timedelta(days=1) or head is None or (int(head[1]), int(head[2])) != (published.month, published.day):
                    raise ValueError('producer or source quote/publication dates disagree')
                day = published
                matches = list(_PRICE.finditer(text[head.end():]))
                if len(matches) != 1:
                    raise ValueError('explicit 2123 solid price, tax basis or unit missing/ambiguous')
                value = Decimal(matches[0][1])
                ident = int(row['articleId'])
                if not value.is_finite() or value <= 0 or ident <= 0:
                    raise ValueError('invalid price or article identity')
            except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
                raise ParseError(f'Invalid 2123 solid producer offer: {exc}') from exc
            if window.start <= day <= window.end:
                if day in points:
                    raise ParseError('Duplicate daily 2123 solid offer')
                points[day] = Obs(day, value, matches[0][1], unit='CNY/MT', currency='CNY',
                    locator=f'public-list:article={ident};2123-solid;VAT-included;producer-reference;url={url}')
        result = tuple(points[d] for d in sorted(points))
        return ParsedBatch(result, tuple(Coverage(p.obs_date, p.obs_date, basis='payload') for p in result))
