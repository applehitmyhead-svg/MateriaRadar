"""隆众资讯 (oilchem.net) channel-page widgets — the free, anonymous dc.oilchem.net/cmsindex API.

chem.oilchem.net/chemical/<product>.shtml (glycerol.shtml is channelId 3712) is a public
channel page whose two price widgets load from dc.oilchem.net/cmsindex with no login and no
cookie — a bare User-Agent is enough (verified 2026-09-03):

  market   GET  /cmsindex/marketPrice/queryByChanel?channelId=N&varietiesId=
           the "市场价格" strip: a few named regional/grade quotes for the latest trading day
           (华东95% 8800 / 华东995% 9200 / 华南95% 8950 / 进口USP 9150, CNY/MT), one date per
           payload. One observation per fetch, accumulated forward like baiinfo_lead.
  diagram  POST /cmsindex/queryChannelDiagram   channelId=N
           the "国际价格走势" chart: about one year of daily points per legend
           (东南亚80%甘油CNF价格 / 东南亚进口USP甘油CNF价格, USD/MT) — the only free oilchem
           payload with history, so the first ingest backfills a year.

Everything else on the site (company quotes, 产业链 prices, the ndc data-centre API) is
subscription-only and comes back as "****"; a masked value here is a ParseError, never a
silent gap.

Config:
    channel_id  the page's channelId (glycerol = 3712)
    mode        "market" | "diagram"
    item        market: the quote's webShowName ("华东95%");
                diagram: the legend key ("4_4774") or its text ("东南亚80%甘油CNF价格")
    index_id    market only: match the row's indexId instead of item (stable if renamed)
"""

from __future__ import annotations

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
_BASE = "https://dc.oilchem.net/cmsindex"
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")


class OilchemChannel:
    """One quote of the market strip, or one legend of the history chart, on a channel page."""

    name = "oilchem_channel"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    # ------------------------------------------------------------------- plan
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        channel = str(cfg["channel_id"]).strip()
        if not channel.isdigit():
            raise ParseError(f"{self.series_key}: channel_id must be numeric, got {channel!r}")
        mode = self._mode(cfg)
        headers = {"User-Agent": _UA, "Accept": "application/json, text/plain, */*",
                   "Referer": f"https://chem.oilchem.net/chemical/{channel}.shtml"}
        if mode == "market":
            return [Request(request_key=f"oilchem-channel:{channel}:market",
                            url=f"{_BASE}/marketPrice/queryByChanel?channelId={channel}&varietiesId=",
                            headers=headers, label=f"oilchem-market-{channel}", cacheable=False)]
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        return [Request(request_key=f"oilchem-channel:{channel}:diagram",
                        url=f"{_BASE}/queryChannelDiagram", method="POST",
                        body=f"channelId={channel}".encode("ascii"), headers=headers,
                        label=f"oilchem-diagram-{channel}", cacheable=False)]

    # ------------------------------------------------------------------ parse
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ParseError(f"{self.series_key}: not JSON ({len(response.body)} bytes)") from None
        if str(data.get("status")) != "200" or not isinstance(data.get("response"), dict):
            raise ParseError(f"{self.series_key}: oilchem status {data.get('status')!r} "
                             f"{data.get('message')!r} — login wall or layout change")
        payload = data["response"]
        unit, currency = str(cfg.get("unit", "")), str(cfg.get("currency", ""))
        if self._mode(cfg) == "market":
            return self._parse_market(payload, window, cfg, unit, currency)
        return self._parse_diagram(payload, window, cfg, unit, currency)

    def _parse_market(self, payload, window, cfg, unit, currency) -> ParsedBatch:
        rows = payload.get("dataList") or []
        want_id = str(cfg["index_id"]).strip() if cfg.get("index_id") else None
        want_name = str(cfg["item"]).strip() if cfg.get("item") else None
        row = next((r for r in rows
                    if (want_id and str(r.get("indexId")) == want_id)
                    or (want_name and str(r.get("webShowName", "")).strip() == want_name)), None)
        if row is None:
            names = [str(r.get("webShowName")) for r in rows]
            raise ParseError(f"{self.series_key}: {want_name or want_id!r} not on the strip; "
                             f"have {names}")
        value = self._number(str(row.get("dataValue", "")))
        raw_date = str(row.get("dataDate", "")).strip()
        try:
            obs_date = date(int(raw_date[:4]), int(raw_date[4:6]), int(raw_date[6:8]))
        except ValueError:
            raise ParseError(f"{self.series_key}: bad dataDate {raw_date!r}") from None
        if not (window.start <= obs_date <= window.end):
            return ParsedBatch(())
        obs = Obs(obs_date, value, str(row.get("dataValue")).strip(), unit=unit or "CNY/MT",
                  currency=currency or "CNY",
                  locator=f"market:{row.get('indexId')}:{row.get('webShowName')}")
        return ParsedBatch((obs,), (Coverage(obs_date, obs_date, basis="payload"),))

    def _parse_diagram(self, payload, window, cfg, unit, currency) -> ParsedBatch:
        legends = payload.get("legends") or {}
        series_map = payload.get("diagramDataMap") or {}
        item = str(cfg["item"]).strip()
        key = item if item in series_map else next(
            (k for k, label in legends.items() if str(label).strip() == item), None)
        if key is None or key not in series_map:
            raise ParseError(f"{self.series_key}: no legend {item!r}; have {dict(legends)}")
        observations, masked = [], 0
        for point in series_map[key]:
            raw = str(point.get("priceValue", "")).strip()
            if not _NUMBER.fullmatch(raw):
                masked += 1
                continue
            try:
                obs_date = date.fromisoformat(str(point.get("publishDate", ""))[:10])
            except ValueError:
                raise ParseError(f"{self.series_key}: bad publishDate {point!r}") from None
            if window.start <= obs_date <= window.end:
                observations.append(Obs(obs_date, Decimal(raw), raw, unit=unit or "USD/MT",
                                        currency=currency or "USD",
                                        locator=f"diagram:{key}:{legends.get(key, '')}"))
        if masked and not observations:
            raise ParseError(f"{self.series_key}: all {masked} points of {legends.get(key)!r} "
                             f"are masked — subscription wall")
        if not observations:
            return ParsedBatch((), warnings=(f"{self.series_key}: no {item!r} points in window",))
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations), (Coverage(min(dates), max(dates), basis="payload"),))

    # ---------------------------------------------------------------- helpers
    def _mode(self, cfg: SourceConfig) -> str:
        mode = str(cfg.get("mode", "market")).strip().lower()
        if mode not in ("market", "diagram"):
            raise ParseError(f"{self.series_key}: mode must be market|diagram, got {mode!r}")
        return mode

    def _number(self, raw: str) -> Decimal:
        raw = raw.strip().replace(",", "")
        if not _NUMBER.fullmatch(raw):
            raise ParseError(f"{self.series_key}: value {raw!r} is masked or non-numeric — "
                             f"subscription wall")
        try:
            return Decimal(raw)
        except InvalidOperation:
            raise ParseError(f"{self.series_key}: unparseable value {raw!r}") from None
