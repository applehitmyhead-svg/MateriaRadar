"""Japan Customs 税関別品別国別表 — LAB imports by customs district, from e-Stat files.

UN Comtrade gives Japan only at the national level. Japan Customs (財務省貿易統計), served
through e-Stat, publishes the same trade at **customs-district** granularity — one CSV per
district per month — which is what lets us separate Kanto (Tokyo + Yokohama) from Kansai
(Osaka + Kobe). The files are free and need no API key.

Access is via the stable file-download endpoint:
    https://www.e-stat.go.jp/stat-search/file-download?statInfId={id}&fileKind=1
The opaque `statInfId` changes with each release. Current releases are discovered from
the official HTML dataset listing, matching the year, import direction and exact district.
Past-year ids remain pinned for reproducible historical requests. Both steps are public.

Each district file for year Y carries that year's Jan..latest monthly columns, so ONE file
yields up to twelve monthly observations. Layout (0-indexed, comma-separated, Shift-JIS):
    0 Exp/Imp  1 Year  2 Custom  3 HS(9-digit, quoted)  4 Country  5 Unit1  6 Unit2
    7..9 Quantity1/Quantity2/Value for the year, then the same triple per month Jan..Dec.
Quantity2 is the weight in KG; Value is in THOUSAND yen (千円).

LAB's 9-digit code changed at a 2020 reclassification: it was 381700000 (the whole 3817
line) through ~March 2020, then split, with alkylbenzene becoming 381700100 from ~April 2020
(the exact cutover month varies by country but the two codes never both carry a country in
the same month, so accepting both never double-counts). Hence `hs` may be a LIST of codes;
for Japan LAB use ["381700000", "381700100"].

One observation per month: value = weight-weighted unit value in JPY/MT over source-country
flows of at least `min_shipment_kg` (sub-20t flows are samples — the same rule the customs
series use). high/low are the extreme source-country unit values, value_raw = "<t>t/n=<n>".
The unit-value spread across sources is meaningful here: the pricey small flows are HAB
(heavy alkylbenzene, transformer-oil grade), not commodity LAB — read by source, not blended.
"""

from __future__ import annotations

import csv
import html
import io
import re
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://www.e-stat.go.jp/stat-search/file-download?statInfId={sid}&fileKind=1"
_LISTING = ("https://www.e-stat.go.jp/stat-search/files?layout=dataset&cycle=1&toukei=00350300"
            "&tstat=000001013143&tclass1=000001013229&tclass2=000001013231&year={year}0")
_PORTS = {"tokyo": ("東京", "100"), "yokohama": ("横浜", "200"),
          "osaka": ("大阪", "400"), "kobe": ("神戸", "300")}


