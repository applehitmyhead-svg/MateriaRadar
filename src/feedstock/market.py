"""Snapshot price queries shared by desktop charts and workbook reports.

Only stored observations are returned: no resampling, interpolation or quantity conversion.
The caller owns the SQLite read transaction, including its knowledge-time snapshot.
Chart and spreadsheet libraries are deliberately absent from the import graph.
"""
from __future__ import annotations

import calendar
import json
import re
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from functools import cached_property

from . import catalogs
from .commodity_names import CommodityName, display_names
from .product_names import EN_NAMES, SHORT_NAMES, english_display_name, source_free_name

INDUSTRY_ORDER = ("petrochem", "grease", "coalchem", "fertilizer", "chloralkali", "battery", "inorganic")


def _basis_value(value):
    """Hashable identity copy; keep container types/order and leave stored config intact."""
    if isinstance(value, dict):
        return ("dict", tuple(sorted((key, _basis_value(item)) for key, item in value.items())))
    if isinstance(value, (list, tuple)):
        return (type(value).__name__, tuple(_basis_value(item) for item in value))
    return value


def _quote_basis(p: Point, s: Series) -> tuple:
    """Economic identity, excluding parser/lookback and other technical settings."""
    values = (p.unit, p.currency,
              trade_basis(p, s), p.config.get("grade", s.grade),
              _quote_region(p, s),
              *(p.config.get(k) for k in ("hs_code", "hs", "hsk", "flow", "reporter", "partner", "specification")),
              *((p.config.get("supplier"), p.config.get("spec_brand"))
                if (p.source_type or s.source) == "chemicalbook_quotes" else ()))
    # Customs HS groups and structured specifications are JSON arrays/objects.
    # The dashboard and charts put this identity in sets, so freeze nested values
    # rather than dropping fields or mutating the historical configuration.
    return tuple(_basis_value(value) for value in values)


def _quote_region(point: Point, series: Series) -> str:
    # ChemicalBook originally called its delivery-place filter "region". The
    # country filter is now separate; this is the same quoted location, not a
    # permission to merge different suppliers, grades or delivery places.
    if (point.source_type or series.source) == "chemicalbook_quotes":
        return point.config.get("quote_region", point.config.get("region", series.region))
    return point.config.get("region", series.region)


def trade_basis(point: Point, series: Series) -> str:
    """Use the actual customs direction, including legacy auto-selected KR quotes."""
    source = point.source_type or series.source
    if source == "krcustoms":
        if match := re.search(r"(?:^|; )basis=(FOB|CIF)(?:;|$)", point.locator):
            return match[1]
        flow = point.config.get("flow")
        if flow == "auto":
            return "CIF" if point.value_raw.endswith(" imp") else "FOB" if point.value_raw.endswith(" exp") else "unknown"
        if flow in ("import", "export"):
            return "CIF" if flow == "import" else "FOB"
    if source in {"comtrade", "comext", "census_trade", "estat_hinbetsu"}:
        flow = point.config.get("flow", "import")
        return "CIF" if flow == "import" else "FAS" if source == "census_trade" else "FOB"
    if source == "estat_customs":
        return "CIF"
    return point.config.get("basis", series.basis)

QUOTE_TYPES = {
    "spot": ("現貨", "Spot"), "futures": ("期貨", "Futures"),
    "producer": ("廠商參考價", "Producer reference"),
    "customs": ("海關均價", "Customs unit value"),
    "benchmark": ("月度基準", "Monthly benchmark"),
    "assessment": ("評估價", "Assessment"), "adjustment": ("調價公告", "Price adjustment"),
}
STATES = {
    "current": ("當期報價", "Current quote"),
    "valid": ("報價仍在有效期", "Within validity period"),
    "unpublished": ("資料尚未發布", "Awaiting publication"),
    "stale": ("等待新報價", "Awaiting new quote"),
    "failed": ("抓取失敗（保留既有價）", "Fetch failed · stored price retained"),
    "disabled": ("來源未啟用", "Source disabled"),
    "key_required": ("待設定金鑰", "API key required"),
    "closed": ("最近交易日（週末休市）", "Last trading day · weekend"),
}
REGIONS = {"northeast_asia": ("東北亞", "Northeast Asia"),
           "cn": ("中國", "China"), "us": ("美國", "United States"),
           "eu": ("歐洲", "Europe"), "asia": ("亞洲", "Asia"),
           "na": ("北美", "North America"), "kr": ("韓國", "South Korea"),
           "jp": ("日本", "Japan"), "tw": ("台灣", "Taiwan"),
           "my": ("馬來西亞", "Malaysia"), "id": ("印尼", "Indonesia"),
           "th": ("泰國", "Thailand"), "ph": ("菲律賓", "Philippines"),
           "intl": ("國際", "International")}

