"""Pure readers for 100ppi's explicitly dated benchmark news archive.

The one-time history importer keeps existing observations and only adds missing
calendar dates. Morning publications do not revise a later intraday assessment.
"""
from __future__ import annotations

import html
import re
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import urlsplit

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request

_IDS = {"顺酐": 656, "苯酐": 916}
_LINK = re.compile(r"https://www\.100ppi\.com/news/detail-(\d{4})(\d{2})(\d{2})-(\d+)\.html")


def _clean(text):
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", text)))


def _rows(response, cfg):
    commodity = str(cfg["commodity"])
    if commodity not in _IDS:
        raise ParseError("Benchmark history is restricted to the verified anhydride series")
    text = response.body.decode("utf-8", errors="strict")
    title = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
    if not title or commodity+"商品动态" not in _clean(title[1]):
        raise ParseError("100ppi benchmark archive product identity changed")
    parts = urlsplit(response.request.url)
    if (parts.scheme != "https" or parts.netloc != "www.100ppi.com"
            or not re.fullmatch(r"/news/list-14-1217-"+str(_IDS[commodity])+r"-\d+\.html", parts.path)):
        raise ParseError("Unexpected 100ppi benchmark archive URL")
    result = []
    for row in re.findall(r"<li\b.*?</li>", text, re.S | re.I):
        if commodity+"基准价为" not in _clean(row):
            continue
        links = re.findall(r'<a[^>]*href=[\"\'](https://www\.100ppi\.com/news/detail-\d{8}-\d+\.html)[\"\'][^>]*>(.*?)</a>', row, re.S | re.I)
        wanted = [(url, _clean(label)) for url, label in links if commodity+"基准价为" in _clean(label)]
        if len(wanted) != 1:
            raise ParseError("Ambiguous benchmark news row")
        url, label = wanted[0]
        m = re.fullmatch(r"(\d{1,2})月(\d{1,2})日生意社"+re.escape(commodity)+r"基准价为(\d+(?:\.\d+)?)(元/吨)?", label)
        link = _LINK.fullmatch(url)
        stamps = re.findall(r"<span[^>]*>(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2})</span>", row, re.S | re.I)
        if not m or not link or len(stamps) != 1:
            raise ParseError("Invalid dated benchmark price row")
        try:
            day = date(int(link[1]), int(link[2]), int(link[3]))
            value = Decimal(m[3])
        except ValueError as exc:
            raise ParseError("Invalid benchmark publication date") from exc
        published = date.fromisoformat(stamps[0][0])
        if not day <= published <= day + timedelta(days=1) or (day.month, day.day) != (int(m[1]), int(m[2])) or value <= 0:
            raise ParseError("Benchmark title, URL, publication date or price disagree")
        result.append((day, value, m[3], bool(m[4]), url, stamps[0][1]))
    return result


def _in_window(day, window, cfg):
    before = cfg.get("history_before")
    return (window.start <= day <= window.end
            and (before is None or day < date.fromisoformat(str(before))))


def follow_listing(response, window, cfg):
    return [Request("ppi:news_article:"+_LINK.fullmatch(url)[4], url, cacheable=False)
            for day, _, _, unit, url, _ in _rows(response, cfg)
            if not unit and _in_window(day, window, cfg)]


def parse_listing(response, window, cfg):
    points, warnings, seen = [], [], set()
    for day, value, raw, unit, url, stamp in _rows(response, cfg):
        if not _in_window(day, window, cfg):
            continue
        if day in seen:
            raise ParseError("Duplicate daily benchmark publication")
        seen.add(day)
        if not unit:
            warnings.append(f"{day}: title omits unit; require original article")
            continue
        points.append(Obs(day, value, raw, unit="CNY/MT", currency="CNY",
                          locator=f"benchmark-news:published={stamp};url={url}"))
    return ParsedBatch(tuple(points), tuple(Coverage(p.obs_date, p.obs_date, basis="payload") for p in points), tuple(warnings))


def parse_article(response, window, cfg):
    commodity = str(cfg['commodity'])
    if commodity not in _IDS:
        raise ParseError("Unsupported benchmark product")
    url = response.request.url
    link = _LINK.fullmatch(url)
    text = response.body.decode('utf-8', errors='strict')
    pattern = r'(\d{1,2})月(\d{1,2})日生意社'+re.escape(commodity)+r'基准价为(\d+(?:\.\d+)?)(元/吨)?'
    titles = [t for t in re.findall(r'<h1\b[^>]*>(.*?)</h1>', text, re.S | re.I)
              if re.fullmatch(pattern, _clean(t))]
    if len(titles) != 1 or not link:
        raise ParseError("Missing benchmark article identity")
    m = re.fullmatch(pattern, _clean(titles[0]))
    day = date(int(link[1]), int(link[2]), int(link[3]))
    info = re.search(r'<div[^>]*class=[\"\']nd-info[\"\'][^>]*>(.*?)<div', text, re.S | re.I)
    stamp = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日', _clean(info[1])) if info else None
    if ((day.month, day.day) != (int(m[1]), int(m[2])) or not stamp
            or not day <= date(*map(int, stamp.groups())) <= day + timedelta(days=1)):
        raise ParseError("Benchmark article date disagrees with title/publication")
    main = re.search(r'<div[^>]*class=[\"\']nd-c\s+width588[\"\'][^>]*>(.*?)<div[^>]*class=[\"\']related-news', text, re.S | re.I)
    if not main:
        raise ParseError("Original benchmark article body missing")
    plain = _clean(main[1])
    body_price = re.search(r'生意社'+re.escape(commodity)+r'基准价为(\d+(?:\.\d+)?)', plain)
    if not body_price or Decimal(body_price[1]) != Decimal(m[3]):
        raise ParseError("Benchmark article title/body prices disagree")
    # Early 2022 articles omitted the unit in prose, but explicitly identify the
    # same official benchmark chart (PPID 660/541). Inherit its already verified
    # CNY/MT product definition; unrelated sidebar units never qualify.
    graph_id = {'顺酐': 660, '苯酐': 541}[commodity]
    chart = re.search(r'https://www\.100ppi\.com/graph/(?:index/graph/)?'+str(graph_id)+r'---(?:[0-9-]+|W\d+H\d+M\d+R\d+Y\d+C)p\.png', main[1])
    explicit_unit = bool(m[4]) or bool(re.search(re.escape(commodity)+r'年度统计[（(][^()（）]{0,120}元/吨[）)]', plain))
    if not explicit_unit and not chart:
        raise ParseError("Original article lacks a verified benchmark unit/product definition")
    if not _in_window(day, window, cfg):
        return ParsedBatch(())
    value = Decimal(m[3])
    if value <= 0:
        raise ParseError("Nonpositive benchmark price")
    point = Obs(day, value, m[3], unit='CNY/MT', currency='CNY', locator='benchmark-article:url='+url)
    return ParsedBatch((point,), (Coverage(day, day, basis='payload'),))
