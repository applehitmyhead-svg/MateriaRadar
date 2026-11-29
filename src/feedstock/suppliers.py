"""Offline producer directory. Product matches are independent of price provenance."""
from __future__ import annotations

import ipaddress
import json
import math
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from .commodity_names import NAMES, identify


def public_link(value: str) -> bool:
    try:
        url = urlsplit(value)
        host = (url.hostname or "").lower().rstrip(".")
        if (url.scheme not in {"http", "https"} or url.username is not None
                or url.password is not None or url.port not in {None, 80, 443}
                or "." not in host or host.endswith((".local", ".internal", ".localhost"))
                or any(c.isspace() or c == "\\" for c in value)):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return not host.replace(".", "").isdigit()
    except ValueError:
        return False


@dataclass(frozen=True)
class Product:
    label: str
    key: str
    source: str
    as_of: str = ""
    basis: str = ""

    def caption(self, language):
        if self.key == "ammonia" and self.label.casefold() in {"ammonia", "アンモニア"}:
            return {"zh-TW": "氨", "ja": "アンモニア", "ko": "암모니아"}.get(language, "Ammonia")
        definition = NAMES.get(self.key)
        if definition:
            return definition.chinese if language == "zh-TW" else definition.english
        return self.label


@dataclass(frozen=True)
class Plant:
    name: str
    place: str
    source: str
    as_of: str
    country: str = ""
    precision: str = "country"
    lat: float | None = None
    lon: float | None = None
    geo_source: str = ""
    reviewed_on: str = ""

    def __post_init__(self):
        if self.country and not re.fullmatch("[A-Z]{2}", self.country):
            raise ValueError("Invalid plant country")
        if self.precision in {"country", "unmapped"}:
            if self.lat is not None or self.lon is not None:
                raise ValueError("A location without coordinates cannot specify latitude or longitude")
        elif (self.precision not in {"site", "reported", "locality", "region"} or not self.country
              or not isinstance(self.lat, (int, float)) or not isinstance(self.lon, (int, float))
              or not -85 <= self.lat <= 85 or not -180 <= self.lon <= 180 or not public_link(self.geo_source)):
            raise ValueError("Invalid georeferenced plant")


@dataclass(frozen=True)
class Capacity:
    product: str
    scope: str
    amount: float
    unit: str
    year: int
    source: str
    lower: float | None = None

    @property
    def display(self):
        value = f"{self.amount:,}" if self.lower is None else f"{self.lower:,}–{self.amount:,}"
        return f"{value} {self.unit}"


@dataclass(frozen=True)
class Mailbox:
    email: str
    purpose: str
    source: str


@dataclass(frozen=True)
class SalesContact:
    name: str
    role: str
    products: str
    region: str
    email: str
    source: str


def _valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._%+\-]{0,63}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+", email))


@dataclass(frozen=True)
class Producer:
    id: str
    scope: str
    name: str
    aliases: tuple[str, ...]
    website: str
    address: str
    address_kind: str
    phone: str
    sources: dict[str, str]
    products: tuple[Product, ...]
    plants: tuple[Plant, ...]
    capacities: tuple[Capacity, ...]
    mailboxes: tuple[Mailbox, ...]
    sales_contacts: tuple[SalesContact, ...]
    plant_review: str = ""

    @property
    def references(self):
        urls = [*self.sources.values(), *(p.source for p in self.products),
                *(p.source for p in self.plants), *(c.source for c in self.capacities),
                *(m.source for m in self.mailboxes),
                *(s.source for s in self.sales_contacts)]
        return tuple(dict.fromkeys(urls))

    def product_names(self, language):
        return tuple(dict.fromkeys(p.caption(language) for p in self.products))


# Older snapshots can contain source descriptions in both name fields.
# These entries resolve a producer family only; market series and prices stay distinct.
_SERIES_PRODUCTS = {
    "batt.cn.fut.gfex.silicon": "metal_silicon",
    "cn.fut.ine.nr20": "nr",
    "cn.fut.shfe.rubber": "nr",
    "cn.fut.shfe.bitumen": "asphalt",
    "intl.spot.gasoil_ice": "ulsd",  # ICE low sulphur gasoil, 10 ppm diesel.
    "cn.idx.nbs_paraffin": "paraffin_wax",
    "kr.customs.liquid_paraffin_export": "white_oil",  # HSK 2710197320, liquid paraffin.
    "coal.intl.wb.coal_australia": "thermal_coal",
    "coal.intl.wb.coal_south_africa": "thermal_coal",
    "grease.intl.palm_kernel_oil": "pko",
    "tw.spot.fishing_oil_a_cpc": "fuel_oil",
    "tw.spot.marine_diesel_heavy_cpc": "diesel",
    "tw.spot.marine_diesel_light_cpc": "diesel",
    "tw.spot.gasoline92_cpc": "gasoline",
    "tw.spot.gasoline95_cpc": "gasoline",
    "tw.spot.gasoline98_cpc": "gasoline",
}


def series_product(series):
    return _SERIES_PRODUCTS.get(series.key) or identify(series.key, series.name, series.english)


