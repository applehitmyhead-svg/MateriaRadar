"""Loading feedstock.toml (committed) and secrets.toml (never committed).

Config is a parse input — adapters receive it in parse() as well as plan() — so its hash
participates in replay invalidation. Change a series' meaning and the stored history must
be re-folded rather than silently re-interpreted.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import catalogs, paths
from .errors import ConfigError
from .model import SourceConfig
from .registry import SOURCES

# Keys consumed by the engine rather than by an adapter; excluded from the adapter's view.
_ENGINE_KEYS = {
    "key", "source", "display_name", "unit", "currency", "quantity_unit", "tz",
    "frequency", "decimals", "active", "lookback_days", "price_type",
}


@dataclass(frozen=True, slots=True)
class SeriesSpec:
    key: str
    source: str
    display_name: str
    unit: str
    currency: str
    quantity_unit: str | None
    tz: str
    frequency: str
    decimals: int
    price_type: str
    active: bool
    lookback_days: int
    adapter_config: dict[str, Any]

    @property
    def config_json(self) -> str:
        """Canonical JSON of the adapter-visible config; the hash preimage."""
        return json.dumps(self.adapter_config, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"))

    @property
    def config_hash(self) -> str:
        return hashlib.sha256(self.config_json.encode("utf-8")).hexdigest()

    def source_config(self, secrets: dict[str, str] | None = None) -> SourceConfig:
        return SourceConfig(self.adapter_config, secrets)


@dataclass(frozen=True, slots=True)
class Config:
    series: list[SeriesSpec]
    settings: dict[str, Any]

    def by_key(self, key: str) -> SeriesSpec:
        for spec in self.series:
            if spec.key == key:
                return spec
        raise ConfigError(f"no series named {key!r} in feedstock.toml")


def config_path() -> Path:
    return paths.resource_root() / "feedstock.toml"


def secrets_path() -> Path:
    return paths.secrets_path()


def load_secrets() -> dict[str, str]:
    """secrets.toml is optional; none of the three v1 sources needs one."""
    path = secrets_path()
    result = {}
    if path.exists():
        with path.open("rb") as handle:
            result = {k: str(v) for k, v in tomllib.load(handle).items()}
    from .market_settings import source_keys
    result.update(source_keys())
    return result


def load(path: Path | None = None) -> Config:
    target = path or config_path()
    if not target.exists():
        raise ConfigError(f"{target} not found")
    with target.open("rb") as handle:
        raw = tomllib.load(handle)

    # Companion config files, merged with hand-written feedstock.toml winning key
    # collisions: two fixed files (feedstock.generated.toml, the taxonomy-matched spot
    # series; feedstock.trade.toml, the import/export customs-analysis module) plus every
    # non-residual book's own companion toml (catalogs.BOOKS — feedstock.grease.toml,
    # feedstock.coalchem.toml, …), each a self-contained module deliberately kept apart
    # from the main price feed. A fourth book's toml joins this list automatically once
    # it is registered in catalogs.BOOKS — no edit needed here.
    if path is None:
        companions = ["feedstock.generated.toml", "feedstock.trade.toml", "feedstock.international.toml"]
        companions += [b.toml for b in catalogs.BOOKS if b.toml]
        for companion in companions:
            extra = target.parent / companion
            if not extra.exists():
                continue
            with extra.open("rb") as handle:
                gen = tomllib.load(handle)
            hand_keys = {b.get("key") for b in raw.get("series", [])}
            for block in gen.get("series", []):
                if block.get("key") not in hand_keys:
                    raw.setdefault("series", []).append(block)

    settings = raw.get("settings", {})
    specs: list[SeriesSpec] = []
    seen: set[str] = set()
    for index, block in enumerate(raw.get("series", []), start=1):
        if "key" not in block:
            raise ConfigError(f"[[series]] #{index} has no 'key'")
        key = str(block["key"])
        if key in seen:
            raise ConfigError(f"duplicate series key {key!r}")
        seen.add(key)
        source = str(block.get("source", ""))
        if source not in SOURCES:
            raise ConfigError(
                f"series {key!r}: unknown source {source!r}; known: {sorted(SOURCES)}"
            )
        frequency = str(block.get("frequency", "B"))
        if frequency not in {"D", "B", "W", "M", "Q", "I"}:
            raise ConfigError(f"series {key!r}: bad frequency {frequency!r}")
        specs.append(SeriesSpec(
            key=key,
            source=source,
            display_name=str(block.get("display_name", key)),
            unit=str(block.get("unit", "")),
            currency=str(block.get("currency", "")),
            quantity_unit=block.get("quantity_unit"),
            tz=str(block.get("tz", "UTC")),
            frequency=frequency,
            decimals=int(block.get("decimals", 4)),
            price_type=str(block.get("price_type", "assessment")),
            active=bool(block.get("active", True)),
            lookback_days=int(block.get("lookback_days", 7)),
            adapter_config={k: v for k, v in block.items() if k not in _ENGINE_KEYS},
        ))
    if not specs:
        raise ConfigError(f"{target} defines no [[series]] blocks")
    return Config(specs, settings)
