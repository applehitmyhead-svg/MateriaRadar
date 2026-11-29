"""Reference identifiers retain forms, grades, source evidence and text digits."""
import re
from contextlib import closing

import pytest
from openpyxl import Workbook, load_workbook

from feedstock import market_export
from feedstock import product_identifiers as ids


def test_registry_codes_have_evidence_and_valid_digits():
    data = ids.registry()
    assert len(data["products"]) > 300
    for name, record in {**data["products"], **data["overrides"]}.items():
        for field, source in (("hs", "hs_sources"), ("ccc", "ccc_sources"),
                              ("cas", "identity_sources"), ("un", "identity_sources")):
            if record[field]:
                urls = record.get("transport_sources") if field == "un" else None
                urls = urls or record[source]
                assert urls and all(url.startswith("https://") for url in urls), (name, field)
        assert all(ids.valid_cas(code) for code in record["cas"]), name
        assert all(re.sub(r"\D", "", code)[:6] in record["hs"] for code in record["ccc"]), name
        assert record["transport_status"] != "not_listed", name


@pytest.mark.parametrize(("code", "valid"), [
    ("67-56-1", True), ("1310-73-2", True), ("9006-04-6", True),
    ("67-56-2", False), ("67561", False), ("UN1230", False), ("", False),
])
def test_cas_validation_uses_check_digit(code, valid):
    assert ids.valid_cas(code) is valid


@pytest.mark.parametrize(("key", "hs", "un"), [
    ("chlor.cn.spot.caustic_flake", "281511", "1823"),
    ("chlor.cn.spot.caustic_soda", "281512", "1824"),
    ("chlor.cn.fut.czce.caustic_soda", "281512", "1824"),
])
def test_liquid_and_solid_soda_have_separate_classifications(key, hs, un):
    codes = ids.lookup(key)
    assert codes.hs == (hs,) and codes.un == (un,)
    assert codes.cas == ("1310-73-2",)


def test_polymeric_and_pure_mdi_are_separate():
    pure, polymer = ids.lookup("cn.spot.pure_mdi_sci"), ids.lookup("cn.spot.mdi")
    assert pure.hs == ("292910",) and pure.cas == ("101-68-8",)
    assert polymer.hs == ("390931",) and polymer.cas == ("9016-87-9",)


def test_chemical_grade_references_do_not_assign_unrelated_cas():
    assert ids.lookup("grease.kr.fatty_alcohol_c12").cas == ("112-53-8",)
    assert ids.lookup("grease.cn.fatty_alcohol_c1214").cas == ("80206-82-2",)
    assert ids.lookup("grease.kr.fatty_amine").cas == ("112-18-5",)
    assert ids.lookup("grease.cn.fatty_amine").cas == ("61788-45-2",)
    assert ids.lookup("inorg.cn.spot.zinc_sulfate").cas == ("7446-20-0",)
    assert not ids.lookup("batt.cn.spot.ncm_sci").cas


def test_unknown_and_fx_identifiers_remain_empty_and_localized():
    unknown = ids.lookup("cn.spot.unidentified")
    assert not any((unknown.hs, unknown.ccc, unknown.cas, unknown.un))
    assert "待確認" in unknown.caption() and "Pending verification" in unknown.caption("en")
    assert len(unknown.caption().splitlines()) == 3
    fx = ids.lookup("intl.fx.usdtwd", "Methanol", "Methanol")
    assert not any((fx.product, fx.hs, fx.ccc, fx.cas, fx.un))


def test_summary_identifier_sheet_roundtrip_keeps_codes_text_and_original_prices(tmp_path, monkeypatch):
    reference = ids.ProductIdentifiers(
        hs=("010121",), ccc=("0101.21.00.00-7",), cas=("67-56-1",),
        un=("0123",), transport_status="listed", note="條件參考",
        hs_sources=("https://www.wcoomd.org/",),
        ccc_sources=("https://hscode.customs.gov.tw/",),
        identity_sources=("https://chemicalsafety.ilo.org/",),
        reviewed_on="2026-10-12")
    monkeypatch.setattr(ids, "lookup", lambda *_: reference)
    wb = Workbook()
    wb.active.title = "prices"
    wb.active.append(["date", "value", "unit"])
    wb.active.append(["2026-10-09", 703.3, "CNY/MT"])
    ws = wb.create_sheet(market_export.IDENTIFIER_SHEET)
    entry = dict(key="cn.spot.a", industry="石油化學", chinese="商品", english="Commodity", item="A")
    market_export.identifier_sheet(ws, [entry, {**entry, "key": "intl.fx.usdtwd"}])
    path = tmp_path / "summary.xlsx"
    wb.save(path)
    wb.close()
    with closing(load_workbook(path)) as loaded:
        assert list(loaded["prices"].values) == [
            ("date", "value", "unit"), ("2026-10-09", 703.3, "CNY/MT")]
        sheet = loaded[market_export.IDENTIFIER_SHEET]
        assert sheet.max_row == 4 and sheet.freeze_panes == "E4"
        assert [sheet.cell(4, c).value for c in range(5, 9)] == [
            "010121", "0101.21.00.00-7", "67-56-1", "0123"]
        assert all(sheet.cell(4, c).data_type == "s" and sheet.cell(4, c).number_format == "@"
                   for c in range(5, 9))
        assert [sheet.cell(4, c).hyperlink.target for c in range(10, 13)] == [
            reference.hs_sources[0], reference.ccc_sources[0], reference.identity_sources[0]]
        assert len(sheet["O4"].value.splitlines()) == 3


