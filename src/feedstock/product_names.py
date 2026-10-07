"""Concise display labels; never price identities, parser inputs or merge rules."""
from __future__ import annotations

import re

# Companion sources can be queried independently even when they are not columns
# in a historical book. Preserve their own grades instead of borrowing a spine's.
SHORT_NAMES = {
    "batt.cn.spot.lithium_carbonate_sci": "碳酸鋰電池級現貨",
    "batt.cn.spot.lithium_hydroxide_cngold": "氫氧化鋰電池級",
    "chlor.cn.spot.bromine_cngold": "溴素（工業級 · 罐裝）",
    "chlor.cn.spot.bromine_sci": "溴素全國成交價",
    "chlor.cn.spot.caustic_soda_cngold": "燒鹼32%液鹼離子膜一等品",
    "chlor.cn.spot.fluorite_cngold": "螢石FC-97化工用濕態",
    "chlor.cn.spot.hydrochloric_acid_cngold": "鹽酸31.0%min",
    "chlor.cn.spot.hydrofluoric_acid_cngold": "氫氟酸工業級99.95優等品",
    "chlor.cn.spot.soda_ash_light_cngold": "純鹼輕質99.20%min優等品",
    "cn.spot.abs_cngold": "ABS通用級",
    "cn.spot.acetic_acid_cngold": "醋酸優等品",
    "cn.spot.acetic_anhydride_cngold": "醋酐優等品",
    "cn.spot.acetone_cngold": "丙酮",
    "cn.spot.acn_an_cngold": "丙烯腈",
    "cn.spot.adipic_acid_cngold": "己二酸",
    "cn.spot.aniline_cngold": "苯胺",
    "cn.spot.bac_cngold": "醋酸丁酯國標99.9%",
    "cn.spot.bd_cngold": "丁二烯",
    "cn.spot.bdo_cngold": "1,4-丁二醇",
    "cn.spot.bpa_sci": "雙酚A華東商談中點",
    "cn.spot.br_cngold": "順丁橡膠BR9000",
    "cn.spot.chlorinated_paraffin_ppi": "氯化石蠟月末價",
    "cn.spot.jet_kerosene": "航煤中國市場價",
    "cn.spot.jet_kerosene_ndrc": "航煤發改委出廠價",
    "cn.spot.cpl_cngold": "己內醯胺優等品",
    "cn.spot.cpl_sci": "己內醯胺華東液體成交中點",
    "cn.spot.cyclohexane_cngold": "環己烷優等品99%",
    "cn.spot.cyclohexanone_cngold": "環己酮優等品",
    "cn.spot.cyclohexanone_sci": "環己酮山東市場中點",
    "cn.spot.dbp_cngold": "DBP鄰苯二甲酸二丁酯",
    "cn.spot.deg_cngold": "二甘醇優等品≥99.9%",
    "cn.spot.dmf_cngold": "DMF含量99%",
    "cn.spot.dop_cngold": "DOP鄰苯二甲酸二辛酯",
    "cn.spot.ea_cngold": "醋酸乙酯國標優等品",
    "cn.spot.ech_cngold": "環氧氯丙烷",
    "cn.spot.eo_cngold": "環氧乙烷工業級99.90%優等品",
    "cn.spot.ethanol_cngold": "乙醇95%食品級",
    "cn.spot.eva_cngold": "EVA發泡級",
    "cn.spot.gbl_sci": "GBL華東評估中點／下週預測",
    "cn.spot.hdpe_cngold": "HDPE 5000S拉絲級",
    "cn.spot.ipa_cngold": "異丙醇",
    "cn.spot.ldpe_cngold": "LDPE 2426H薄膜級",
    "cn.spot.ma_cngold": "順酐",
    "cn.spot.mdi_cngold": "聚合MDI PM200合格品",
    "cn.spot.meg_cngold": "乙二醇聚酯級",
    "cn.spot.mek_cngold": "丁酮通用級≥99.5%",
    "cn.spot.mibk_cngold": "MIBK 99.5",
    "cn.spot.mibk_sciw": "MIBK華東市場中點",
    "cn.spot.mixed_xylene_cngold": "混二甲苯異構級",
    "cn.spot.mtbe_cngold": "MTBE",
    "cn.spot.n_butanol_cngold": "正丁醇",
    "cn.spot.nbr_cngold": "丁腈橡膠NBR",
    "cn.spot.nparaffin_jinling_sci": "重蠟C14-C17金陵掛牌",
    "cn.spot.nparaffin_light_jinling_sci": "輕蠟C10-C13金陵掛牌",
    "cn.spot.pa6_sci": "PA6華東常規紡中黏有光",
    "cn.spot.pa_cngold": "苯酐≥99.0%",
    "cn.spot.pc_cngold": "PC通用級",
    "cn.spot.pg_cngold": "丙二醇優級≥99.5%",
    "cn.spot.phenol_cngold": "苯酚",
    "cn.spot.pmma_cngold": "PMMA通用透明級",
    "cn.spot.po_cngold": "環氧丙烷",
    "cn.spot.ps_cngold": "PS 525注塑級",
    "cn.spot.sbr_cngold": "丁苯橡膠SBR 1502",
    "cn.spot.spandex_sci": "氨綸40D華東成交中點",
    "cn.spot.tdi_cngold": "TDI優級品99.5%",
    "cn.spot.toluene_cngold": "甲苯",
    "coal.cn.idx.nbs_thermal_5500": "動力煤山西優混5500",
    "coal.cn.spot.ammonium_sulfate_ppi": "硫酸銨",
    "coal.cn.spot.anthracite_sci": "無煙煤晉城洗小塊",
    "coal.cn.spot.calcium_carbide_cngold": "電石一級品",
    "coal.cn.spot.carbon_black_ppi": "炭黑",
    "coal.cn.spot.chloroform_ppi": "三氯甲烷",
    "coal.cn.spot.chloroform_sci": "三氯甲烷華泰廠報",
    "coal.cn.spot.crude_benzene_sci": "粗苯盛發焦化週定價",
    "coal.cn.spot.dcm_ppi": "二氯甲烷",
    "coal.cn.spot.dcm_sci": "二氯甲烷山東散水",
    "coal.cn.spot.formaldehyde_ppi": "甲醛",
    "coal.cn.spot.ht_coal_tar_sci": "高溫煤焦油山東商談",
    "coal.cn.spot.methanol_cngold": "甲醇",
    "coal.cn.spot.thermal_coal_ppi": "動力煤",
    "fert.cn.spot.ammonia_cngold": "液氨優等品",
    "fert.cn.spot.dap_sci": "磷酸二銨64%全國市場均價",
    "fert.cn.spot.map_cngold": "磷酸一銨55%粉狀",
    "fert.cn.spot.nitric_acid_cngold": "硝酸工業級98%濃硝酸",
    "fert.cn.spot.phosphoric_acid_cngold": "磷酸工業級優等級85%",
    "fert.cn.spot.phosphoric_acid_sci": "磷酸工業級85%熱法",
    "fert.cn.spot.potassium_chloride_cngold": "氯化鉀62%氧化鉀優等品",
    "fert.cn.spot.potassium_sulfate_cngold": "硫酸鉀氧化鉀≥50%顆粒",
    "fert.cn.spot.sulfuric_acid_cngold": "硫酸工業級98%濃硫酸",
    "fert.cn.spot.urea_cngold": "尿素中小顆粒優等品",
    "fert.cn.spot.urea_sci": "尿素中小顆粒全國市場均價",
    "fert.cn.spot.yellow_phosphorus_cngold": "黃磷優等品含量≥99.90%",
    "grease.cn.fatty_alcohol_c1214_sci": "脂肪醇C12-14華東均價",
    "grease.cn.fatty_amine_sciw": "脂肪胺氫化牛脂基伯胺",
    "grease.cn.glycerin_95_east": "甘油95%華東",
    "grease.cn.glycerin_95_south": "甘油95%華南",
    "grease.cn.glycerin_995_east": "甘油99.5%華東",
    "grease.cn.glycerin_usp_import": "甘油USP進口",
    "grease.cn.lauric_acid_sci": "月桂酸華東進口",
    "grease.cn.np10": "NP-10",
    "grease.cn.oleic_acid_pko_sciw": "棕櫚仁油酸",
    "grease.cn.stearic_acid_sci": "硬脂酸國產一級",
    "grease.intl.groundnut_oil": "花生油",
    "grease.intl.sunflower_oil": "葵花油",
    "grease.sea.glycerin_80_cnf": "甘油80%東南亞CNF中國",
    "grease.sea.glycerin_usp_cnf": "甘油USP東南亞進口CNF中國",
    "inorg.cn.spot.hydrogen_peroxide_cngold": "雙氧水27.5%min",
    "inorg.cn.spot.titanium_dioxide_cngold": "鈦白粉硫酸法金紅石型",
    "intl.spot.crude_dubai": "杜拜Dubai",
    "intl.asia.reference.methanol_methanex": "甲醇",
    "intl.cn.reference.methanol_methanex": "甲醇",
    "intl.eu.reference.methanol_methanex": "甲醇",
    "intl.na.reference.methanol_methanex": "甲醇未折扣參考價",
    "tw.crude.brent": "布蘭特Brent",
    "tw.crude.wti": "西德州WTI",
    "intl.us.spot.brent_eia": "布蘭特Brent現貨",
    "intl.us.spot.wti_eia": "西德州WTI現貨",
    "intl.us.spot.gasoline_usgc_eia": "汽油美灣現貨",
    "intl.us.spot.diesel_usgc_eia": "柴油美灣現貨",
    "intl.us.spot.henry_hub_eia": "天然氣Henry Hub現貨",
    "intl.us.spot.propane_mont_belvieu_eia": "丙烷Mont Belvieu現貨",
    "cn.trade.lab_export": "LAB中國出口",
    "cn.trade.lab_import": "LAB中國進口",
    "es.trade.lab_export": "LAB西班牙出口",
    "id.trade.lab_export": "LAB印尼出口",
    "jp.trade.lab_import_kobe": "LAB日本神戶關進口",
    "jp.trade.lab_import_osaka": "LAB日本大阪關進口",
    "jp.trade.lab_import_tokyo": "LAB日本東京關進口",
    "jp.trade.lab_import_yokohama": "LAB日本橫濱關進口",
    "kr.trade.lab_export": "LAB韓國出口",
    "kr.trade.lab_mirror": "LAB韓國出口CIF鏡像全量",
    "my.trade.lab_import": "LAB馬來西亞進口CIF",
    "ph.trade.lab_import": "LAB菲律賓進口",
    "sa.trade.lab_export": "LAB沙烏地出口",
    "th.trade.lab_export": "LAB泰國出口FOB",
    "tw.trade.lab_export": "LAB台灣出口CIF鏡像",
    "vn.trade.lab_import": "LAB越南進口",
}

