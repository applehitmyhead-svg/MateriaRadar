"""Saved text sizes remain independent of OS schedules and preserve old defaults."""
from dataclasses import replace

import pytest

from feedstock import settings
from feedstock.app import theme
from feedstock.scheduler import desktop


def test_legacy_preferences_keep_original_medium_font_size(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"theme":"dark","language":"en","schedule_times":["08:00"]}', encoding="utf-8")
    loaded = settings.load(path)
    assert loaded.font_size == "medium" and loaded.theme == "dark"
    assert loaded.active_schedule_times == ("08:00",)


@pytest.mark.parametrize("level", ["small", "medium", "large"])
def test_font_size_roundtrip_does_not_touch_foreign_schedule(tmp_path, monkeypatch, level):
    path = tmp_path / "settings.json"
    original = settings.Settings()
    settings.save(original, path)

    def unexpected():
        pytest.fail("Saving text size must not contact the operating system scheduler")

    monkeypatch.setattr(desktop, "status", unexpected)
    changed = replace(original, font_size=level)
    desktop.save_preferences(changed, path)
    assert settings.load(path) == changed


@pytest.mark.parametrize("value", ["standard", "", None, 12, True, []])
def test_invalid_text_sizes_are_rejected(value):
    with pytest.raises(settings.SettingsError, match="Unsupported font size"):
        settings.Settings(font_size=value)


@pytest.mark.parametrize("points", [8, 9, 10, 13, 21, -10])
def test_font_scaling_keeps_medium_unchanged_and_changes_both_directions(points):
    small = theme.font_points(points, "small")
    medium = theme.font_points(points, "medium")
    large = theme.font_points(points, "large")
    assert medium == points
    assert abs(small) < abs(medium) < abs(large)
    assert (small < 0) == (points < 0) == (large < 0)
