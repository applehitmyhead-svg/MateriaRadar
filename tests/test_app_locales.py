"""New locales preserve language choices, numeric messages and quote semantics."""
import ast
import re
from pathlib import Path

import pytest

from feedstock import market, settings
from feedstock.app import i18n


@pytest.mark.parametrize("language,system", [("ja", "ja_JP"), ("ko", "ko-KR"),
                                          ("ja", "Japanese_Japan"), ("ko", "Korean_Korea")])
def test_locale_resolution_and_preference_roundtrip(language, system, tmp_path, monkeypatch):
    monkeypatch.delenv("FEEDSTOCK_LANGUAGE", raising=False)
    assert i18n.resolve_language(system_locale=system) == language
    (tmp_path / "ui-language.txt").write_text(language, encoding="utf-8")
    assert i18n.resolve_language(install_dir=tmp_path, system_locale="en_US") == language
    monkeypatch.setenv("FEEDSTOCK_LANGUAGE", "en")
    assert i18n.resolve_language(language, system_locale="en_US") == language
    target = tmp_path / "settings.json"
    settings.save(settings.Settings(language=language), target)
    assert settings.load(target).language == language


@pytest.mark.parametrize("language", ["ja", "ko"])
def test_catalog_coverage_and_placeholders(language):
    translated = i18n.TRANSLATIONS[language]
    assert set(translated) == set(i18n.EN)
    for original, value in translated.items():
        assert value.strip(), original
        assert set(re.findall(r"\{v\d+\}", original)) == set(re.findall(r"\{v\d+\}", value))
    # Covers static tx calls as well as tuple-driven columns and status messages.
    for path in (Path(__file__).parents[1] / "src/feedstock/app").glob("*.py"):
        if path.name in {"i18n.py", "translations.py"}:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and (
                (isinstance(node.func, ast.Attribute) and node.func.attr == "tx")
                or (isinstance(node.func, ast.Name) and node.func.id == "tx")
            ) and len(node.args) >= 2:
                first = node.args[0]
                if (isinstance(first, ast.Constant) and isinstance(first.value, str)
                        and re.search("[\u4e00-\u9fff]", first.value)):
                    assert first.value in translated, (path.name, first.value)


@pytest.mark.parametrize("language", ["ja", "ko"])
def test_dynamic_values_and_market_labels(language, monkeypatch):
    monkeypatch.setattr(i18n, "LANGUAGE", language)
    assert "685" in i18n.message("資料庫更新完成：685 序列，2 失敗。")
    assert i18n.message("資料庫更新完成：685 序列，2 失敗。") != "資料庫更新完成：685 序列，2 失敗。"
    path = "C:/reports/價格/{literal}.xlsx"
    assert path in i18n.message("等待手動關閉 Excel 活頁簿：" + path)
    assert "6.7125" in i18n.translate_pair("匯率: USD/CNY = 6.7125", "", language)
    assert market.label(market.QUOTE_TYPES, "customs", language) == i18n.tr("海關均價")
    assert market.label(market.STATES, "failed", language) == i18n.tr("抓取失敗（保留既有價）")
    assert i18n.translate_pair(" · 上漲 12 / 下跌 3 / 持平 8", "", language)
    assert len(i18n.tr("一 二 三 四 五 六 日").split()) == 7