EN_NAMES = {
    "chlor.cn.spot.bromine_cngold": "Bromine (Industrial Grade · Cans)",
    "cn.spot.cyclohexane_cngold": "Cyclohexane",
    "batt.cn.spot.lithium_carbonate_sci": "Lithium Carbonate (Battery Grade)",
    "batt.cn.spot.lithium_hydroxide_cngold": "Lithium Hydroxide (Battery Grade)",
    "cn.spot.hdpe_cngold": "HDPE 5000S (Yarn Grade)",
    "cn.spot.ldpe_cngold": "LDPE 2426H (Film Grade)",
    "grease.sea.glycerin_80_cnf": "Glycerin 80%",
    "grease.sea.glycerin_usp_cnf": "Glycerin USP",
    "intl.asia.reference.methanol_methanex": "Methanol",
    "intl.cn.reference.methanol_methanex": "Methanol",
    "intl.eu.reference.methanol_methanex": "Methanol",
    "intl.na.reference.methanol_methanex": "Methanol (non-discounted reference)",
}

TRADE_NAMES = {}
for _commodity, (_zh, _en) in {
    "methanol": ("甲醇", "Methanol"), "benzene": ("苯", "Benzene"),
    "toluene": ("甲苯", "Toluene"), "meg": ("乙二醇", "Monoethylene glycol (MEG)"),
    "glycerol": ("精製甘油", "Glycerol (refined)"),
}.items():
    for _region in ("eu", "us"):
        for _flow, _direction in (("import", "進口"), ("export", "出口")):
            _key = f"{'grease' if _commodity == 'glycerol' else 'intl'}.{_region}.customs.{_commodity}_{_flow}"
            SHORT_NAMES[_key] = _zh + _direction
            EN_NAMES[_key] = f"{_en} ({_flow.title()})"
            TRADE_NAMES[_key] = _flow

