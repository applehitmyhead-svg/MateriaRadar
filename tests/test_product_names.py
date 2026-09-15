"""Display cleanup preserves grades, trade terms and independent quote histories."""
import json
from dataclasses import replace

import pytest

from feedstock import export, market
from feedstock.product_names import source_free_name
from test_ppi_history import _seed


@pytest.mark.parametrize(("before", "after"), [
    ("Carbon Black (N330, SCI99)", "Carbon Black (N330)"),
    ("Compound Fertilizer (NPK 45%, NBS)", "Compound Fertilizer (NPK 45%)"),
    ("Urea (Black Sea FOB, World Bank)", "Urea (Black Sea FOB)"),
    ("Lithium Carbonate (Battery Grade)", "Lithium Carbonate (Battery Grade)"),
    ("焦炭·大商所期貨", "焦炭·大商所期貨"),
    ("Methanol · Methanex North America (non-discounted)", "Methanol (non-discounted)"),
    ("杜拜原油 Dubai (中國商務部·倫敦FOB·日度·USD/桶)", "杜拜原油 Dubai (倫敦FOB)"),
])
def test_publisher_cleanup_preserves_economic_qualifiers(before, after):
    assert source_free_name(before) == after


def test_companion_names_do_not_change_price_identity_or_revision_chain(conn):
    keys = ["batt.cn.spot.lithium_carbonate_sci", "batt.cn.spot.lithium_carbonate_cngold",
            "cn.spot.hdpe_cngold", "intl.na.reference.methanol_methanex"]
    for key in keys:
        _seed(conn, key, values=[("2026-09-01", "", "100"), ("2026-09-02", "", "110")],
              adapter_config={"specification": key, "basis": "independent quote"})
    before = {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t}")]
              for t in ("series", "series_version", "observation")}
    data = market.MarketData(conn)
    assert data.series[keys[0]].name == "碳酸鋰電池級現貨"
    assert data.series[keys[1]].name == "碳酸鋰工業級"
    assert "Battery Grade" in data.series[keys[0]].english
    assert "5000S" in data.series[keys[2]].name and "5000S" in data.series[keys[2]].english
    assert "non-discounted" in data.series[keys[3]].english
    assert len({data.series[k].series_id for k in keys}) == 4
    s = replace(data.series[keys[0]], source="sci99_infolist")
    assert "卓創資訊" in s.search_text and "sci99" in s.search_text
    for key in keys:
        s = data.series[key]
        assert s.config == json.loads(conn.execute(
            "SELECT config_json FROM series_version WHERE series_id=? ORDER BY version DESC LIMIT 1",
            (s.series_id,)).fetchone()[0])
    assert before == {t: [tuple(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in before}


def test_user_english_override_only_loses_its_publisher_annotation():
    assert export._pick_en("", {}, "custom", {"custom": "Custom Grade 123 (N330, SCI99)"}) == "Custom Grade 123 (N330)"


def test_customs_display_keeps_direction_and_refined_grade_without_market_suffix(conn):
    keys = ["grease.eu.customs.glycerol_import", "grease.eu.customs.glycerol_export"]
    for key, flow, basis in zip(keys, ("import", "export"), ("CIF", "FOB"), strict=True):
        _seed(conn, key, values=[("2026-09-01", "2026-09", "100")], frequency="M",
              adapter_config={"english_name": f"Glycerol (refined) · EU {flow} {basis}", "flow": flow, "basis": basis})
    data = market.MarketData(conn)
    assert data.series[keys[0]].name == "精製甘油進口"
    assert data.series[keys[1]].name == "精製甘油出口"
    assert data.series[keys[0]].english == "Glycerol (refined) (Import)"
    assert data.series[keys[1]].english == "Glycerol (refined) (Export)"
    assert [data.series[k].basis for k in keys] == ["CIF", "FOB"]