def test_non_dangerous_and_pending_have_distinct_excel_values():
    wb = Workbook()
    market_export.identifier_sheet(wb.active, [
        dict(key="intl.spot.rubber_tsr20_sgx", industry="石油化學", chinese="天然橡膠",
             english="Natural Rubber", item="NR"),
        dict(key="cn.spot.unidentified", industry="石油化學", chinese="未知", english="Unknown", item=""),
    ])
    assert wb.active["H4"].value == "無" and "非危險品" in wb.active["I4"].value
    assert wb.active["H5"].value == "待確認" and "待" in wb.active["I5"].value
    wb.close()


def test_compact_caption_retains_every_conditional_code():
    codes = ids.lookup("grease.cn.rapeseed_oil")
    text = codes.caption("en", compact=True)
    assert len(text.splitlines()) == 3
    assert "HS CODE:" in text and "CAS:" in text and "UN:" in text
    assert "HS6" not in text and "CCC" not in text
    for field in ("hs8", "cas", "un"):
        assert all(value in text for value in getattr(codes, field))
    assert all(value not in text for value in codes.ccc)
    assert "UN: N/A" in codes.caption("en")


def test_compact_empty_codes_do_not_claim_non_dangerous_status():
    pending = ids.lookup("cn.spot.unidentified")
    rubber = ids.lookup("intl.spot.rubber_tsr20_sgx")
    assert "UN: Pending verification" in pending.caption("en", compact=True)
    assert "UN: Pending verification" in pending.caption("en")
    assert rubber.transport_status == "non_dangerous"
    assert "UN: N/A" in rubber.caption("en")


def test_hs_display_uses_eight_ccc_digits_and_deduplicates_tariff_suffixes():
    codes = ids.ProductIdentifiers(
        hs=("010121", "010129"),
        ccc=("0101.21.00.00-7", "0101.21.00.10-5", "0101.29.00.00-0"),
        cas=("67-56-1",), un=("0123",))
    assert codes.hs8 == ("0101.21.00", "0101.29.00")
    assert codes.caption(compact=True).splitlines() == [
        "HS CODE: 0101.21.00 / 0101.29.00", "CAS: 67-56-1", "UN: 0123"]
    assert codes.ccc == ("0101.21.00.00-7", "0101.21.00.10-5", "0101.29.00.00-0")
    assert codes.hs == ("010121", "010129")


def test_hs_display_does_not_guess_eight_digits_from_an_hs6_only_reference():
    codes = ids.ProductIdentifiers(hs=("291412",))
    assert not codes.hs8
    assert codes.caption(compact=True).splitlines()[0] == "HS CODE: —"


def test_methyl_ethyl_ketone_display_matches_requested_identifiers():
    codes = ids.lookup("cn.spot.mek")
    assert codes.caption(compact=True).splitlines() == [
        "HS CODE: 2914.12.00", "CAS: 78-93-3", "UN: 1193"]
    assert "CCC" not in codes.caption() and "HS6" not in codes.caption()

def test_reviewed_transport_status_tracks_grade_and_public_evidence():
    catalog = ids.registry()
    eps, polystyrene = catalog["products"]["eps"], catalog["products"]["ps"]
    assert eps["un"] == ["2211"] and polystyrene["transport_status"] == "non_dangerous"
    assert catalog["products"]["dcpd"]["un"] == ["2048"]
    assert catalog["products"]["formaldehyde"]["transport_status"] == "conditional"
    phthalic = catalog["products"]["pa"]
    assert phthalic["transport_status"] == "conditional" and "0.05%" in phthalic["transport_note"]
    fibre = ids.lookup("cn.spot.carbon_fiber_t700_12k_guotai")
    assert [fibre.transport_display(lang) for lang in ("zh-TW", "en", "ja", "ko")] == [
        "無", "N/A", "該当なし", "해당 없음"]
    assert fibre.transport_sources and fibre.transport_reviewed_on
    crude = ids.lookup("grease.id.glycerin_crude_fob")
    assert not crude.un and crude.transport_status == "conditional"
    assert "methanol" in crude.description("en")