SOURCE_NAMES = {
    "oilchem_phenolic": ("隆眾酚醛樹脂廠商報價", "OilChem phenolic supplier offers"),
    "oilchem_supplier": ("隆眾廠商報價（公開摘要）", "OilChem supplier offers (public summary)"),
    "chemicalbook_quotes": ("ChemicalBook 廠商報價", "ChemicalBook supplier offers"),
    "fred_csv": ("EIA / FRED", "EIA / FRED"), "methanex": ("Methanex", "Methanex"),
    "comext": ("Eurostat 歐盟海關", "Eurostat Comext"), "census_trade": ("美國 Census", "US Census"),
    "mpob_daily": ("馬來西亞 MPOB", "MPOB Malaysia"), "comtrade": ("UN Comtrade", "UN Comtrade"),
    "krcustoms": ("韓國海關", "Korea Customs"), "estat_customs": ("日本海關（地區）", "Japan Customs (regional)"),
    "estat_hinbetsu": ("日本海關（全國）", "Japan Customs (national)"),
    "worldbank_pinksheet": ("世界銀行", "World Bank"), "yahoo_chart": ("Yahoo Finance", "Yahoo Finance"),
    "ppi_board": ("生意社基準", "SunSirs benchmark"), "ppi_quotes": ("生意社報價", "SunSirs quotes"),
    "cpc_price": ("台灣中油", "CPC Taiwan"), "cpc_lpg_notice": ("台灣中油調價公告", "CPC price announcements"),
    "baiinfo_lead": ("百川盈孚", "Baiinfo"), "cctd_echarts": ("中國煤炭市場網", "CCTD"),
    "cngold_price": ("金投價格網", "Cngold"), "gimni_json": ("印尼 GIMNI", "GIMNI Indonesia"),
    "icc_weekly": ("中國煤炭資源網", "ICC weekly"), "moea_oil": ("台灣經濟部", "Taiwan MOEA"),
    "mofcom_intl_price": ("中國商務部", "China MOFCOM"), "opinet": ("韓國 Opinet", "Opinet Korea"),
    "nbs_bulk_price": ("中國國家統計局", "China NBS"), "qianzhan_xdata": ("前瞻資料", "Qianzhan"),
    "oilchem_channel": ("隆眾資訊", "OilChem"),
    "oilchem_public_daily": ("隆眾公開晨報", "OilChem public daily"), "sci99_infolist": ("卓創資訊", "SCI99"),
    "shfe_daily": ("上海期貨交易所", "SHFE"), "czce_daily": ("鄭州商品交易所", "CZCE"),
    "sgx_settle": ("新加坡交易所", "SGX"), "sina_futures": ("新浪期貨", "Sina Futures"),
    **{key: ("上海鋼聯", "Mysteel") for key in ("mysteel_hot", "mysteel_nenghua", "mysteel_quote", "mysteel_summary", "mysteel_tip")},
}


def label(values: dict, key: str, language: str = "zh-TW") -> str:
    if language in {"ja", "ko"}:
        from .app.i18n import translate_pair
        return translate_pair(*values.get(key, (key, key)), language)
    return values.get(key, (key, key))[language == "en"]


def _is_exchange_rate(key: str) -> bool:
    """FX namespaces in every region are conversion inputs, never products."""
    return ".fx." in key


def quote_type(key: str, source: str, price_type: str) -> str:
    if source in {"krcustoms", "estat_customs", "estat_hinbetsu", "comtrade", "comext", "census_trade"}:
        return "customs"
    if ".fut." in key or source in {"czce_daily", "shfe_daily", "sina_futures"}:
        return "futures"
    if source == "worldbank_pinksheet":
        return "benchmark"
    if price_type == "adjustment":
        return "adjustment"
    if source in {"methanex", "cpc_price"} or price_type == "producer_bulletin":
        return "producer"
    if price_type in QUOTE_TYPES:
        return price_type
    if ".spot." in key or source == "fred_csv":
        return "spot"
    return "assessment"


@dataclass(frozen=True)
class Series:
    key: str
    series_id: int
    name: str
    english: str
    industry: str
    category: str
    grade: str
    region: str
    basis: str
    source: str
    source_label: str
    frequency: str
    quote_type: str
    active: bool
    config: dict
    last_attempt: str | None = None
    last_success: str | None = None
    last_status: str | None = None
    error: str = ""
    fills: tuple[str, ...] = ()

    @cached_property
    def names(self) -> CommodityName:
        return display_names(self.key, self.name, self.english, self.grade)

    @cached_property
    def search_text(self) -> str:
        # Aliases are search aids only; never identity or merge keys.
        return " ".join((self.key, self.name, self.english, self.grade, self.basis,
                         self.names.chinese, self.names.english, self.names.abbreviation,
                         self.source_label, str(self.config.get("aliases", "")),
                         *SOURCE_NAMES.get(self.source, (self.source,)),
                         *REGIONS.get(self.region, (self.region,)))).casefold().replace("硅", "矽")


