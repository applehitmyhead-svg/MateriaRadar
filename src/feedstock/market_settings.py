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
    if key is not None and not isinstance(key, str):
        return "setup_required"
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
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 80:
            raise ValueError("Enter a comparison name (1–80 characters)")
        if (not isinstance(self.keys, tuple) or not 1 <= len(self.keys) <= 4
                or any(not isinstance(k, str) or not k for k in self.keys)
                or len(set(self.keys)) != len(self.keys)):
            raise ValueError("Select one to four distinct series")
        if self.mode not in ("indexed", "absolute") or type(self.days) is not int or not 1 <= self.days <= 36500:
            raise ValueError("Invalid comparison period or mode")
        if not isinstance(self.start, str) or not isinstance(self.end, str):
            raise ValueError("Invalid comparison dates")
        if (self.start or self.end) and date.fromisoformat(self.start) > date.fromisoformat(self.end):
            raise ValueError("Start date must precede end date")


@dataclass(frozen=True)
class Preferences:
    favorites: tuple[str, ...] = ()
    comparisons: tuple[Preset, ...] = ()
    sources: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(DEFAULT_DISABLED_SOURCES, False))


def _decode(raw: bytes) -> tuple[Preferences, bool]:
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Unsupported market settings version")
    sources = data.get("sources", {})
    if not isinstance(sources, dict) or any(type(v) is not bool for v in sources.values()):
        raise ValueError("Invalid source settings")
    favorites, comparisons = data.get("favorites", []), data.get("comparisons", [])
    damaged = not isinstance(favorites, list) or not isinstance(comparisons, list)
    valid = dict.fromkeys(k for k in favorites if isinstance(k, str) and k) if isinstance(favorites, list) else {}
    if isinstance(favorites, list):
        damaged |= any(not isinstance(k, str) or not k for k in favorites)
    presets = {}
    for entry in comparisons if isinstance(comparisons, list) else ():
        try:
            if not isinstance(entry, dict) or not isinstance(entry.get("keys"), list):
                raise ValueError("Invalid comparison keys")
            preset = Preset(**{**entry, "keys": tuple(entry["keys"])})
            preset.validate()
            if preset.name in presets:
                raise ValueError("Duplicate comparison name")
        except (TypeError, ValueError):
            damaged = True
            continue
        presets[preset.name] = preset
    return Preferences(tuple(valid), tuple(presets.values()),
                       {**dict.fromkeys(DEFAULT_DISABLED_SOURCES, False), **sources}), damaged


def load(path: Path | None = None) -> Preferences:
    target = path or paths.data_dir() / "market-settings.json"
    try:
        raw = target.read_bytes()
    except FileNotFoundError:
        return Preferences()
    return _decode(raw)[0]


def disabled_preferences() -> Preferences:
    from .registry import SOURCES
    return Preferences(sources=dict.fromkeys(SOURCES, False))


def load_for_display() -> Preferences:
    """Offline access to stored quotes remains available if source policy cannot be read."""
    try:
        return load()
    except (OSError, ValueError):
        return disabled_preferences()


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
    target = path or paths.data_dir() / "market-settings.json"
    try:
        raw = target.read_bytes()
    except FileNotFoundError:
        pass
    else:
        # Never overwrite an unknown version or unreadable source policy. For
        # recoverable display entries, retain the original on the first edit.
        if _decode(raw)[1]:
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.stem + "-",
                                             suffix=".bak", delete=False) as backup:
                backup.write(raw)
                backup.flush()
                os.fsync(backup.fileno())
    atomic_json(target, {"version": 1, **asdict(prefs)})


def _read_source_keys() -> dict[str, str]:
    path = paths.data_dir() / "source-keys.json"
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    keys = json.loads(raw)
    if not isinstance(keys, dict) or any(not isinstance(value, str) for value in keys.values()):
        raise ValueError("Invalid source key file")
    return keys


def source_keys() -> dict[str, str]:
    # A broken optional credentials file cannot authorize a source or prevent offline reads.
    try:
        return _read_source_keys()
    except (OSError, ValueError):
        return {}


def save_source_key(name: str, value: str) -> None:
    keys = _read_source_keys()  # Refuse to overwrite an unreadable file.
    if value.strip():
        keys[name] = value.strip()
    else:
        keys.pop(name, None)
    atomic_json(paths.data_dir() / "source-keys.json", keys, private=True)
