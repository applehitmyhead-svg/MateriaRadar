"""Appearance persistence, readable palettes and alpha-based scalable symbols."""
import json

import pytest

from feedstock import settings
from feedstock.app import theme
from feedstock.app.icons import raster


def test_legacy_settings_keep_day_mode_and_all_existing_fields(tmp_path):
    file = tmp_path / "settings.json"
    file.write_text('{"daily":false,"schedule_times":["08:00"],"schedule_enabled":[false],"language":"en"}')
    previous = settings.load(file)
    assert previous.theme == "light"
    preferences = settings.Settings(daily=False, schedule_times=("08:00",), schedule_enabled=(False,),
                                    language="en", theme="dark")
    settings.save(preferences, file)
    assert settings.load(file) == preferences
    assert "token" not in json.dumps(json.loads(file.read_text()))


@pytest.mark.parametrize("mode", ["night", "", None, True, []])
def test_invalid_modes_are_rejected(mode):
    with pytest.raises(settings.SettingsError, match="Unsupported appearance"):
        settings.Settings(theme=mode)


def luminance(color):
    values = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    values = [v/12.92 if v <= 0.04045 else ((v+0.055)/1.055)**2.4 for v in values]
    return sum(a*b for a, b in zip(values, (0.2126, 0.7152, 0.0722), strict=True))


@pytest.mark.parametrize("mode", ["light", "dark"])
@pytest.mark.parametrize("foreground,background", [
    ("INK", "WHITE"), ("INK", "PAPER"), ("MUTED", "WHITE"), ("NAV_TEXT", "NAVY"),
    ("ON_ACCENT", "PRIMARY"), ("ON_TEAL", "TEAL"),
])
def test_text_colors_have_usable_contrast(mode, foreground, background):
    values = theme.palette(mode)
    a, b = sorted((luminance(values[foreground]), luminance(values[background])))
    assert (b + 0.05)/(a + 0.05) >= 4.5


@pytest.mark.parametrize("kind", ["sun", "moon", "settings", "nav_market", "nav_search",
                                  "nav_compare", "nav_reports", "nav_sources"])
@pytest.mark.parametrize("size", [(20, 20), (30, 30), (40, 40)])
def test_day_night_and_gear_are_crisp_transparent_artwork(kind, size):
    picture = raster(kind, size)
    alpha = picture.getchannel("A")
    assert picture.size == size and picture.mode == "RGBA"
    assert alpha.getpixel((0, 0)) == 0
    assert alpha.getextrema() == (0, 255)
    assert any(alpha.histogram()[1:255])


def test_day_night_palette_does_not_alter_default_version():
    from importlib.metadata import version

    from feedstock import __version__

    assert __version__ == version("feedstock")
    assert theme.palette("dark")["WHITE"] == "#313338"
    assert theme.palette("light")["WHITE"] == "#FFFFFF"
