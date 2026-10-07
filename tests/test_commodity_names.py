"""Localized captions preserve grade distinctions and the underlying price data."""
from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest
from openpyxl import Workbook, load_workbook

from feedstock import export, market, market_export
from feedstock.commodity_names import display_names
from test_ppi_history import _seed


@pytest.mark.parametrize(("key", "zh", "en", "expected"), [
    ("cn.spot.hdpe_cngold", "HDPE 5000S", "HDPE 5000S",
     ("高密度聚乙烯（5000S）", "High-Density Polyethylene (5000S)", "HDPE")),
    ("cn.spot.meg", "乙二醇", "MEG", ("乙二醇", "Monoethylene Glycol", "MEG")),
    ("cn.spot.lab", "烷基苯", "LAB", ("直鏈烷基苯", "Linear Alkylbenzene", "LAB")),
    ("cn.spot.petg", "PETG", "PETG",
     ("乙二醇改質聚對苯二甲酸乙二醇酯", "Polyethylene Terephthalate, Glycol-Modified", "PETG")),
    ("cn.spot.pure_mdi_sci", "純MDI", "Pure MDI",
     ("純二苯基甲烷二異氰酸酯", "Pure Diphenylmethane Diisocyanate", "MDI")),
    ("cn.spot.mdi", "聚合MDI PM200", "MDI",
     ("聚合二苯基甲烷二異氰酸酯（PM200）", "Polymeric Diphenylmethane Diisocyanate (PM200)", "MDI")),
    ("intl.wb.tsp", "磷酸三鈣", "Triple Superphosphate",
     ("重過磷酸鈣", "Triple Superphosphate", "TSP")),
    ("cn.spot.np10", "NP-10", "NP-10",
     ("壬基酚聚氧乙烯醚", "Nonylphenol Ethoxylate", "NP-10")),
])
def test_complete_names_and_trade_abbreviations(key, zh, en, expected):
    names = display_names(key, zh, en, "★Legacy family")
    assert (names.chinese, names.english, names.abbreviation) == expected


def test_complete_names_preserve_qualifiers_and_user_captions():
    for key, zh, en, qualifier in (
        ("cn.spot.br", "順丁橡膠 BR9000", "BR9000", "BR9000"),
        ("cn.spot.pa66", "尼龍66 中黏", "Nylon-66 (Medium Viscosity)", "Medium Viscosity"),
        ("batt.cn.spot.lithium_carbonate_sci", "碳酸鋰電池級", "Lithium Carbonate (Battery Grade)", "Battery Grade"),
        ("grease.eu.customs.glycerol_export", "精製甘油出口", "Glycerol (refined) (Export)", "Export"),
        ("intl.us.spot.natgas_eia", "天然氣", "Henry Hub natural gas", "Henry Hub"),
    ):
        assert qualifier in display_names(key, zh, en).english
    custom = display_names("cn.spot.hdpe", "自訂聚乙烯", "Custom Grade 123 (N330, SCI99)")
    assert (custom.chinese, custom.english, custom.abbreviation) == (
        "自訂聚乙烯", "Custom Grade 123 (N330)", "HDPE")
    assert display_names("unknown", "新產品", "New Product", "★Group").abbreviation == "Group"
    assert "PM400" in display_names("cn.spot.mdi", "聚合MDI", "MDI (Grade PM400)").english
    assert display_names("cn.spot.mdi", "聚合MDI", "Polymeric MDI (Grade PM400)").english == (
        "Polymeric Diphenylmethane Diisocyanate (Grade PM400)")
    assert "CIF" in display_names("tw.crude.cif_usd", "台灣進口原油", "CIF").english
    assert "380" not in display_names("cn.spot.fuel_oil", "燃料油", "FU").english


def test_full_names_and_abbreviations_are_searchable_without_rewriting_data(conn):
    key = "cn.spot.hdpe_cngold"
    _seed(conn, key, values=[("2026-09-01", "", "100"), ("2026-09-02", "", "110")])
    before = {table: list(map(tuple, conn.execute(f"SELECT * FROM {table}")))
              for table in ("series", "series_version", "observation")}
    data = market.MarketData(conn, today=date(2026, 9, 3))
    q = data.quote(key)
    assert q.series.names.abbreviation == "HDPE"
    for search in ("高密度聚乙烯", "High-Density Polyethylene", "HDPE", "5000S"):
        assert market.filter_quotes([q], search=search) == [q]
    assert before == {table: list(map(tuple, conn.execute(f"SELECT * FROM {table}"))) for table in before}
    # Two MDI products may share an abbreviation but remain independent quotes.
    a = replace(q.series, key="cn.spot.mdi", name="聚合MDI PM200", english="MDI", grade="MDI")
    b = replace(q.series, key="cn.spot.pure_mdi_sci", name="純MDI", english="Pure MDI", grade="MDI")
    assert a.names.abbreviation == b.names.abbreviation == "MDI"
    assert a.names.english != b.names.english and a.key != b.key