class EstatCustoms:
    """One Japan customs district's LAB import unit value, monthly, from e-Stat CSVs."""

    name = "estat_customs"
    parser_version = "3"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        port = str(cfg["port"])
        ids = cfg["ids"]                      # {year(str): statInfId(str)}; from config, no I/O
        requests = []
        for year in range(window.start.year, window.end.year + 1):
            if cfg.get("discover_current") and year == window.end.year:
                requests.append(Request(f"estat:list:{port}:{year}", _LISTING.format(year=year),
                                        label=f"estat-list-{port}-{year}", cacheable=False))
                continue
            sid = ids.get(str(year))
            if not sid:                       # year not harvested — history, not an error
                continue
            requests.append(Request(
                request_key=f"estat:{port}:{year}",   # stable cursor key; the id lives in the url
                url=_URL.format(sid=sid),
                label=f"{port}-{year}", cacheable=True,
            ))
        return requests

    def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]:
        if not response.request.request_key.startswith("estat:list:"):
            return []
        port = str(cfg["port"])
        if port not in _PORTS:
            raise ParseError("Unknown Japan Customs district")
        year = int(response.request.request_key.rsplit(":", 1)[1])
        name = _PORTS[port][0]
        text = response.body.decode("utf8")
        matches = []
        for card in re.findall(r"<article\b[^>]*>(.*?)</article>", text, re.S):
            title = html.unescape(re.sub("<[^>]+>", " ", card))
            # Exact port name excludes e.g. Tokyo (other districts).
            pattern = rf"{year}年(\d{{1,2}})月分\s+税関別品別国別表\s*\(輸入[^)]*\)\s*{name}\s*$"
            month = re.search(pattern, title.strip())
            sid = re.search(r"file-download\?statInfId=(\d+)&(?:amp;)?fileKind=1", card)
            if month and sid:
                matches.append((int(month[1]), sid[1]))
        if not matches:
            raise ParseError("Japan Customs listing has no matching current district import CSV")
        month, sid = max(matches)
        return [Request(f"estat:{port}:{year}:{sid}", _URL.format(sid=sid),
                        label=f"{port}-{year}-{month:02d}", cacheable=True)]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        if response.request.request_key.startswith("estat:list:"):
            return ParsedBatch(())
        port = str(cfg["port"])
        hs_cfg = cfg.get("hs", "381700100")
        hs_set = {str(hs_cfg)} if isinstance(hs_cfg, str) else {str(h) for h in hs_cfg}
        min_kg = Decimal(str(cfg.get("min_shipment_kg", 20000)))
        try:
            text = response.body.decode(cfg.get("encoding", "shift_jis"))
        except UnicodeDecodeError:
            raise ParseError("Japan Customs CSV encoding changed") from None

        lines = text.splitlines()
        if not lines or not lines[0].startswith("Exp"):
            raise ParseError(f"{self.series_key}: unexpected e-Stat CSV header "
                             f"{lines[0][:40] if lines else '<empty>'!r}")

        # month -> [(kg, thousand_yen)] over source countries
        monthly: dict[int, list[tuple[Decimal, Decimal]]] = defaultdict(list)
        year: int | None = None
        seen = set()
        for cols in csv.reader(io.StringIO(text)):
            if not cols or cols[0].startswith("Exp"):
                continue
            if len(cols) < 46:
                raise ParseError("Japan Customs monthly CSV columns missing")
            if cols[3].strip().strip("'") not in hs_set:
                continue
            if cols[0].strip() != "2" or cols[2].strip() != _PORTS[port][1]:
                raise ParseError("Japan Customs CSV trade direction/district mismatch")
            if cols[6].strip() != "KG":
                raise ParseError("Japan Customs quantity is not net kilograms")
            identity = tuple(cols[:5])
            if identity in seen:
                raise ParseError("Japan Customs duplicate country/product rows")
            seen.add(identity)
            try:
                row_year = int(cols[1])
            except ValueError:
                raise ParseError(f"{self.series_key}: bad Year {cols[1]!r}") from None
            if year is not None and year != row_year:
                raise ParseError("Japan Customs CSV mixes years")
            year = row_year
            if cols[4].strip() in {"0", "000"}:
                continue
            for month in range(1, 13):
                kg_text, val_text = cols[8 + 3 * month], cols[9 + 3 * month]
                try:
                    kg, val = Decimal(kg_text), Decimal(val_text)
                except InvalidOperation:
                    continue
                if not kg.is_finite() or not val.is_finite() or kg < 0 or val < 0:
                    raise ParseError("Japan Customs invalid net weight/value")
                if kg >= min_kg and val > 0:
                    monthly[month].append((kg, val))

        if year is None or not monthly:
            return ParsedBatch(())            # HS absent this file — history, not error

        observations = []
        for month in sorted(monthly):
            flows = monthly[month]
            total_kg = sum(k for k, _ in flows)
            total_val = sum(v for _, v in flows)          # thousand yen
            unit_prices = sorted(v * 1000000 / k for k, v in flows)
            weighted = (total_val * 1000000 / total_kg).quantize(Decimal(1), rounding=ROUND_HALF_UP)
            obs_date = date(year, month, 1)
            observations.append(Obs(
                obs_date, weighted,
                value_raw=f"{total_kg / 1000:.1f}t/n={len(flows)}",
                point_key=f"{year:04d}-{month:02d}",
                high=unit_prices[-1].quantize(Decimal(1), rounding=ROUND_HALF_UP),
                low=unit_prices[0].quantize(Decimal(1), rounding=ROUND_HALF_UP),
                unit="JPY/MT", currency="JPY",
                locator=f"estat:{port}:{year:04d}-{month:02d}; flow=import; basis=CIF; "
                        f"JPY_thousand={total_val}; net_kg={total_kg}; countries={len(flows)}",
            ))
        days = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(days), max(days), basis="payload"),))
