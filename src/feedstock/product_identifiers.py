"""Reviewed product identifiers, independent of price-history identities.

Codes are evidence-backed reference data. An absent UN number is not a claim
that every concentration, formulation or transport form is non-dangerous.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .commodity_names import identify


@dataclass(frozen=True)
class ProductIdentifiers:
    product: str = ""
    hs: tuple[str, ...] = ()
    ccc: tuple[str, ...] = ()
    cas: tuple[str, ...] = ()
    un: tuple[str, ...] = ()
    note: str = ""
    note_en: str = ""
    transport_status: str = "unverified"
    identity_status: str = "composition_required"
    hs_sources: tuple[str, ...] = ()
    ccc_sources: tuple[str, ...] = ()
    identity_sources: tuple[str, ...] = ()
    reviewed_on: str = ""

    def text(self, field: str) -> str:
        return " / ".join(getattr(self, field))

    @property
    def hs8(self) -> tuple[str, ...]:
        """Display the first eight CCC digits, retaining leading zeros and punctuation."""
        return tuple(dict.fromkeys(code[:10] for code in self.ccc))

    def description(self, language: str = "zh-TW") -> str:
        return self.note_en if language == "en" else self.note

    def caption(self, language: str = "zh-TW", *, compact: bool = False) -> str:
        english = language == "en"
        pending = "Pending verification" if english else "待確認"
        cas = self.text("cas") or ("Composition required" if english else "依成分確認")
        un = self.text("un")
        if not un:
            un = ("Not listed" if english else "未列示") if self.transport_status == "not_listed" else (
                "—" if self.transport_status == "non_dangerous" else pending)
        if compact:
            return (f"HS CODE: {self.text('hs8') or '—'}\n"
                    f"CAS: {self.text('cas') or '—'}\nUN: {self.text('un') or '—'}")
        return (f"HS CODE: {self.text('hs8') or pending}\n"
                f"CAS: {cas}\nUN: {un}")


def valid_cas(value: str) -> bool:
    if not re.fullmatch(r"\d{2,7}-\d{2}-\d", value):
        return False
    digits = value.replace("-", "")
    return sum(int(d) * i for i, d in enumerate(reversed(digits[:-1]), 1)) % 10 == int(digits[-1])


@lru_cache(maxsize=1)
def registry() -> dict:
    path = Path(__file__).with_name("assets") / "product-identifiers.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema_version") != 1:
        raise ValueError("Unsupported product identifier registry")
    for record in (*data["products"].values(), *data.get("overrides", {}).values()):
        if any(not re.fullmatch(r"\d{6}", code) for code in record.get("hs", [])):
            raise ValueError("HS reference must contain six-digit identifiers")
        if any(not re.fullmatch(r"\d{4}\.\d{2}\.\d{2}\.\d{2}-\d", code)
               or re.sub(r"\D", "", code)[:6] not in record.get("hs", [])
               for code in record.get("ccc", [])):
            raise ValueError("Taiwan CCC reference must contain its eleven digits and matching HS")
        if any(not valid_cas(code) for code in record.get("cas", [])):
            raise ValueError("Invalid CAS check digit")
        if any(not re.fullmatch(r"\d{4}", code) or code == "0000" for code in record.get("un", [])):
            raise ValueError("UN reference must contain four-digit identifiers")
    return data


def lookup(key: str, chinese: str = "", english: str = "") -> ProductIdentifiers:
    if ".fx." in key:
        return ProductIdentifiers()
    product = identify(key, chinese, english)
    data = registry()
    record = data.get("overrides", {}).get(key, data["products"].get(product, {}))
    if not record:
        return ProductIdentifiers(
            product=product or "", note="尚待確認產品成分與供應商安全資料表。",
            note_en="Product composition and supplier SDS require verification.")
    return ProductIdentifiers(
        product=product or "",
        hs=tuple(record.get("hs", [])), ccc=tuple(record.get("ccc", [])), cas=tuple(record.get("cas", [])),
        un=tuple(record.get("un", [])), note=record.get("note", ""),
        note_en=record.get("note_en", ""), transport_status=record.get("transport_status", "unverified"),
        identity_status=record.get("identity_status", "composition_required"),
        hs_sources=tuple(record.get("hs_sources", [])),
        ccc_sources=tuple(record.get("ccc_sources", [])),
        identity_sources=tuple(record.get("identity_sources", [])),
        reviewed_on=record.get("reviewed_on", data["reviewed_on"]))


def for_series(series) -> ProductIdentifiers:
    return lookup(series.key, series.name, series.english)
