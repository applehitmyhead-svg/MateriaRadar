"""Source switching prompts for keys before enabling and never exposes the key."""
from types import SimpleNamespace

import pytest

from feedstock import config, market_settings
from feedstock.app.dashboard import Dashboard


@pytest.fixture
def source_panel(data_dir, monkeypatch):
    panel = Dashboard.__new__(Dashboard)
    panel.language = "en"
    panel.owner = SimpleNamespace(smoke=False, app_name="MateriaRadar", controller=SimpleNamespace(busy=False))
    panel._sources_busy = False
    panel.prefs = market_settings.Preferences(favorites=("saved.product",))
    desired = [True]
    panel.source_controls = {source: (None, SimpleNamespace(get=lambda: desired[0]), None, None)
                             for source in ("keyed_fixture", "public", "incomplete")}
    panel.sources = SimpleNamespace(selection_set=lambda source: None)
    panel._render_sources = lambda: None
    panel.reload = lambda: None
    specs = [SimpleNamespace(source=source, active=True, adapter_config=options)
             for source, options in (
                 ("keyed_fixture", {"api_key_name": "FIXTURE_API_KEY"}),
                 ("public", {}), ("incomplete", {"setup_required": True}))]
    monkeypatch.setattr(config, "load", lambda: SimpleNamespace(series=specs))
    monkeypatch.setattr(config, "load_secrets", market_settings.source_keys)
    return panel, desired


@pytest.mark.parametrize("answer", [None, "", "   "])
def test_cancel_or_empty_key_keeps_keyed_source_disabled_without_writing(source_panel, data_dir, monkeypatch, answer):
    panel, _ = source_panel
    monkeypatch.setattr("feedstock.app.dashboard.simpledialog.askstring", lambda *args, **kwargs: answer)
    panel._toggle_source("keyed_fixture")
    assert panel.prefs.sources.get("keyed_fixture", False) is False
    assert not (data_dir / "source-keys.json").exists()
    assert not (data_dir / "market-settings.json").exists()


def test_key_is_saved_before_enabling_and_can_be_changed_on_reenable(source_panel, monkeypatch):
    panel, desired = source_panel
    prompts = []

    def answer(*args, **kwargs):
        prompts.append(kwargs)
        return "key-one" if len(prompts) == 1 else "key-two"

    monkeypatch.setattr("feedstock.app.dashboard.simpledialog.askstring", answer)
    panel._toggle_source("keyed_fixture")
    assert market_settings.source_keys() == {"FIXTURE_API_KEY": "key-one"}
    assert market_settings.load().sources["keyed_fixture"] is True
    assert market_settings.load().favorites == ("saved.product",)
    assert prompts[0]["show"] == "•"
    desired[0] = False
    panel._toggle_source("keyed_fixture")
    assert len(prompts) == 1 and market_settings.load().sources["keyed_fixture"] is False
    desired[0] = True
    panel._toggle_source("keyed_fixture")
    assert prompts[1]["initialvalue"] == "key-one"
    assert market_settings.source_keys() == {"FIXTURE_API_KEY": "key-two"}
    assert market_settings.load().sources["keyed_fixture"] is True


def test_public_switch_needs_no_key_and_incomplete_or_busy_sources_cannot_enable(source_panel, monkeypatch):
    panel, _ = source_panel
    monkeypatch.setattr("feedstock.app.dashboard.simpledialog.askstring", lambda *args, **kwargs: pytest.fail("no key prompt expected"))
    panel._toggle_source("incomplete")
    assert "incomplete" not in panel.prefs.sources
    panel._sources_busy = True
    panel._toggle_source("public")
    assert "public" not in panel.prefs.sources
    panel._sources_busy = False
    panel._toggle_source("public")
    assert market_settings.load().sources["public"] is True


def test_failed_settings_save_keeps_source_disabled(source_panel, monkeypatch):
    panel, _ = source_panel
    errors = []
    monkeypatch.setattr(market_settings, "save", lambda prefs: (_ for _ in ()).throw(PermissionError()))
    monkeypatch.setattr("feedstock.app.dashboard.messagebox.showerror", lambda *args, **kwargs: errors.append(args))
    panel._toggle_source("public")
    assert "public" not in panel.prefs.sources and len(errors) == 1
