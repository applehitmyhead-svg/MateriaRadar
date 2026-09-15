"""MPOB (Malaysian Palm Oil Board) — official daily palm prices, one year-matrix per fetch.

MPOB's public admin2 surface (bepi.mpob.gov.my/admin2/, NOT the login-walled portal)
serves the official Malaysian daily physical palm price as a day×month HTML matrix — one
POST per year returns the whole year, so a decade of daily data is ~18 requests, not
thousands (unlike Comtrade's per-month throttle). The flagship is CPO Local Delivered
(RM/tonne, 2008→today, updated same-day): the origin physical price that sits upstream of
the World Bank CIF benchmark.

Verified 2026-08-28: 2026 monthly averages RM/tonne Jan 4,018.50 … Jul 4,493.00.

Matrix shape: a header row 'Date | January … December', then rows keyed by day-of-month
'01'..'31' with 12 monthly columns, and a final 'Average' row. Non-trading cells carry
PH (public holiday), NT (no trade), or '-' (no data / future) — all dropped, they are not
zero prices. Values are comma-grouped ('4,735.50'). The year comes from the request the
adapter planned (tahun=YYYY), never the wall clock.

Config:
    page    which admin2 view: 'cpo' = price_local_daily_view_cpo_msia.php (CPO local).
    start_year  earliest year to request (default 2008; 2005-2007 serve empty).

Report mode (the products beyond CPO). The admin2 monthly views for PK / CPKO / RBD /
PFAD stopped being populated after 2021; MPOB moved them to a Laravel portal,
price.mpob.gov.my/dailys/<report>?date=<Month YYYY>, one month table per GET, served
only when the request carries the bepi.mpob.gov.my Referer (403 otherwise). Each table:
row 1 'Date | <product> | <product> …', row 2 the delivery months (4 per product — the
first is the spot month, the rest forward positions, mostly NT), then one row per day.
Daily rows exist back to at least 2015. Verified 2026-09-02, September 2026 day 1:
pn_cpo CPKO 8,148.00 RM/MT, mas_ppo PFAD 1,092.50 US$/MT.

    report   'pn_cpo' Peninsular local RM/MT: CPO | Palm Kernel ex-mill | CPKO
             'pn_rbd' Peninsular local RM/MT: RBD P. Oil | RBD Olein | RBD Stearin
             'mas_ppo' export FOB US$/MT: RBD P. Oil | RBD Olein | RBD Stearin | PFAD
             'mas_rbd' export FOB US$/MT: RBD PK Oil | RBD PK Olein | RBD PK Stearin | PKE
    product  which column: a 0-based index, or a case-insensitive substring of the
             header ("Crude Palm Kernel Oil", "PFAD"). Spot delivery month only.
"""

from __future__ import annotations

import html
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_PAGES = {"cpo": "price_local_daily_view_cpo_msia.php"}
_BASE = "https://bepi.mpob.gov.my/admin2/"
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_ROW = re.compile(r"<tr.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)
_MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], start=1)}
_NULL = {"", "PH", "NT", "-", "--", "N/A", "NA"}
DEFAULT_START_YEAR = 2008

_PORTAL = "https://price.mpob.gov.my/dailys/"
_PORTAL_REFERER = "https://bepi.mpob.gov.my/index.php/import/1030-daily3-2"
_REPORTS = ("pn_cpo", "pn_rbd", "mas_ppo", "mas_rbd")
_MONTH_NAMES = list(_MONTHS)                 # January … December, portal spells them out
PORTAL_FIRST = date(2015, 1, 1)              # earliest month the portal serves rows for

_NUM = re.compile(r"-?[\d,]+(?:\.\d+)?")     # numeric core; MPOB may append a footnote marker


def _decimal(raw: str) -> Decimal:
    """RM/MT value. MPOB sometimes appends a footnote marker to a daily cell
    (`4,668.50**` = provisional/estimated), so take the leading numeric core and drop the
    thousands commas; the untouched cell text is still kept as the observation's value_text.
    A cell with no numeric core raises InvalidOperation for the caller's ParseError."""
    match = _NUM.match(raw.strip())
    if match is None:
        raise InvalidOperation
    return Decimal(match.group(0).replace(",", ""))