@dataclass(frozen=True)
class Point:
    key: str
    day: str
    value: Decimal
    unit: str
    currency: str
    frequency: str
    price_type: str
    point_key: str
    revision: int
    known_from: str
    source_url: str
    locator: str
    blob_sha256: str | None
    version: int
    config: dict
    confirmed_on: str | None = None
    confirmed_through: str | None = None
    confirmation_url: str | None = None
    source_type: str = ""
    value_raw: str = ""

    @property
    def display_day(self) -> str:
        return self.confirmed_on or self.day

    @property
    def valid_through(self) -> str:
        if self.confirmed_through:
            return self.confirmed_through
        day = date.fromisoformat(self.day)
        # Explicit effective periods, if asserted by the source, are authoritative.
        if match := re.search(r"valid_through=(\d{4}-\d{2}-\d{2})", self.locator):
            return match[1]
        if self.frequency == "Q":
            month = (day.month - 1) // 3 * 3 + 3
            return date(day.year, month, calendar.monthrange(day.year, month)[1]).isoformat()
        if self.frequency == "M":
            return day.replace(day=calendar.monthrange(day.year, day.month)[1]).isoformat()
        cap = self.config.get("cap_days", {"W": 7, "I": 11}.get(self.frequency, 1))
        try:
            cap = int(cap)
            return (day + timedelta(days=max(cap - 1, 0))).isoformat()
        except (TypeError, ValueError, OverflowError):
            # An invalid override cannot establish validity beyond the quote date.
            return self.day


@dataclass(frozen=True)
class Quote:
    series: Series
    latest: Point | None
    previous: Point | None
    state: str

    @property
    def source(self) -> str:
        return (self.latest.source_type if self.latest else "") or self.series.source

    @property
    def change_pct(self) -> Decimal | None:
        a, b = self.latest, self.previous
        if not a or not b or not b.value or (a.unit, a.currency) != (b.unit, b.currency):
            return None
        if _quote_basis(a, self.series) != _quote_basis(b, self.series):
            return None
        return (a.value / b.value - 1) * 100


_POINT_SQL = """
SELECT s.series_key, o.obs_date, o.value_text, v.unit, v.currency, v.frequency,
       v.price_type, o.point_key, o.revision, o.known_from_utc, f.url_redacted,
       o.row_locator, o.blob_sha256, o.sv_id, v.config_json, s.source_type, o.value_raw
FROM observation o JOIN series s USING(series_id)
JOIN series_version v USING(sv_id) JOIN fetch f ON f.fetch_id=o.known_from_fetch
WHERE o.series_id=? AND o.known_to_utc IS NULL AND o.status='ok'
"""


def _point(row) -> Point:
    return Point(row[0], row[1], Decimal(row[2]), *row[3:14], json.loads(row[14]), source_type=row[15], value_raw=row[16])


def _select_points(rows, futures: bool) -> list[Point]:
    picked: dict[str, Point] = {}
    for row in rows:
        p = _point(row)
        previous = picked.get(p.day)
        if previous is None or (futures and previous.point_key <= p.day[:7] < p.point_key) or (not futures and not p.point_key):
            picked[p.day] = p
    return [picked[d] for d in sorted(picked)]


