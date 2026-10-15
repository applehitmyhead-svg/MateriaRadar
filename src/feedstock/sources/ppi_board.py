"""100ppi (生意社 / Business Society) — the composite spot-benchmark adapter.

One logical series here is one commodity's 生意社基准价. That number is published through
FOUR surfaces with different reach into the past, and plan() composes them by window;
parse() dispatches on the request_key it planned. All four were verified to carry the
IDENTICAL benchmark value for overlapping dates (e.g. 苯乙烯 9304.00 on both the board and
the 现期表 for 2026-08-26), which is what justifies folding them into one series — the
provenance of every row still records exactly which page it came from.

  day     detail-day---{board}.html            today + yesterday; no dated variant exists
  sf      sf/day-{YYYY-MM-DD}.html             现期表, DAILY, back to ≥2016 — but only for
                                               commodities with listed futures
  graph   graph/cindex.php?f=graph_ppid_ave    the chart feed: ~92 daily points, any
                                               commodity with a ppid (packed JS, unpacked here)
  month   detail-month-{YYYY-MM}-{board}.html  month-END value, archive back to 2018-01;
                                               the LAST-RESORT fallback, requested only
                                               where no daily surface can reach — including,
                                               for futures commodities, the months BEFORE the
                                               commodity joined the 现期表 (`sf_since`)

Daily data is deliberately preferred: the user computes their own interval averages
(10/15-day, monthly), so a provider's monthly aggregate is only fetched for spans where
daily genuinely does not exist (non-futures commodities, before the ~92-day chart window).

Board ids: 11 能源 · 12 有色 · 13 钢铁 · 14 化工 · 15 橡塑 · 16 纺织 · 17 建材 · 18 农副

Two config keys deal with the archive's history quirks:

  sf_since   ISO date a futures commodity first appeared in the 现期表 (纯苯 2025-07-08,
             PX 2023-09-15...). Months strictly before it are fetched from the monthly
             archive, which otherwise would be skipped for sf commodities entirely.
  aliases    older board names for the same benchmark. The 2018 boards suffixed regions
             and grades that later vanished (丙烯(华东)→丙烯, 顺酐(99.5%)→顺酐); rows are
             matched against {commodity} ∪ aliases.

The HW_CHECK anti-bot interstitial is handled in transport.py, not here.
"""

from __future__ import annotations

import html
import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_ROW = re.compile(r"<tr.*?</tr>", re.S | re.I)
_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
_TITLE_DAY = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
_TITLE_MONTH = re.compile(r"(\d{4})年(\d{1,2})月\)")
_COL_DATE = re.compile(r"(\d{1,2})月(\d{1,2})日")
_PACKED = re.compile(
    r"eval\(function\(p,a,c,k,e,d\).*?\}\('(?P<p>.*)',(?P<a>\d+),(?P<c>\d+),"
    r"'(?P<k>.*?)'\.split\('\|'\)", re.S)

MONTH_ARCHIVE_START = date(2018, 1, 1)  # earlier month pages are empty shells
SF_ARCHIVE_START = date(2016, 1, 1)     # 现期表 verified at 2016-08; assume year start
GRAPH_SPAN_DAYS = 92                    # the chart feed serves a fixed trailing window

_NULL_TOKENS = {"", "-", "--", "—", "N/A"}


