"""Dated ChemicalBook supplier offers, including public historical reports."""
from __future__ import annotations

import html
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window


def _text(value):
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", value)))


def _cells(row):
    return [_text(cell) for cell in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.S | re.I)]


def _code(cfg):
    code = str(cfg["product_code"]).lower()
    if not re.fullmatch(r"cb[0-9]+", code):
        raise ParseError("Invalid ChemicalBook product code")
    return code


def _title(text, cfg, *, report=False):
    titles = re.findall(r"<h1\b[^>]*>(.*?)</h1>", text, re.S | re.I)
    product = re.escape(str(cfg["product"]))
    pattern = r"\d{1,2}月\d{1,2}日"+product+"最新价格" if report else product+"价格"
    if len(titles) != 1 or not re.fullmatch(pattern, _text(titles[0])):
        raise ParseError("ChemicalBook product/report identity changed")
    return _text(titles[0])


def _published(text):
    stamp = re.search(r"(?:发布日期:)?\s*(\d{1,4})/(\d{1,2})/(\d{1,4})", _text(text))
    if not stamp:
        raise ParseError("ChemicalBook report publication date missing")
    a, b, c = map(int, stamp.groups())
    try:
        return date(a, b, c) if a >= 2000 else date(c, a, b)
    except ValueError as exc:
        raise ParseError("ChemicalBook invalid publication date") from exc