def catalog_metadata(rows) -> tuple[dict, dict]:
    """Read the existing editable book names and approved fill lists without copying them.

    Called only by the export/desktop extra, never during crawler startup.
    """
    from . import books, export

    names = {r["series_key"]: r["display_name"] for r in rows}
    english = export._english_by_head(rows)
    meta, fills = {}, {}
    for book in books.BOOKS:
        view, scope = book.VIEW, book.SCOPE
        primary = scope.name == "petrochem"
        tree = export.TREE if primary else view.tree
        short = export.SHORT if primary else view.short
        family = export.FAMILY if primary else view.family
        en = export.EN_OVERRIDE if primary else view.en

        def key_of(k, scope=scope, view=view):
            if scope.name == "petrochem":
                return export._series_key_of(k)
            return k if view.key_mode == "full" else scope.prefixes[0] + k

        for category, keys in tree:
            for k in keys:
                key = key_of(k)
                display = names.get(key, "")
                meta.setdefault(key, {
                    "industry": scope.name, "category": export._t(category),
                    "name": export._ov_name(k, display or k, short),
                    "english": export._pick_en(display, english, k, override=en),
                    "grade": export._t(family.get(k, "")),
                    "basis": export._basis(k, display, short),
                })
        # Editable concise names also cover independent companions outside TREE.
        # Add display fields only; never inherit another series' quote identity.
        for k in short.keys() | en.keys():
            key = key_of(k)
            entry = meta.setdefault(key, {})
            if k in short:
                entry.setdefault("name", export._ov_name(k, names.get(key, ""), short))
            if k in en:
                entry.setdefault("english", export._pick_en(names.get(key, ""), english, k, override=en))
        for spine, sources in (export.HISTORY_FILL if primary else view.history_fill).items():
            fills.setdefault(key_of(spine), tuple(key_of(f) for f in sources))
    # These are already approved catalog precedences, not new inferred matches.
    fills.setdefault("tw.crude.dubai", ("intl.spot.crude_dubai",))
    fills.setdefault("cn.spot.jet_kerosene_official",
                     ("cn.spot.jet_kerosene_official_petro", "cn.spot.jet_kerosene_ndrc"))
    # Independent sources outside the historical book tree still need English
    # names. This is a display fallback, never an identity or merge decision.
    for row in rows:
        entry = meta.setdefault(row["series_key"], {})
        if not entry.get("english"):
            key = row["series_key"].rsplit(".", 1)[-1]
            entry["english"] = export._pick_en(row["display_name"], english, key) or key.replace("_", " ").title()
    return meta, fills