# Remove publisher annotations only. Exchange names, manufacturers, grades and
# trade terms are meaningful descriptions and must remain.
_PUBLISHER = re.compile(
    r"金投(?:價格網|价格网)?|卓[創创](?:資訊|资讯)?|生意[社設设](?:基[準准][價价])?"
    r"|中國商務部|中国商务部|國統局|国统局|MOEA|MOFCOM|路透社?|Reuters"
    r"|\b(?:SCI99|SunSirs|Cngold|NBS|100ppi)\b|隆[眾众衆](?:資訊|资讯)?"
    r"|World Bank|世界銀行|世界银行|前瞻(?:數據庫|数据库|資料)?|(?:上海)?[鋼钢]聯"
    r"|百川盈孚|Methanex|UN Comtrade|Eurostat|US Census|美國 Census|Yahoo(?: Finance)?"
    r"|\b(?:MPOB|EIA|FRED|Opinet)\b|e-Stat",
    re.I,
)
_NOTE = re.compile(r"([（(])([^（）()]*)([）)])")
_CADENCE_UNIT = re.compile(
    r"^(?:日度|日報|日報價|週度|周度|週評|月度|季價|旬均價|板\s*\d+"
    r"|USD/桶|(?:CNY|USD|EUR)/(?:MT|KG|bbl|gal|MMBtu)|(?:daily|monthly|quarterly))$",
    re.I,
)


