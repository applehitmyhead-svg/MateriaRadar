"""Installer language, preference persistence, and complete desktop text coverage."""
import ast
import re
from pathlib import Path

from feedstock import settings
from feedstock.app import i18n


def test_installer_language_wins_over_os_but_user_preference_wins(tmp_path, monkeypatch):
    monkeypatch.delenv("FEEDSTOCK_LANGUAGE", raising=False)
    (tmp_path / "ui-language.txt").write_text("en", encoding="utf-8")
    assert i18n.resolve_language(install_dir=tmp_path, system_locale="zh_TW") == "en"
    assert i18n.resolve_language("zh-TW", install_dir=tmp_path, system_locale="en_US") == "zh-TW"
    (tmp_path / "ui-language.txt").write_text("zh-TW", encoding="utf-8")
    assert i18n.resolve_language(install_dir=tmp_path, system_locale="en_US") == "zh-TW"


def test_old_preferences_and_language_round_trip(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"daily":true}', encoding="utf-8")
    assert settings.load(path).language == "auto"
    settings.save(settings.Settings(language="en"), path)
    assert settings.load(path).language == "en"


def test_every_desktop_translation_has_english_and_preserves_placeholders():
    folder = Path(__file__).parents[1] / "src/feedstock/app"
    texts = []
    for name in ("window.py", "schedule_editor.py"):
        tree = ast.parse((folder / name).read_text(encoding="utf-8"))
        texts.extend(n.args[0].value for n in ast.walk(tree)
                     if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"_t", "tr"}
                     and n.args and isinstance(n.args[0], ast.Constant))
    for text in texts:
        assert text in i18n.EN, text
        assert not re.search(r"[\u4e00-\u9fff]", i18n.EN[text]), text
        assert set(re.findall(r"\{v\d+\}", text)) == set(re.findall(r"\{v\d+\}", i18n.EN[text]))


def test_dynamic_service_messages(monkeypatch):
    monkeypatch.setattr(i18n, "LANGUAGE", "en")
    assert i18n.message("開始更新 685 個序列（當日）") == "Updating 685 series (daily)"
    assert i18n.message("資料庫更新完成：685 序列，2 失敗。") == "Database updated: 685 series, 2 failed."
    assert i18n.message("等待手動關閉 Excel 活頁簿：C:/reports/quotes.xlsx") == (
        "Waiting for you to close the Excel workbook: C:/reports/quotes.xlsx"
    )
    assert i18n.tr("原料海巡雷達") == "MateriaRadar"
    assert i18n.tr("市場價格資訊中心") == "Market Price Information Center"
    assert i18n.tr("原料海巡雷達｜市場價格資訊中心") == (
        "MateriaRadar | Market Price Information Center"
    )