class MarketData:
    def __init__(self, conn: sqlite3.Connection, *, today: date | None = None,
                 metadata: bool = True):
        self.conn = conn
        self.today = today or date.today()
        self.series: dict[str, Series] = {}
        self._latest: dict[str, list[Point]] = {}
        self._history: dict[tuple, list[Point]] = {}
        self._fx_cache = {}
        self._notices = None
        rows = conn.execute("""
            SELECT s.*, v.frequency, v.price_type, v.config_json,
                   rs.status last_status, rs.error_msg last_error
            FROM series s JOIN series_version v ON v.sv_id=(
                SELECT sv_id FROM series_version WHERE series_id=s.series_id ORDER BY version DESC LIMIT 1)
            LEFT JOIN run_series rs ON rs.series_id=s.series_id AND rs.run_id=(
                SELECT max(run_id) FROM run_series WHERE series_id=s.series_id)
            ORDER BY s.series_key
        """).fetchall()
        rows = [r for r in rows if r["source_type"] != "census_trade"]
        meta, fills = catalog_metadata(rows) if metadata else ({}, {})
        from .config import load, load_secrets
        from .market_settings import REMOVED_SOURCES, load_for_display
        configured = {s.key: s for s in load().series if s.source not in REMOVED_SOURCES}
        self.configured_keys = frozenset(configured)
        self.source_health = {}
        for row in rows:
            spec = configured.get(row["series_key"])
            if not row["active"] or spec is None or not spec.active:
                continue
            health = self.source_health.setdefault(row["source_type"], {"last_success": "", "failed": 0, "errors": []})
            health["last_success"] = max(health["last_success"], row["last_success_utc"] or "")
            health["failed"] += row["last_status"] == "failed"
            if row["last_status"] == "failed" and row["last_error"]:
                health["errors"].append(row["last_error"])
        self.preferences = load_for_display()
        self.secret_names = {key for key, value in load_secrets().items() if value}
        from .market_settings import source_enabled
        self.configured_sources = frozenset(s.source for s in configured.values())
        self.enabled_sources = {source for source in self.configured_sources
                                if source_enabled(source, configured.values(), self.secret_names, self.preferences)}
        for r in rows:
            key = r["series_key"]
            if _is_exchange_rate(key) or r["price_type"] == "adjustment":
                continue
            cfg = json.loads(r["config_json"])
            m = meta.get(key, {})
            parts = key.split(".")
            region = str(cfg.get("region", next((p for p in parts if p in REGIONS), "intl")))
            industry = m.get("industry") or next(
                (b.name for b in catalogs.BOOKS if b.prefixes and key.startswith(b.prefixes)), "petrochem")
            spec = configured.get(key)
            self.series[key] = Series(
                key, r["series_id"], source_free_name(str(cfg.get("chinese_name", m.get("name", SHORT_NAMES.get(key, r["display_name"]))))).replace("硅", "矽"),
                english_display_name(key, str(cfg.get("english_name", EN_NAMES.get(key, m.get("english", "")))) or r["display_name"]),
                industry, m.get("category", ""), str(cfg.get("grade", m.get("grade", ""))),
                region, str(cfg.get("basis", m.get("basis", ""))), r["source_type"],
                r["source_type"], r["frequency"],
                quote_type(key, r["source_type"], r["price_type"]),
                bool(r["active"]) and (spec.active if spec else True), cfg,
                r["last_attempt_utc"], r["last_success_utc"], r["last_status"],
                r["last_error"] or "", fills.get(key, ()))
        for key, spec in configured.items():
            if key in self.series or not spec.active or _is_exchange_rate(key) or spec.price_type == "adjustment":
                continue
            cfg = spec.adapter_config
            industry = next((b.name for b in catalogs.BOOKS if b.prefixes and key.startswith(b.prefixes)), "petrochem")
            m = meta.get(key, {})
            self.series[key] = Series(key, 0, source_free_name(str(cfg.get("chinese_name", m.get("name", SHORT_NAMES.get(key, spec.display_name))))).replace("硅", "矽"),
                english_display_name(key, str(cfg.get("english_name", EN_NAMES.get(key, m.get("english", spec.display_name))))), industry, "", str(cfg.get("grade", "")),
                str(cfg.get("region", "intl")), str(cfg.get("basis", "")), spec.source, spec.source,
                spec.frequency, quote_type(key, spec.source, spec.price_type), True, cfg)
        self.snapshot_id = str(conn.execute(
            "SELECT coalesce(max(fetch_id),0) FROM fetch").fetchone()[0])

    def raw_latest(self, key: str) -> list[Point]:
        if key not in self._latest:
            s = self.series.get(key)
            if s is None:
                return []
            # Two distinct dates, including ALL contracts for those dates.
            cutoff = self.conn.execute("""
                SELECT DISTINCT obs_date FROM observation
                WHERE series_id=? AND known_to_utc IS NULL AND status='ok' AND obs_date<=?
                ORDER BY obs_date DESC LIMIT 2
            """, (s.series_id, self.today.isoformat())).fetchall()
            rows = self.conn.execute(_POINT_SQL +
                " AND o.obs_date BETWEEN ? AND ? ORDER BY o.obs_date,o.point_key",
                (s.series_id, cutoff[-1][0], self.today.isoformat())) if cutoff else []
            self._latest[key] = _select_points(rows, s.quote_type == "futures")
        return self._latest[key]

    def history_bounds(self) -> dict[str, tuple[str, str]]:
        """Actual chart limits in this snapshot, including approved historical fills.

        Current revisions and real quotes only; future dates and no-quote markers
        cannot extend a calendar. Read all raw limits together, then check the
        first week where a daily fill can suppress a spine's month-board point.
        """
        raw = {r[0]: (r[1], r[2]) for r in self.conn.execute("""
            SELECT s.series_key,
                (SELECT o.obs_date FROM observation o WHERE o.series_id=s.series_id
                 AND o.known_to_utc IS NULL AND o.status='ok' AND o.obs_date<=?
                 ORDER BY o.obs_date LIMIT 1),
                (SELECT o.obs_date FROM observation o WHERE o.series_id=s.series_id
                 AND o.known_to_utc IS NULL AND o.status='ok' AND o.obs_date<=?
                 ORDER BY o.obs_date DESC LIMIT 1)
            FROM series s
        """, (self.today.isoformat(), self.today.isoformat())) if r[1] is not None}
        result = {}
        for key, series in self.series.items():
            limits = [raw[k] for k in (key, *series.fills) if k in self.series and k in raw]
            if not limits:
                continue
            first, last = min(r[0] for r in limits), max(r[1] for r in limits)
            if series.fills:
                edge = min(last, (date.fromisoformat(first) + timedelta(days=7)).isoformat())
                points = self.history(key, first, edge)
                if points:
                    first = points[0].day
            result[key] = (first, last)
        return result

    def history(self, key: str, start: str, end: str, *, merged: bool = True) -> list[Point]:
        date.fromisoformat(start)
        date.fromisoformat(end)
        if start > end:
            raise ValueError("start date must be on or before end date")
        token = (key, start, end, merged)
        if token in self._history:
            return self._history[token]
        s = self.series[key]
        rows = self.conn.execute(_POINT_SQL +
            " AND o.obs_date BETWEEN ? AND ? ORDER BY o.obs_date,o.point_key",
            (s.series_id, start, min(end, self.today.isoformat())))
        points = _select_points(rows, s.quote_type == "futures")
        if merged and s.fills:
            from .export import _merge_fills
            raw = {key: points}
            raw.update({f: self.history(f, start, end, merged=False)
                        for f in s.fills if f in self.series})
            values = defaultdict(dict, {k: {p.day: p.value for p in pp} for k, pp in raw.items()})
            lookup = {(k, p.day): p for k, pp in raw.items() for p in pp}
            monthly = {(k, p.day) for k, pp in raw.items() for p in pp
                       if re.fullmatch(r"\d{4}-\d{2}", p.point_key)}
            origins = {}
            _merge_fills(values, {key: s.fills}, monthly, origins=origins,
                         replace_monthly=key != "cn.spot.jet_kerosene_official")
            points = [lookup[(origins.get(key, {}).get(d, key), d)] for d in sorted(values[key])]
        self._history[token] = points
        return points

    def quote(self, key: str) -> Quote:
        s = self.series[key]
        pp = self.raw_latest(key)
        if s.fills:
            latest = [p.day for k in (key, *s.fills) for p in self.raw_latest(k)]
            if latest:
                start = (date.fromisoformat(min(latest)) - timedelta(days=31)).isoformat()
                pp = self.history(key, start, self.today.isoformat())
        latest, previous = (pp[-1] if pp else None), (pp[-2] if len(pp) > 1 else None)
        # An unchanged-price announcement is evidence of validity, never a new
        # observation. Keep the original quote date and lineage on the Point.
        if latest and key in {"tw.spot.propane_cpc", "tw.spot.butane_cpc", "tw.spot.lpg_mix_cpc"}:
            from .export import _cpc_lpg_confirmed, _cpc_lpg_evidence
            if self._notices is None:
                self._notices = {d: proof for d, proof in _cpc_lpg_evidence(self.conn).items()
                                 if d <= self.today.isoformat()}
            _, confirmed = _cpc_lpg_confirmed({latest.day: latest.value}, {d: p[0] for d, p in self._notices.items()})
            if confirmed:
                days = sorted(confirmed)
                previous = replace(latest, confirmed_on=days[-2] if len(days) > 1 else None)
                latest = replace(latest, confirmed_on=days[-1], confirmed_through=confirmed[days[-1]],
                                 confirmation_url=self._notices[days[-1]][1])
        state = "unpublished"
        if latest:
            if latest.display_day == self.today.isoformat():
                state = "current"
            elif latest.valid_through >= self.today.isoformat():
                state = "valid"
            elif latest.frequency == "B" and self.today.weekday() >= 5 and (self.today - date.fromisoformat(latest.day)).days <= 2:
                state = "closed"
            elif latest.frequency in {"M", "Q"} and s.quote_type in {"customs", "benchmark"}:
                # Historical reference months are NOT current executable quotations.
                state = "unpublished"
            else:
                state = "stale"
        if s.last_status == "failed":
            state = "failed"
        from .market_settings import DEFAULT_DISABLED_SOURCES
        if (not s.active or not self.preferences.sources.get(s.source, s.source not in DEFAULT_DISABLED_SOURCES)
                or (s.source in self.configured_sources and s.source not in self.enabled_sources)):
            state = "disabled"
        if state != "disabled" and s.config.get("api_key_name") and (not isinstance(s.config["api_key_name"], str)
                or s.config["api_key_name"] not in self.secret_names):
            state = "key_required"
        return Quote(s, latest, previous, state)

    def quotes(self) -> list[Quote]:
        # A removed configuration must not resurrect an obsolete product merely
        # because an older database/installer still has active=1 for its history.
        return [self.quote(k) for k in self.series
                if self.series[k].active and k in self.configured_keys]

    def period_averages(self, quotes: list[Quote] | None = None) -> dict:
        """Both completed-period views from one real-history window and snapshot."""
        from .market_periods import average_quotes, completed_periods

        quotes = self.quotes() if quotes is None else quotes
        periods = [p for frequency in ("W", "M") for p in completed_periods(frequency, self.today)]
        first, last = min(p.first for p in periods).isoformat(), max(p.last for p in periods).isoformat()
        histories = {q.series.key: self.history(q.series.key, first, last) for q in quotes
                     if q.series.active and q.state not in {"disabled", "key_required"}
                     and not _is_exchange_rate(q.series.key)}
        return {frequency: average_quotes(quotes, histories, frequency, self.today) for frequency in ("W", "M")}

    def at(self, key: str, day: str) -> Point | None:
        """Exact catalog date, with approved source precedence and its original unit."""
        start = day[:7] + "-01"
        end = date.fromisoformat(start)
        end = end.replace(day=calendar.monthrange(end.year, end.month)[1]).isoformat()
        points = self.history(key, start, end) if key in self.series else []
        return next((p for p in points if p.day == day), None)

    def fx(self, point: Point, target: str = "USD") -> tuple[Decimal | None, str]:
        # Legacy SGX/MOFCOM observations identify the currency as USD but quote
        # its minor unit explicitly. Keep the native quote and scale only here.
        if target == "USD" and (point.currency == "UScent" or point.unit.startswith("UScent/")):
            return point.value / 100, "100 UScent = 1 USD"
        if point.currency == target:
            return point.value, "original"
        if target != "USD":
            return None, ""
        key = f"intl.fx.usd{point.currency.lower()}"
        inverse = point.currency == "EUR"
        if inverse:
            key = "intl.fx.eurusd"
        token = (point.currency, point.display_day)
        if token not in self._fx_cache:
            self._fx_cache[token] = self.conn.execute("""
            SELECT p.obs_date,p.value_text FROM v_price p
            WHERE p.series_key=? AND p.obs_date<=? AND p.value_num>0
            ORDER BY p.obs_date DESC LIMIT 1
            """, (key, point.display_day)).fetchone()
        row = self._fx_cache[token]
        if row is None:
            return None, ""
        rate = Decimal(row[1])
        value = point.value * rate if inverse else point.value / rate
        return value, f"{key} {row[0]} = {rate}"