class Directory:
    def __init__(self, data):
        if data["schema"] != 1:
            raise ValueError("Unsupported producer directory format")
        self.reviewed_on = data["reviewed_on"]
        self.credits = tuple(data["credits"])
        if not all(c["label"] and public_link(c["url"]) for c in self.credits):
            raise ValueError("Invalid producer directory attribution")
        self.by_id: dict[str, Producer] = {}
        self.by_product: dict[str, list[Producer]] = defaultdict(list)
        self.search_text: dict[str, str] = {}
        for row in data["producers"]:
            producer = Producer(
                id=row["id"], scope=row["scope"], name=row["name"], aliases=tuple(row["aliases"]),
                website=row["website"], address=row["address"], address_kind=row["address_kind"], phone=row["phone"],
                sources=row["sources"], products=tuple(Product(**p) for p in row["products"]),
                plants=tuple(Plant(**p) for p in row["plants"]), plant_review=row.get("plant_review", ""),
                capacities=tuple(Capacity(**c) for c in row["capacities"]),
                mailboxes=tuple(Mailbox(**m) for m in row.get("mailboxes", ())),
                sales_contacts=tuple(SalesContact(**s) for s in row.get("sales_contacts", ())),
            )
            if (not producer.id or not producer.name or producer.id in self.by_id
                    or producer.scope not in {"major", "quoted", "product"} or producer.address_kind not in {"hq", "business"}
                    or not producer.products or (not producer.plants and producer.scope != "product")
                    or not producer.references
                    or not all(public_link(url) for url in producer.references)
                    or (producer.website and not public_link(producer.website))
                    or any(getattr(producer, k) and not producer.sources.get(k)
                           for k in ("website", "address", "phone"))
                    or any(not _valid_email(m.email) or not m.purpose for m in producer.mailboxes)
                    or any(not c.name or not c.role or not c.products or (c.email and not _valid_email(c.email))
                           for c in producer.sales_contacts)
                    or any((p.key and p.key not in NAMES) or p.basis not in {"", "capacity", "underlying", "domestic_report", "production_record"}
                           or (p.basis and not p.as_of) for p in producer.products)
                    or any(not math.isfinite(c.amount) or c.amount <= 0 or not c.unit or not c.scope or not c.year
                           or (c.lower is not None and not 0 < c.lower <= c.amount)
                           for c in producer.capacities)):
                raise ValueError(f"Invalid producer profile: {producer.id}")
            self.by_id[producer.id] = producer
            for key in dict.fromkeys(p.key for p in producer.products if p.key):
                self.by_product[key].append(producer)
            terms = [producer.name, *producer.aliases, *producer.product_names("en"),
                     *producer.product_names("zh-TW"), *(p.label for p in producer.products),
                     *(NAMES[p.key].abbreviation for p in producer.products if p.key),
                     *(p.place for p in producer.plants), *(p.name for p in producer.plants)]
            self.search_text[producer.id] = " ".join(terms).casefold()

    def search(self, query="", scope="major", country=""):
        """Country applies to actual plant records, never the company's mailing address."""

        words = query.casefold().split()
        return [p for p in self.by_id.values()
                if (scope == "all" or p.scope == scope) and all(w in self.search_text[p.id] for w in words)
                and (not country or (country == "?" and not any(g.country for g in p.plants))
                     or any(g.country == country for g in p.plants))]

    def matching_products(self, producer, series):
        key = series_product(series)
        return tuple(p for p in producer.products if key and p.key == key)

    def for_quote(self, quote):
        series = quote.series
        key = series_product(series)
        direct_id = quoted_producer_id(quote)
        direct = self.by_id.get(direct_id)
        related = tuple(p for p in self.by_product.get(key, ()) if p is not direct)
        return direct, related


_METHANEX = frozenset(f"intl.{region}.reference.methanol_methanex" for region in ("asia", "cn", "na", "eu"))


def quoted_producer_id(quote):
    """Only verified source adapters/series and their actual observed price can identify an issuer."""
    point = quote.latest
    if point is None or point.key != quote.series.key or not public_link(point.source_url):
        return None
    key = point.key
    host = (urlsplit(point.source_url).hostname or "").lower().rstrip(".")
    source = point.source_type
    if source == "methanex" and key in _METHANEX and (host == "methanex.com" or host.endswith(".methanex.com")):
        return "methanex"
    if (source in {"cpc_price", "cpc_lpg_notice"} and key.startswith("tw.")
            and (host == "cpc.com.tw" or host.endswith(".cpc.com.tw"))):
        return "cpc-taiwan"
    if (source == "sci99_infolist" and key == "cn.spot.phenolic_resin_2123_chengfeng_sci"
            and host == "ochem.sci99.com"):
        return "chengfeng"
    if host == "oilchem.net" or host.endswith(".oilchem.net"):
        if source == "oilchem_supplier" and key == "cn.spot.carbon_fiber_t700_12k_guotai":
            return "guotai-dacheng"
        if source == "oilchem_phenolic" and key == "cn.spot.phenolic_resin_2123_chengfeng_oilchem":
            return "chengfeng"
    return None


@lru_cache(maxsize=1)
def directory() -> Directory:
    path = Path(__file__).with_name("assets") / "suppliers.json"
    return Directory(json.loads(path.read_text(encoding="utf-8")))
