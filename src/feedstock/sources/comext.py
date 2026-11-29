"""Eurostat Comext monthly value / net mass, verified on DS-045409.

Every statistical dimension is checked; euro values divided by units of 100 kg
become EUR/MT with a factor of 10. Missing/confidential mass never yields zero.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from ..errors import ParseError
from ..model import Obs, ParsedBatch, Request

BASE = "https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409"


class Comext:
    name = "comext"
    parser_version = "3"

    def __init__(self, series_key, cfg):
        self.series_key, self.cfg = series_key, cfg

    def plan(self, window, cfg):
        requests = []
        for year in range(window.start.year, window.end.year + 1):
            params = {"lang": "EN", "freq": "M", "reporter": str(cfg.get("reporter", "EU27_2020")),
                      "partner": str(cfg.get("partner", "EXT_EU27_2020")), "product": str(cfg["hs"]),
                      "flow": "1" if cfg["flow"] == "import" else "2",
                      "indicators": ["VALUE_IN_EUROS", "QUANTITY_IN_100KG"],
                      "sinceTimePeriod": f"{year}-01", "untilTimePeriod": f"{year}-12"}
            if cfg.get("flow") not in ("import", "export") or not re.fullmatch(r"\d{6}|\d{8}", str(cfg["hs"])):
                raise ParseError("Comext requires an import/export flow and HS6/CN8 commodity code")
            requests.append(Request(f"comext:{params['reporter']}:{params['partner']}:{cfg['hs']}:{params['flow']}:{year}",
                                    BASE + "?" + urlencode(params, doseq=True), cacheable=False))
        return requests

    def parse(self, response, window, cfg):
        try:
            payload = json.loads(response.body, parse_float=Decimal)
        except (ValueError, UnicodeDecodeError):
            raise ParseError("Comext did not return JSON") from None
        if not isinstance(payload, dict) or payload.get("class") != "dataset" or payload.get("source") != "ESTAT":
            raise ParseError("Comext returned an error or asynchronous response, not a dataset")
        extension = payload.get("extension")
        if not isinstance(extension, dict) or str(extension.get("id", "")).upper() != "DS-045409":
            raise ParseError("Unexpected Comext dataset")
        dimensions = payload.get("id", [])
        sizes = payload.get("size", [])
        required = {"freq", "reporter", "partner", "product", "flow", "indicators", "time"}
        if (not isinstance(dimensions, list) or not all(isinstance(d, str) for d in dimensions)
                or not isinstance(sizes, list) or set(dimensions) != required or len(sizes) != len(dimensions)
                or len(dimensions) != len(required) or any(type(s) is not int or s < 0 for s in sizes)):
            raise ParseError("Comext dimension schema changed")
        expected = {"freq": "M", "reporter": str(cfg.get("reporter", "EU27_2020")),
                    "partner": str(cfg.get("partner", "EXT_EU27_2020")), "product": str(cfg["hs"]),
                    "flow": "1" if cfg["flow"] == "import" else "2"}
        indexes = []
        try:
            for d, size in zip(dimensions, sizes, strict=True):
                index = payload["dimension"][d]["category"]["index"]
                if isinstance(index, list) and all(isinstance(key, str) for key in index):
                    index = {key: i for i, key in enumerate(index)}
                if (not isinstance(index, dict) or len(index) != size
                        or any(type(i) is not int or not 0 <= i < size for i in index.values())
                        or len(set(index.values())) != size):
                    raise ParseError("Comext category indexes are inconsistent")
                if d in expected and set(index) != {expected[d]}:
                    raise ParseError(f"Comext {d} does not match the requested trade scope")
                if d == "indicators" and set(index) != {"VALUE_IN_EUROS", "QUANTITY_IN_100KG"}:
                    raise ParseError("Comext mass/value unit changed")
                indexes.append({position: key for key, position in index.items()})
        except (KeyError, TypeError):
            raise ParseError("Comext category metadata missing") from None
        cells = defaultdict(dict)
        values = payload.get("value", {})
        status = payload.get("status", {})
        if not isinstance(values, (list, dict)) or not isinstance(status, (list, dict)):
            raise ParseError("Comext observation values/status have invalid types")
        entries = enumerate(values) if isinstance(values, list) else values.items()
        for flat, value in entries:
            if value is None:
                continue
            try:
                index = int(flat)
            except (ValueError, TypeError):
                raise ParseError("Comext observation index is invalid") from None
            if index < 0:
                raise ParseError("Comext observation index outside dimensions")
            coords = {}
            for dimension, size, choices in reversed(list(zip(dimensions, sizes, indexes, strict=True))):
                if not size:
                    raise ParseError("Comext empty dimension has observations")
                coords[dimension] = choices[index % size]
                index //= size
            if index:
                raise ParseError("Comext observation index outside dimensions")
            flag = (status[int(flat)] if int(flat) < len(status) else "") if isinstance(status, list) else status.get(str(flat), "")
            if flag is not None and not isinstance(flag, str):
                raise ParseError("Comext observation flag is not text")
            cells[coords["time"]][coords["indicators"]] = (value, flag or "")
        obs = []
        for period, measures in sorted(cells.items()):
            if not re.fullmatch(r"\d{4}-\d{2}", period):
                raise ParseError("Comext period is not monthly")
            try:
                day = date.fromisoformat(period + "-01")
            except ValueError:
                raise ParseError("Comext invalid calendar month") from None
            if not window.start <= day <= window.end:
                continue
            amount, aflag = measures.get("VALUE_IN_EUROS", (None, ""))
            mass, mflag = measures.get("QUANTITY_IN_100KG", (None, ""))
            if amount is None or mass is None or any(f in aflag + mflag for f in "cnz"):
                continue
            try:
                amount, mass = Decimal(str(amount)), Decimal(str(mass))
            except InvalidOperation:
                raise ParseError("Comext non-numeric value or mass") from None
            if not amount.is_finite() or not mass.is_finite() or amount < 0 or mass < 0:
                raise ParseError("Comext non-finite value or mass")
            if amount <= 0 or mass <= 0:
                continue
            price = amount / mass * 10
            locator = (f"{period}; HS={cfg['hs']}; reporter={expected['reporter']}; partner={expected['partner']}; "
                       f"flow={cfg['flow']}; basis={'CIF' if cfg['flow'] == 'import' else 'FOB'}; "
                       f"EUR={amount}; net_100kg={mass}; flags={aflag}/{mflag}")
            obs.append(Obs(day, price, f"{amount}/{mass}*10", point_key=period,
                           unit="EUR/MT", currency="EUR", locator=locator))
        return ParsedBatch(tuple(obs))