def filter_quotes(quotes: list[Quote], *, search: str = "", industry: str = "",
                  region: str = "", source: str = "", kind: str = "", grade: str = "",
                  favorites: set[str] | None = None) -> list[Quote]:
    terms = search.casefold().replace("硅", "矽").split()
    return [q for q in quotes if not _is_exchange_rate(q.series.key)
            and all(t in q.series.search_text for t in terms)
            and (not industry or q.series.industry == industry)
            and (not region or q.series.region == region)
            and (not source or q.source == source)
            and (not kind or q.series.quote_type == kind)
            and (not grade or grade.casefold() in q.series.search_text)
            and (favorites is None or q.series.key in favorites)]


@dataclass(frozen=True)
class Comparison:
    mode: str
    series: dict[str, list[tuple[Point, Decimal]]]
    base_date: str | None
    spread: tuple[str, Decimal] | None = None
    base_dates: dict[str, str] = field(default_factory=dict)
    unavailable: dict[str, str] = field(default_factory=dict)
    native_fallback: bool = False
    currency: str = "native"
    prices: dict[str, list[Decimal]] = field(default_factory=dict)
    missing_fx: dict[str, int] = field(default_factory=dict)

    def unit(self, key: str) -> str:
        points = self.series.get(key, [])
        if not points:
            return ""
        unit = points[0][0].unit
        return usd_unit(unit) if self.currency == "USD" else unit

    def quote_price(self, key: str, index: int) -> Decimal:
        # Indexed ordinates and quote prices are different values. Hover reports
        # the real quote in the selected display currency.
        values = self.prices.get(key)
        return values[index] if values is not None else self.series[key][index][0].value