class PpiBoard:
    """One commodity's 生意社基准价, composed from board/现期表/chart/month surfaces."""

    name = "ppi_board"
    parser_version = "5"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        requests: list[Request] = []
        today = window.end

        # 1. Today's board — the freshest number plus yesterday's confirmation.
        #    daily_board=false: monthly-archive-only commodities (氯化石蜡 is quoted in
        #    the month archive but has no day-board row, which parses strictly).
        if cfg.get("board") is not None and cfg.get("daily_board", True):
            board = int(cfg["board"])
            requests.append(Request(
                request_key=f"ppi:day:{board}",
                url=f"https://top.100ppi.com/zdb/detail-day---{board}.html",
                label=f"board{board}", cacheable=True))

        # 2. 现期表 daily history — the 10-year surface, futures-listed commodities only.
        sf_name = cfg.get("sf_name")
        if sf_name:
            day = max(window.start, SF_ARCHIVE_START)
            # The last two days are already covered by the board; older ones by sf pages.
            sf_end = min(window.end, today - timedelta(days=1))
            while day <= sf_end:
                if day.weekday() < 5:
                    stamp = day.isoformat()
                    requests.append(Request(
                        request_key=f"ppi:sf:{stamp}",
                        url=f"https://www.100ppi.com/sf/day-{stamp}.html",
                        label=f"sf-{stamp}", cacheable=True))
                day += timedelta(days=1)

        # 3. Chart feed — ~92 daily points for anything with a ppid. One request.
        ppid = cfg.get("ppid")
        if ppid and window.start <= today - timedelta(days=2):
            requests.append(Request(
                request_key=f"ppi:graph:{ppid}",
                url=f"https://www.100ppi.com/graph/cindex.php?f=graph_ppid_ave&ppid={ppid}",
                label=f"graph{ppid}", cacheable=False))

        # 4. Monthly archive — ONLY where no daily surface reaches: non-futures
        #    commodities before the chart window opens, and futures commodities for
        #    the months before they joined the 现期表 (sf_since).
        sf_since = self._sf_since(cfg)
        wants_month = (not sf_name or sf_since is not None)
        if wants_month and cfg.get("board") is not None and cfg.get("monthly_fallback", True):
            board = int(cfg["board"])
            daily_horizon = today - timedelta(days=GRAPH_SPAN_DAYS if ppid else 2)
            if sf_name:
                daily_horizon = min(daily_horizon, sf_since)
            cursor = max(window.start, MONTH_ARCHIVE_START).replace(day=1)
            last = min(window.end, daily_horizon).replace(day=1)
            while cursor < last:
                ym = f"{cursor.year:04d}-{cursor.month:02d}"
                requests.append(Request(
                    request_key=f"ppi:month:{board}:{ym}",
                    url=f"https://top.100ppi.com/zdb/detail-month-{ym}-{board}.html",
                    label=f"board{board}-{ym}", cacheable=True))
                cursor = (cursor.replace(year=cursor.year + 1, month=1)
                          if cursor.month == 12 else cursor.replace(month=cursor.month + 1))

        if cfg.get("board") is None and not sf_name and not ppid:
            raise ParseError(f"{self.series_key}: config plans no requests at all "
                             f"(needs at least one of board/sf_name/ppid)")
        # A monthly-only series legitimately plans nothing on a short daily window.
        return requests

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        kind = response.request.request_key.split(":", 2)[1]
        if kind in {"news", "news_article"}:
            from .ppi_benchmark_history import parse_article, parse_listing
            return (parse_article if kind == "news_article" else parse_listing)(response, window, cfg)
        if kind == "graph":
            return self._parse_graph(response.body, cfg)
        text = response.body.decode(cfg.get("encoding", "utf-8"), errors="replace")
        rows = _ROW.findall(text)
        if kind == "day":
            if not rows:
                raise ParseError(f"{self.series_key}: no <tr> rows in board payload")
            return self._parse_day(text, rows, cfg)
        if kind == "sf":
            return self._parse_sf(text, rows, cfg)
        if kind == "month":
            return self._parse_month(text, rows, cfg)
        raise ParseError(f"{self.series_key}: unrecognised request kind {kind!r}")

    def follow(self, response: Response, window: Window, cfg: SourceConfig):
        if response.request.request_key.startswith("ppi:news:"):
            from .ppi_benchmark_history import follow_listing
            return follow_listing(response, window, cfg)
        return []

    # ------------------------------------------------------------------- day
    def _parse_day(self, text: str, rows: list[str], cfg: SourceConfig) -> ParsedBatch:
        commodity = cfg["commodity"]
        names = self._names(cfg)
        year = self._year_from_title(text)

        header = self._cells(rows[0])
        # Header shape: 商品 | 行业 | <d-1>价格 | <d0>价格 | 单位 | 日涨跌 | 同比涨跌
        date_columns: list[tuple[int, date]] = []
        for index, cell in enumerate(header):
            if match := _COL_DATE.search(cell):
                month, day = int(match.group(1)), int(match.group(2))
                date_columns.append((index, self._resolve(year, month, day)))
        if not date_columns:
            raise ParseError(f"{self.series_key}: no date columns in header {header!r}")

        observations: list[Obs] = []
        found = False
        for line, row in enumerate(rows[1:], start=2):
            cells = self._cells(row)
            if not cells or cells[0] not in names:
                continue
            found = True
            unit = cells[4] if len(cells) > 4 else ""
            for index, obs_date in date_columns:
                if index >= len(cells):
                    continue
                raw = cells[index].strip()
                if raw in _NULL_TOKENS:
                    observations.append(Obs(obs_date, None, raw, status="no_quote",
                                            locator=f"row={line}:col={index}"))
                    continue
                observations.append(Obs(
                    obs_date, self._decimal(raw, f"row={line}:col={index}"), raw,
                    unit=self._unit(unit), currency=self._currency(unit),
                    locator=f"row={line}:col={index}"))
            break

        if not found:
            raise ParseError(
                f"{self.series_key}: commodity {commodity!r} not present on board "
                f"{cfg['board']} ({len(rows) - 1} rows scanned)")
        dates = [o.obs_date for o in observations]
        coverage = (Coverage(min(dates), max(dates), basis="payload"),) if dates else ()
        return ParsedBatch(tuple(observations), coverage)

    # -------------------------------------------------------------------- sf
    def _parse_sf(self, text: str, rows: list[str], cfg: SourceConfig) -> ParsedBatch:
        """One 现期表 day: 商品 | 现货 | nearest contract | main contract ...

        The commodity being absent is history, not an error: each commodity joins the
        table only once its futures list (苯乙烯 in 2019, 纯苯 in 2025...). Weekends and
        holidays serve no page or an empty shell.
        """
        title = _TITLE_DAY.search(text)
        if title is None or not rows:
            return ParsedBatch(())
        obs_date = self._resolve(int(title.group(1)), int(title.group(2)),
                                 int(title.group(3)))
        wanted = cfg["sf_name"]
        for line, row in enumerate(rows, start=1):
            cells = self._cells(row)
            # Only rows of the actual price table qualify: 商品|现货|合约|价格|价差|%.
            # Sidebar news lists reuse commodity names in 2-cell rows and must not match.
            if len(cells) < 5 or cells[0] != wanted:
                continue
            raw = cells[1].strip()
            locator = f"sf:row={line}"
            if raw in _NULL_TOKENS:
                obs = Obs(obs_date, None, raw, status="no_quote", locator=locator)
            else:
                # The 现期表 prints everything in 元/吨 (its own header says so).
                obs = Obs(obs_date, self._decimal(raw, locator), raw,
                          unit="CNY/MT", currency="CNY", locator=locator)
            return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))
        return ParsedBatch(())

    # ------------------------------------------------------------------ graph
    def _parse_graph(self, body: bytes, cfg: SourceConfig) -> ParsedBatch:
        """The chart feed: Dean-Edwards-packed echarts options with ~92 daily points."""
        text = body.decode("utf-8", errors="replace")
        packed = _PACKED.search(text)
        if packed is None:
            raise ParseError(f"{self.series_key}: chart payload has no packed script "
                             f"({len(body)} bytes)")
        unpacked = self._unpack(packed.group("p"), int(packed.group("a")),
                                int(packed.group("c")), packed.group("k").split("|"))
        dates = re.findall(r"\d{4}-\d{2}-\d{2}", unpacked)
        series = re.search(r"series.*?data\s*:\s*\[(?P<nums>[-\d.,\s]+)\]", unpacked, re.S)
        if not dates or series is None:
            raise ParseError(f"{self.series_key}: unpacked chart has no date/value arrays")
        values = [v.strip() for v in series.group("nums").split(",") if v.strip()]
        if len(values) != len(dates):
            raise ParseError(f"{self.series_key}: chart has {len(dates)} dates but "
                             f"{len(values)} values")
        observations: list[Obs] = []
        for index, (day_text, raw) in enumerate(zip(dates, values, strict=True)):
            obs_date = date.fromisoformat(day_text)
            locator = f"graph[{index}]"
            if raw in _NULL_TOKENS or raw.lower() == "null":
                observations.append(Obs(obs_date, None, raw, status="no_quote",
                                        locator=locator))
                continue
            observations.append(Obs(obs_date, self._decimal(raw, locator), raw,
                                    locator=locator))
        dates_d = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates_d), max(dates_d), basis="payload"),))

    @staticmethod
    def _unpack(p: str, a: int, c: int, k: list[str]) -> str:
        """Reverse the Dean Edwards packer (a dictionary substitution, not encryption)."""
        def encode(number: int) -> str:
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            out = ""
            while True:
                digit = number % a
                out = (chr(digit + 29) if digit > 35 else digits[digit]) + out
                number //= a
                if number == 0:
                    return out
        for index in range(c - 1, -1, -1):
            if k[index]:
                p = re.sub(r"\b" + re.escape(encode(index)) + r"\b", k[index], p)
        return p.replace("\\'", "'")

    # ------------------------------------------------------------------ month
    def _parse_month(self, text: str, rows: list[str], cfg: SourceConfig) -> ParsedBatch:
        """One archived month; stores the 月末 (month-end) value under point_key YYYY-MM.

        Absence is history here too: the 化工 board had ~74 commodities in 2018 against
        ~326 today. Pre-2018 URLs serve an empty shell, which is an empty batch.
        """
        title = _TITLE_MONTH.search(text)
        if not rows or title is None:
            return ParsedBatch(())
        year, month = int(title.group(1)), int(title.group(2))
        anchor = date(year, month, 1)
        point_key = f"{year:04d}-{month:02d}"

        header = self._cells(rows[0])
        try:
            value_col = header.index("月末价格")
        except ValueError:
            raise ParseError(f"{self.series_key}: monthly header has no 月末价格 "
                             f"column: {header!r}") from None

        names = self._names(cfg)
        for line, row in enumerate(rows[1:], start=2):
            cells = self._cells(row)
            if not cells or cells[0] not in names:
                continue
            unit = cells[4] if len(cells) > 4 else ""
            raw = cells[value_col].strip() if value_col < len(cells) else ""
            locator = f"month:row={line}:col={value_col}"
            if raw in _NULL_TOKENS:
                obs = Obs(anchor, None, raw, point_key=point_key, status="no_quote",
                          locator=locator)
            else:
                obs = Obs(anchor, self._decimal(raw, locator), raw, point_key=point_key,
                          unit=self._unit(unit), currency=self._currency(unit),
                          locator=locator)
            return ParsedBatch((obs,), (Coverage(anchor, anchor, basis="payload"),))
        return ParsedBatch(())

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _names(cfg: SourceConfig) -> frozenset[str]:
        """Row names that identify this commodity: the current one plus older aliases."""
        return frozenset([cfg["commodity"], *cfg.get("aliases", ())])

    @staticmethod
    def _sf_since(cfg: SourceConfig) -> date | None:
        """The 现期表 join date; tomllib yields a date for a bare key, str if quoted."""
        raw = cfg.get("sf_since")
        if raw is None or isinstance(raw, date):
            return raw
        return date.fromisoformat(str(raw))

    def _decimal(self, raw: str, locator: str) -> Decimal:
        try:
            return Decimal(raw.replace(",", ""))
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: {locator}: unparseable value {raw!r}") from None

    @staticmethod
    def _cells(row: str) -> list[str]:
        out = []
        for cell in _CELL.findall(row):
            clean = html.unescape(_TAG.sub("", cell)).strip()
            out.append(re.sub(r"\s+", " ", clean))
        return out

    @staticmethod
    def _year_from_title(text: str) -> int:
        """The board's own title carries the year; the column headers do not."""
        if match := _TITLE_DAY.search(text):
            return int(match.group(1))
        raise ParseError("board payload has no '(YYYY年M月D日)' title to take the year from")

    @staticmethod
    def _resolve(year: int, month: int, day: int) -> date:
        """Handle the year boundary: a January board shows a December column."""
        try:
            return date(year, month, day)
        except ValueError:
            raise ParseError(f"invalid board date {year}-{month}-{day}") from None

    @staticmethod
    def _unit(raw: str) -> str:
        return {"元/吨": "CNY/MT", "美元/吨": "USD/MT", "美元/桶": "USD/bbl",
                "元/桶": "CNY/bbl"}.get(raw, raw)

    @staticmethod
    def _currency(raw: str) -> str:
        return "USD" if raw.startswith("美元") else "CNY"