class MpobDaily:
    """One MPOB admin2 daily price view, one calendar year per request."""

    name = "mpob_daily"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        if cfg.get("report") is not None:
            return self._plan_report(window, cfg)
        page = str(cfg.get("page", "cpo"))
        if page not in _PAGES:
            raise ParseError(f"{self.series_key}: unknown page {page!r} "
                             f"(known: {sorted(_PAGES)})")
        start_year = int(cfg.get("start_year", DEFAULT_START_YEAR))
        first = max(window.start.year, start_year)
        body_tmpl = "tahun={year}&jenis=1Y&Submit123=View+Price"
        return [Request(
            request_key=f"mpob:{page}:{year}",
            url=_BASE + _PAGES[page], method="POST",
            body=body_tmpl.format(year=year).encode("ascii"),
            headers={"User-Agent": _UA, "Referer": _BASE + "daily.php",
                     "Content-Type": "application/x-www-form-urlencoded"},
            label=f"mpob-{page}-{year}", cacheable=True,
        ) for year in range(first, window.end.year + 1)]

    # -------------------------------------------------------------- report mode
    def _plan_report(self, window: Window, cfg: SourceConfig) -> list[Request]:
        report = str(cfg["report"])
        if report not in _REPORTS:
            raise ParseError(f"{self.series_key}: unknown report {report!r} "
                             f"(known: {list(_REPORTS)})")
        first = max(window.start, PORTAL_FIRST)
        requests: list[Request] = []
        year, month = first.year, first.month
        while (year, month) <= (window.end.year, window.end.month):
            stamp = f"{year:04d}-{month:02d}"
            requests.append(Request(
                request_key=f"mpob:{report}:{stamp}",
                url=f"{_PORTAL}{report}?date={_MONTH_NAMES[month - 1]}%20{year}",
                headers={"User-Agent": _UA, "Referer": _PORTAL_REFERER,
                         "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"},
                label=f"mpob-{report}-{stamp}", cacheable=True,
            ))
            year, month = (year + 1, 1) if month == 12 else (year, month + 1)
        return requests

    def _parse_report(self, response: Response, cfg: SourceConfig) -> ParsedBatch:
        _, report, stamp = response.request.request_key.split(":")
        year, month = int(stamp[:4]), int(stamp[5:7])
        text = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        # The portal leaves some <tr> unclosed (days 1-3 of a month share one </tr>), so
        # a <tr>…</tr> regex would glue three days into one row; split on the openings.
        rows = [self._cells(chunk) for chunk in re.split(r"<tr\b[^>]*>", text, flags=re.I)[1:]]

        # Row 1 names the products (after the Date cell); row 2 lists the delivery
        # months, `span` per product; the spot month is each product's first column.
        header = next((r for r in rows if len(r) > 1 and r[0].lower().startswith("date")), None)
        if header is None:
            raise ParseError(f"{self.series_key}: {report} {stamp}: no product header row "
                             f"({len(rows)} rows, {len(text)} chars) — layout changed or gated")
        products = header[1:]
        months_row = next((r for r in rows if len(r) >= len(products) * 2
                           and all(re.match(r"[A-Z][a-z]{2,4}\d{4}$", c) for c in r)), None)
        if months_row is None:
            raise ParseError(f"{self.series_key}: {report} {stamp}: no delivery-month row")
        span = len(months_row) // len(products)

        want = cfg["product"]
        if isinstance(want, int) or str(want).isdigit():
            index = int(want)
            if not 0 <= index < len(products):
                raise ParseError(f"{self.series_key}: product index {index} out of range "
                                 f"for {products}")
        else:
            needle = str(want).lower()
            matches = [i for i, name in enumerate(products) if needle in name.lower()]
            if len(matches) != 1:
                raise ParseError(f"{self.series_key}: product {want!r} matches "
                                 f"{len(matches)} of {products}")
            index = matches[0]
        column = 1 + index * span

        observations: list[Obs] = []
        for cells in rows:
            if not cells or not cells[0].isdigit() or column >= len(cells):
                continue                          # header / Average / blank rows
            raw = cells[column].strip()
            if raw in _NULL:
                continue                          # PH / NT / '-' — no trade, not a price
            try:
                obs_date = date(year, month, int(cells[0]))
            except ValueError:
                continue
            try:
                value = _decimal(raw)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: {stamp}-{cells[0]}: unparseable "
                                 f"value {raw!r}") from None
            observations.append(Obs(
                obs_date, value, raw,
                unit=str(cfg.get("unit", "MYR/MT")),
                currency=str(cfg.get("currency", "MYR")),
                locator=f"mpob:{report}:{stamp}:r{cells[0]}c{column}"))

        if not observations:
            return ParsedBatch(())                # a month with no trade rows yet
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    # -------------------------------------------------------------- year matrix
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        if response.request.request_key.split(":")[1] in _REPORTS:
            return self._parse_report(response, cfg)
        year = int(response.request.request_key.rsplit(":", 1)[1])
        text = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        rows = [self._cells(r) for r in _ROW.findall(text)]

        month_cols: dict[int, int] = {}
        for cells in rows:
            for index, cell in enumerate(cells):
                if cell in _MONTHS:
                    month_cols[index] = _MONTHS[cell]
            if month_cols:
                break
        if not month_cols:
            raise ParseError(f"{self.series_key}: no month header row "
                             f"(year {year}, {len(rows)} rows) — layout changed")

        observations: list[Obs] = []
        for cells in rows:
            if not cells or not cells[0].isdigit():
                continue                          # header / Average / blank rows
            day = int(cells[0])
            for index, month in month_cols.items():
                if index >= len(cells):
                    continue
                raw = cells[index].strip()
                if raw in _NULL:
                    continue                      # PH / NT / '-' — no trade, not a price
                try:
                    obs_date = date(year, month, day)
                except ValueError:
                    continue                      # e.g. 31 April — matrix pads all months
                try:
                    value = _decimal(raw)
                except InvalidOperation:
                    raise ParseError(f"{self.series_key}: {year}-{month:02d}-{day:02d}: "
                                     f"unparseable value {raw!r}") from None
                observations.append(Obs(
                    obs_date, value, raw,
                    unit=str(cfg.get("unit", "MYR/MT")),
                    currency=str(cfg.get("currency", "MYR")),
                    locator=f"mpob:{year}:r{day}c{index}"))

        if not observations:
            return ParsedBatch(())                # a future/empty year is history, not error
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    @staticmethod
    def _cells(row: str) -> list[str]:
        return [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
                for c in _CELL.findall(row)]
