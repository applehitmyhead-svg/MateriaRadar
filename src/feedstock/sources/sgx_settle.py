"""SGX derivatives daily settlement — api.sgx.com, one monthly contract's history.

The Singapore Exchange serves an anonymous JSON endpoint (no key, no cookie):
GET /derivatives/v1.0/history/symbol/{SYMBOL} returns every daily settlement that
contract has ever carried. A monthly energy contract's symbol is ROOT + month-code +
two-digit year, e.g. 1MF + Q + 26 = "1MFQ26" (the Aug-2026 delivery of the "Platts
Singapore FO 180cst Index Futures", product 1MF, 1,000 mt, USD/MT, cash-settled).

Front-month stitch: a contract is the PROMPT (front) month only during its own delivery
month, so plan() asks for one contract per calendar month in the window and parse() keeps
only the records whose record-date falls in that contract's delivery month. Concatenated
across months this is a continuous daily front-month settlement — the exchange-published
number that IS Singapore 180 HSFO. (1MF cash-settles to the mean of the Platts FOB
Singapore HSFO 180 assessment: the settlement datum is exchange-published and free to use,
but its basis is Platts-derived — the same footing as any Brent/WTI futures settlement.)

Verified live 2026-08-31: 1MFQ26 delivery-month settlements 2026-08 ran $577-585/MT;
front-month depth confirmed back to 2018-01 (partial) / 2019-01 (full).

Config:
    contract    the SGX product root, default "1MF" (Singapore FO 180cst)
    data_start  earliest month to request, default "2018-01" (API history floor)

Settlements are marked daily even on zero-volume days, so every trading day has a value;
weekend/holiday gaps are simply absent (no withdrawal, same as the Yahoo daily channel).
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://api.sgx.com/derivatives/v1.0/history/symbol/"
_HEADERS = {
    "Referer": "https://www.sgx.com/",
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
}
# CME/ICE-style delivery-month codes.
_CODE = "FGHJKMNQUVXZ"                         # index 0..11 => month 1..12
_MONTH = {c: i + 1 for i, c in enumerate(_CODE)}
_DATA_START = date(2018, 1, 1)                 # api history floor (2018-01 partial)


def _sym(root: str, year: int, month: int) -> str:
    return f"{root}{_CODE[month - 1]}{year % 100:02d}"


class SgxSettle:
    """One SGX monthly contract root as a continuous front-month daily settlement."""

    name = "sgx_settle"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        root = str(cfg.get("contract", "1MF")).strip()
        if not root:
            raise ParseError(f"{self.series_key}: contract root is empty")
        floor = _DATA_START
        if raw := cfg.get("data_start"):
            floor = date.fromisoformat(f"{raw}-01" if len(str(raw)) == 7 else str(raw))

        start = max(window.start, floor)
        # One request per calendar month; a contract is front only in its delivery month.
        cur = (window.end.year, window.end.month)          # the still-updating front month
        requests: list[Request] = []
        y, m = start.year, start.month
        while (y, m) <= (window.end.year, window.end.month):
            sym = _sym(root, y, m)
            requests.append(Request(
                request_key=f"sgx:{root}:{y:04d}{m:02d}",
                url=f"{_URL}{sym}", headers=dict(_HEADERS),
                label=sym,
                cacheable=(y, m) < cur,                    # past months immutable; front live
            ))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        return requests

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ParseError(f"{self.series_key}: response is not JSON "
                             f"({len(response.body)} bytes): {exc}") from None
        data = payload.get("data")
        if data is None:
            raise ParseError(f"{self.series_key}: JSON has no 'data' "
                             f"(keys: {sorted(payload)[:8]})")
        if not data:
            return ParsedBatch(())                          # month not listed / no history yet

        symbol = str(data[0].get("symbol", "")).strip()
        try:
            code, yy = symbol[len(str(cfg.get("contract", "1MF"))):][:1], symbol[-2:]
            deliv_month, deliv_year = _MONTH[code], 2000 + int(yy)
        except (KeyError, ValueError):
            raise ParseError(f"{self.series_key}: cannot decode delivery month from "
                             f"symbol {symbol!r}") from None

        decimals = int(cfg.get("decimals", 2))
        quantum = Decimal(1).scaleb(-decimals)
        observations: list[Obs] = []
        for line, rec in enumerate(data):
            rd = str(rec.get("record-date", "")).strip()
            try:
                obs_date = date.fromisoformat(rd)
            except ValueError:
                raise ParseError(f"{self.series_key}: bad record-date {rd!r} "
                                 f"at row {line} of {symbol}") from None
            if (obs_date.year, obs_date.month) != (deliv_year, deliv_month):
                continue                                    # a back-month settlement — skip
            settle = rec.get("daily-settlement-price")
            if settle in (None, "", 0, 0.0):
                continue                                    # unsettled / placeholder
            try:
                value = Decimal(str(settle)).quantize(quantum)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: unparseable settlement "
                                 f"{settle!r} on {rd}") from None
            observations.append(Obs(
                obs_date, value, symbol, unit="USD/MT", currency="USD",
                locator=f"sgx:{symbol}:{rd}"))

        if not observations:
            return ParsedBatch(())
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))
