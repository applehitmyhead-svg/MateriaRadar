"""Malformed preferences never silently redirect exports or replace good settings."""

import json

import pytest

from feedstock import settings


def test_settings_defaults_and_round_trip(tmp_path):
    path = tmp_path / "使用者 設定" / "settings.json"
    assert settings.load(path) == settings.Settings()
    preferences = settings.Settings(str(tmp_path / "原物料 價格"), False, ("08:30", "17:45"))
    settings.save(preferences, path)
    assert settings.load(path) == preferences
    assert not list(path.parent.glob("*.tmp"))


@pytest.mark.parametrize("raw", [
    [], {"daily": "false"}, {"daily": 0}, {"output_dir": "relative"},
    {"output_dir": None}, {"output_dir": "bad\u0000path"}, {"schedule_times": "07:00"},
    {"schedule_times": []}, {"schedule_times": ["7:00"]}, {"schedule_times": ["24:00"]},
    {"schedule_times": ["07:60"]}, {"schedule_times": [7]},
    {"schedule_times": ["07:00", "07:00"]}, {"unknown": True},
])
def test_invalid_settings_are_rejected_without_rewrite(tmp_path, raw):
    path = tmp_path / "settings.json"
    source = json.dumps(raw)
    path.write_text(source, encoding="utf-8")
    with pytest.raises(settings.SettingsError):
        settings.load(path)
    assert path.read_text(encoding="utf-8") == source


def test_atomic_save_failure_preserves_existing_preferences(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(), path)
    original = path.read_bytes()

    def denied(*_args):
        raise PermissionError("locked")

    monkeypatch.setattr(settings.os, "replace", denied)
    with pytest.raises(settings.SettingsError, match="locked"):
        settings.save(settings.Settings(daily=False), path)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_bad_json_is_preserved(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"daily":', encoding="utf-8")
    with pytest.raises(settings.SettingsError, match="無法讀取設定"):
        settings.load(path)
    assert path.read_text(encoding="utf-8") == '{"daily":'
