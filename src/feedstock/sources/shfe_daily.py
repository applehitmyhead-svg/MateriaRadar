"""SHFE 上期所 and INE 上海国际能源中心 daily settlement files.

Both exchanges run the same platform and serve the same JSON shape, so one adapter covers
both and `exchange` selects the host:

  https://www.shfe.com.cn/data/tradedata/future/dailydata/kx{YYYYMMDD}.dat
  https://www.ine.com.cn/data/tradedata/future/dailydata/kx{YYYYMMDD}.dat

(Note the path changed from the older /data/dailydata/kx/ form, which now 404s for every
date including historical ones.)

Rows live in `o_curinstrument`. Three kinds of row are NOT contracts and are skipped:
  * DELIVERYMONTH '小计'  — per-product subtotal
  * PRODUCTID   '总计'    — grand total
  * PRODUCTID   'sc_tas'  — Trade-At-Settlement, a distinct instrument from 'sc_f'
Matching PRODUCTID exactly against '{product}_f' excludes all three by construction.

DELIVERYMONTH is four digits, 'YYMM' ('2609' -> 2026-09) — unlike CZCE's three-digit form.

The SHFE file is a superset that also carries INE's products, but INE products are
configured against the INE host anyway: it is their authoritative publisher, and the
aggregation is a convenience we should not depend on.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_HOSTS = {"shfe": "www.shfe.com.cn", "ine": "www.ine.com.cn"}

_FIELDS = {
    "settle": "SETTLEMENTPRICE",
    "close": "CLOSEPRICE",
    "open": "OPENPRICE",
    "high": "HIGHESTPRICE",
    "low": "LOWESTPRICE",
    "prev_settle": "PRESETTLEMENTPRICE",
}


class ShfeDaily:
    """Reads one product's contracts out of an SHFE or INE daily file."""

    name = "shfe_daily"
    parser_version = "2"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        """One request per weekday in the window.

        Holidays 404, which the engine records as 'no session' rather than a failure. The
        window never extends past today in the series timezone, so the placeholder file
        the exchange publishes for the next trading day is not requested.
        """
        exchange = str(cfg.get("exchange", "shfe")).lower()
        if exchange not in _HOSTS:
            raise ParseError(f"{self.series_key}: unknown exchange {exchange!r}; "
                             f"expected one of {sorted(_HOSTS)}")
        host = _HOSTS[exchange]

        requests: list[Request] = []
        day = window.start
        while day <= window.end:
            if day.weekday() < 5:
                stamp = day.strftime("%Y%m%d")
                requests.append(Request(
                    request_key=f"{exchange}:{stamp}",
                    url=f"https://{host}/data/tradedata/future/dailydata/kx{stamp}.dat",
                    label=stamp, cacheable=True,
                ))
            day += timedelta(days=1)
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON: {exc}") from None

        rows = payload.get("o_curinstrument")
        if rows is None:
            raise ParseError(f"{self.series_key}: payload has no 'o_curinstrument' "
                             f"(keys: {sorted(payload)[:8]})")

        obs_date = self._report_date(payload)
        if obs_date is None:
            # Some archived files (holiday stubs, partial re-publishes) carry an empty
            # or malformed report_date. That is a bad file, not a bad series: skip it
            # with a warning rather than failing the whole (possibly multi-year) window.
            return ParsedBatch((), warnings=(
                f"{self.series_key}: unusable report_date in payload — file skipped",))
        product = str(cfg["product"]).lower()
        wanted = f"{product}_f"
        field = str(cfg.get("field", "settle"))
        if field not in _FIELDS:
            raise ParseError(f"{self.series_key}: unknown field {field!r}; "
                             f"expected one of {sorted(_FIELDS)}")
        column = _FIELDS[field]
        contracts = cfg.get("contracts")
        unit = cfg.get("unit", "")
        currency = cfg.get("currency", "CNY")

        observations: list[Obs] = []
        seen: set[str] = set()
        matched = 0
        for index, row in enumerate(rows):
            if str(row.get("PRODUCTID", "")).strip() != wanted:
                continue
            delivery = str(row.get("DELIVERYMONTH", "")).strip()
            if not delivery.isdigit():
                continue                     # 小计 subtotal, or the blank trailing row
            matched += 1
            point_key = self._delivery_month(delivery)
            if contracts and point_key not in contracts:
                continue
            if point_key in seen:
                if cfg.get("on_duplicate", "error") == "error":
                    raise ParseError(
                        f"{self.series_key}: duplicate contract {wanted} {point_key}")
                observations = [o for o in observations if o.point_key != point_key]
            seen.add(point_key)

            raw = row.get(column, "")
            locator = f"$.o_curinstrument[{index}].{column}"
            value = self._decimal(raw)
            if value is None:
                # Settlement is published after the close; an empty field earlier in the
                # day is genuinely "no price yet", and the later fetch that fills it in
                # becomes an honest revision rather than a silently rewritten row.
                observations.append(Obs(obs_date, None, str(raw), point_key=point_key,
                                        status="no_quote", locator=locator))
                continue
            observations.append(Obs(
                obs_date, value, str(raw), point_key=point_key,
                high=self._decimal(row.get("HIGHESTPRICE")),
                low=self._decimal(row.get("LOWESTPRICE")),
                unit=unit, currency=currency, locator=locator,
            ))

        if not matched:
            # Absence is history, not an error: fuel oil (fu) was delisted and only
            # relisted on 2018-07-16, so mid-2018 files genuinely lack it. A typo'd
            # product yields no_data on every file, which `status` makes visible.
            return ParsedBatch(())
        if not observations:
            return ParsedBatch(())
        return ParsedBatch(tuple(observations),
                           (Coverage(obs_date, obs_date, basis="payload"),))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _report_date(payload: dict) -> date | None:
        """Trust the date the file states about itself, not the one we asked for.

        Returns None for an empty/malformed value (seen on some archived holiday-stub
        files) so the caller can skip just that file instead of failing the series.
        """
        raw = str(payload.get("report_date", "")).strip()
        if len(raw) != 8 or not raw.isdigit():
            return None
        try:
            return date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))
        except ValueError:
            return None

    @staticmethod
    def _delivery_month(delivery: str) -> str:
        """'2609' -> '2026-09'. Four digits here, unlike CZCE's three."""
        if len(delivery) != 4:
            raise ParseError(f"unexpected DELIVERYMONTH {delivery!r}; expected 'YYMM'")
        year, month = 2000 + int(delivery[:2]), int(delivery[2:])
        if not 1 <= month <= 12:
            raise ParseError(f"DELIVERYMONTH month out of range: {delivery!r}")
        return f"{year:04d}-{month:02d}"

    @staticmethod
    def _decimal(raw: object) -> Decimal | None:
        """Empty string and 0-for-untraded both mean 'no price', not a value of zero."""
        if raw is None:
            return None
        text = str(raw).strip().replace(",", "")
        if not text or text in {"-", "0", "0.0", "0.00"}:
            return None
        try:
            return Decimal(text)
        except InvalidOperation:
            raise ParseError(f"unparseable numeric {raw!r}") from None
