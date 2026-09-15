"""US Census monthly HS trade unit values; a user-supplied API key is required.

Import value is General Imports CIF, export value is FAS (not FOB). Quantities
must explicitly be kilograms; gross shipping weight is never substituted.
"""
from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from ..errors import ParseError
from ..model import Obs, ParsedBatch, Request


class CensusTrade:
    name = "census_trade"
    parser_version = "1"

    def __init__(self, series_key, cfg):
        self.series_key, self.cfg = series_key, cfg

    @staticmethod
    def _fields(cfg):
        if cfg["flow"] == "import":
            return "imports", "I_COMMODITY", "GEN_CIF_MO", "GEN_QY1_MO", "CIF"
        if cfg["flow"] == "export":
            return "exports", "E_COMMODITY", "ALL_VAL_MO", "QTY_1_MO", "FAS"
        raise ParseError("Census trade flow must be import or export")

    def plan(self, window, cfg):
        flow, commodity, amount, quantity, _ = self._fields(cfg)
        hs = str(cfg["hs"])
        if not re.fullmatch(r"\d{6}|\d{10}", hs):
            raise ParseError("Census requires HS6 or HS10")
        key = cfg.secret(str(cfg.get("api_key_name", "census_api_key")))
        requests = []
        for year in range(max(2010, window.start.year), window.end.year + 1):
            params = {"get": ",".join((commodity, amount, quantity, "UNIT_QY1")),
                      "time": f"from {year}-01 to {year}-12", commodity: hs,
                      "CTY_CODE": str(cfg.get("partner", "0000")), "key": key}
            # The Census API specifies query-string keys. Engine._redact removes
            # this parameter before writing fetch URLs or replay metadata.
            requests.append(Request(f"census:{flow}:{hs}:{params['CTY_CODE']}:{year}",
                f"https://api.census.gov/data/timeseries/intltrade/{flow}/hs?" + urlencode(params),
                cacheable=False))
        return requests

    def parse(self, response, window, cfg):
        if response.status == 204:
            return ParsedBatch(())
        _, commodity, amount_field, quantity_field, basis = self._fields(cfg)
        try:
            payload = json.loads(response.body)
        except (ValueError, UnicodeDecodeError):
            raise ParseError("Census did not return JSON; check the API key and service status") from None
        if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
            raise ParseError("Census response schema changed")
        header = payload[0]
        required = {commodity, amount_field, quantity_field, "UNIT_QY1", "time", "CTY_CODE"}
        if not required.issubset(header) or len(set(header)) != len(header):
            raise ParseError("Census commodity/value/quantity metadata missing")
        obs, seen = [], set()
        for values in payload[1:]:
            if len(values) != len(header):
                raise ParseError("Census row width differs from its header")
            row = dict(zip(header, values, strict=True))
            if row[commodity] != str(cfg["hs"]) or row["CTY_CODE"] != str(cfg.get("partner", "0000")):
                raise ParseError("Census row does not match the requested commodity or partner")
            period = row["time"]
            if not isinstance(period, str) or not re.fullmatch(r"\d{4}-\d{2}", period):
                raise ParseError("Census period must be monthly")
            if period in seen:
                raise ParseError("Census returned overlapping trade scopes for a month")
            seen.add(period)
            day = date.fromisoformat(period + "-01")
            if not window.start <= day <= window.end:
                continue
            if row[quantity_field] in (None, "", "0") or row[amount_field] in (None, "", "0"):
                continue
            if str(row["UNIT_QY1"]).strip().upper() not in {"KG", "KGS"}:
                raise ParseError("Census quantity unit is not kilograms; no unit value calculated")
            try:
                amount, weight = Decimal(row[amount_field]), Decimal(row[quantity_field])
            except (InvalidOperation, TypeError):
                raise ParseError("Census invalid trade value or net quantity") from None
            if not amount.is_finite() or not weight.is_finite():
                raise ParseError("Census non-finite value or quantity")
            if amount <= 0 or weight <= 0:
                continue
            obs.append(Obs(day, amount / weight * 1000, f"{amount}/{weight}*1000", point_key=period,
                           unit="USD/MT", currency="USD",
                           locator=f"{period}; HS={cfg['hs']}; US; partner={row['CTY_CODE']}; {basis}; "
                                   f"{amount_field}={amount}; net_kg={weight}; flow={cfg['flow']}"))
        return ParsedBatch(tuple(obs))
