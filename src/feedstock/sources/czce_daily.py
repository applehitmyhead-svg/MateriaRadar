"""CZCE 郑州商品交易所 daily settlement files.

The cleanest source in the project: one static pipe-delimited .txt per trading day, no
anti-bot, no session. (The .htm sibling returns 412 — the .txt does not.)

  https://www.czce.com.cn/cn/DFSStaticFiles/Future/{YYYY}/{YYYYMMDD}/FutureDataDaily.txt

Header: 合约代码|昨结算|今开盘|最高价|最低价|今收盘|今结算|涨跌1|涨跌2|成交量(手)|持仓量|增减量|成交额(万元)|交割结算价

Contract codes carry an absolute delivery month (MA610 = methanol, Oct 2026), so each
contract maps to a point_key of 'YYYY-MM'. That is what keeps a rolling front-month series
from silently splicing two different contracts into one history.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_FIELDS = {
    "settle": 6,      # 今结算
    "close": 5,       # 今收盘
    "open": 2,        # 今开盘
    "high": 3,        # 最高价
    "low": 4,         # 最低价
    "prev_settle": 1, # 昨结算
}


class CzceDaily:
    """Reads one product's contracts out of a CZCE daily settlement file."""

    name = "czce_daily"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        """One request per calendar day in the window.

        Weekends are skipped here; public holidays still 404 and the engine treats a 404
        on this source as 'no data for that day', not a failure.
        """
        requests: list[Request] = []
        day = window.start
        while day <= window.end:
            if day.weekday() < 5:  # Mon-Fri
                stamp = day.strftime("%Y%m%d")
                url = (f"https://www.czce.com.cn/cn/DFSStaticFiles/Future/"
                       f"{day.year}/{stamp}/FutureDataDaily.txt")
                requests.append(Request(request_key=f"czce:{stamp}", url=url,
                                        label=stamp, cacheable=True))
            day += timedelta(days=1)
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        # Files before ~2020 are GBK; later ones UTF-8. Try strict UTF-8 first and fall
        # back, rather than decoding GBK bytes as UTF-8-with-replacement, which would
        # quietly mangle the header line we take the session date from.
        try:
            text = response.body.decode("utf-8")
        except UnicodeDecodeError:
            text = response.body.decode("gbk", errors="replace")
        product = str(cfg["product"]).upper()          # 'MA', 'TA', 'SA'
        field = cfg.get("field", "settle")
        if field not in _FIELDS:
            raise ParseError(f"{self.series_key}: unknown field {field!r}; "
                             f"expected one of {sorted(_FIELDS)}")
        column = _FIELDS[field]

        obs_date = self._date_from_title(text)
        contracts = cfg.get("contracts")               # None => every contract for the product

        observations: list[Obs] = []
        seen: set[str] = set()
        for lineno, line in enumerate(text.splitlines(), start=1):
            if "|" not in line:
                continue
            cells = [c.strip() for c in line.split("|")]
            code = cells[0]
            if not code.startswith(product):
                continue
            suffix = code[len(product):]
            if not suffix.isdigit() or len(suffix) != 3:
                continue                                # skip 小计/合计 and other products
            if contracts and code not in contracts:
                continue
            if column >= len(cells):
                raise ParseError(f"{self.series_key}: line {lineno}: only {len(cells)} columns")

            point_key = self._delivery_month(suffix, obs_date)
            if point_key in seen:
                if cfg.get("on_duplicate", "error") == "error":
                    raise ParseError(f"{self.series_key}: duplicate contract {code}")
                observations = [o for o in observations if o.point_key != point_key]
            seen.add(point_key)

            raw = cells[column]
            if not raw or (raw in {"-", "0.00"} and field == "settle" and cells[9] in {"0", ""}):
                observations.append(Obs(obs_date, None, raw, point_key=point_key,
                                        status="no_quote", locator=f"line={lineno}"))
                continue
            try:
                value = Decimal(raw.replace(",", ""))
            except InvalidOperation:
                raise ParseError(
                    f"{self.series_key}: line {lineno}: unparseable {field} {raw!r} for {code}"
                ) from None
            observations.append(Obs(
                obs_date, value, raw, point_key=point_key,
                unit=cfg.get("unit", "CNY/MT"), currency="CNY",
                locator=f"line={lineno}:{code}",
            ))

        if not observations:
            raise ParseError(f"{self.series_key}: no {product} contracts in the {obs_date} file")

        return ParsedBatch(tuple(observations),
                           (Coverage(obs_date, obs_date, basis="payload"),))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _date_from_title(text: str) -> date:
        """First line: '郑州商品交易所期货每日行情表(2026-08-25)'."""
        head = text.splitlines()[0] if text.splitlines() else ""
        start = head.find("(")
        end = head.find(")")
        if start == -1 or end == -1:
            raise ParseError(f"CZCE file has no '(YYYY-MM-DD)' header; got {head[:80]!r}")
        try:
            return date.fromisoformat(head[start + 1:end].strip())
        except ValueError:
            raise ParseError(f"CZCE header date unparseable: {head[start:end + 1]!r}") from None

    @staticmethod
    def _delivery_month(suffix: str, obs_date: date) -> str:
        """'610' -> '2026-10'. The leading digit is the year within the current decade.

        Resolved against the observation date so a contract more than five years out rolls
        into the next decade rather than silently landing in the past.
        """
        year_digit, month = int(suffix[0]), int(suffix[1:])
        if not 1 <= month <= 12:
            raise ParseError(f"CZCE contract month out of range: {suffix!r}")
        decade = obs_date.year - obs_date.year % 10
        year = decade + year_digit
        # A delivery month cannot precede the session that traded it — that contract has
        # already expired. Compare year AND month: comparing years alone resolves '512'
        # seen in Aug 2026 to a dead 2025-12 instead of 2035-12. The contract expiring in
        # the current month is still live, so the comparison is strict.
        if (year, month) < (obs_date.year, obs_date.month):
            year += 10
        return f"{year:04d}-{month:02d}"
