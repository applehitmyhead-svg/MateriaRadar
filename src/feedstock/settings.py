"""Validated per-user desktop preferences, saved without exposing partial JSON."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .errors import FeedstockError


class SettingsError(FeedstockError):
    """Preferences cannot be read or would be unsafe/ambiguous to use."""


@dataclass(frozen=True, slots=True)
class Settings:
    output_dir: str = ""
    daily: bool = True
    schedule_times: tuple[str, ...] = ("07:00", "11:00", "15:00")
    language: str = "auto"

    def __post_init__(self) -> None:
        if not isinstance(self.language, str) or self.language not in {"auto", "zh-TW", "en"}:
            raise SettingsError("Unsupported interface language.")
        if not isinstance(self.output_dir, str) or "\x00" in self.output_dir:
            raise SettingsError("Excel 資料夾必須是有效路徑。")
        if self.output_dir and not Path(self.output_dir).is_absolute():
            raise SettingsError("Excel 資料夾必須使用完整路徑。")
        if type(self.daily) is not bool:
            raise SettingsError("更新範圍必須是布林值。")
        if not isinstance(self.schedule_times, tuple) or not self.schedule_times:
            raise SettingsError("請設定至少一個每日排程時間。")
        if len(self.schedule_times) > 24:
            raise SettingsError("每日排程最多 24 個時間。")
        if any(not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value)
               for value in self.schedule_times):
            raise SettingsError("排程時間請使用 24 小時制 HH:MM，例如 07:00。")
        if len(set(self.schedule_times)) != len(self.schedule_times):
            raise SettingsError("排程時間不能重複。")

    def resolved_output_dir(self) -> Path:
        from .paths import default_output_dir

        return Path(self.output_dir) if self.output_dir else default_output_dir()


def settings_path() -> Path:
    from .paths import data_dir

    return data_dir() / "settings.json"


def load(path: Path | None = None) -> Settings:
    target = path if path is not None else settings_path()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SettingsError(f"無法讀取設定 {target}：{exc}") from exc
    if not isinstance(raw, dict):
        raise SettingsError("設定內容必須是 JSON 物件。")
    unknown = set(raw) - {"output_dir", "daily", "schedule_times", "language"}
    if unknown:
        raise SettingsError(f"設定含有無法辨識的欄位：{', '.join(sorted(unknown))}")
    values = dict(raw)
    if "schedule_times" in values:
        if not isinstance(values["schedule_times"], list):
            raise SettingsError("排程時間必須是清單。")
        values["schedule_times"] = tuple(values["schedule_times"])
    return Settings(**values)


def save(settings: Settings, path: Path | None = None) -> None:
    if not isinstance(settings, Settings):
        raise SettingsError("只能儲存有效的 Settings 設定。")
    target = path if path is not None else settings_path()
    temporary: Path | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=f".{target.name}.", suffix=".tmp",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(asdict(settings), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        raise SettingsError(f"無法儲存設定 {target}：{exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