class ChemicalbookQuotes:
    name = "chemicalbook_quotes"
    # 2: public report archive, exact supplier/grade matching and provider dates.
    parser_version = "2"
    max_follow_depth = 2

    def __init__(self, series_key: str, cfg: SourceConfig):
        self.series_key, self.cfg = series_key, cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        code = _code(cfg)
        result = [Request(f"chemicalbook:{code}",
                         f"https://www.chemicalbook.com/priceindex_{code}.htm", cacheable=False)]
        if (window.end-window.start).days > 30:
            result.append(Request(f"chemicalbook:list:{code}:1",
                f"https://www.chemicalbook.com/PriceInfoAll_{code.upper()}.htm", cacheable=False))
        return result

    def follow(self, response: Response, window: Window, cfg: SourceConfig):
        code = _code(cfg)
        parts = urlsplit(response.request.url)
        if parts.scheme != "https" or parts.netloc != "www.chemicalbook.com" or parts.query or parts.fragment:
            raise ParseError("Unexpected ChemicalBook archive URL")
        path = parts.path
        if re.fullmatch(r"/PriceInfo_\d+\.htm", path, re.I):
            return []
        text = response.body.decode("utf-8", errors="strict")
        _title(text, cfg)
        reports = []
        if re.fullmatch(r"/PriceInfoAll_"+re.escape(code)+r"(?:_\d+)?\.htm", path, re.I):
            cards = [s for s in re.findall(r"<ul\b.*?</ul>", text, re.S | re.I)
                     if re.search(r"/PriceInfo_\d+\.htm", s, re.I)]
            if not cards:
                raise ParseError("ChemicalBook archive report list missing")
            dates = []
            for card in cards:
                stamps = re.findall(r'<li[^>]*class=[\"\']align_r[\"\'][^>]*>(.*?)</li>', card, re.S | re.I)
                if len(stamps) != 1:
                    raise ParseError("ChemicalBook archive report date missing")
                stamp = _published(stamps[0])
                dates.append(stamp)
                if stamp >= window.start and stamp <= window.end + timedelta(days=7):
                    reports.extend(re.findall(r'href=[\"\'](/PriceInfo_\d+\.htm)[\"\']', card, re.I))
            requests = []
            page = re.search(r"_(\d+)\.htm$", path)
            number = int(page[1]) if page else 1
            if number == 1 and window.start <= min(dates):
                pages = [int(x) for x in re.findall(r'data-page-number=[\"\'](\d+)[\"\']', text)]
                if not pages or max(pages) > 100:
                    raise ParseError("ChemicalBook archive pagination missing or excessive")
                for p in range(2, max(pages)+1):
                    requests.append(Request(f"chemicalbook:list:{code}:{p}",
                        f"https://www.chemicalbook.com/PriceInfoAll_{code.upper()}_{p}.htm", cacheable=False))
        elif path.lower() == f"/priceindex_{code}.htm":
            requests = []
            reports = re.findall(r'href=[\"\'](/PriceInfo_\d+\.htm)[\"\']', text, re.I)
        else:
            raise ParseError("Unexpected ChemicalBook listing identity")
        for link in dict.fromkeys(reports):
            ident = re.search(r"\d+", link)[0]
            requests.append(Request(f"chemicalbook:report:{ident}", "https://www.chemicalbook.com"+link, cacheable=False))
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        text = response.body.decode("utf-8", errors="strict")
        if re.fullmatch(r"/PriceInfoAll_cb\d+(?:_\d+)?\.htm", urlsplit(response.request.url).path, re.I):
            _title(text, cfg)
            if 'NewsListBox' not in text:
                raise ParseError("ChemicalBook archive list missing")
            return ParsedBatch(())
        report = bool(re.fullmatch(r"/PriceInfo_\d+\.htm", urlsplit(response.request.url).path, re.I))
        header = (["日期", "交货地", "厂家", "规格/品牌", "价格", "单位"] if report else
                  ["日期", "交货地", "厂家", "产品名称", "规格/品牌", "价格", "单位"])
        span = None
        if report:
            title = _title(text, cfg, report=True)
            stamp = re.search(r'<span[^>]*id=[\"\']ContentPlaceHolder1_UpdateTime[\"\'][^>]*>(.*?)</span>', text, re.S | re.I)
            if not stamp:
                raise ParseError("ChemicalBook report publication missing")
            published = _published(stamp[1])
            match = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日(?:-(\d{4})年(\d{1,2})月(\d{1,2})日)?，"+re.escape(str(cfg['product']))+"各厂家最新报价统计表", _text(text))
            if not match:
                raise ParseError("ChemicalBook report period missing")
            try:
                start = date(*map(int, match.groups()[:3]))
                span = (start, date(*map(int, match.groups()[3:])) if match[4] else start)
            except ValueError as exc:
                raise ParseError("ChemicalBook invalid report period") from exc
            if not span[0] <= span[1] <= published or not title.startswith(f"{span[1].month}月{span[1].day}日"):
                raise ParseError("ChemicalBook report dates disagree")
        tables = []
        for table in re.findall(r"<table\b.*?</table>", text, re.S | re.I):
            rows = re.findall(r"<tr\b.*?</tr>", table, re.S | re.I)
            if rows and _cells(rows[0]) == header:
                tables.append(rows[1:])
        if len(tables) != 1:
            raise ParseError("ChemicalBook supplier table missing or ambiguous")
        wanted = [str(cfg[k]) for k in ("quote_region", "supplier", "product", "spec_brand")]
        found = False
        observations = {}
        blocked = set()
        warnings = []
        for row in tables[0]:
            cells = _cells(row)
            if len(cells) != len(header):
                raise ParseError("ChemicalBook supplier row layout changed")
            if report:
                # Historical reports omit the cosmetic brand cell, but retain the
                # same named supplier, delivery province and exact 98% grade.
                region = cells[1].split("省", 1)[0]
                if (region != wanted[0] or cells[2] != wanted[1] or cells[3] not in {str(cfg['grade']), *map(str, cfg.get('grade_aliases', ())) }):
                    continue
                raw, unit = cells[4:6]
            else:
                if cells[1:5] != wanted:
                    continue
                raw, unit = cells[5:7]
            found = True
            if unit != "元/吨":
                raise ParseError("ChemicalBook quote unit changed")
            try:
                day = date.fromisoformat(cells[0])
                value = Decimal(raw)
            except (ValueError, InvalidOperation) as exc:
                raise ParseError("ChemicalBook invalid quote date/price") from exc
            if span and not span[0] <= day <= span[1]:
                raise ParseError("ChemicalBook supplier date outside report period")
            if not value.is_finite() or value <= 0:
                raise ParseError("ChemicalBook nonpositive/nonfinite quote")
            if not window.start <= day <= window.end:
                continue
            if day in blocked:
                continue
            if day in observations and observations[day].value != value:
                if cfg.get("skip_conflicting_dates", False):
                    blocked.add(day)
                    del observations[day]
                    warnings.append(f"{day}: conflicting exact-grade supplier prices; retain raw report, omit price; url={response.request.url}")
                    continue
                raise ParseError("ChemicalBook conflicting same-day supplier quotes")
            observations[day] = Obs(day, value, raw, unit="CNY/MT", currency="CNY",
                locator=("report:"+response.request.url+";" if report else "supplier:")+"|".join(cells[:5]))
        if not found and not report:
            if cfg.get("index_optional", False):
                _title(text, cfg)
            else:
                raise ParseError("ChemicalBook configured supplier/grade not present")
        points = tuple(observations[d] for d in sorted(observations))
        return ParsedBatch(points, tuple(Coverage(p.obs_date, p.obs_date, basis="payload") for p in points), tuple(warnings))