def test_excel_uses_the_same_complete_names_and_keeps_prices_units_conditions(conn, tmp_path):
    key = "cn.spot.hdpe_cngold"
    _seed(conn, key, values=[("2026-09-01", "", "100"), ("2026-09-02", "", "110")])
    data = market.MarketData(conn, today=date(2026, 9, 3))
    data.series = {key: data.series[key]}
    wb = Workbook()
    ws = wb.active
    ws.title = "總覽(當日)"
    columns = ("产品", "英文名稱", "品項", "產品", "序列代碼", "資料日期", "單位", "產地／條件")
    for col, value in enumerate(columns, 1):
        ws.cell(3, col, value)
    for col, value in enumerate((110, "HDPE 5000S", "★聚乙烯", "HDPE 5000S", key,
                                 "2026-09-02", "CNY/MT", "中國 EXW"), 1):
        ws.cell(4, col, value)
    market_export.enrich_book(wb, data, "petrochem", origins={}, key_of=lambda k: k)
    names = data.series[key].names
    assert (ws["D4"].value, ws["B4"].value, ws["C4"].value) == (
        "高密度聚乙烯（5000S）", "High-Density Polyethylene (5000S)", "HDPE")
    assert (ws["A4"].value, ws["F4"].value, ws["G4"].value, ws["H4"].value) == (
        110, "2026-09-02", "CNY/MT", "中國 EXW")
    assert export._grade("petg", "PETG") == "乙二醇改質聚對苯二甲酸乙二醇酯"
    target = tmp_path / "summary.xlsx"
    market_export.build_summary(data, target)
    with closing(load_workbook(target, read_only=True)) as summary:
        assert tuple(summary["跨產業總覽"].cell(4, c).value for c in (2, 3, 6, 7)) == (
            names.english, "HDPE", 110, "CNY/MT")


@pytest.mark.parametrize("key,zh,en,expected", [
    ("cn.spot.hdpe", "HDPE 5000S（天津港FOB）", "HDPE 5000S (Tianjin FOB)",
     ("高密度聚乙烯（5000S）（天津港）（FOB）", "High-Density Polyethylene (5000S) (Tianjin) (FOB)")),
    ("cn.spot.caustic_soda", "燒鹼32%液鹼離子膜一等品", "Caustic Soda Flake 99% (China EXW)",
     ("氫氧化鈉（32%液鹼離子膜一等品）", "Sodium Hydroxide (Flake 99%) (China) (EXW)")),
    ("intl.us.spot.natgas_eia", "天然氣Henry Hub現貨", "Henry Hub natural gas spot",
     ("天然氣（Henry Hub現貨）", "Natural Gas (Henry Hub) (spot)")),
    ("grease.eu.customs.glycerol_export", "精製甘油出口", "Glycerol (refined) (Export)",
     ("精製甘油（出口）", "Refined Glycerol (Export)")),
])
def test_grade_origin_and_trade_conditions_are_bracketed_without_losing_information(key, zh, en, expected):
    names = display_names(key, zh, en)
    assert (names.chinese, names.english) == expected
    again = display_names(key, names.chinese, names.english)
    assert again == names, "rebuilding Excel must not add nested or repeated parentheses"


def test_chemical_locants_and_formula_parentheses_are_not_grades():
    names = display_names("cn.spot.bdo", "1,4-丁二醇（99.5%）", "1,4-Butanediol (99.5%)")
    assert (names.chinese, names.english) == ("1,4-丁二醇（99.5%）", "1,4-Butanediol (99.5%)")
    names = display_names("intl.spot.kerosene", "航煤", "Kerosene")
    assert display_names("intl.spot.kerosene", names.chinese, names.english) == names
    names = display_names("inorg.cn.spot.calcium_hydroxide", "氫氧化鈣（Ca(OH)2）", "Calcium Hydroxide (Ca(OH)2)")
    assert (names.chinese, names.english) == ("氫氧化鈣（Ca(OH)2）", "Calcium Hydroxide (Ca(OH)2)")
    assert display_names("inorg.cn.spot.calcium_hydroxide", names.chinese, names.english) == names


@pytest.mark.parametrize("key,raw,expected", [
    ("cn.spot.sbr", "丁苯橡膠SBR 1520", "丁苯橡膠（SBR 1520）"),
    ("tw.spot.mf180_lsfo_cpc", "低硫船用燃料油MF-180", "低硫船用燃料油（MF-180）"),
    ("cn.spot.cr244", "氯丁橡膠CR244", "氯丁橡膠（CR244）"),
    ("coal.intl.wb.coal_south_africa", "南非煤RB6000", "南非煤（RB6000）"),
    ("coal.intl.wb.coal_australia", "澳洲煤NEWC6000", "澳洲煤（NEWC6000）"),
    ("cn.idx.nbs_br", "順丁膠BR9000", "順丁膠（BR9000）"),
    ("intl.spot.rubber_rss3_sgx", "天膠RSS3", "天然橡膠（RSS3）"),
    ("intl.spot.rubber_tsr20_sgx", "天膠TSR20", "天然橡膠（TSR20）"),
    ("cn.spot.isoprene_rubber", "異戊二烯橡膠SKI-3", "聚異戊二烯橡膠（SKI-3）"),
    ("chlor.cn.spot.r22", "製冷劑R22", "二氟一氯甲烷冷媒"),
])
def test_legacy_grade_names_keep_their_main_name_and_bracket_grade(key, raw, expected):
    names = display_names(key, raw, "")
    assert names.chinese == expected
    assert display_names(key, names.chinese, names.english) == names


def test_isoprene_english_grade_is_separated():
    names = display_names("cn.spot.isoprene_rubber", "異戊二烯橡膠SKI-3", "Isoprene Rubber SKI-3")
    assert names.english == "Isoprene Rubber (SKI-3)"
    assert display_names("cn.spot.isoprene_rubber", names.chinese, names.english) == names
