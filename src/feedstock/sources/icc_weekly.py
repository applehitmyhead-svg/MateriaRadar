"""ICC (International Coconut Community) weekly price update — coconut oil, copra and
the other lauric-chain quotes, one page, one week at a time.

coconutcommunity.org/page-statistics/weekly-price-update is the free weekly benchmark
for the lauric chain: coconut oil at the Philippine millgate and CIF Rotterdam (sellers,
Philippines/Indonesia), copra, desiccated coconut, copra meal — all in US$/MT, dated by
the week's Saturday. The page only ever shows the LATEST week in its "Latest Prices"
panel, plus a small Chart.js history (the last ~7 weeks) for three series: coconut oil
CIF Rotterdam (`coil`), desiccated coconut Philippines FOB (`dessi`) and copra
Philippines domestic (`copraa`). There is no download and the statistics portal is a
login-walled app, so this adapter accumulates forward: every fetch stores the panel's
week (and, for the three charted series, the chart's weeks), and the bitemporal store
keeps them.

Verified 2026-09-02 (week of 22 August 2026): coconut oil Philippines millgate 1,720,
CIF Rotterdam 1,963, copra Philippines 843 US$/MT; chart labels '02 May 2026' …
'22 August 2026'.

Config:
    product  substring of the panel's product header, e.g. "COCONUT OIL", "COPRA"
    market   substring of the market label, e.g. "Philippines (Domestic, Millgate"
    chart    optional Chart.js key whose history matches this market: coil | dessi | copraa
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://coconutcommunity.org/page-statistics/weekly-price-update"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_PANEL_DATE = re.compile(r"Latest Prices.*?<div class=\"top-right\">\s*([^<]+?)\s*</div>", re.S)
_SECTION = re.compile(r'<li class="wpu-product-header">\s*(.*?)\s*</li>(.*?)'
                      r'(?=<li class="wpu-product-header">|</ul>)', re.S)
_ITEM = re.compile(r'<div class="wpu-country">\s*(.*?)\s*</div>\s*'
                   r'<div class="wpu-price">\s*(.*?)\s*</div>', re.S)
_CHART = re.compile(r"chartDataObj\s*=\s*\{(.*?)\};", re.S)
_CHART_ARRAY = re.compile(r"(\w+)\s*:\s*\[([^\]]*)\]")
_CHART_KEYS = {"coil", "dessi", "copraa"}


def _parse_day(text: str) -> date:
    return datetime.strptime(text.strip(), "%d %B %Y").date()


class IccWeekly:
    """One market's weekly US$/MT quote out of the ICC weekly price update page."""

    name = "icc_weekly"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        return [Request(
            request_key="icc:weekly",
            url=_URL, headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.9"},
            label="icc-weekly", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        raw = response.body.decode("utf-8", errors="replace")
        product, market = str(cfg["product"]), str(cfg["market"])
        chart_key = cfg.get("chart")
        if chart_key is not None and chart_key not in _CHART_KEYS:
            raise ParseError(f"{self.series_key}: unknown chart key {chart_key!r} "
                             f"(known: {sorted(_CHART_KEYS)})")

        date_match = _PANEL_DATE.search(raw)
        if date_match is None:
            raise ParseError(f"{self.series_key}: no 'Latest Prices' panel date "
                             f"— layout changed ({len(raw)} chars)")
        try:
            panel_date = _parse_day(html.unescape(date_match.group(1)))
        except ValueError:
            raise ParseError(f"{self.series_key}: bad panel date "
                             f"{date_match.group(1)!r}") from None

        points: dict[date, tuple[Decimal, str, str]] = {}      # date -> (value, raw, locator)

        # The chart carries the last few weeks for three series; take those first (they
        # are unrounded), then let the panel add its week if the chart lacks it.
        if chart_key:
            chart = _CHART.search(raw)
            if chart is None:
                raise ParseError(f"{self.series_key}: no chartDataObj block for {chart_key!r}")
            arrays = {k: v for k, v in _CHART_ARRAY.findall(chart.group(1))}
            if "labels" not in arrays or chart_key not in arrays:
                raise ParseError(f"{self.series_key}: chart lacks labels/{chart_key} "
                                 f"(has {sorted(arrays)})")
            labels = [s.strip().strip("'\"") for s in arrays["labels"].split(",") if s.strip()]
            values = [s.strip() for s in arrays[chart_key].split(",")]
            if len(labels) != len(values):
                raise ParseError(f"{self.series_key}: chart {chart_key}: {len(labels)} labels "
                                 f"vs {len(values)} values")
            for index, (label, value_text) in enumerate(zip(labels, values, strict=True)):
                try:
                    day = _parse_day(label)
                    value = Decimal(value_text)
                except (ValueError, InvalidOperation):
                    raise ParseError(f"{self.series_key}: chart {chart_key}[{index}] "
                                     f"{label!r}={value_text!r}") from None
                if value > 0:
                    points[day] = (value, value_text, f"chart:{chart_key}[{index}]")

        found = False
        for header, body in _SECTION.findall(raw):
            if product.lower() not in html.unescape(header).lower():
                continue
            for country, price in _ITEM.findall(body):
                if market.lower() not in html.unescape(country).lower():
                    continue
                found = True
                digits = re.sub(r"[^\d.]", "", html.unescape(price))
                try:
                    value = Decimal(digits)
                except InvalidOperation:
                    raise ParseError(f"{self.series_key}: unparseable price {price!r} "
                                     f"for {country!r}") from None
                if panel_date not in points and value > 0:
                    points[panel_date] = (value, price.strip(), f"panel:{header.strip()}")
                break
            if found:
                break
        if not found:
            raise ParseError(f"{self.series_key}: market {market!r} not under product "
                             f"{product!r} in the Latest Prices panel")

        observations = [
            Obs(day, value, raw_text, unit=str(cfg.get("unit", "USD/MT")),
                currency=str(cfg.get("currency", "USD")), locator=locator)
            for day, (value, raw_text, locator) in sorted(points.items())
            if window.start <= day <= window.end]
        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
