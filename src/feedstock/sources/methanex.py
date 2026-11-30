"""Public Methanex posted references; original currencies, quantities and periods.

The published history workbook is monthly. Europe is promoted to a quarterly
observation only for the configured, verified period and when its months agree.
"""
from __future__ import annotations

import calendar
import html
import re
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from ..errors import ParseError
from ..model import Obs, ParsedBatch, Request
from ..safe_xml import open_xlsx
from .worldbank_pinksheet import WorldbankPinksheet

PAGE = "https://www.methanex.com/our-products/about-methanol/pricing/"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REGIONS = {"asia": ("Asia Pacific", "E", "USD/MT"), "cn": ("China", "F", "USD/MT"),
           "na": ("North America", "B", "USD/gal"), "eu": ("Europe", "D", "EUR/MT")}


def _text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


class Methanex:
    name = "methanex"
    parser_version = "3"

    def __init__(self, series_key, cfg):
        self.series_key, self.cfg = series_key, cfg

    def plan(self, window, cfg):
        return [Request("methanex:current", PAGE, cacheable=False)]

    def follow(self, response, window, cfg):
        if response.request.request_key != "methanex:current":
            return []
        text = response.body.decode("utf-8")
        links = re.findall(r'<a[^>]+href=["\']([^"\']+)["\'][^>]*>\s*Historical Methanex Posted Price', text, re.I)
        if len(links) != 1:
            raise ParseError("Methanex historical workbook link missing or ambiguous")
        url = html.unescape(links[0])
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.hostname != "www.methanex.com" or not parsed.path.endswith(".xlsx"):
            raise ParseError("Methanex history must be an official HTTPS XLSX")
        return [Request("methanex:history", url, cacheable=True)]

    def parse(self, response, window, cfg):
        region = str(cfg["region"])
        if region not in REGIONS:
            raise ParseError("Unknown Methanex market")
        if response.request.request_key == "methanex:history":
            return self._history(response, window, cfg)
        text = response.body.decode("utf-8")
        rows = [_text(r) for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", text, re.S | re.I)]
        rows = [r for r in rows if r.startswith(REGIONS[region][0] + " ")]
        if len(rows) != 1:
            raise ParseError(f"Methanex {region}: expected one regional price row")
        row = re.sub(r"\s+,", ",", rows[0])
        validity = re.search(r"Valid (\w+ \d{1,2}, \d{4})\s*[–—-]\s*(\w+ \d{1,2}, \d{4})", row)
        posted = re.search(r"Posted (\w+ \d{1,2}, \d{4})", row)
        token = "Euro" if region == "eu" else "USD"
        quantity = "Gal" if region == "na" else "MT"
        price = re.search(rf"{token}\s+([\d,.]+)/{quantity}\b", row, re.I)
        if not validity or not posted or not price:
            raise ParseError(f"Methanex {region}: price, unit or effective period missing")
        start, end = [datetime.strptime(v, "%B %d, %Y").date() for v in validity.groups()]
        if start > end:
            raise ParseError("Methanex effective period is reversed")
        if not window.start <= start <= window.end:
            return ParsedBatch(())
        point_key = f"{start.year}-Q{(start.month - 1) // 3 + 1}" if region == "eu" else start.strftime("%Y-%m")
        unit = REGIONS[region][2]
        obs = Obs(start, Decimal(price[1].replace(",", "")), price[1], point_key=point_key,
                  unit=unit, currency=unit.split("/")[0],
                  locator=f"{region}; posted={posted[1]}; valid_through={end}; posted reference; {quantity}")
        return ParsedBatch((obs,))

    def _history(self, response, window, cfg):
        region = str(cfg["region"])
        _, column, unit = REGIONS[region]
        reader = WorldbankPinksheet(self.series_key, cfg)
        try:
            with open_xlsx(response.body) as archive:
                strings = reader._shared_strings(archive)
                sheet = reader._sheet_for(archive, "Mx Monthly")
                values = {}
                for row in sheet.iter(f"{NS}row"):
                    cells = {reader._col(c.get("r")): reader._value(c, strings) for c in row.findall(f"{NS}c")}
                    values[int(row.get("r"))] = cells
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise ParseError(f"Methanex history structure changed: {exc}") from None
        headers = values.get(6, {})
        expected = "€/MT" if region == "eu" else "$/gal" if region == "na" else "$/MT"
        if headers.get("A") != "Date" or str(headers.get(column, "")).strip() != expected:
            raise ParseError("Methanex historical date/unit header changed")
        collected = []
        for rownum, cells in values.items():
            if rownum <= 6 or not cells.get("A"):
                continue
            raw = cells.get(column)
            if raw in (None, "", "n/a"):
                continue
            try:
                day = date(1899, 12, 30) + timedelta(days=int(cells["A"]))
                value = Decimal(raw)
            except (ValueError, InvalidOperation):
                raise ParseError(f"Methanex history invalid date or price at row {rownum}") from None
            if not value.is_finite() or value <= 0:
                raise ParseError(f"Methanex history invalid monthly quote at row {rownum}")
            collected.append((day, value, raw, rownum))
        if region == "eu":
            first = date.fromisoformat(str(cfg.get("history_start", "2016-01-01")))
            quarters = defaultdict(list)
            for item in collected:
                if item[0] >= first:
                    quarters[(item[0].year, (item[0].month - 1) // 3)].append(item)
            collected = []
            for (year, quarter), rows in quarters.items():
                if len({r[1] for r in rows}) != 1:
                    raise ParseError(f"Methanex Europe {year} Q{quarter + 1}: monthly prices differ; cannot infer a quarterly quote")
                start = date(year, quarter * 3 + 1, 1)
                if not any(r[0] == start for r in rows):
                    continue
                collected.append((start, rows[0][1], rows[0][2], rows[0][3]))
        observations = []
        for day, value, raw, rownum in collected:
            if not window.start <= day <= window.end:
                continue
            month = (day.month - 1) // 3 * 3 + 3 if region == "eu" else day.month
            end = date(day.year, month, calendar.monthrange(day.year, month)[1])
            key = f"{day.year}-Q{(day.month - 1) // 3 + 1}" if region == "eu" else day.strftime("%Y-%m")
            observations.append(Obs(day, value, raw, point_key=key, unit=unit,
                                    currency=unit.split("/")[0], locator=f"Mx Monthly!{column}{rownum}; valid_through={end}; posted reference"))
        if not collected:
            raise ParseError("Methanex history contains no valid prices")
        return ParsedBatch(tuple(observations))