def usd_unit(unit: str) -> str:
    """Change the currency alone; never infer a mass/volume conversion."""
    return "USD/" + unit.split("/", 1)[1] if "/" in unit else "USD"


def compare(data: MarketData, keys: list[str], start: str, end: str,
            mode: str = "absolute", *, currency: str = "native") -> Comparison:
    if not 1 <= len(keys) <= 4 or len(set(keys)) != len(keys):
        raise ValueError("Select one to four distinct series")
    if mode not in {"indexed", "absolute"}:
        raise ValueError("Unknown comparison mode")
    if currency not in {"native", "USD"}:
        raise ValueError("Unknown display currency")
    if date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Start date must precede end date")
    history, unavailable, prices, missing_fx = {}, {}, {}, {}
    for k in keys:
        if k not in data.series:
            unavailable[k] = "unknown_series"
            continue
        pp = data.history(k, start, end)
        if not pp:
            unavailable[k] = "no_observations"
            continue
        if len({_quote_basis(p, data.series[k]) for p in pp}) != 1:
            unavailable[k] = "basis_changed"
            continue
        values = [(p, data.fx(p)[0] if currency == "USD" else p.value) for p in pp]
        available = [(p, value) for p, value in values if value is not None]
        if len(available) < len(values):
            missing_fx[k] = len(values) - len(available)
        if not available:
            unavailable[k] = "missing_fx"
            continue
        # Original Points and lineage remain unchanged. Converted prices belong
        # only to this read-only result, using each quote's historical as-of FX.
        history[k] = [p for p, _ in available]
        prices[k] = [value for _, value in available]
    units = {(usd_unit(pp[0].unit), "USD") if currency == "USD" else
             (pp[0].unit, pp[0].currency) for pp in history.values()}
    fallback = mode == "absolute" and len(units) > 1
    metadata = {"currency": currency, "prices": prices, "missing_fx": missing_fx}
    if fallback:
        mode = "indexed"
    if mode == "indexed":
        result, bases = {}, {}
        for k, pp in history.items():
            # Use the first real, convertible quote. No missing date/rate is invented.
            base = prices[k][0]
            if base == 0:
                unavailable[k] = "zero_base"
                continue
            bases[k] = pp[0].day
            result[k] = [(p, value / base * 100) for p, value in zip(pp, prices[k], strict=True)]
        days = set(bases.values())
        return Comparison(mode, result, next(iter(days)) if len(days) == 1 else None,
                          base_dates=bases, unavailable=unavailable, native_fallback=fallback,
                          **metadata)
    # Display currency alone never establishes product or trade-term equivalence.
    signatures = {(_quote_basis(p, data.series[k]), p.frequency, p.price_type,
                   data.series[k].quote_type, _basis_value(data.series[k].config.get("comparison_group", k)))
                  for k, pp in history.items() for p in pp}
    spread = None
    if (len(history) == 2 and len(keys) == 2 and len(signatures) == 1
            and all(data.series[k].config.get("comparison_group") for k in keys)):
        common = set.intersection(*(set(p.day for p in pp) for pp in history.values()))
        if common:
            day = max(common)
            a, b = [next(value for p, value in zip(history[k], prices[k], strict=True) if p.day == day)
                    for k in keys]
            spread = (day, a - b)
    return Comparison(mode, {k: list(zip(pp, prices[k], strict=True)) for k, pp in history.items()},
                      None, spread, unavailable=unavailable, **metadata)


