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


def test_legacy_schedule_defaults_to_enabled_and_switches_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"schedule_times":["07:00","11:00","15:00"]}', encoding="utf-8")
    previous = settings.load(path)
    assert previous.schedule_enabled == (True, True, True)
    preferences = settings.Settings(schedule_enabled=(True, False, True))
    settings.save(preferences, path)
    assert settings.load(path) == preferences
    assert settings.load(path).schedule_times == previous.schedule_times
    assert settings.load(path).active_schedule_times == ("07:00", "15:00")
    settings.save(settings.Settings(schedule_enabled=(False,) * 3), path)
    assert settings.load(path).active_schedule_times == ()


@pytest.mark.parametrize("times,enabled", [
    (("07:00", "07:59"), None), (("23:30", "00:00"), None),
    (("07:00", "07:30"), (True, False)), (("07:00", "07:00"), (True, False)),
    (tuple(f"{hour:02d}:00" for hour in range(6)), None),
    (("07:00",), ()), (("07:00",), (1,)), (("07:00",), [True]),
])
def test_all_time_rows_are_validated_even_when_disabled(times, enabled):
    with pytest.raises(settings.SettingsError):
        settings.Settings(schedule_times=times, schedule_enabled=enabled)


@pytest.mark.parametrize("times", [("07:00", "08:00"), ("23:30", "00:30"),
                                    ("07:13",), ("00:00", "23:00")])
def test_one_hour_is_accepted_including_across_midnight(times):
    assert settings.Settings(schedule_times=times).active_schedule_times == times


def test_added_time_avoids_disabled_slots_and_midnight_neighbours():
    assert settings.next_schedule_time(("07:00", "11:00", "15:00")) == "16:00"
    assert settings.next_schedule_time(("00:00", "23:00")) == "01:00"
    assert settings.next_schedule_time(("bad input",)) == "07:00"
    times = ("00:00", "23:00", "01:00", "07:00")
    settings.Settings(schedule_times=(*times, settings.next_schedule_time(times)))
