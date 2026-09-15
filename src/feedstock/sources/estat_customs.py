"""Japan Customs 税関別品別国別表 — LAB imports by customs district, from e-Stat files.

UN Comtrade gives Japan only at the national level. Japan Customs (財務省貿易統計), served
through e-Stat, publishes the same trade at **customs-district** granularity — one CSV per
district per month — which is what lets us separate Kanto (Tokyo + Yokohama) from Kansai
(Osaka + Kobe). The files are free and need no API key.

Access is via the stable file-download endpoint:
    https://www.e-stat.go.jp/stat-search/file-download?statInfId={id}&fileKind=1
The catch is the opaque `statInfId` per (district, release): the clean JSON listing endpoint
(`/retrieve/api_file`) is gated behind the site's JS and returns nothing to a plain client,
so the ids are harvested with a browser and pinned in config (`ids`, a year -> statInfId
table). Past-year ids are stable; only the current year's id changes as months are added, so
a refresh means re-harvesting one id. (The robust long-term path is the e-Stat getStatsData
API with a free appId — a follow-up.)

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

from collections import defaultdict
from datetime import date
from decimal import Decimal

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_URL = "https://www.e-stat.go.jp/stat-search/file-download?statInfId={sid}&fileKind=1"


class EstatCustoms:
    """One Japan customs district's LAB import unit value, monthly, from e-Stat CSVs."""

    name = "estat_customs"
    parser_version = "2"        # v2: `hs` accepts a list (2020 LAB code change 000->100)

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        port = str(cfg["port"])
        ids = cfg["ids"]                      # {year(str): statInfId(str)}; from config, no I/O
        requests = []
        for year in range(window.start.year, window.end.year + 1):
            sid = ids.get(str(year))
            if not sid:                       # year not harvested — history, not an error
                continue
            requests.append(Request(
                request_key=f"estat:{port}:{year}",   # stable cursor key; the id lives in the url
                url=_URL.format(sid=sid),
                label=f"{port}-{year}", cacheable=True,
            ))
        return requests

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        port = str(cfg["port"])
        hs_cfg = cfg.get("hs", "381700100")
        hs_set = {str(hs_cfg)} if isinstance(hs_cfg, str) else {str(h) for h in hs_cfg}
        min_kg = float(cfg.get("min_shipment_kg", 20000))
        text = response.body.decode(cfg.get("encoding", "shift_jis"), errors="replace")

        lines = text.splitlines()
        if not lines or not lines[0].startswith("Exp"):
            raise ParseError(f"{self.series_key}: unexpected e-Stat CSV header "
                             f"{lines[0][:40] if lines else '<empty>'!r}")

        # month -> [(kg, thousand_yen)] over source countries
        monthly: dict[int, list[tuple[float, float]]] = defaultdict(list)
        year: int | None = None
        for line in lines[1:]:
            if not line.strip():
                continue
            cols = line.split(",")
            if len(cols) < 46 or cols[3].strip().strip("'") not in hs_set:
                continue
            try:
                year = int(cols[1])
            except ValueError:
                raise ParseError(f"{self.series_key}: bad Year {cols[1]!r}") from None
            for month in range(1, 13):
                kg_text, val_text = cols[8 + 3 * month], cols[9 + 3 * month]
                try:
                    kg, val = float(kg_text), float(val_text)
                except ValueError:
                    continue
                if kg >= min_kg and val > 0:
                    monthly[month].append((kg, val))

        if year is None or not monthly:
            return ParsedBatch(())            # HS absent this file — history, not error

        observations = []
        for month in sorted(monthly):
            flows = monthly[month]
            total_kg = sum(k for k, _ in flows)
            total_val = sum(v for _, v in flows)          # thousand yen
            unit_prices = sorted(v * 1e6 / k for k, v in flows)   # per-country JPY/MT
            weighted = Decimal(str(round(total_val * 1e6 / total_kg)))
            obs_date = date(year, month, 1)
            observations.append(Obs(
                obs_date, weighted,
                value_raw=f"{total_kg / 1000:.1f}t/n={len(flows)}",
                point_key=f"{year:04d}-{month:02d}",
                high=Decimal(str(round(unit_prices[-1]))),
                low=Decimal(str(round(unit_prices[0]))),
                locator=f"estat:{port}:{year:04d}-{month:02d}",
            ))
        days = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(days), max(days), basis="payload"),))