def _ranking_quotes(quotes: list[Quote], industry: str) -> list[Quote]:
    shared = catalogs.book(industry).shared
    return [q for q in quotes if not _is_exchange_rate(q.series.key)
            and (q.series.industry == industry or q.series.key in shared)
            and q.state not in {"disabled", "key_required"} and q.latest
            and q.change_pct is not None]


def ranking_frequencies(quotes: list[Quote], industry: str) -> set[str]:
    """Publication frequencies with comparable quotes in this industry."""
    return {q.latest.frequency for q in _ranking_quotes(quotes, industry)}


def monthly_ranking_cutoff(today: date) -> date:
    """Inclusive quote-date boundary, one calendar month before the viewing date."""
    year, month = divmod(today.year * 12 + today.month - 1 - 1, 12)
    month += 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def search_quote_cutoff(today: date) -> date:
    """Six calendar months, with the boundary day included."""
    year, zero_month = divmod(today.year * 12 + today.month - 1 - 6, 12)
    month = zero_month + 1
    return date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def searchable_quotes(quotes: list[Quote], *, today: date | None = None) -> list[Quote]:
    """Hide old/unpublished prices in search only; never remove history or Excel rows."""
    day = today or date.today()
    first, last = search_quote_cutoff(day).isoformat(), day.isoformat()
    return [q for q in quotes if q.latest is not None and first <= q.latest.display_day <= last]


def daily_ranking_cutoff(today: date) -> date:
    """Inclusive quote-date boundary three calendar days before the viewing date."""
    return today - timedelta(days=3)


def ranking_candidates(quotes: list[Quote], frequency: str = "daily",
                       *, today: date | None = None) -> dict[str, list[Quote]]:
    """Comparable recent quotes, including genuine unchanged prices."""
    frequencies = {"B", "D"} if frequency == "daily" else {frequency}
    viewing_day = today or date.today()
    cutoff = (daily_ranking_cutoff(viewing_day).isoformat() if frequency == "daily" else
              monthly_ranking_cutoff(viewing_day).isoformat() if frequency == "M" else None)
    return {industry: [q for q in _ranking_quotes(quotes, industry)
                      if q.latest.frequency in frequencies
                      and (cutoff is None or q.latest.day >= cutoff)
                      and q.latest.day <= viewing_day.isoformat()]
            for industry in INDUSTRY_ORDER}


def rankings(quotes: list[Quote], frequency: str = "daily", limit: int | None = None,
             *, today: date | None = None) -> dict:
    """All native movers by default; a caller may request an explicit limit."""
    result = {}
    for industry, eligible in ranking_candidates(quotes, frequency, today=today).items():
        gains = sorted((q for q in eligible if q.change_pct > 0),
                       key=lambda q: (-q.change_pct, q.series.key))[:limit]
        losses = sorted((q for q in eligible if q.change_pct < 0),
                        key=lambda q: (q.change_pct, q.series.key))[:limit]
        result[industry] = (gains, losses)
    return result
