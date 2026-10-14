"""Per-computer watchlists and comparison presets, separate from legacy settings."""
from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

from . import paths

REMOVED_SOURCES = frozenset({"census_trade"})
DEFAULT_DISABLED_SOURCES = frozenset()


def source_problem(spec, secret_names: set[str]) -> str:
    if spec.adapter_config.get("setup_required"):
        return "setup_required"
    key = spec.adapter_config.get("api_key_name")
    return "key_required" if key and key not in secret_names else ""


def source_enabled(source: str, specs, secret_names: set[str], prefs) -> bool:
    """A user switch cannot enable an incomplete connection."""
    if source in REMOVED_SOURCES:
        return False
    group = [s for s in specs if s.source == source and s.active]
    return (any(not source_problem(s, secret_names) for s in group)
            and prefs.sources.get(source, source not in DEFAULT_DISABLED_SOURCES))

@dataclass(frozen=True)
class Preset:
    name: str
    keys: tuple[str, ...]
    mode: str = "absolute"
    days: int = 365
    start: str = ""
    end: str = ""

    def validate(self) -> None:
        if not self.name.strip() or len(self.name) > 80:
            raise ValueError("Enter a comparison name (1–80 characters)")
        if not 1 <= len(self.keys) <= 4 or len(set(self.keys)) != len(self.keys):
            raise ValueError("Select one to four distinct series")
        if self.mode not in {"indexed", "absolute"} or not 1 <= self.days <= 36500:
            raise ValueError("Invalid comparison period or mode")
        if (self.start or self.end) and date.fromisoformat(self.start) > date.fromisoformat(self.end):
            raise ValueError("Start date must precede end date")


@dataclass(frozen=True)
class Preferences:
    favorites: tuple[str, ...] = ()
    comparisons: tuple[Preset, ...] = ()
    sources: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(DEFAULT_DISABLED_SOURCES, False))


def load(path: Path | None = None) -> Preferences:
    target = path or paths.data_dir() / "market-settings.json"
    if not target.exists():
        return Preferences()
    data = json.loads(target.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("Unsupported market settings version")
    result = Preferences(
        tuple(dict.fromkeys(data.get("favorites", []))),
        tuple(Preset(**{**p, "keys": tuple(p["keys"])}) for p in data.get("comparisons", [])),
        {**dict.fromkeys(DEFAULT_DISABLED_SOURCES, False), **data.get("sources", {})})
    _validate(result)
    return result


def _validate(prefs: Preferences) -> None:
    if any(not isinstance(k, str) or not k for k in prefs.favorites):
        raise ValueError("Invalid favorite series")
    for preset in prefs.comparisons:
        preset.validate()
    if len({p.name for p in prefs.comparisons}) != len(prefs.comparisons):
        raise ValueError("Comparison names must be unique")
    if any(not isinstance(k, str) or not isinstance(v, bool) for k, v in prefs.sources.items()):
        raise ValueError("Invalid source settings")


def atomic_json(target: Path, data: dict, *, private: bool = False) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{target.name}-", dir=target.parent)
    temp = Path(name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if private:
            temp.chmod(0o600)
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def save(prefs: Preferences, path: Path | None = None) -> None:
    _validate(prefs)
    atomic_json(path or paths.data_dir() / "market-settings.json", {"version": 1, **asdict(prefs)})


def source_keys() -> dict[str, str]:
    path = paths.data_dir() / "source-keys.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_source_key(name: str, value: str) -> None:
    keys = source_keys()
    if value.strip():
        keys[name] = value.strip()
    else:
        keys.pop(name, None)
    atomic_json(paths.data_dir() / "source-keys.json", keys, private=True)