def source_free_name(name: str) -> str:
    """Remove source fragments while preserving other parenthesised qualifiers."""
    def note(match: re.Match) -> str:
        body = match[2]
        if not _PUBLISHER.search(body):
            return match[0]
        parts = [p.strip() for p in re.split(r"[,，·]", body)]
        kept = [p for p in parts if p and not _PUBLISHER.search(p) and not _CADENCE_UNIT.fullmatch(p)]
        return match[1] + ", ".join(kept) + match[3] if kept else ""

    clean = _NOTE.sub(note, name or "")
    # Bare source descriptions follow the actual product/specification. Keep an
    # all-publisher label intact rather than returning an empty commodity name.
    if match := _PUBLISHER.search(clean):
        prefix = clean[:match.start()].rstrip(" ·,，/(")
        if prefix:
            qualifiers = [m[0] for m in _NOTE.finditer(clean[match.start():])
                          if not _CADENCE_UNIT.fullmatch(m[2].strip())]
            clean = " ".join((prefix, *qualifiers))
    return re.sub(r"\s+", " ", clean).strip()


def english_display_name(key: str, name: str) -> str:
    clean = source_free_name(name)
    if key in TRADE_NAMES and "·" in clean:
        # The market and trade basis have their own fields; retain trade direction
        # so imports and exports still have distinct captions in pickers/charts.
        return clean.split("·", 1)[0].strip() + f" ({TRADE_NAMES[key].title()})"
    return clean
