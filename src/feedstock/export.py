"""Render the mainline spot product catalog to a macro-enabled .xlsm workbook.

Kept out of the core import graph: only `feedstock export` imports this module, so the
package's minimal runtime (no pandas, no openpyxl) is unaffected. openpyxl is the single
optional dependency — `uv sync --extra export`, or `uv run --with openpyxl feedstock export`.
The as-of FX join and the per-category pivot are plain Python (bisect over the sorted rate
series), so pandas — with its cp314 wheel risk — stays out.

Workbook shape:
  更新價格    leftmost: the one-click refresh (an in-workbook hyperlink caught by the embedded
              VBA — see _refresh_sheet / _attach_macros); only when the target is .xlsm
  總覽        one filterable row per product (dual-currency snapshot); the opening sheet
  <10 sheets> one per category tree: date column on the left (newest first), one column per
              product, each cell that day's USD/MT (CNY/MT / the day's as-of USDCNY)
  說明        legend
"""

from __future__ import annotations

import bisect
import contextlib
import json
import math
import re
import sqlite3
import zipfile
from collections import defaultdict
from copy import copy
from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from unicodedata import east_asian_width
from urllib.parse import urlsplit

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.hyperlink import Hyperlink

from . import books, catalogs
from .commodity_names import display_names


def _make_t():
    """Simplified→Traditional converter for every Chinese string the workbook shows —
    the source boards (生意社/鋼聯) publish 简体 product names, but the catalog is read by
    a Taiwan desk, so display text is normalised to 繁體 (s2t, char-level, no regional
    idiom drift). Config/regex stay 简体 (they match the source); only display is converted.
    Falls back to identity if opencc is absent so a bare `--with openpyxl` still renders."""
    try:
        from opencc import OpenCC
        cc = OpenCC("s2t")

        def convert(s):
            if not isinstance(s, str):
                return s
            # s2t renders 皂→皁 (archaic variant); the desk uses 皂 (肥皂/皂粒). And it
            # over-formalises 台→臺, but 台灣中油 is the company's own registered brand.
            # 托 in the trade name 烏洛托品 (hexamine) is not the verb 託; s2t also picks the
            # archaic 覈 for 核 (核准／核對) — the desk writes 核.
            return (cc.convert(s).replace("皁", "皂").replace("臺灣", "台灣")
                    .replace("烏洛託品", "烏洛托品").replace("覈", "核"))
        return convert
    except Exception:
        return lambda s: s


_t = _make_t()

# Adapter source_type -> the 來源 column label (繁體). The overview names the origin here
# so the product column never has to repeat it (·韓FOB, ·WB … drop out of the name).
_SOURCE_LABEL = {
    "ppi_board": "生意社", "ppi_quotes": "生意社",
    "mysteel_hot": "上海鋼聯", "mysteel_quote": "上海鋼聯",
    "mysteel_summary": "上海鋼聯", "mysteel_nenghua": "上海鋼聯",
    "cngold_price": "金投價格網", "qianzhan_xdata": "前瞻數據庫",
    "yahoo_chart": "Yahoo", "krcustoms": "韓國海關",
    "estat_hinbetsu": "日本e-Stat", "estat_customs": "日本e-Stat",
    "fred_csv": "EIA美灣", "moea_oil": "台灣經濟部", "opinet": "韓國Opinet",
    "cpc_price": "台灣中油", "mofcom_intl_price": "中國商務部",
    "comtrade": "UN Comtrade", "worldbank_pinksheet": "World Bank",
    "gimni_json": "印尼GIMNI", "mpob_daily": "馬來MPOB",
    "czce_daily": "中國期交所", "shfe_daily": "中國期交所",
    "sina_futures": "中國期交所",              # DCE/CZCE settlements via Sina's free k-line feed
    "icc_weekly": "ICC週報", "baiinfo_lead": "百川盈孚", "oilchem_channel": "隆众資訊",
    "chemicalbook_quotes": "ChemicalBook 廠商報價",
    "oilchem_phenolic": "隆眾酚醛樹脂廠商報價",
    "oilchem_supplier": "隆眾廠商報價（公開摘要）",
    "sci99_infolist": "卓創資訊", "oilchem_public_daily": "隆眾公開晨報",
    "nbs_bulk_price": "國統局旬報", "cctd_echarts": "中國煤炭市場網",
}


def _strip_source(name: str) -> str:
    """Drop a trailing ·source/·basis segment so the overview product column carries the
    product alone (重蠟·韓FOB → 重蠟, 棕榈油·WB → 棕榈油); the 來源 column holds the origin."""
    return name.rsplit("·", 1)[0] if "·" in name else name


def _en_name(display: str) -> str:
    """The English product name out of a bilingual display_name: drop the trailing (note)
    where the source / 產地FOB / ·CIF live, then take the first English run that starts on a
    word boundary — string start (Brent 原油期货 → 'Brent') or after a space (丁酮 Methyl
    Ethyl Ketone → 'Methyl Ethyl Ketone'; 雙酚A Bisphenol A → 'Bisphenol A'; 對二甲苯 PX →
    'PX'). The boundary skips a letter fused to a 中文 name (the A in 雙酚A). Empty when the
    board gives no English (硬脂酸 印尼出口單價 → '', filled from a sibling by _zh_head)."""
    body = re.sub(r"[（(][^（()）]*[)）]", " ", display or "")   # drop (notes/別名) — incl. 產地FOB/·CIF
    for m in re.finditer(r"(?:^|(?<=\s))([A-Za-z0-9][A-Za-z0-9 .,/&#'+\-]*)", body):
        run = m.group(1).strip()
        if not re.search(r"[A-Za-z]", run):                    # a bare 1,4-/number, keep looking
            continue
        if re.fullmatch(r"[Cc]\d+(-[Cc]?\d+)?", run):          # a carbon-chain grade (C10-13), not a name
            continue
        return run
    return ""


def _zh_head(display: str) -> str:
    """The leading 中文 product token (硬脂酸 印尼出口單價 → '硬脂酸') — the key that lets a
    product's English, present on one vantage's display, fill its other vantages' rows."""
    m = re.match(r"[一-鿿]+", display or "")
    return m.group(0) if m else ""


def _english_by_head(rows_meta) -> dict[str, str]:
    """{leading-中文 token: English} learned across all series, so an origin-FOB row whose
    own board gave no English still shows it (硬脂酸·印尼FOB borrows 'Stearic Acid' from
    硬脂酸·韓CIF)."""
    out: dict[str, str] = {}
    for r in rows_meta:
        en, head = _en_name(r["display_name"]), _zh_head(r["display_name"])
        if en and head:
            out.setdefault(head, en)
    return out


# Last-resort English for product families the boards name only in 中文 (no bilingual
# sibling to borrow from): matched as a substring of the display, 简/繁 variants listed.
_EN_KEYWORDS = [
    ("全馏分", "mixed-paraffin"), ("全餾分", "mixed-paraffin"),   # full-cut, before 液蜡/重蜡
    ("氯化石蜡", "Chlorinated Paraffin"), ("氯化石蠟", "Chlorinated Paraffin"),
    ("轻蜡", "n-paraffin (light)"), ("輕蠟", "n-paraffin (light)"),
    ("重蜡", "n-paraffin (heavy)"), ("重蠟", "n-paraffin (heavy)"),
    ("液蜡", "n-paraffin"), ("液蠟", "n-paraffin"),
    ("液體石蠟", "n-paraffin"), ("正构烷烃", "n-paraffin"),
    ("精炼棕榈", "RBD Palm Oil"), ("精煉棕榈", "RBD Palm Oil"),
    ("脂肪酸馏出物", "PFAD"), ("脂肪酸餾出物", "PFAD"), ("PFAD", "PFAD"),
    ("脂肪醇", "Fatty Alcohol"),
    ("航空煤油", "Kerosene"), ("煤油", "Kerosene"),
    ("间二甲苯", "Meta-Xylene"), ("間二甲苯", "Meta-Xylene"),
    ("癸二酸酯", "Dioctyl Sebacate"),
]


# The desk's own English product names (from its India 供應商產品 list, 2024-10) — the
# authority for the 英文名稱 column and the fix for the few the auto-extractor mangles: the
# 純苯 FOB rows extract 'FOB' (and pollute the shared 純苯 head), DOS becomes 'Bis  Sebacate'
# once its (2-Ethylhexyl) note is stripped, PMMA becomes 'Poly', and ABS/EVA/TDI/PTA keep a
# stray acronym prefix ('EVA  Ethylene…'). Keyed by catalog suffix; wins over extraction.
EN_OVERRIDE = {
    "ethylene_nea_oilchem": "Ethylene (Northeast Asia · CFR)",
    "benzene": "Benzene", "benzene_kr": "Benzene", "benzene_kr_customs": "Benzene",
    "dos": "Dioctyl Sebacate", "pmma": "Polymethyl Methacrylate",
    "pta": "Purified Terephthalic Acid", "eva": "Ethylene Vinyl Acetate",
    "tdi": "Toluene Diisocyanate", "abs": "Acrylonitrile Butadiene Styrene",
    # 油脂化工: spell out the trade acronyms the boards give bare (CPO/PKO/RBD/PFAD/LAS/AES),
    # so 英文名稱 carries the full name as on the mainline sheet; the 同族 column keeps the acronym.
    "my.cpo_local": "Crude Palm Oil", "id.cpo_fob": "Crude Palm Oil",
    "id.cpo_reference": "Crude Palm Oil", "th.cpo_fob": "Crude Palm Oil",
    "id.pko_fob": "Palm Kernel Oil", "my.pko_fob": "Palm Kernel Oil",
    "kr.pko_refined": "Refined Palm Kernel Oil", "my.cpko_local": "Crude Palm Kernel Oil",
    "my.rbd_pko_fob": "RBD Palm Kernel Oil", "my.pke_fob": "Palm Kernel Expeller",
    "my.rbd_olein_local": "RBD Palm Olein", "my.rbd_olein_fob": "RBD Palm Olein",
    "my.rbd_stearin_local": "RBD Palm Stearin", "my.rbd_stearin_fob": "RBD Palm Stearin",
    "my.rbd_olein_fob_lz": "RBD Palm Olein", "my.rbd_stearin_fob_lz": "RBD Palm Stearin",
    "my.pfad_fob": "Palm Fatty Acid Distillate", "id.pfad_fob": "Palm Fatty Acid Distillate",
    "kr.las_surfactant": "Linear Alkylbenzene Sulfonate",
    "cn.las_surfactant": "Linear Alkylbenzene Sulfonate",
    "cn.aes_surfactant": "Alcohol Ether Sulfate",
    "intl.cno_cif_rotterdam": "Coconut Oil", "my.palm_fatty_acid_fob": "Palm Fatty Acid",
    # Exchange-settlement vantages whose display gives only the contract ticker (SC/FU/LU/MA/RU):
    # name them "<product> Futures", matching the DCE rows' own "MEG Futures" / "PP Futures".
    "crude_ine": "Crude Oil Futures", "fuel_oil_shfe": "Fuel Oil Futures",
    "lsfo_ine": "Low-Sulfur Fuel Oil Futures", "methanol_fut": "Methanol Futures",
    "nr_shfe": "Natural Rubber Futures", "pta_fut": "PTA Futures",
    "nr_rss3_sgx": "RSS3 Natural Rubber",
    # The desk's own wording, hand-entered in the workbook on 2026-09-03 and baked in here so
    # a regeneration (更新價格) reproduces it exactly.
    "meg_fut": "MEG (Futures)", "deg": "Diethylene Glycol (DEG)",
    "teg": "Triethylene Glycol (TEG)", "teg_kr": "Triethylene Glycol (TEG)",
    "dop": "Dioctyl Phthalate",          # the 生意社 board is the phthalate (user 2026-09-03)
    "chlorinated_paraffin": "Chlorinated Paraffin 52#",
    "chlorinated_paraffin_cngold": "Chlorinated Paraffin 52#",
    "dotp": "Dioctyl Terephthalate",     # cngold display name leads with the bare acronym
    "pure_mdi_sci": "Pure MDI",
    "thf_sci": "Tetrahydrofuran",
    "am_sci": "Acrylamide (crystal)",
    "pa6_sci": "Nylon-6", "pa66_sci": "Nylon-66",   # same product as the 生意社 columns, same English
    # 2026-09-03 卓創/cngold back-fill vantages (511452c): the displays lead with a bare
    # acronym the extractor keeps; spell them out to match each product's spot sibling, and
    # order the SCRWF grade like the TSR20/RSS3 siblings ("<grade> Natural Rubber").
    "mek_sci": "Methyl Ethyl Ketone", "mma": "Methyl Methacrylate", "nr": "SCRWF Natural Rubber",
    # 2026-09-03 oleochem 卓創 back-fill vantages (95a0648): bare acronyms / leaked basis or
    # grade tokens, aligned to each product's spot sibling.
    "cn.las_surfactant_sci": "Linear Alkylbenzene Sulfonate", "cn.aes_surfactant_sci": "Alcohol Ether Sulfate",
    "cn.lauric_acid_cif_sci": "Lauric Acid", "cn.soap_noodles_sciw": "Soap Noodles",
    # 台灣中油 牌價史（S1d）：display_name 自帶英文，這裡再給一份乾淨版本供 EN_OVERRIDE 優先採用。
    "gasoline92_cpc": "Unleaded Gasoline 92", "gasoline95_cpc": "Unleaded Gasoline 95",
    "gasoline98_cpc": "Unleaded Gasoline 98", "diesel_cpc": "Super Diesel",
    "marine_diesel_light_cpc": "Marine Light Diesel", "marine_diesel_heavy_cpc": "Marine Heavy Diesel",
    "mf380_cpc": "Marine Fuel Oil MF-380", "mf180_lsfo_cpc": "Low-Sulfur Marine Fuel Oil MF-180",
    "lsfo05_cpc": "Low-Sulfur Fuel Oil 0.5%", "fishing_oil_a_cpc": "Fishing Boat Fuel Oil A",
    "propane_cpc": "Propane", "butane_cpc": "Butane", "lpg_mix_cpc": "LPG (Propane-Butane Mix)",
    "base_oil_150n_baiinfo": "Base Oil Group II 150N",
    # S1 主線補充（2026-09-06）。
    "petroleum_coke": "Petroleum Coke", "asphalt": "Asphalt", "bitumen_fut": "Bitumen Futures",
    "sulfur": "Sulfur", "dea": "Diethanolamine", "tea": "Triethanolamine",
    "octanol": "2-Ethylhexanol", "n_propanol": "n-Propanol", "tba": "tert-Butanol",
    "npg": "Neopentyl Glycol", "dpg": "Dipropylene Glycol",
    "acetic_acid": "Acetic Acid", "acetic_anhydride": "Acetic Anhydride",
    "solvent_d40": "Solvent D40", "solvent_d80": "Solvent D80",
    "n_hexane": "n-Hexane", "n_heptane": "n-Heptane", "petroleum_ether": "Petroleum Ether",
    "dmf": "Dimethylformamide", "dmac": "Dimethylacetamide", "triethylamine": "Triethylamine",
    "cyclohexylamine": "Cyclohexylamine", "isophorone": "Isophorone",
    "formic_acid": "Formic Acid", "propionic_acid": "Propionic Acid", "isobutyric_acid": "Isobutyric Acid",
    "succinic_anhydride": "Succinic Anhydride", "fumaric_acid": "Fumaric Acid",
    "isobutyraldehyde": "Isobutyraldehyde",
    "eps": "Expandable Polystyrene", "silicone_dmc": "Silicone DMC", "trimethylbenzene": "Trimethylbenzene",
    "nr20_fut": "TSR20 Futures", "natgas_hh": "Henry Hub Natural Gas",
    "wb_natgas_us": "Natural Gas US", "wb_natgas_europe": "Natural Gas Europe",
    "wb_lng_japan": "LNG Japan",
    "wb_rubber_tsr20": "Rubber TSR20", "wb_rubber_rss3": "Rubber RSS3",
    # S1 補充候選 acetic_acid_cngold/acetic_anhydride_cngold/dmf_cngold/meg_cngold 已於
    # 2026-09-07 重疊閘門過閘，併入各自脊柱的 HISTORY_FILL——不再是獨立欄，移除 EN 覆寫。
    # S1b 卓創 sci99 主線補充（2026-09-06）。
    "sulfur_solid_sci": "Sulfur (Solid)", "sulfur_liquid_sci": "Sulfur (Liquid)",
    "white_oil_dalian_hengli_sci": "White Oil 68#",
    "paraffin_wax_fob_dalian_sci": "Paraffin Wax (Dalian FOB)",
    "paraffin_wax_58_refinery_sci": "Paraffin Wax 58#",
    "microwax_jinan_sci": "Microcrystalline Wax 80A",
    "lng_jiangsu_sci": "LNG", "petroleum_ether_shenmu_sci": "Petroleum Ether Type II",
    "alkylate_sci": "Alkylate Oil", "bunker_180cst_sci": "Bunker Fuel 180CST",
    "n_butane_sci": "n-Butane", "isobutane_sci": "Isobutane",
    "base_oil_150sn_regen_sci": "Base Oil 150SN (Re-refined)",
    "n_hexane_jinling_sci": "n-Hexane (Food Grade)",
    "ethane_shaanxi_sci": "Ethane", "propane_sci": "Propane",
    "glycol_ether_eb_sci": "Ethylene Glycol Butyl Ether",
    "glycol_ether_deb_sci": "Diethylene Glycol Butyl Ether",
    "pm_glycol_ether_sci": "Propylene Glycol Methyl Ether",
    "acetic_acid_fob_china_sci": "Acetic Acid (FOB China)",
    "pva_1799_sci": "Polyvinyl Alcohol 1799#",
    "ox_sci": "Ortho-Xylene", "isobutylene_sci": "Isobutylene", "piperylene_sci": "Piperylene",
    "c5_petroleum_resin_sci": "C5 Petroleum Resin", "formic_acid_99_sci": "Formic Acid 99%",
    "butyl_rubber_1675n_sci": "Butyl Rubber 1675N",
    "isoprene_rubber_ski3_sci": "Isoprene Rubber SKI-3",
    "npg_hydrogenated_sci": "Neopentyl Glycol (Hydrogenated)",
    "tpu_sci": "Thermoplastic Polyurethane",
    "ptmeg_1800_sci": "Polytetramethylene Ether Glycol 1800",
    "soft_foam_polyether_sci": "Polyether Polyol (Soft Foam)",
    "hard_foam_polyether_sci": "Polyether Polyol (Rigid Foam)",
    "pop_polyether_2045_sci": "POP Polyether 2045",
    "pom_yuyao_yth_m90_sci": "Polyoxymethylene M90",
    "pbt_sci": "Polybutylene Terephthalate", "poe_4c_import_sci": "Polyolefin Elastomer POE",
    "petg_yinjinda_yh101_sci": "PETG YH101",
    "pbat_east_china_sci": "Polybutylene Adipate Terephthalate",
    "pvc_paste_east_china_sci": "PVC Paste Resin", "pp_powder_shandong_sci": "PP Powder",
    "nmp_east_china_sci": "N-Methylpyrrolidone", "daa_jiangsu_jiye_sci": "Diacetone Alcohol",
    "cyclohexylamine_sci": "Cyclohexylamine", "sbs_fujian_f875_sci": "SBS F875",
    "cr244_hengshui_sci": "Chloroprene Rubber CR244",
    "natural_latex_thai_east_china_sci": "Natural Latex (Thailand)",
    "phenolic_resin_2123_chengfeng_sci": "Phenolic Resin 2123",
    "dcpd_98_chuanheyuan_cb": "Dicyclopentadiene (98%)",
    "dcpd_98_hengjiu_cb": "Dicyclopentadiene (98%, Wuhan Hengjiu)",
    "phenolic_resin_2123_chengfeng_oilchem": "Phenolic Resin (2123 solid, Chengfeng)",
    "carbon_fiber_t700_12k_guotai": "Carbon Fiber (T700/12K, Guotai Dacheng)",
    "dinp_east_china_sci": "Diisononyl Phthalate", "eps_jiangsu_sci": "Expandable Polystyrene",
}


def _pick_en(display: str, en_by_head: dict[str, str], key: str | None = None,
            override: dict[str, str] = EN_OVERRIDE) -> str:
    from .product_names import source_free_name

    if key and key in override:
        return source_free_name(override[key])
    en = _en_name(display) or en_by_head.get(_zh_head(display), "")
    if en:
        return source_free_name(en)
    for keyword, name in _EN_KEYWORDS:
        if keyword in (display or ""):
            return name
    return ""


# UN Comtrade rows are keyed by exporting country; the 來源 names the origin so a SE-Asia
# FOB reads 馬來·UN Comtrade rather than a bare, ambiguous 'UN Comtrade'.
_COMTRADE_ORIGIN = {"id": "印尼", "my": "馬來", "th": "泰國"}


def _source_label(series_key: str, source_type: str) -> str:
    """The 來源 label, with the exporting country prepended for UN Comtrade origin FOBs."""
    if source_type == "comtrade":
        seg = series_key.replace("grease.", "").split(".")[0]
        if seg in _COMTRADE_ORIGIN:
            return f"{_COMTRADE_ORIGIN[seg]}·UN Comtrade"
    return _SOURCE_LABEL.get(source_type, "")


# The catalog's editorial structure: series_key suffix -> category, in列出 order.
TREE: list[tuple[str, list[str]]] = [
    ("一、原油", ["crude_brent", "crude_wti", "crude_dubai", "crude_oman", "crude_ine"]),
    ("二、基礎能源／油品", ["naphtha", "naphtha_sg", "naphtha_jp", "gasoline", "gasoline_sg", "nbs_gasoline95",
                    "diesel", "diesel_jp", "diesel_ice", "nbs_diesel0", "jet_kerosene_official",
                    "jet_kerosene_kr", "jet_kerosene_sg", "jet_kerosene_jp", "jet_kerosene_usgulf", "jet_kerosene_cpc",
                    "gasoline92_cpc", "gasoline95_cpc", "gasoline98_cpc", "diesel_cpc", "marine_diesel_light_cpc",
                    "mf380_cpc", "mf180_lsfo_cpc", "lsfo05_cpc", "propane_cpc", "butane_cpc", "lpg_mix_cpc",
                    "base_oil_150n_baiinfo",
                    "fuel_oil", "fuel_oil_sg180", "fuel_oil_sg380", "fuel_oil_shfe", "lsfo_ine", "lpg", "lpg_fut",
                    "nbs_lpg", "mtbe", "mtbe_kr", "methanol", "methanol_fut",
                    # S1 主線補充（2026-09-06）：石油焦／瀝青／硫磺（生意社）＋國統局旬均 LNG。
                    "petroleum_coke", "asphalt", "bitumen_fut", "sulfur", "nbs_lng",
                    # S1b 卓創 sci99 主線補充：白油／石蠟／微晶蠟／LNG地區價／石油醚廠報／烷基化油／
                    # 船用油／丁烷異丁烷／基礎油150SN再生／正己烷金陵／硫磺固液／乙烷／丙烷（皆閘門待評，
                    # 與其它同名脊柱重疊天數不足 20 日，各自成欄，見說明）。
                    "white_oil_dalian_hengli_sci", "paraffin_wax_fob_dalian_sci", "paraffin_wax_58_refinery_sci",
                    "microwax_jinan_sci", "lng_jiangsu_sci", "alkylate_sci",
                    "bunker_180cst_sci", "n_butane_sci", "isobutane_sci", "base_oil_150sn_regen_sci",
                    "sulfur_solid_sci", "sulfur_liquid_sci", "ethane_shaanxi_sci",
                    "propane_sci"]),
    ("三、烯烴", ["ethylene", "ethylene_nea_oilchem", "ethylene_kr", "propylene", "propylene_fut", "bd", "eo", "po", "ech",
              "isobutylene_sci", "piperylene_sci"]),
    ("四、芳烴", ["benzene", "benzene_fut", "benzene_kr", "benzene_kr_customs", "nbs_benzene", "toluene", "styrene", "styrene_fut",
              "phenol", "chlorobenzene", "aniline", "px", "px_fut", "mx", "mx_jp", "mixed_xylene",
              "trimethylbenzene", "ox_sci"]),
    ("五、醇／二醇／醚", ["ethanol", "ethanol_sci", "nbs_ethanol", "ipa", "n_butanol", "sba", "meg", "meg_fut", "deg", "teg", "teg_kr",
                    "bdo", "pg", "pg_sci", "thf", "thf_sci", "mea",
                    "dea", "tea", "octanol", "n_propanol", "tba", "npg", "dpg",
                    "glycol_ether_eb_sci", "glycol_ether_deb_sci", "pm_glycol_ether_sci", "npg_hydrogenated_sci"]),
    ("六、溶劑／酮／酯", ["mek", "mek_sci", "acetone", "mibk", "cyclohexanone", "cyclohexane", "dipa", "ea", "ea_sciw", "bac", "bac_sciw", "sbac", "ipac",
                   "acetic_acid", "nbs_acetic_acid", "acetic_acid_fob_china_sci",
                   "acetic_anhydride",
                   "solvent_d40", "solvent_d80", "n_hexane", "n_hexane_jinling_sci", "n_heptane",
                   "petroleum_ether", "petroleum_ether_shenmu_sci", "dmf", "dmac",
                   "triethylamine", "cyclohexylamine", "cyclohexylamine_sci", "isophorone",
                   "daa_jiangsu_jiye_sci", "nmp_east_china_sci"]),
    ("七、酸／酸酐／中間體", ["acrylic_acid", "acrylic_acid_sci", "ba", "ba_kr", "maa", "mma", "hema", "acn_an", "am", "am_sci", "pam", "ma", "pa",
                     "adipic_acid", "cpl", "ptsa", "bpa", "pta", "pta_fut",
                     "formic_acid", "formic_acid_99_sci", "propionic_acid", "isobutyric_acid",
                     "succinic_anhydride", "fumaric_acid", "isobutyraldehyde",
                     "c5_petroleum_resin_sci", "phenolic_resin_2123_chengfeng_sci", "dcpd_98_chuanheyuan_cb", "dcpd_98_hengjiu_cb", "phenolic_resin_2123_chengfeng_oilchem", "carbon_fiber_t700_12k_guotai"]),
    ("八、增塑劑／石蠟", ["dop", "dotp", "dbp", "dos", "dos_kr", "chlorinated_paraffin_cngold", "chlorinated_paraffin",
                   "nbs_paraffin",
                   "nparaffin_heavy_kr", "nparaffin_heavy_jp", "nparaffin_1", "nparaffin_2",
                   "nparaffin_fushun", "nparaffin_fushun_sci", "nparaffin_jinling", "nparaffin_jinxi_sci",
                   "nparaffin_yitai",
                   "nparaffin_light_kr", "nparaffin_light_jp", "nparaffin_light_jinling",
                   "nparaffin_light_luan", "nparaffin_light_sxhd", "dinp_east_china_sci"]),
    ("九、聚合物／樹脂", ["hdpe", "ldpe", "lldpe", "lldpe_fut", "nbs_lldpe", "eva", "pp", "pp_fut", "nbs_pp", "pp_fiber",
                   "pp_powder_shandong_sci", "pvc", "pvc_fut", "pvc_paste_east_china_sci", "ps", "eps",
                   "eps_jiangsu_sci", "abs", "pc",
                   "pet", "pet_fut", "pmma", "psf", "psf_fut", "epoxy_resin", "epoxy_resin_sci", "pa6",
                   "pa66", "pa66_sci", "spandex", "silicone_dmc",
                   "pva_1799_sci", "pom_yuyao_yth_m90_sci", "pbt_sci", "poe_4c_import_sci",
                   "petg_yinjinda_yh101_sci", "pbat_east_china_sci"]),
    ("十、聚氨酯", ["mdi", "pure_mdi_sci", "tdi",
              "soft_foam_polyether_sci", "hard_foam_polyether_sci", "pop_polyether_2045_sci",
              "ptmeg_1800_sci", "tpu_sci"]),
    ("十一、橡膠", ["br", "sbr", "nbr", "nr", "nbs_nr", "br_fut", "nbs_br", "nr_shfe", "nr20_fut",
               "nr_tsr20_sgx", "nr_rss3_sgx",
               "butyl_rubber_1675n_sci", "isoprene_rubber_ski3_sci", "sbs_fujian_f875_sci",
               "cr244_hengshui_sci", "natural_latex_thai_east_china_sci",
               "wb_rubber_tsr20", "wb_rubber_rss3"]),
    ("十二、天然氣", ["natgas_hh", "wb_natgas_us", "wb_natgas_europe", "wb_lng_japan"]),
]
# One continuous column per product: the 生意社 daily is the spine and the free archives
# behind it back-fill only the days the spine lacks (setdefault: spine > first fill > next).
# _cngold = 金投价格网 daily national reference (2023-10→), _sci = 卓创 daily assessment
# summaries (rolling 1yr), _sciw = 卓创 weekly 周评. 氯化石蠟 is the original case:
# the 52# quote stream > cngold > the delisted 生意社 基准价. Fill suffixes never get
# their own column; they exist only to be merged here (2026-09-03).
HISTORY_FILL: dict[str, list[str]] = {
    # 氯化石蠟52#: the 金投 daily national reference is the spine (user 2026-09-04), the
    # 生意社 基准价 (2019-2024, month board delisted) fills the years behind it; the 生意社
    # 52# 報價中位數 (multi-vendor asks, mixed grades, 2026-08-24→) is its own column.
    "chlorinated_paraffin_cngold": ["chlorinated_paraffin_ppi"],
    "cyclohexanone": ["cyclohexanone_cngold", "cyclohexanone_sci"],
    "bpa": ["bpa_sci"],
    "cpl": ["cpl_cngold", "cpl_sci"],
    "mibk": ["mibk_cngold", "mibk_sciw"],           # daily 金投 ahead of the weekly 卓創 ladder
    # 溶劑酮酯／酸酸酐 (2026-09-04): the 金投 daily reference behind the 生意社 spines.
    "mek": ["mek_cngold"], "cyclohexane": ["cyclohexane_cngold"], "ea": ["ea_cngold"],
    "bac": ["bac_cngold"], "pa": ["pa_cngold"],
    "eo": ["eo_cngold"],                            # 烯烴 (2026-09-05)
    "acetone": ["acetone_cngold"],
    "toluene": ["toluene_cngold"],
    "ipa": ["ipa_cngold"],
    "n_butanol": ["n_butanol_cngold"],
    "phenol": ["phenol_cngold"],
    "aniline": ["aniline_cngold"],
    "bd": ["bd_cngold"],
    "acn_an": ["acn_an_cngold"],
    "ma": ["ma_cngold"],
    "adipic_acid": ["adipic_acid_cngold"],
    "bdo": ["bdo_cngold"],
    "dop": ["dop_cngold"],
    "dbp": ["dbp_cngold"],
    # 聚合物樹脂／聚氨酯 (2026-09-04): the 生意社 spines had month points only before their
    # 2026-05-27 daily board; the 金投 daily reference (an exact mirror) fills 2025-07-23→.
    "hdpe": ["hdpe_cngold"], "ldpe": ["ldpe_cngold"], "eva": ["eva_cngold"], "ps": ["ps_cngold"],
    "abs": ["abs_cngold"], "pc": ["pc_cngold"], "pmma": ["pmma_cngold"], "mdi": ["mdi_cngold"],
    "tdi": ["tdi_cngold"],
    # 醇二醇醚 (2026-09-04): the 金投 daily reference behind the 生意社 spines — all three
    # exact mirrors (72 overlapping days, median 0.0%; 乙醇 95% 食品級 is the 生意社 basis too).
    # The 卓創 columns stay separate: ethanol_sci -2.3%, pg_sci -6.8% against the spine.
    "ethanol": ["ethanol_cngold"], "deg": ["deg_cngold"], "pg": ["pg_cngold"],
    # 卓創 daily reports on the 生意社 level fill behind the spine: 氨綸40D (overlap median
    # -0.6%) and PA6 (-1.6% — 0.09 points past the 1.5% gate, accepted by the user
    # 2026-09-04); PA66 (-7.4%) and 環氧 E-51 (-1.7%) stay their own columns.
    "spandex": ["spandex_sci"], "pa6": ["pa6_sci"],
    # 金陵 液蠟 挂牌價: the 鋼聯 快訊 spine and the 卓創 energy 廠家日報 quote the same monthly
    # list price (2026-09: 9900 / 10600 on both) — the daily 卓創 posts fill the spine's gaps.
    "nparaffin_jinling": ["nparaffin_jinling_sci"],
    "nparaffin_light_jinling": ["nparaffin_light_jinling_sci"],
    "mixed_xylene": ["mixed_xylene_cngold"],
    "po": ["po_cngold"],
    "ech": ["ech_cngold"],
    "mtbe": ["mtbe_cngold"],
    "nbr": ["nbr_cngold"],
    "sbr": ["sbr_cngold"],
    "br": ["br_cngold"],
    # S1 主線補充（2026-09-06）：硫磺 — 金投全國參考價(2025-04→) 回補生意社脊柱缺口，重疊 70 日
    # 中位差 0.00%（過閘）。
    "sulfur": ["sulfur_cngold"],
    # 重疊閘門重評（2026-09-07）：acetic_acid/acetic_anhydride/dmf/meg 的金投候選 2026-09-04
    # 首次登記時快照 0 筆重疊（閘門待評，各自獨立成欄）；本次重評重疊已累積 66-171 日，四者
    # 中位差皆 0.00%（金投精確鏡射生意社脊柱），過閘併入。
    "acetic_acid": ["acetic_acid_cngold"], "acetic_anhydride": ["acetic_anhydride_cngold"],
    "dmf": ["dmf_cngold"], "meg": ["meg_cngold"],
}
# International proxy columns: catalog suffix -> (full series key, factor to USD/MT).
# These series are already USD-denominated (no FX join); `factor` converts the source
# unit to USD/MT — e.g. EIA jet fuel is USD/gal and 1 MT jet ≈ 7.88 bbl = 330.96 gal
# (BP conversion factor), so ×330.96. They appear ONLY on category sheets (the 總覽
# snapshot stays a pure China-spot view).
PROXY: dict[str, tuple[str, float]] = {
    "jet_kerosene_usgulf": ("intl.spot.kerosene", 330.96),
    # 台灣中油 JET A-1 國際線 USD/L → USD/MT at 0.798 kg/L (same BP basis as the Gulf
    # jet gal factor: 330.96 gal/MT × 3.78541 L/gal = 1252.87 L/MT).
    "jet_kerosene_cpc": ("tw.spot.jet_kerosene_cpc", 1252.87),
    # Crude oil benchmarks kept in their native USD/bbl (user 2026-08-28) — the 原油 sheet
    # is labelled USD/bbl, the only sheet not in USD/MT, since crude trades per barrel.
    "crude_brent": ("intl.fut.brent", 1.0),
    "crude_wti": ("intl.fut.wti", 1.0),
    "crude_dubai": ("tw.crude.dubai", 1.0),
    # Korea Customs HSK-10 monthly unit values (USD/MT already; factor 1) — the free
    # deep-history route for products the Chinese boards only picked up in 2023-25.
    "ethylene_kr": ("kr.customs.ethylene_export", 1.0),
    "ethylene_nea_oilchem": ("intl.spot.ethylene_nea_oilchem", 1.0),
    "mtbe_kr": ("kr.customs.mtbe", 1.0),
    "mx_jp": ("jp.trade.mx_export", 1.0),
    # Liquid-paraffin deep-history spine, Korea HSK-10 export FOB, monthly 2002→ — the
    # free anchor for the sparse Chinese producer bulletins: n-paraffin 2710192030 is the
    # LIGHT/LAB-feedstock C10-13 cut, 유동파라핀 2710197320 the HEAVY/white-oil cut.
    "nparaffin_light_kr": ("kr.customs.nparaffin_export", 1.0),
    "nparaffin_heavy_kr": ("kr.customs.liquid_paraffin_export", 1.0),
    "teg_kr": ("kr.customs.teg_import", 1.0),
    "ba_kr": ("kr.customs.ba_import", 1.0),
    "dos_kr": ("kr.customs.dos_import", 1.0),
    "jet_kerosene_kr": ("kr.customs.jet_export", 1.0),
    # 隆众/oilchem Singapore jet FOB, USD/bbl → USD/MT at 7.88 bbl/MT (EIA 330.96 gal/MT ÷ 42).
    "jet_kerosene_sg": ("intl.spot.jet_kerosene_singapore", 7.88),
    # 純苯·韓FOB shows the live daily spot (上海鋼聯/生意社 free FOB-Korea assessment); the
    # Korea customs monthly (a lagged unit-value ~8% below spot) keeps its deep 2015→ history
    # in a separate 海關月均 column rather than masquerading as the current marker.
    "benzene_kr": ("intl.spot.benzene_fob_korea", 1.0),
    "benzene_kr_customs": ("kr.customs.benzene_export", 1.0),
    # MOFCOM 商务部 Singapore HSFO FOB, USD/MT, already USD-native (replaced the SGX 1MF).
    "fuel_oil_sg180": ("intl.spot.fuel_oil_180_singapore", 1.0),
    "fuel_oil_sg380": ("intl.spot.fuel_oil_380_singapore", 1.0),
    # 商務部 国际商品报价 international quotes (2026-09-02). bbl→MT per the BP Statistical
    # Review "approximate conversion factors" (barrels per tonne): gasoline 8.35, kerosene/
    # jet 7.88, gas oil/diesel 7.46; naphtha is not in BP's table — 8.90 is the Platts/
    # industry convention (density ~0.71). SGX rubber is UScent/kg → ×10 = USD/MT (exact).
    "naphtha_sg": ("intl.spot.naphtha_singapore", 8.90),
    "naphtha_jp": ("intl.spot.naphtha_japan", 1.0),
    "gasoline_sg": ("intl.spot.gasoline95_singapore", 8.35),
    "diesel_jp": ("intl.spot.diesel_japan", 7.46),
    "diesel_ice": ("intl.spot.gasoil_ice", 1.0),
    "jet_kerosene_jp": ("intl.spot.jet_kerosene_japan", 7.88),
    "crude_oman": ("intl.spot.crude_oman", 1.0),
    "nr_tsr20_sgx": ("intl.spot.rubber_tsr20_sgx", 10.0),
    "nr_rss3_sgx": ("intl.spot.rubber_rss3_sgx", 10.0),
    # S1 主線補充（2026-09-06）：天然氣分頁（USD/MMBtu，不換算 USD/MT）與 World Bank 天然橡膠
    # （USD/kg → USD/MT ×1000）。兩個卓創 sci99 FOB 序列已是 USD/MT，factor 1。
    "natgas_hh": ("intl.fut.natgas_hh", 1.0),
    "wb_natgas_us": ("intl.wb.natgas_us", 1.0),
    "wb_natgas_europe": ("intl.wb.natgas_europe", 1.0),
    "wb_lng_japan": ("intl.wb.lng_japan", 1.0),
    "wb_rubber_tsr20": ("intl.wb.rubber_tsr20", 1000.0),
    "wb_rubber_rss3": ("intl.wb.rubber_rss3", 1000.0),
    "paraffin_wax_fob_dalian_sci": ("intl.spot.paraffin_wax_fob_dalian_sci", 1.0),
    "acetic_acid_fob_china_sci": ("intl.spot.acetic_acid_fob_china_sci", 1.0),
}
# Japan e-Stat proxy columns in JPY/MT — converted at the as-of USDJPY (not a flat factor).
# The 9-digit lines split n-paraffin light(≥95% straight-chain)/heavy(liquid paraffin) that
# no other free source isolates; Japan imports high-purity specialty grades, so these sit
# well above the Korean bulk FOB — a precise-cut reference, compared by trend not by level.
PROXY_JPY: dict[str, str] = {
    "nparaffin_light_jp": "jp.trade.nparaffin_light",
    "nparaffin_heavy_jp": "jp.trade.nparaffin_heavy",
}
# 台灣中油 TWD 牌價 proxy columns (S1d): catalog suffix -> (full series key, factor to
# USD/MT AFTER the as-of USD/TWD division — same two-step shape as PROXY_JPY, just a
# different FX leg). Density table (中油牌價含稅零售，非國際貿易基準，僅供密度換算單位):
#   汽油 0.74 kg/L -> 1000/0.74 = 1351.35 L/MT；柴油 0.84 kg/L -> 1000/0.84 = 1190.48 L/MT；
#   TWD/KL 商品：1 KL = 1000 L，KL/MT = 1/density；甲種漁船油／海運輕重柴油／低硫燃料油0.5%／
#   低硫船用燃油MF-180 0.94 kg/L -> 1/0.94 = 1.0638 KL/MT；船用燃油MF-380 0.99 kg/L ->
#   1/0.99 = 1.0101 KL/MT；LPG（丙烷／丁烷／丙丁烷）TWD/kg -> ×1000 = TWD/MT（無需密度）。
TWD_PROXY: dict[str, tuple[str, float]] = {
    "gasoline92_cpc": ("tw.spot.gasoline92_cpc", 1351.35),
    "gasoline95_cpc": ("tw.spot.gasoline95_cpc", 1351.35),
    "gasoline98_cpc": ("tw.spot.gasoline98_cpc", 1351.35),
    "diesel_cpc": ("tw.spot.diesel_cpc", 1190.48),
    "fishing_oil_a_cpc": ("tw.spot.fishing_oil_a_cpc", 1.0638),
    "lsfo05_cpc": ("tw.spot.lsfo05_cpc", 1.0638),
    "marine_diesel_light_cpc": ("tw.spot.marine_diesel_light_cpc", 1.0638),
    "marine_diesel_heavy_cpc": ("tw.spot.marine_diesel_heavy_cpc", 1.0638),
    "mf180_lsfo_cpc": ("tw.spot.mf180_lsfo_cpc", 1.0638),
    "mf380_cpc": ("tw.spot.mf380_cpc", 1.0101),
    "propane_cpc": ("tw.spot.propane_cpc", 1000.0),
    "butane_cpc": ("tw.spot.butane_cpc", 1000.0),
    "lpg_mix_cpc": ("tw.spot.lpg_mix_cpc", 1000.0),
}
# Chinese exchange settlements (CNY/MT; INE crude CNY/bbl) — the official daily benchmark
# independent of 生意社, shown as ★ vantages beside the spot rows. Joined at the as-of USDCNY
# exactly like cn.spot rows (dual-currency in 總覽), so they never go through PROXY.
CNY_PROXY: dict[str, str] = {
    "methanol_fut": "cn.fut.czce.methanol", "pta_fut": "cn.fut.czce.pta",
    "crude_ine": "cn.fut.ine.crude", "lsfo_ine": "cn.fut.ine.lsfo",
    "fuel_oil_shfe": "cn.fut.shfe.fuel_oil", "nr_shfe": "cn.fut.shfe.rubber",
    "meg_fut": "cn.fut.dce.meg", "pp_fut": "cn.fut.dce.pp", "lldpe_fut": "cn.fut.dce.lldpe",
    "pvc_fut": "cn.fut.dce.pvc", "styrene_fut": "cn.fut.dce.styrene", "lpg_fut": "cn.fut.dce.lpg",
    "px_fut": "cn.fut.czce.px", "benzene_fut": "cn.fut.dce.benzene",
    "propylene_fut": "cn.fut.dce.propylene", "psf_fut": "cn.fut.czce.psf",
    "pet_fut": "cn.fut.czce.pet_bottle", "br_fut": "cn.fut.shfe.br",
    # S1 主線補充（2026-09-06）：INE 20號膠期貨、上期所瀝青期貨、國統局 10 個旬報品種。
    "nr20_fut": "cn.fut.ine.nr20", "bitumen_fut": "cn.fut.shfe.bitumen",
    "nbs_acetic_acid": "cn.idx.nbs_acetic_acid", "nbs_paraffin": "cn.idx.nbs_paraffin",
    "nbs_ethanol": "cn.idx.nbs_ethanol", "nbs_lldpe": "cn.idx.nbs_lldpe",
    "nbs_pp": "cn.idx.nbs_pp", "nbs_br": "cn.idx.nbs_br", "nbs_benzene": "cn.idx.nbs_benzene",
    "nbs_lng": "cn.idx.nbs_lng", "nbs_lpg": "cn.idx.nbs_lpg",
    "nbs_gasoline95": "cn.idx.nbs_gasoline95", "nbs_diesel0": "cn.idx.nbs_diesel0",
    "nbs_nr": "cn.idx.nbs_nr",
}

FAMILY = {
    **{k: "★液蠟·全馏分/重蠟" for k in ("nparaffin_heavy_kr", "nparaffin_heavy_jp", "nparaffin_1", "nparaffin_2", "nparaffin_fushun", "nparaffin_fushun_sci", "nparaffin_jinling", "nparaffin_jinxi_sci", "nparaffin_yitai")},
    **{k: "★液蠟·輕蠟C10-13" for k in ("nparaffin_light_kr", "nparaffin_light_jp", "nparaffin_light_jinling", "nparaffin_light_luan", "nparaffin_light_sxhd")},
    "crude_brent": "★原油·bbl", "crude_wti": "★原油·bbl", "crude_dubai": "★原油·bbl",
    "jet_kerosene_usgulf": "★航空煤油", "jet_kerosene_kr": "★航空煤油",
    "jet_kerosene_official": "★航空煤油", "jet_kerosene_cpc": "★航空煤油",
    "jet_kerosene_sg": "★航空煤油",
    "ethylene": "★乙烯", "ethylene_kr": "★乙烯", "ethylene_nea_oilchem": "★乙烯", "mtbe": "★MTBE", "mtbe_kr": "★MTBE",
    "benzene": "★純苯", "benzene_kr": "★純苯", "benzene_kr_customs": "★純苯",
    "fuel_oil": "★燃料油", "fuel_oil_sg180": "★燃料油", "fuel_oil_sg380": "★燃料油",
    "ba": "★丙烯酸丁酯BA", "ba_kr": "★丙烯酸丁酯BA", "dos": "★DOS", "dos_kr": "★DOS",
    "pp": "★聚丙烯PP", "pp_fiber": "★聚丙烯PP",
    "hdpe": "聚乙烯PE", "ldpe": "聚乙烯PE", "lldpe": "聚乙烯PE",
    "meg": "二醇EG", "deg": "二醇EG", "teg": "二醇EG", "teg_kr": "二醇EG",
    "ea": "醋酸酯", "bac": "醋酸酯", "ipac": "醋酸酯",
    "px": "二甲苯PX/MX", "mx": "二甲苯PX/MX", "mx_kr": "二甲苯PX/MX", "mx_jp": "二甲苯PX/MX", "mixed_xylene": "二甲苯PX/MX",
    "chlorinated_paraffin": "★氯化石蠟CP", "chlorinated_paraffin_ppi": "★氯化石蠟CP",
    "chlorinated_paraffin_cngold": "★氯化石蠟CP",
    "pa6": "尼龍PA", "pa66": "尼龍PA", "pa6_sci": "尼龍PA", "pa66_sci": "尼龍PA",
    "mdi": "二異氰酸酯MDI/TDI", "tdi": "二異氰酸酯MDI/TDI", "pure_mdi_sci": "二異氰酸酯MDI/TDI",
    "br": "橡膠BR/SBR/NBR", "sbr": "橡膠BR/SBR/NBR", "nbr": "橡膠BR/SBR/NBR", "nr": "★天然橡膠NR",
    "mma": "MMA", "sbac": "醋酸酯", "mea": "乙醇胺MEA",
    "bac_sciw": "醋酸酯",
    "ea_sciw": "醋酸酯",
    "epoxy_resin_sci": "EP",
    "acrylic_acid_sci": "AA",
    "pg_sci": "PG",
    "ethanol_sci": "EtOH",
    "thf_sci": "THF",
    "mek_sci": "MEK",
    # 日頻補強（2026-09-02）：期貨／國際視角與現貨成同族
    "naphtha_sg": "★石腦油",
    "naphtha_jp": "★石腦油",
    "gasoline_sg": "★汽油",
    "diesel_jp": "★柴油",
    "diesel_ice": "★柴油",
    "jet_kerosene_jp": "★航空煤油",
    "crude_oman": "★原油·bbl",
    "crude_ine": "★原油·bbl",
    "methanol_fut": "★甲醇",
    "pta_fut": "★PTA",
    "lsfo_ine": "★燃料油",
    "fuel_oil_shfe": "★燃料油",
    "meg_fut": "二醇EG",
    "pp_fut": "★聚丙烯PP",
    "lldpe_fut": "聚乙烯PE",
    "pvc_fut": "★PVC",
    "styrene_fut": "★苯乙烯SM",
    "lpg_fut": "★LPG",
    "px_fut": "二甲苯PX/MX",
    "benzene_fut": "★純苯",
    "propylene_fut": "★丙烯",
    "psf_fut": "★滌綸短纖PSF",
    "pet_fut": "★PET",
    "br_fut": "橡膠BR/SBR/NBR",
    "nr_shfe": "★天然橡膠NR",
    "nr_tsr20_sgx": "★天然橡膠NR",
    "nr_rss3_sgx": "★天然橡膠NR",
    "naphtha": "★石腦油",
    "gasoline": "★汽油",
    "diesel": "★柴油",
    "methanol": "★甲醇",
    "pta": "★PTA",
    "pvc": "★PVC",
    "styrene": "★苯乙烯SM",
    "lpg": "★LPG",
    "propylene": "★丙烯",
    "psf": "★滌綸短纖PSF",
    "pet": "★PET",
    # 同族／牌號 codes the desk hand-entered in the workbook on 2026-09-03 (kept verbatim,
    # including their own shorthand) so 更新價格 reproduces them.
    "bd": "BD", "eo": "EO", "po": "PO", "ech": "ECH", "toluene": "甲苯", "phenol": "酚",
    "chlorobenzene": "MCB", "aniline": "ANI", "ethanol": "EtOH", "ipa": "IPA",
    "n_butanol": "NBA", "sba": "SBA", "bdo": "BDO", "pg": "PG", "thf": "THF",
    "mek": "MEK", "acetone": "Acetone", "mibk": "MIBK", "cyclohexanone": "Anone",
    "cyclohexane": "CH", "dipa": "DIPA", "acrylic_acid": "AA", "maa": "MAA", "hema": "HEMA",
    "acn_an": "AN", "am": "AM", "am_sci": "AM", "pam": "PAM", "ma": "MA", "pa": "PA", "adipic_acid": "ADA",
    "cpl": "CPL", "ptsa": "PTS", "bpa": "BPA", "dop": "DOP", "dotp": "DOTP", "dbp": "DBP", "eva": "EVA",
    "ps": "PS", "abs": "ABS", "pc": "PC", "pmma": "PMMA", "epoxy_resin": "EP",
    "spandex": "PU",
    # S1 主線補充（2026-09-06）：天然氣分頁四列同族標記（USD/MMBtu，比照原油·bbl 的計價單位提示）。
    "natgas_hh": "★天然氣·MMBtu", "wb_natgas_us": "★天然氣·MMBtu",
    "wb_natgas_europe": "★天然氣·MMBtu", "wb_lng_japan": "★天然氣·MMBtu",
}
SHORT = {
    "nparaffin_1": "全馏分1#", "nparaffin_2": "全馏分2#", "nparaffin_fushun": "撫順重質",
    "nparaffin_jinling": "金陵重蠟", "nparaffin_yitai": "伊泰全馏分",
    # 卓創 energy 廠家日報 list prices: the 撫順 one is a 挂牌報價, NOT the 鋼聯 起拍價 the
    # 撫順重質 column carries (~5% apart) — own column, never merged (user 2026-09-04).
    "nparaffin_fushun_sci": "環保重質液蠟·撫順掛牌", "nparaffin_jinxi_sci": "300#重質液蠟·錦西掛牌",
    # 卓創 華東 nylon columns beside the 生意社 basis (PA6 1.6%, PA66 7% apart: not merged)
    "pa6_sci": "尼龍6·華東卓創", "pa66_sci": "尼龍66·華東卓創",
    "pure_mdi_sci": "純MDI·華東卓創",          # no 生意社 純MDI board: the 卓創 快訊 is the column
    "dotp": "對苯二甲酸二辛酯（DOTP）",   # same shape as the DOP header; the cngold display name is a caption
    "nparaffin_light_jinling": "金陵輕蠟", "nparaffin_light_luan": "潞安輕蠟",
    "nparaffin_light_sxhd": "盛鑫浩達輕蠟",
    "nparaffin_heavy_kr": "重蠟·韓FOB", "nparaffin_light_kr": "輕蠟·韓FOB",
    "nparaffin_heavy_jp": "重蠟·日純CIF", "nparaffin_light_jp": "輕蠟·日純CIF",
    "crude_brent": "布蘭特Brent", "crude_wti": "西德州WTI", "crude_dubai": "杜拜Dubai",
    "jet_kerosene_usgulf": "航煤·美灣", "jet_kerosene_kr": "航煤·韓FOB",
    "jet_kerosene_official": "航煤·官方連續", "jet_kerosene_cpc": "航煤·台灣中油",
    "jet_kerosene_sg": "航煤·新加坡FOB",
    # 台灣中油 牌價史（S1d，cpc_price 依表頭選欄）：含稅牌價 TWD，·tail 同 jet_kerosene_cpc 慣例，
    # _BASIS_NORM 正規化為「台灣掛牌」。
    "gasoline92_cpc": "92無鉛汽油·台灣中油", "gasoline95_cpc": "95無鉛汽油·台灣中油",
    "gasoline98_cpc": "98無鉛汽油·台灣中油", "diesel_cpc": "超級柴油·台灣中油",
    "marine_diesel_light_cpc": "海運輕柴油·台灣中油", "mf380_cpc": "船用燃油MF-380·台灣中油",
    "mf180_lsfo_cpc": "低硫船用燃油MF-180·台灣中油", "lsfo05_cpc": "低硫燃料油0.5%·台灣中油",
    "propane_cpc": "丙烷·台灣中油", "butane_cpc": "丁烷·台灣中油", "lpg_mix_cpc": "丙丁烷·台灣中油",
    # 兩個 toml 已建但暫未上 TREE 的 CPC 序列（甲種漁船油／海運重柴油）沿用同一 tail 慣例，供
    # 未來加入 TREE 時直接引用；SHORT 列出不影響現有 TREE（export._short 對未在 TREE 的鍵無操作）。
    "fishing_oil_a_cpc": "甲種漁船油·台灣中油", "marine_diesel_heavy_cpc": "海運重柴油·台灣中油",
    "base_oil_150n_baiinfo": "基礎油二類150N·中國EXW",
    "ethylene_nea_oilchem": "乙烯·東北亞CFR",
    "ethylene_kr": "乙烯·韓FOB", "mtbe_kr": "MTBE·韓關",
    "benzene_kr": "純苯·韓FOB", "benzene_kr_customs": "純苯·韓海關月均",
    "fuel_oil_sg180": "新加坡180·FOB", "fuel_oil_sg380": "新加坡380·FOB",
    "mx_jp": "間二甲苯·日FOB",
    "teg_kr": "三甘醇·韓CIF", "ba_kr": "丁酯·韓CIF", "dos_kr": "DOS族·韓CIF",
    "chlorinated_paraffin_cngold": "氯化石蠟52#", "chlorinated_paraffin": "氯化石蠟52#·生意社報價中位",
    "bac_sciw": "醋酸丁酯·江蘇卓創周",
    "ea_sciw": "醋酸乙酯·江蘇卓創周",
    "epoxy_resin_sci": "環氧樹脂E-51·華東卓創",
    "acrylic_acid_sci": "丙烯酸·華東卓創",
    "pg_sci": "丙二醇·華東卓創",
    "ethanol_sci": "乙醇95%·全國卓創",
    "thf_sci": "四氫呋喃桶裝·華東卓創",      # drum grade: the only sentence every 卓創 THF post carries
    "am_sci": "丙烯酰胺晶體·江浙卓創",       # crystal grade factory offer; the 生意社 board is ~33% lower (solution)
    "mek_sci": "丁酮·江蘇卓創",
    "mma": "MMA一級·華東EXW", "sbac": "醋酸仲丁酯·華東", "mea": "一乙醇胺·華東", "nr": "天然橡膠SCRWF·全國",
    "mixed_xylene": "混合二甲苯", "pp": "PP拉絲", "pp_fiber": "PP纖維",
    # 日頻補強（2026-09-02）：商務部國際報價與交易所結算價
    "naphtha_sg": "石腦油·新加坡FOB", "naphtha_jp": "石腦油·日本C&F",
    "gasoline_sg": "汽油95·新加坡FOB", "diesel_jp": "柴油·日本C&F", "diesel_ice": "輕柴油·ICE",
    "jet_kerosene_jp": "航煤·日本C&F", "crude_oman": "阿曼Oman", "crude_ine": "INE原油·期貨",
    "nr_tsr20_sgx": "天膠TSR20·SGX", "nr_rss3_sgx": "天膠RSS3·SGX", "nr_shfe": "天膠·上期所近月",
    "ethylene": "乙烯·中國報價中點",
    "methanol_fut": "甲醇·鄭商所近月", "pta_fut": "PTA·鄭商所近月",
    "lsfo_ine": "低硫燃料油·INE近月", "fuel_oil_shfe": "燃料油·上期所近月",
    "meg_fut": "乙二醇·大商所期貨", "pp_fut": "PP·大商所期貨", "lldpe_fut": "LLDPE·大商所期貨",
    "pvc_fut": "PVC·大商所期貨", "styrene_fut": "苯乙烯·大商所期貨", "lpg_fut": "LPG·大商所期貨",
    "px_fut": "PX·鄭商所期貨", "benzene_fut": "純苯·大商所期貨", "propylene_fut": "丙烯·大商所期貨",
    "psf_fut": "滌綸短纖·鄭商所期貨", "pet_fut": "瓶片PET·鄭商所期貨", "br_fut": "順丁橡膠·上期所期貨",
    # S1 主線補充（2026-09-06）：石油焦／瀝青／硫磺／醇胺／溶劑／有機酸／EPS／有機矽／20號膠／天然氣。
    "petroleum_coke": "石油焦·中國EXW", "asphalt": "石油瀝青·中國EXW", "bitumen_fut": "石油瀝青·上期所近月",
    "sulfur": "硫磺·中國EXW", "dea": "二乙醇胺·中國EXW", "tea": "三乙醇胺·中國EXW",
    "octanol": "辛醇2-EH·中國EXW", "n_propanol": "正丙醇·中國EXW", "tba": "叔丁醇·中國EXW",
    "npg": "新戊二醇·中國EXW", "dpg": "二丙二醇·中國EXW",
    "acetic_acid": "醋酸·中國EXW", "acetic_anhydride": "醋酐·中國EXW",
    "solvent_d40": "溶劑油D40·中國EXW", "solvent_d80": "溶劑油D80·中國EXW",
    "n_hexane": "正己烷·中國EXW", "n_heptane": "正庚烷·中國EXW", "petroleum_ether": "石油醚·中國EXW",
    "dmf": "DMF·中國EXW", "dmac": "DMAC·中國EXW", "triethylamine": "三乙胺·中國EXW",
    "cyclohexylamine": "環己胺·中國EXW", "isophorone": "異佛爾酮·中國EXW",
    "formic_acid": "甲酸·中國EXW", "propionic_acid": "丙酸·中國EXW", "isobutyric_acid": "異丁酸·中國EXW",
    "succinic_anhydride": "丁二酸酐·中國EXW", "fumaric_acid": "富馬酸·中國EXW",
    "isobutyraldehyde": "異丁醛·中國EXW",
    "eps": "EPS·中國EXW", "silicone_dmc": "有機矽DMC·中國EXW", "trimethylbenzene": "三甲苯·中國EXW",
    "nr20_fut": "20號膠·上海INE近月", "natgas_hh": "Henry Hub天然氣·NYMEX期貨",
    "wb_natgas_us": "美國天然氣（月均）·國際WB", "wb_natgas_europe": "歐洲天然氣（月均）·國際WB",
    "wb_lng_japan": "日本LNG（月均）·日本CIF",
    "wb_rubber_tsr20": "TSR20天然橡膠（月均）·國際WB", "wb_rubber_rss3": "RSS3天然橡膠（月均）·國際WB",
    # 國統局旬報（10 日一值，資料期末日入帳，延續至多 11 日）：「<產品><牌號>（旬均）·中國EXW」。
    "nbs_acetic_acid": "冰醋酸99.5%（旬均）·中國EXW", "nbs_paraffin": "石蠟58#半（旬均）·中國EXW",
    "nbs_ethanol": "乙醇95%（旬均）·中國EXW", "nbs_lldpe": "LLDPE薄膜料（旬均）·中國EXW",
    "nbs_pp": "PP拉絲（旬均）·中國EXW", "nbs_br": "順丁膠BR9000（旬均）·中國EXW",
    "nbs_benzene": "純苯（旬均）·中國EXW", "nbs_lng": "LNG（旬均）·中國EXW",
    "nbs_lpg": "LPG（旬均）·中國EXW", "nbs_gasoline95": "汽油95#（旬均）·中國EXW",
    "nbs_diesel0": "柴油0#（旬均）·中國EXW", "nbs_nr": "天然橡膠SCRWF（旬均）·中國EXW",
    # S1b 卓創 sci99 主線補充（2026-09-06）：牌號／廠名寫在品名，·尾綴為產地＋條件（皆閘門待評，
    # 與同名脊柱重疊不足 20 日，各自成欄）。
    "sulfur_solid_sci": "硫磺固體（國產）·中國EXW", "sulfur_liquid_sci": "硫磺液體（國產）·中國EXW",
    "white_oil_dalian_hengli_sci": "白油68#（大連恒力）·大連EXW",
    "paraffin_wax_fob_dalian_sci": "石蠟（大連貿易商）·大連FOB",
    "paraffin_wax_58_refinery_sci": "石蠟58#（煉廠月均）·中國EXW",
    "microwax_jinan_sci": "微晶蠟80A（濟南煉化）·山東EXW",
    "lng_jiangsu_sci": "LNG（江蘇）·江蘇EXW",
    "petroleum_ether_shenmu_sci": "石油醚Ⅱ類（神木富油）·陝西EXW",
    "alkylate_sci": "烷基化油（山東）·山東EXW",
    "bunker_180cst_sci": "船用油180CST（內貿供船）·中國EXW",
    "n_butane_sci": "正丁烷（山東）·山東EXW", "isobutane_sci": "異丁烷（山東）·山東EXW",
    "base_oil_150sn_regen_sci": "基礎油150SN（再生料）·中國EXW",
    "n_hexane_jinling_sci": "正己烷（金陵食品級）·江蘇EXW",
    "ethane_shaanxi_sci": "乙烷（陝西液化）·陝西EXW", "propane_sci": "丙烷（國內）·中國EXW",
    "glycol_ether_eb_sci": "乙二醇丁醚EB·華東EXW", "glycol_ether_deb_sci": "二乙二醇丁醚DEB·華東EXW",
    "pm_glycol_ether_sci": "丙二醇甲醚PM（桶裝）·華東EXW",
    "acetic_acid_fob_china_sci": "冰醋酸（FOB中國）·中國FOB",
    "pva_1799_sci": "聚乙烯醇PVA1799#（西北電石法）·西北EXW",
    "ox_sci": "鄰二甲苯OX·華東EXW", "isobutylene_sci": "異丁烯（山東）·山東EXW",
    "piperylene_sci": "間戊二烯（中韓石化65%+）·中國EXW",
    "c5_petroleum_resin_sci": "C5石油樹脂（膠黏劑用）·華東EXW",
    "formic_acid_99_sci": "甲酸99%（魯西化工）·山東EXW",
    "butyl_rubber_1675n_sci": "丁基橡膠1675N·華東EXW",
    "isoprene_rubber_ski3_sci": "異戊二烯橡膠SKI-3（上海）·華東EXW",
    "npg_hydrogenated_sci": "新戊二醇NPG（加氫）·華東EXW",
    "tpu_sci": "TPU（鞋材類）·華東EXW", "ptmeg_1800_sci": "PTMEG1800（散水國產）·中國EXW",
    "soft_foam_polyether_sci": "軟泡聚醚（華北）·華北EXW",
    "hard_foam_polyether_sci": "硬泡聚醚（華北）·華北EXW",
    "pop_polyether_2045_sci": "POP聚醚2045（散水）·華東EXW",
    "pom_yuyao_yth_m90_sci": "POM M90（餘姚雲天化）·華東EXW",
    "pbt_sci": "PBT（月均）·中國EXW", "poe_4c_import_sci": "POE 4C（進口）·中國CFR",
    "petg_yinjinda_yh101_sci": "PETG YH101（河南銀金達）·河南EXW",
    "pbat_east_china_sci": "PBAT·華東EXW", "pvc_paste_east_china_sci": "PVC糊樹脂（大盤料）·華東EXW",
    "pp_powder_shandong_sci": "PP粉料（山東）·山東EXW", "nmp_east_china_sci": "NMP·華東EXW",
    "daa_jiangsu_jiye_sci": "二丙酮醇DAA（江蘇濟業）·江蘇EXW",
    "cyclohexylamine_sci": "環己胺（華北）·華北EXW",
    "sbs_fujian_f875_sci": "SBS F875（福建）·福建EXW",
    "cr244_hengshui_sci": "氯丁橡膠CR244（衡水）·河北EXW",
    "natural_latex_thai_east_china_sci": "天然乳膠（泰國散裝）·華東EXW",
    "phenolic_resin_2123_chengfeng_sci": "酚醛樹脂2123（河北成豐）·河北EXW",
    "dcpd_98_chuanheyuan_cb": "雙環戊二烯（98%，山東川禾源）·山東",
    "dcpd_98_hengjiu_cb": "雙環戊二烯（98%，武漢恆久）·湖北",
    "phenolic_resin_2123_chengfeng_oilchem": "酚醛樹脂（2123固體，河北成豐）·河北含稅",
    "carbon_fiber_t700_12k_guotai": "碳纖維（T700／12K，國泰大成）·山東EXW（含稅）",
    "dinp_east_china_sci": "DINP·華東EXW", "eps_jiangsu_sci": "EPS（江蘇普通料）·江蘇EXW",
}

# The two-row product header's second line — 產地＋條件, a fixed band under each product name
# so a trader reads a price's basis (中國EXW 含稅域內／出口FOB／進口CIF／期貨) before comparing
# levels across columns that look alike but aren't (航煤·中國掛牌 vs ·韓FOB vs ·新加坡FOB).
# Most origins are already carried as the label's ·tail; BASIS is the explicit override where
# the label has no ·tail (crude benchmarks) or bundles the origin into the grade (新加坡180·FOB
# → grade 180CST, basis 新加坡FOB, which the ·split can't recover). Bare China-spot → 中國EXW.
BASIS = {
    "crude_brent": "ICE期貨", "crude_wti": "NYMEX期貨", "crude_dubai": "中東FOB",
    "crude_oman": "中東FOB", "crude_ine": "上海INE近月",
    "fuel_oil_sg180": "新加坡FOB", "fuel_oil_sg380": "新加坡FOB",
    "diesel_ice": "ICE期貨", "nr_tsr20_sgx": "SGX期貨", "nr_rss3_sgx": "SGX期貨",
    # World Bank Pink Sheet quotation bases (the 來源 column names the World Bank).
    "intl.palm_oil": "馬來西亞BMD期貨", "intl.palm_kernel_oil": "鹿特丹CIF",
    "intl.coconut_oil": "鹿特丹CIF", "intl.soybean_oil": "荷蘭FOB",
    # MPOB quotes palm kernel Ex-Mill (= EXW); the other local series are Local Delivered (交貨).
    "my.pk_local": "馬來西亞EXW",
    # 化肥書 World Bank Pink Sheet quotation bases (S4, 2026-09-06) — keyed by the FULL series
    # key since books.fertilizer's key_mode is "full", not by a bare mainline suffix.
    "fert.intl.wb.urea": "黑海FOB", "fert.intl.wb.dap": "美灣FOB",
    "fert.intl.wb.tsp": "突尼西亞FOB", "fert.intl.wb.potassium_chloride": "溫哥華FOB",
    "fert.intl.wb.phosphate_rock": "摩洛哥FOB",
}
_GRADE_OVERRIDE = {"fuel_oil_sg180": "180CST", "fuel_oil_sg380": "380CST"}
# Normalise a ·tail into the desk's 產地＋交易條件 phrase (place + Incoterm / venue). The tail
# never names the publisher — the 來源 column does — so 卓創／生意社／隆众／MPOB tails collapse to
# the place + basis they quote (華東卓創 → 華東EXW, 隆众馬FOB → 馬來西亞FOB). Tails that already read
# as 產地＋條件 (新加坡FOB, 印尼FOB, 日本C&F, 大商所期貨 …) pass through unchanged.
_BASIS_NORM = {
    "中國": "中國EXW", "全國": "中國EXW", "全國卓創": "中國EXW", "卓創周": "中國EXW",
    "生意社報價中位": "中國EXW", "中國報價中點": "中國EXW",
    "華東": "華東EXW", "華東卓創": "華東EXW", "華東卓創周": "華東EXW", "華東自提": "華東EXW",
    "華南自提": "華南EXW", "江蘇卓創": "江蘇EXW", "江蘇卓創周": "江蘇EXW", "江浙卓創": "江浙EXW",
    "官方連續": "中國掛牌", "台灣中油": "台灣掛牌", "CIF中國卓創": "中國CIF",
    "韓FOB": "韓國FOB", "韓CIF": "韓國CIF", "韓海關月均": "韓國FOB",
    "韓關": "韓國CIF／FOB",                        # flow="auto": whichever side moved more that month
    "日FOB": "日本FOB", "日純CIF": "日本CIF", "美灣": "美灣FOB", "INE近月": "上海INE近月",
    "馬FOB": "馬來西亞FOB", "馬官方FOB": "馬來西亞FOB",
    "隆众馬FOB": "馬來西亞FOB", "隆衆馬FOB": "馬來西亞FOB",   # the tail is looked up after s2t (众→衆)
    "馬官方日度": "馬來西亞DAP",                    # MPOB local delivered
    "泰FOB": "泰國FOB", "印尼官方": "印尼參考價",
    "菲廠價": "菲律賓EXW", "菲國內": "菲律賓EXW",
    "CIF鹿特丹": "鹿特丹CIF", "CIF鹿特丹日": "鹿特丹CIF", "WB": "國際WB",
}

# ---- Book re-export aliases (S0 registry refactor, 2026-09-06) ----
# GREASE_*/COAL_* used to be defined here; the data now lives in books/grease.py and
# books/coalchem.py (moved verbatim) so a fourth book costs one books/<name>.py module
# instead of edits scattered across this file. Every existing test/import of
# export.GREASE_TREE, export.COAL_SHORT, etc. keeps working unchanged through these aliases.
GREASE_TREE = books.grease.TREE
GREASE_HISTORY_FILL = books.grease.HISTORY_FILL
GREASE_SHEET_ONLY = books.grease.SHEET_ONLY
GREASE_FAMILY = books.grease.FAMILY
GREASE_SHORT = books.grease.SHORT

COAL_TREE = books.coalchem.TREE
COAL_HISTORY_FILL = books.coalchem.HISTORY_FILL
COAL_FAMILY = books.coalchem.FAMILY
COAL_SHORT = books.coalchem.SHORT
COAL_EN = books.coalchem.EN

# _pick_en's `override` parameter defaults to the shared EN_OVERRIDE, but _coalchem_overview
# passes COAL_EN explicitly instead — mutating the module-global EN_OVERRIDE here would leak
# coal-book entries into the mainline/grease lookups (harmless today since full coal keys
# never collide with their bare suffix keys, but fragile to keep doing).


_NAVY, _STAR = "1F3864", "FCE4D6"
_BORDER = Border(*(Side(style="thin", color="D0D0D0"),) * 4)


def default_out_path() -> Path:
    from .paths import book_output

    return book_output("petrochem")


def history_out_path() -> Path:
    from .paths import book_output

    return book_output("petrochem", monthly=True)


def grease_out_path() -> Path:
    from .paths import book_output

    return book_output("grease")


def grease_history_out_path() -> Path:
    from .paths import book_output

    return book_output("grease", monthly=True)


def coalchem_out_path() -> Path:
    from .paths import book_output

    return book_output("coalchem")


def coalchem_history_out_path() -> Path:
    from .paths import book_output

    return book_output("coalchem", monthly=True)


def chloralkali_out_path() -> Path:
    from .paths import book_output

    return book_output("chloralkali")


def chloralkali_history_out_path() -> Path:
    from .paths import book_output

    return book_output("chloralkali", monthly=True)


def fertilizer_out_path() -> Path:
    from .paths import book_output

    return book_output("fertilizer")


def fertilizer_history_out_path() -> Path:
    from .paths import book_output

    return book_output("fertilizer", monthly=True)


def battery_out_path() -> Path:
    from .paths import book_output

    return book_output("battery")


def battery_history_out_path() -> Path:
    from .paths import book_output

    return book_output("battery", monthly=True)


def inorganic_out_path() -> Path:
    from .paths import book_output

    return book_output("inorganic")


def inorganic_history_out_path() -> Path:
    from .paths import book_output

    return book_output("inorganic", monthly=True)


def refresh_launcher_path() -> Path:
    """bin\\refresh.cmd — what the 更新價格 tab's macro Shells (`feedstock button install`
    writes it; the same launcher serves the 原物料價格一鍵更新.xlsm button)."""
    return Path(__file__).resolve().parents[2] / "bin" / "refresh.cmd"


# The committed macro template every .xlsm catalog inherits (scripts/make_catalog_macros.ps1).
_VBA_TEMPLATE = Path(__file__).with_name("assets") / "catalog-macros.xlsm"


def _short(key: str, display: str, short: dict[str, str] = SHORT) -> str:
    if key in short:
        return short[key]
    match = re.match(r"^(.+?)\s+[A-Za-z]", display)   # strip the trailing English name
    return (match.group(1) if match else display).strip()


def _grade(key: str, display: str, short: dict[str, str] = SHORT) -> str:
    """The product/grade for row 3 of a category sheet: the single-line label with its
    ·origin tail dropped (航煤·韓FOB → 航煤), so the origin lives in the row-4 basis line.
    A few labels bundle the grade with the origin (新加坡180·FOB) and are split by hand."""
    if key in _GRADE_OVERRIDE:
        return _t(_GRADE_OVERRIDE[key])
    caption = _t(_short(key, display, short)).split("·", 1)[0]
    return display_names(key, caption, "").chinese


def _basis(key: str, display: str, short: dict[str, str] = SHORT) -> str:
    """The 產地＋條件 label — row 4 of a category sheet and the 總覽 產地／條件 column.
    Explicit BASIS wins; else the label's own ·origin tail (中國/WB/韓關 normalised); else a
    bare name is China domestic spot → 中國EXW."""
    if key in BASIS:
        return _t(BASIS[key])
    label = _t(_short(key, display, short))
    if "·" in label:
        return _t(_BASIS_NORM.get((tail := label.split("·", 1)[1]), tail))
    return "中國EXW"


def _ov_name(key: str, display: str, short: dict[str, str] = SHORT) -> str:
    """The overview product name: 繁體, source-free. Starts from the short label, drops a
    trailing (…) source note and the ·source/·basis suffix, then converts 简→繁 — so the
    來源 column is the only place the origin is named."""
    base = _short(key, display, short)
    base = re.sub(r"\s*[（(].*$", "", base)          # a trailing (生意社頻道) / (鋼聯均價)
    return _t(_strip_source(base)).strip()


def _as_of(fx_dates: list[str], fx_rates: list[float], day: str) -> float | None:
    index = bisect.bisect_right(fx_dates, day) - 1     # ISO dates sort chronologically
    return fx_rates[index] if index >= 0 else None


def _near_month(rows) -> dict[str, float]:
    """{obs_date: value} keeping ONE contract per day of a multi-contract futures series.

    Exchange-direct settlements (czce_daily / shfe_daily) store every listed contract, one
    row per delivery month with point_key "YYYY-MM". The catalog shows the 近月: the
    nearest delivery month strictly AFTER the observation month — a contract already in
    its delivery month is thin and skipped (user 2026-09-04) — and, when every listed
    month is at or before it, the earliest one. Single-point series (point_key "" for the
    新浪 主力連續 rows) pass through unchanged. `rows` are (obs_date, point_key, value)
    ordered by obs_date, point_key — the first row of a day is therefore the fallback."""
    picked: dict[str, tuple[str, float]] = {}
    for obs_date, point_key, value in rows:
        current = picked.get(obs_date)
        if current is None or current[0] <= obs_date[:7] < point_key:
            picked[obs_date] = (point_key, float(value))
    return {day: value for day, (_, value) in picked.items()}


_MONTH_KEY = re.compile(r"\d{4}-\d{2}")      # point_key of a 生意社 月板 row (obs_date = the 1st)


def _note_month_point(monthly: set[tuple[str, str]], product: str, day: str, point_key) -> None:
    """Record whether the value kept for (product, day) is a 月板 point. Rows arrive 月板
    first, daily last (ORDER BY point_key DESC), so a daily row on the same day un-marks it."""
    if _MONTH_KEY.fullmatch(str(point_key or "")):
        monthly.add((product, day))
    else:
        monthly.discard((product, day))


def _merge_fills(usd: dict[str, dict[str, float]], fills_by_spine: dict[str, list[str]],
                 monthly: set[tuple[str, str]], *,
                 origins: dict[str, dict[str, str]] | None = None,
                 replace_monthly: bool = True) -> None:
    """One continuous column per spine: the spine keeps every day it has and the fills, in
    order, supply the rest. The one exception (user 2026-09-04): a spine 月板 point — the
    生意社 month board's month-end value dated the 1st (point_key YYYY-MM) — yields in every
    month the fill was already running at (a daily value within the 1st-7th): replaced where
    the fill has that day, dropped where the 1st is a weekend/holiday so the grid's as-of
    cadence rules apply instead of parking a month-end value on the missing daily date.
    Months the fill does not reach (the deep years, or a fill that starts mid-month) keep
    their month point. Daily spine points (point_key '') always win; a later fill never
    overrides an earlier one."""
    origins = origins if origins is not None else {}
    for spine, fills in fills_by_spine.items():
        column = usd[spine]
        # Only the original spine's month boards may yield. A month board supplied by
        # the first fill retains that fill's precedence over every subsequent source.
        spine_months = {d for p, d in monthly if p == spine} if replace_monthly else set()
        suppressed_months: set[str] = set()
        for fill in fills:
            fill_days = usd.get(fill, {})
            covered = {d[:7] for d in fill_days if d[8:] <= "07" and (fill, d) not in monthly}
            for day in [d for d in spine_months if d[:7] in covered]:
                if day in fill_days:
                    column[day] = fill_days[day]
                    origins.setdefault(spine, {})[day] = origins.get(fill, {}).get(day, fill)
                else:
                    column.pop(day, None)
                    origins.get(spine, {}).pop(day, None)
                    suppressed_months.add(day)
                monthly.discard((spine, day))
                if day in fill_days and (fill, day) in monthly:
                    monthly.add((spine, day))
                spine_months.discard(day)
            for day, value in fill_days.items():
                if day in suppressed_months and (fill, day) in monthly:
                    continue             # a lower-priority month board must not reappear
                if day not in column:
                    column[day] = value
                    origins.setdefault(spine, {})[day] = origins.get(fill, {}).get(day, fill)
                    if (fill, day) in monthly:
                        monthly.add((spine, day))


def _current_sources(values, source_of, origins, key_of=lambda k: k) -> dict[str, str]:
    """Keep the catalog identity, but label its latest value with the supplying source."""
    result = dict(source_of)
    for key, days in values.items():
        if days:
            origin = origins.get(key, {}).get(max(days), key)
            result[key_of(key)] = source_of.get(key_of(origin), "")
    return result


def _month_end(year: int, month: int) -> date:
    return date(year, 12, 31) if month == 12 else date(year, month + 1, 1) - timedelta(days=1)


def _cpc_lpg_evidence(conn: sqlite3.Connection) -> dict[str, tuple[str, str]]:
    """Read proven zero-adjustment events; zero is an adjustment, never a LPG price."""
    notices = {}
    for row in conn.execute(
            "SELECT o.obs_date,o.point_key,o.row_locator FROM observation o"
            " JOIN series s USING(series_id) JOIN series_version v USING(sv_id)"
            " WHERE s.series_key='tw.event.lpg_industrial_cpc'"
            " AND o.known_to_utc IS NULL AND o.status='ok' AND o.value_num=0"
            " AND v.unit='TWD/kg' AND v.currency='TWD' AND v.price_type='adjustment'"
            " AND v.frequency='I'"):
        try:
            day = date.fromisoformat(row[0])
            proof = json.loads(row[2])
            through = proof["valid_through"]
            if not isinstance(proof["source_url"], str):
                continue
            url = urlsplit(proof["source_url"])
            if (proof["event"] == "unchanged" and row[1] == row[0][:7]
                    and through == _month_end(day.year, day.month).isoformat()
                    and url.scheme == "https" and url.hostname == "www.cpc.com.tw"):
                notices[row[0]] = (through, proof["source_url"])
        except (ValueError, TypeError, KeyError):
            continue
    return notices


def _cpc_lpg_notices(conn: sqlite3.Connection) -> dict[str, str]:
    return {day: through for day, (through, _) in _cpc_lpg_evidence(conn).items()}


def _cpc_lpg_confirmed(prices: dict[str, float], notices: dict[str, str]
                       ) -> tuple[dict[str, float], dict[str, str]]:
    """Extend a real native price only along an unbroken chain of unchanged months.

    Original prices always win and reset the anchor after a change. Each confirmation
    runs from its explicit effective date through month end; missing months and the
    days before a notice's effective date receive no inferred confirmation.
    """
    result = dict(prices)
    # Preserve the existing cadence cap on actual price observations. Only new
    # confirmations need an additional, stricter month-end boundary.
    valid_through: dict[str, str] = {}
    months = {day[:7] for day in notices}
    price_dates = sorted(prices)
    for day, through in sorted(notices.items()):
        index = bisect.bisect_right(price_dates, day) - 1
        if index < 0 or day in prices:
            continue
        anchor = price_dates[index]
        month = date(int(anchor[:4]), int(anchor[5:7]), 1)
        while month.isoformat()[:7] < day[:7]:
            month = _month_end(month.year, month.month) + timedelta(days=1)
            if month.isoformat()[:7] not in months:
                break
        else:
            result[day] = prices[anchor]
            valid_through[day] = through
    return result, valid_through


def _build_grid(all_days: list[str], window_days: int, monthly: bool) -> list[str]:
    """The date axis for the category sheets, newest first.

    Daily (default): every date any product quoted, capped to the last `window_days`
    calendar days (window_days<=0 => full history). Monthly: one row per calendar
    month (its month-end date, the newest capped to the last real quote) over the
    same window — the readable resolution for multi-year deep-history review, where
    a daily grid would run to thousands of near-duplicate rows. Cells come from
    _cell_value: on the daily axis a day shows only what was quoted (weekends and
    holidays blank), on the monthly axis a month-end row shows the month's last quote."""
    if not all_days:
        return []
    latest, earliest = all_days[-1], all_days[0]
    if window_days > 0:
        cutoff = (date.fromisoformat(latest) - timedelta(days=window_days)).isoformat()
        earliest = max(earliest, cutoff)
        if not monthly:
            all_days = [d for d in all_days if d >= cutoff]
    if not monthly:
        return sorted(all_days, reverse=True)
    months: list[str] = []
    y, m = int(earliest[:4]), int(earliest[5:7])
    last_ym = (int(latest[:4]), int(latest[5:7]))
    while (y, m) <= last_ym:
        month_end = _month_end(y, m).isoformat()
        months.append(min(month_end, latest) if (y, m) == last_ym else month_end)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return sorted(months, reverse=True)


def build_catalog(conn: sqlite3.Connection, out_path: Path, window_days: int = 400,
                  monthly: bool = False, *, market_data=None) -> int:
    """Write the workbook; return the number of category sheets. `conn` is read-only.

    Category sheets show a grid over the last `window_days` calendar days (daily rows by
    default; one row per month when `monthly`, for readable multi-year depth), each cell
    forward-filled to the product's effective price that day (last quote on or before it) —
    so a monthly-quoted product reads as its standing price, not a blank."""
    conn.row_factory = sqlite3.Row
    names = {r["series_key"].replace("cn.spot.", ""): r["display_name"] for r in
             conn.execute("SELECT series_key, display_name FROM series WHERE series_key LIKE 'cn.spot.%'")}
    rows_meta = conn.execute("SELECT series_key, source_type, display_name FROM series").fetchall()
    source_of = {r["series_key"]: _source_label(r["series_key"], r["source_type"]) for r in rows_meta}
    display_of = {r["series_key"]: r["display_name"] for r in rows_meta}
    en_by_head = _english_by_head(rows_meta)
    fx = conn.execute("SELECT obs_date, value_num FROM v_price WHERE series_key='intl.fx.usdcny'"
                      " AND value_num IS NOT NULL ORDER BY obs_date").fetchall()
    fx_dates = [r[0] for r in fx]
    fx_rates = [float(r[1]) for r in fx]

    usd: dict[str, dict[str, float]] = defaultdict(dict)     # product -> {date: USD/MT}
    cny: dict[str, dict[str, float]] = defaultdict(dict)     # native values, before merging
    origins: dict[str, dict[str, str]] = {}
    month_points: set[tuple[str, str]] = set()               # (product, day) that is a 月板 point
    # 'YYYY-MM' 月板 rows sort first, '' daily rows last: a day carrying both keeps the daily.
    for row in conn.execute("SELECT replace(series_key,'cn.spot.','') k, obs_date, value_num, point_key"
                            " FROM v_price WHERE series_key LIKE 'cn.spot.%' AND value_num IS NOT NULL"
                            " ORDER BY point_key DESC"):
        rate = _as_of(fx_dates, fx_rates, row[1])
        if rate:
            usd[row[0]][row[1]] = round(float(row[2]) / rate, 2)
            cny[row[0]][row[1]] = float(row[2])
            _note_month_point(month_points, row[0], row[1], row[3])

    # International proxy columns are USD-native: unit factor only, no FX join.
    for suffix, (series_key, factor) in PROXY.items():
        for row in conn.execute("SELECT obs_date, value_num FROM v_price"
                                " WHERE series_key=? AND value_num IS NOT NULL", (series_key,)):
            usd[suffix][row[0]] = round(float(row[1]) * factor, 2)
        names.setdefault(suffix, suffix)

    # Exchange settlements are CNY: the same as-of USDCNY join as the spot rows, and the
    # raw CNY kept so 總覽 can show them dual-currency like any China row. A series that
    # stores every listed contract collapses to its 近月 per day (_near_month); the 新浪
    # 主力連續 series are single-point and pass through.
    for suffix, series_key in CNY_PROXY.items():
        rows = conn.execute("SELECT obs_date, point_key, value_num FROM v_price"
                            " WHERE series_key=? AND value_num IS NOT NULL"
                            " ORDER BY obs_date, point_key", (series_key,))
        for obs_date, value in _near_month(rows).items():
            rate = _as_of(fx_dates, fx_rates, obs_date)
            if rate:
                cny[suffix][obs_date] = round(value, 2)
                usd[suffix][obs_date] = round(value / rate, 2)
        names.setdefault(suffix, display_of.get(series_key, suffix))

    # Dubai deep history: crude_dubai's PROXY source (tw.crude.dubai, MOEA/路透) is only a
    # rolling ~22-business-day window and cannot be backfilled. MOFCOM 迪拜原油 (daily, ~2020→,
    # 2-3 business-day lag) fills the years behind it — setdefault keeps the fresher MOEA quote
    # on the newest days and back-fills everything older, so one continuous Dubai column results.
    dubai = usd["crude_dubai"]
    for row in conn.execute("SELECT obs_date, value_num FROM v_price"
                            " WHERE series_key='intl.spot.crude_dubai' AND value_num IS NOT NULL"):
        if row[0] not in dubai:
            dubai[row[0]] = round(float(row[1]), 2)
            origins.setdefault("crude_dubai", {})[row[0]] = "intl.spot.crude_dubai"

    # Japan e-Stat proxies are JPY/MT: convert at the as-of USDJPY.
    jpy = conn.execute("SELECT obs_date, value_num FROM v_price WHERE series_key='intl.fx.usdjpy'"
                       " AND value_num IS NOT NULL ORDER BY obs_date").fetchall()
    jpy_dates, jpy_rates = [r[0] for r in jpy], [float(r[1]) for r in jpy]
    for suffix, series_key in PROXY_JPY.items():
        for row in conn.execute("SELECT obs_date, value_num FROM v_price"
                                " WHERE series_key=? AND value_num IS NOT NULL", (series_key,)):
            if rate := _as_of(jpy_dates, jpy_rates, row[0]):
                usd[suffix][row[0]] = round(float(row[1]) / rate, 2)
        names.setdefault(suffix, suffix)

    # 台灣中油 TWD proxies: convert at the as-of USD/TWD, then apply the unit factor (see
    # TWD_PROXY's docstring comment for the density table) — same two-step shape as the
    # Japan JPY proxies just above, opposite FX pair.
    twd = conn.execute("SELECT obs_date, value_num FROM v_price WHERE series_key='intl.fx.usdtwd'"
                       " AND value_num IS NOT NULL ORDER BY obs_date").fetchall()
    twd_dates, twd_rates = [r[0] for r in twd], [float(r[1]) for r in twd]
    twd_native: dict[str, dict[str, float]] = defaultdict(dict)
    for suffix, (series_key, factor) in TWD_PROXY.items():
        for row in conn.execute("SELECT obs_date, value_num FROM v_price"
                                " WHERE series_key=? AND value_num IS NOT NULL", (series_key,)):
            twd_native[suffix][row[0]] = float(row[1])
            if rate := _as_of(twd_dates, twd_rates, row[0]):
                usd[suffix][row[0]] = round(float(row[1]) / rate * factor, 2)
        names.setdefault(suffix, suffix)

    valid_through_of: dict[str, dict[str, str]] = {}
    notices = _cpc_lpg_notices(conn)
    for key in ("propane_cpc", "butane_cpc", "lpg_mix_cpc"):
        confirmed, valid_through_of[key] = _cpc_lpg_confirmed(twd_native[key], notices)
        for day, price in confirmed.items():
            if day not in twd_native[key] and (rate := _as_of(twd_dates, twd_rates, day)):
                usd[key][day] = round(price / rate * TWD_PROXY[key][1], 2)
                origins.setdefault(key, {})[day] = "tw.event.lpg_industrial_cpc"
    source_of["tw.event.lpg_industrial_cpc"] = "台灣中油（既有牌價＋不調價公告確認）"

    # Official notices always precede estimates: 中石化, 中石油 backup, then NDRC.
    # This is a standing monthly price, so the spot month-board replacement exception
    # must not let a backup overwrite an actual primary notice on the same date.
    jet = usd["jet_kerosene_official"]
    _merge_fills(usd, {"jet_kerosene_official": ["jet_kerosene_official_petro", "jet_kerosene_ndrc"]},
                 month_points, origins=origins, replace_monthly=False)

    # One continuous column per product (HISTORY_FILL): the spine keeps every day it has,
    # the fills behind it supply the rest — the 卓创/金投 daily back-fills of the 生意社
    # spines (2026-09-03), the 生意社 基准价 behind the 金投 氯化石蠟 spine — except that a
    # spine 月板 point yields to a daily fill on the same day (_merge_fills).
    _merge_fills(usd, HISTORY_FILL, month_points, origins=origins)

    try:
        for ym, est in conn.execute("SELECT ym, est_cny_mt FROM v_jet_official_est"
                                    " WHERE est_cny_mt IS NOT NULL AND actual_cny_mt IS NULL"
                                    " AND ym BETWEEN '2017-12' AND '2023-08'"):
            day = f"{ym}-01"
            if day not in jet and (rate := _as_of(fx_dates, fx_rates, day)):
                jet[day] = round(float(est) / rate, 2)
                cny["jet_kerosene_est"][day] = float(est)
                origins.setdefault("jet_kerosene_official", {})[day] = "jet_kerosene_est"
    except sqlite3.OperationalError:
        pass                                   # pre-009 database: no view, no column
    # The snapshot, previous point and category cells must describe the same merged
    # history. Keep the actual supplier's unrounded native CNY and that date's FX.
    snap = {}
    for k, days in usd.items():
        if not days or not _series_key_of(k).startswith("cn.spot."):
            continue
        day = max(days)
        origin = origins.get(k, {}).get(day, k)
        native = cny.get(origin, {}).get(day)
        if native is not None and (rate := _as_of(fx_dates, fx_rates, day)):
            snap[k] = {"obs_date": day, "cny_mt": native, "usdcny": rate}
    source_of["cn.spot.jet_kerosene_est"] = "公式估算（核定歷史缺口）"
    source_of = _current_sources(usd, source_of, origins,
                                 lambda k: k if k.startswith(("intl.", "tw.")) else _series_key_of(k))

    # One shared grid (the union of quote dates, or month-ends when monthly), newest
    # first, plus each product's own sorted series for the as-of forward-fill.
    all_days = sorted({d for m in usd.values() for d in m})
    grid = _build_grid(all_days, window_days, monthly)
    series = {k: (sorted(v), [v[d] for d in sorted(v)]) for k, v in usd.items()}

    freq_of = _cadence_by_key(conn)
    # How far a column may carry its last value on the daily grid: its series' cadence
    # (a merged column takes the spine's) — weekly 7 days, monthly 31, daily nothing —
    # unless the series sets an explicit `cap_days` override (the 旬 NBS series: I/11).
    ptype_of = _price_type_by_key(conn)
    cap_days_by_key = _cap_days_by_key(conn)
    cap_of = {k: cap_days_by_key.get(_series_key_of(k)) or
              _carry_cap(freq_of.get(_series_key_of(k), "B"), ptype_of.get(_series_key_of(k), ""))
              for k in series}
    wb = Workbook()
    _overview(wb.active, names, snap, usd, source_of, display_of, en_by_head, cny,
              freq_of=freq_of)
    _overview(wb.create_sheet(), names, snap, usd, source_of, display_of, en_by_head, cny,
              freq_of=freq_of, monthly_sheet=True)
    for ws in wb.worksheets:
        _overview_quote_units(ws, conn, origins=origins, series_key_fn=_series_key_of)
    carry_by_key = _carry_days_by_key(conn)
    carry_of = {k: carry_by_key[_series_key_of(k)] for k in series if _series_key_of(k) in carry_by_key}
    for cat, keys in TREE:
        title = _t(re.sub(r"^[一二三四五六七八九十]+、", "", cat).replace("／", "")[:28])
        _category_sheet(wb.create_sheet(title), cat, keys, names, series, grid,
                        cap_of=cap_of, month_points=month_points, monthly_grid=monthly,
                        carry_of=carry_of, valid_through_of=valid_through_of)
    _legend(wb.create_sheet("說明"), window_days, monthly)
    from .market import MarketData
    from .market_export import enrich_book
    enrich_book(wb, market_data or MarketData(conn), "petrochem", origins=origins,
                key_of=_series_key_of)
    _finish(wb, out_path, "petrochem")
    return len(TREE)


def build_book_catalog(conn: sqlite3.Connection, book, out_path: Path,
                       window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Write one non-residual book's independent workbook (grease or coalchem today);
    return sheet count. `book` is a `books.<name>` module (SCOPE + VIEW).

    Two ingest-scope shapes, unchanged from the pre-S0 builders (VIEW.key_mode tells them
    apart): "suffix" (grease) scans every `series_key LIKE '<prefix>%'` row and strips the
    prefix to get the column key, with a per-row currency lookup (grease mixes CNY/MYR/USD
    natives); "full" (coalchem) loads an explicit key set — tree ∪ fills ∪ SCOPE.shared —
    and treats every value as the book's one native currency (CNY), deriving USD/MT
    afterwards from the as-of FX rate. `_merge_fills` always runs on the native-currency
    dict BEFORE the other currency is derived from it — coalchem rounds CNY first, then
    divides by the as-of FX for USD; grease divides each row to USD directly at read time
    (no separate CNY column) — each book's original rounding order is preserved."""
    conn.row_factory = sqlite3.Row
    view = book.VIEW
    scope = book.SCOPE
    tree_keys = {k for _, ks in (view.tree + view.sheet_only) for k in ks}
    fill_keys = {f for fills in view.history_fill.values() for f in fills}

    def sk(k: str) -> str:
        """Column key -> the store's series_key."""
        return k if view.key_mode == "full" else scope.prefixes[0] + k

    month_points: set[tuple[str, str]] = set()   # (product, day) that is a 月板 point
    origins: dict[str, dict[str, str]] = {}
    cny: dict[str, dict[str, float]] | None = None
    fx_dates = fx_rates = None

    if view.key_mode == "suffix":
        prefix = scope.prefixes[0]
        names = {r["series_key"].replace(prefix, ""): r["display_name"] for r in
                 conn.execute("SELECT series_key, display_name FROM series"
                              " WHERE series_key LIKE ?", (prefix + "%",))}
        rows_meta = conn.execute("SELECT series_key, source_type, display_name FROM series"
                                 " WHERE series_key LIKE ?", (prefix + "%",)).fetchall()
        source_of = {r["series_key"].replace(prefix, ""): _source_label(r["series_key"], r["source_type"])
                    for r in rows_meta}
        display_of = {r["series_key"].replace(prefix, ""): r["display_name"] for r in rows_meta}
        en_by_head = _english_by_head(rows_meta)

        # As-of FX per non-USD currency this book's series use.
        fx_by_ccy: dict[str, tuple[list[str], list[float]]] = {}
        for ccy, key in (("CNY", "intl.fx.usdcny"), ("MYR", "intl.fx.usdmyr")):
            fx_rows = conn.execute("SELECT obs_date, value_num FROM v_price WHERE series_key=?"
                                   " AND value_num IS NOT NULL ORDER BY obs_date", (key,)).fetchall()
            fx_by_ccy[ccy] = ([r[0] for r in fx_rows], [float(r[1]) for r in fx_rows])

        usd: dict[str, dict[str, float]] = defaultdict(dict)
        for row in conn.execute("SELECT replace(series_key,?,'') k, series_key, obs_date,"
                                " value_num, currency, point_key FROM v_price"
                                " WHERE series_key LIKE ? AND value_num IS NOT NULL"
                                " ORDER BY point_key DESC", (prefix, prefix + "%")):
            ccy = row["currency"]
            if ccy in fx_by_ccy:
                dates, ratesc = fx_by_ccy[ccy]
                rate = _as_of(dates, ratesc, row["obs_date"])
                if not rate:
                    continue
                usd[row["k"]][row["obs_date"]] = round(float(row["value_num"]) / rate, 2)
            else:
                usd[row["k"]][row["obs_date"]] = round(float(row["value_num"]), 2)
            _note_month_point(month_points, row["k"], row["obs_date"], row["point_key"])

        _merge_fills(usd, view.history_fill, month_points, origins=origins)
    else:
        # USD-native keys (World Bank Pink Sheet etc.): value_num is already USD/MT, not this
        # book's native CNY — books.fertilizer.VIEW.usd_native is the only user today; every
        # other "full" book has no such attribute, so `usd_native` is empty for them and this
        # branch never fires (getattr keeps grease/coalchem/chloralkali's own code path exact).
        usd_native = frozenset(getattr(view, "usd_native", ()))
        keys = sorted(tree_keys | fill_keys | set(scope.shared))
        fut_keys = [k for k in keys if k in scope.fut]
        spot_keys = [k for k in keys if k not in scope.fut and k not in usd_native]
        native_keys = [k for k in keys if k in usd_native]

        placeholders = ",".join("?" for _ in keys)
        rows_meta = conn.execute(
            f"SELECT series_key, source_type, display_name FROM series"
            f" WHERE series_key IN ({placeholders})", keys).fetchall()
        names = {r["series_key"]: r["display_name"] for r in rows_meta}
        source_of = {r["series_key"]: _source_label(r["series_key"], r["source_type"]) for r in rows_meta}
        display_of = {r["series_key"]: r["display_name"] for r in rows_meta}
        en_by_head = _english_by_head(rows_meta)

        fx = conn.execute("SELECT obs_date, value_num FROM v_price WHERE series_key='intl.fx.usdcny'"
                          " AND value_num IS NOT NULL ORDER BY obs_date").fetchall()
        fx_dates = [r[0] for r in fx]
        fx_rates = [float(r[1]) for r in fx]

        cny = defaultdict(dict)
        if spot_keys:
            spot_placeholders = ",".join("?" for _ in spot_keys)
            for row in conn.execute(
                    f"SELECT series_key, obs_date, value_num, point_key FROM v_price"
                    f" WHERE series_key IN ({spot_placeholders}) AND value_num IS NOT NULL"
                    f" ORDER BY point_key DESC", spot_keys):
                cny[row["series_key"]][row["obs_date"]] = round(float(row["value_num"]), 2)
                _note_month_point(month_points, row["series_key"], row["obs_date"], row["point_key"])
        for key in fut_keys:
            fut_rows = conn.execute("SELECT obs_date, point_key, value_num FROM v_price"
                                    " WHERE series_key=? AND value_num IS NOT NULL"
                                    " ORDER BY obs_date, point_key", (key,))
            for obs_date, value in _near_month(fut_rows).items():
                cny[key][obs_date] = round(value, 2)

        usd_direct: dict[str, dict[str, float]] = defaultdict(dict)
        if native_keys:
            native_placeholders = ",".join("?" for _ in native_keys)
            for row in conn.execute(
                    f"SELECT series_key, obs_date, value_num, point_key FROM v_price"
                    f" WHERE series_key IN ({native_placeholders}) AND value_num IS NOT NULL"
                    f" ORDER BY point_key DESC", native_keys):
                usd_direct[row["series_key"]][row["obs_date"]] = round(float(row["value_num"]), 2)
                _note_month_point(month_points, row["series_key"], row["obs_date"], row["point_key"])

        _merge_fills(cny, view.history_fill, month_points, origins=origins)

        usd = defaultdict(dict)
        for k, days in cny.items():
            for d, v in days.items():
                if rate := _as_of(fx_dates, fx_rates, d):
                    usd[k][d] = round(v / rate, 2)
        # The mirror image of the loop above: a USD-native series' value IS the USD/MT
        # figure already, so it goes into `usd` unchanged; CNY is *derived* from it at the
        # same as-of USDCNY rate (same forward-fill rule, opposite direction) so the category
        # sheet's CNY grid and the 總覽's dual-currency columns both carry a value.
        for k, days in usd_direct.items():
            for d, v in days.items():
                usd[k][d] = v
                if rate := _as_of(fx_dates, fx_rates, d):
                    cny[k][d] = round(v * rate, 2)

    src = cny if cny is not None else usd
    source_of = _current_sources(src, source_of, origins)
    all_days = sorted({d for m in src.values() for d in m})
    grid = _build_grid(all_days, window_days, monthly)
    # `if v`: a HISTORY_FILL spine with no data of its own AND none of its fills ingested
    # yet auto-vivifies to an empty dict via defaultdict access in _merge_fills — drop it
    # rather than carry a column with no dates and no display_name.
    series = {k: (sorted(v), [v[d] for d in sorted(v)]) for k, v in src.items() if v}

    freq_of = _cadence_by_key(conn)
    ptype_of = _price_type_by_key(conn)
    cap_days_by_key = _cap_days_by_key(conn)
    cap_of = {k: cap_days_by_key.get(sk(k)) or _carry_cap(freq_of.get(sk(k), "B"), ptype_of.get(sk(k), ""))
             for k in series}
    carry_by_key = _carry_days_by_key(conn)
    carry_of = {k: carry_by_key[sk(k)] for k in series if sk(k) in carry_by_key}

    wb = Workbook()
    _book_overview(wb.active, view, names, usd, source_of, display_of, en_by_head,
                  cny=cny, freq_of=freq_of, fx_dates=fx_dates, fx_rates=fx_rates,
                  series_key_fn=sk)
    # 總覽(當月) only when the book actually has monthly-cadence (freq "M") series — customs /
    # World Bank / 中石化 月報. A book with none (氯鹼/鋰電/無機鹽 as of 2026-09-08) would get an
    # empty sheet, so skip it entirely; the control workbook drops that book's 當月 button in step.
    if any(freq_of.get(sk(k), "B") == "M" for k in series):
        _book_overview(wb.create_sheet(), view, names, usd, source_of, display_of, en_by_head,
                      cny=cny, freq_of=freq_of, fx_dates=fx_dates, fx_rates=fx_rates,
                      series_key_fn=sk, monthly_sheet=True)
    for ws in wb.worksheets:
        _overview_quote_units(ws, conn, origins=origins, series_key_fn=sk)
    unit_override = view.sheet_unit if view.sheet_unit != "USD/MT" else None
    for cat, cat_keys in view.tree + view.sheet_only:
        title = _t(re.sub(r"^[一二三四五六七八九十]+、", "", cat).split("（")[0].replace("／", "")[:28])
        _category_sheet(wb.create_sheet(title), cat, cat_keys, names, series, grid,
                        family=view.family, short=view.short,
                        cap_of=cap_of, month_points=month_points, monthly_grid=monthly,
                        carry_of=carry_of, unit_override=unit_override)
    _write_legend(wb.create_sheet("說明"), view.legend_lines(window_days, monthly))
    from .market import MarketData
    from .market_export import enrich_book
    enrich_book(wb, market_data or MarketData(conn), scope.name, origins=origins, key_of=sk)
    _finish(wb, out_path, scope.name)
    return len(view.tree) + len(view.sheet_only)


def build_grease_catalog(conn: sqlite3.Connection, out_path: Path,
                         window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 油脂化工 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.grease, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def build_coalchem_catalog(conn: sqlite3.Connection, out_path: Path,
                           window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 煤化工 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.coalchem, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def build_chloralkali_catalog(conn: sqlite3.Connection, out_path: Path,
                              window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 氯鹼氟矽 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.chloralkali, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def build_fertilizer_catalog(conn: sqlite3.Connection, out_path: Path,
                             window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 化肥農化 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.fertilizer, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def build_battery_catalog(conn: sqlite3.Connection, out_path: Path,
                          window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 鋰電光伏 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.battery, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def build_inorganic_catalog(conn: sqlite3.Connection, out_path: Path,
                            window_days: int = 0, monthly: bool = False, *, market_data=None) -> int:
    """Thin wrapper: the independent 無機鹽氣體 workbook via build_book_catalog."""
    return build_book_catalog(conn, books.inorganic, out_path, window_days=window_days, monthly=monthly, market_data=market_data)


def _grease_legend(ws, window_days: int, monthly: bool = False) -> None:
    """Back-compat alias: the legend text now lives in books.grease.legend_lines."""
    _write_legend(ws, books.grease.legend_lines(window_days, monthly))


def _coalchem_legend(ws, window_days: int, monthly: bool = False) -> None:
    """Back-compat alias: the legend text now lives in books.coalchem.legend_lines."""
    _write_legend(ws, books.coalchem.legend_lines(window_days, monthly))


def _book_overview(ws, view, names, usd, source_of, display_of, en_by_head, *,
                   cny: dict | None = None,
                   freq_of: dict[str, str] | None = None,
                   fx_dates: list[str] | None = None, fx_rates: list[float] | None = None,
                   series_key_fn=lambda k: k,
                   monthly_sheet: bool = False) -> None:
    """One book's overview sheet — VIEW.overview_style picks the mainline-shaped 14-column
    dual-currency layout ("dual", coalchem: CNY native, USD derived, 序列代碼 = the real
    series_key) or the USD-only 12-column layout ("usd_only", grease: 序列代碼 =
    "grease."+suffix). `series_key_fn` is build_book_catalog's `sk` — the same column-key
    -> series_key mapping cap_of/carry_of use, so cadence/序列代碼 agree with the sheets."""
    freq_of = freq_of or {}
    dual = view.overview_style == "dual"
    ws.title = "總覽(當月)" if monthly_sheet else "總覽(當日)"
    if dual:
        note = ("月度更新的產品（按『更新當月價格』才刷新）" if monthly_sheet else
                "每日／不定期更新的產品（『更新當日價格』的範圍）· 每日 CNY 時序見各分類分頁")
        ws["A1"] = _t(f"{view.title} · 雙幣 · 最新價並列前一日以供驗證 · " + note)
        raw_headers = ("分類", "品項", "產品", "英文名稱", "產地／條件", "序列代碼",
                       "CNY/MT", "當日USDCNY", "USD/MT", "前一日日期", "前一日USD/MT", "漲跌%",
                       "資料日期", "來源")
        widths = [18, 18, 22, 26, 14, 32, 11, 11, 11, 12, 13, 10, 12, 12]
    else:
        note = ("月度更新的產品（海關、UN Comtrade、World Bank 等，按『更新當月價格』才刷新）"
                if monthly_sheet else
                "每日／週度更新的產品（『更新當日價格』的範圍）· 每日時序見各分類分頁")
        ws["A1"] = _t(f"{view.title} · 統一 USD/MT · 最新價並列前一日以供驗證 · " + note)
        raw_headers = ("分類", "品項", "產品／視角", "英文名稱", "產地／條件", "序列代碼",
                       "USD/MT", "前一日日期", "前一日USD/MT", "漲跌%", "最新日期", "來源")
        widths = [26, 14, 20, 22, 14, 32, 11, 12, 13, 10, 12, 12]
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color=_NAVY)
    headers = [_t(h) for h in raw_headers]
    for col, text in enumerate(headers, 1):
        cell = ws.cell(3, col, text)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.alignment = Alignment(horizontal="center")
    row = 4
    seen: set[str] = set()   # a repeated tree key (蒽油/高溫煤焦油) gets one row
    for cat, keys in view.tree:
        for k in keys:
            if dual and k in seen:
                continue
            days = (cny or {}).get(k) if dual else usd.get(k)
            if not days:
                continue
            if (freq_of.get(series_key_fn(k), "B") == "M") != monthly_sheet:
                continue                  # the other overview sheet lists this one
            fam = _t(view.family.get(k, ""))
            series_code = series_key_fn(k)
            if dual:
                seen.add(k)
                obs_date = max(days)
                cny_v = days[obs_date]
                usdmt = usd.get(k, {}).get(obs_date)
                # The as-of USDCNY rate, not cny_v / (already-rounded) usdmt — that
                # recomputation loses precision twice over.
                usdcny = round(rate, 4) if (rate := _as_of(fx_dates or [], fx_rates or [], obs_date)) else None
                prev_date, prev_usd, change = _prev_point(usd.get(k, {}), obs_date)
                values = [_t(cat), fam, _ov_name(k, names.get(k, k), view.short),
                          _pick_en(display_of.get(k, ""), en_by_head, k, override=view.en),
                          _basis(k, names.get(k, k), view.short), series_code,
                          cny_v, usdcny, usdmt, prev_date, prev_usd, change, obs_date,
                          source_of.get(k, "")]
            else:
                latest = max(days)
                prev_date, prev_usd, change = _prev_point(days)
                values = [_t(cat), fam, _ov_name(k, names.get(k, k), view.short),
                          _pick_en(display_of.get(k, ""), en_by_head, k),
                          _basis(k, names.get(k, k), view.short), series_code,
                          days[latest], prev_date, prev_usd, change, latest,
                          source_of.get(k, "")]
            for col, (head, value) in enumerate(zip(raw_headers, values, strict=True), 1):
                cell = ws.cell(row, col, value)
                cell.font = Font(name="Arial", size=10)
                cell.border = _BORDER
                if fam.startswith("★"):
                    cell.fill = PatternFill("solid", fgColor=_STAR)
                if fmt := _OVERVIEW_FORMAT.get(head):
                    cell.number_format = fmt
            row += 1
    for i, width in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    _hide_columns(ws, raw_headers)
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(raw_headers))}{row - 1}"



def _cadence_by_key(conn: sqlite3.Connection) -> dict[str, str]:
    """series_key -> frequency (B/D/W/I/M) from the store, the same field the refresh
    scopes use — so the 當日 / 當月 overview split matches the two buttons exactly."""
    try:
        return {r[0]: r[1] for r in conn.execute("SELECT series_key, frequency FROM v_health")}
    except sqlite3.OperationalError:
        return {}                                  # pre-view database: everything on 當日


def _carry_days_by_key(conn: sqlite3.Connection) -> dict[str, int]:
    """series_key -> `carry_days` from the latest series_version's adapter config: how many
    days a transaction-day source (MPOB official FOB) may repeat its last done, flagged."""
    out: dict[str, int] = {}
    try:
        rows = conn.execute(
            "SELECT s.series_key, v.config_json FROM series s JOIN series_version v"
            " ON v.sv_id = (SELECT max(sv_id) FROM series_version x WHERE x.series_id = s.series_id)")
    except sqlite3.OperationalError:
        return out
    for key, config_json in rows:
        try:
            days = int((json.loads(config_json or "{}") or {}).get("carry_days", 0))
        except (ValueError, TypeError, json.JSONDecodeError):
            days = 0
        if days > 0:
            out[key] = days
    return out


def _cap_days_by_key(conn: sqlite3.Connection) -> dict[str, int]:
    """series_key -> `cap_days` from the latest series_version's adapter config: an explicit
    per-series override of the unflagged staleness cap otherwise derived from cadence alone
    (_carry_cap) — the 旬 (ten-day) NBS series stay on frequency 'I' (already whitelisted,
    no schema change) and set `cap_days = 11` so their period-end average shows unflagged
    for 11 days, then blanks, instead of inheriting I's generic 31-day cap. Mirrors
    `_carry_days_by_key` exactly; the two are independent per-series knobs (a series may
    set either, both, or neither)."""
    out: dict[str, int] = {}
    try:
        rows = conn.execute(
            "SELECT s.series_key, v.config_json FROM series s JOIN series_version v"
            " ON v.sv_id = (SELECT max(sv_id) FROM series_version x WHERE x.series_id = s.series_id)")
    except sqlite3.OperationalError:
        return out
    for key, config_json in rows:
        try:
            days = int((json.loads(config_json or "{}") or {}).get("cap_days", 0))
        except (ValueError, TypeError, json.JSONDecodeError):
            days = 0
        if days > 0:
            out[key] = days
    return out


def _price_type_by_key(conn: sqlite3.Connection) -> dict[str, str]:
    """series_key -> price_type of the latest series_version (producer_bulletin, assessment,
    assessment_text, market, quote_median …) — a standing quote carries on the daily grid."""
    try:
        return {r[0]: r[1] or "" for r in conn.execute(
            "SELECT s.series_key, v.price_type FROM series s JOIN series_version v"
            " ON v.sv_id = (SELECT max(sv_id) FROM series_version x WHERE x.series_id = s.series_id)")}
    except sqlite3.OperationalError:
        return {}


def _finish(wb: Workbook, out_path: Path, catalog: str) -> None:
    """Save; for a .xlsm target first add the leftmost 更新價格 tab and embed the macro
    template — never for .xlsx (Excel refuses a macro payload behind that extension, and
    the deep-history *-history.xlsx views have no refresh to offer). `catalog` is
    "petrochem" or "grease": the tab's buttons fetch only that workbook's series and the
    launcher reopens only that workbook. 總覽 stays the opening sheet: the catalog is
    read far more often than it is refreshed."""
    if out_path.suffix.lower() == ".xlsm":
        _refresh_sheet(wb.create_sheet("更新價格", 0), refresh_launcher_path(), datetime.now(),
                       catalog)
        _attach_macros(wb)
    elif "說明" in wb.sheetnames:
        for row in wb["說明"].iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "最左『更新價格』分頁" in cell.value:
                    cell.value = "• 請使用 Feedstock 桌面程式更新價格與重建 Excel；此活頁簿不含巨集。"
                elif isinstance(cell.value, str):
                    cell.value = cell.value.replace("『更新價格』按鈕各抓一次", "桌面更新操作各抓一次")
    wb.active = wb.sheetnames.index("總覽(當日)")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    if wb.vba_archive is not None:
        # openpyxl's writer reads the template zip during save() and, on some zipfile
        # implementations, leaves its BytesIO closed but the ZipFile object itself still
        # referenced via wb.vba_archive — a later GC then re-closes it in ZipFile.__del__,
        # which raises "I/O operation on closed file" as an unraisable exception (surfaced by
        # pytest as PytestUnraisableExceptionWarning, attributed to whatever test happens to
        # run when GC fires). Close explicitly, right here, and drop the reference so nothing
        # is left for a later, unrelated GC pass to choke on.
        with contextlib.suppress(ValueError):
            wb.vba_archive.close()
        wb.vba_archive = None


def _refresh_sheet(ws, launcher: Path, generated_at: datetime, catalog: str) -> None:
    """The 更新價格 tab: the one-click refresh living inside the catalog itself.

    openpyxl cannot author a form button, so each "button" is a merged coloured cell carrying
    an IN-WORKBOOK hyperlink to itself. The embedded ThisWorkbook.Workbook_SheetFollowHyperlink
    event (scripts/make_catalog_macros.ps1) catches the click, tells the two buttons apart by
    the BtnDaily / BtnAll names defined here, and runs Refresh.RefreshPrices with "daily" or
    "" — which reads the launcher's absolute path (LauncherPath) and this workbook's scope
    (CatalogScope: "petrochem" or "grease"), Shells the launcher with both as arguments, and
    closes THIS catalog only so the rebuild can overwrite it; the launcher fetches only this
    workbook's series, rebuilds only this workbook, and reopens only it.
    An in-workbook link — unlike a link to the .cmd — raises no Office hyperlink warning.
    Codename shRefresh is what the template's single document module is called and what
    the event compares against, so Excel pairs the two and the click reaches the macro."""
    which = catalogs.CATALOG_LABELS[catalog]
    ws.title = "更新價格"
    ws.sheet_properties.codeName = "shRefresh"
    ws.sheet_properties.tabColor = "C00000"
    ws["A1"] = _t(f"Feedstock · 更新價格（{which}）")
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color=_NAVY)
    # Two buttons; the macro tells them apart by the BtnDaily / BtnAll names, not by address.
    buttons = (
        ("A3:D5", "BtnDaily", _NAVY, f"▶ 更新當日價格（{which}）",
         "每日／不定期價格，並每天檢查一次指定國際月價／季價 → 通常幾分鐘"),
        ("A7:D9", "BtnAll", "44546A", f"▶ 更新當月價格（{which}全部序列）",
         "本目錄全部序列含海關／UN Comtrade／e-Stat 月度來源 → 可達半小時；每月跑一次即可"),
    )
    for area, name, color, label, tip in buttons:
        ws.merge_cells(area)
        anchor = area.split(":")[0]
        button = ws[anchor]
        button.value = _t(label)
        button.hyperlink = Hyperlink(ref=anchor, location=f"'{ws.title}'!{anchor}", tooltip=_t(tip))
        button.font = Font(name="Arial", size=16, bold=True, color="FFFFFF")
        button.fill = PatternFill("solid", fgColor=color)
        button.alignment = Alignment(horizontal="center", vertical="center")
        col, row = anchor[0], int(anchor[1:])
        ws.parent.defined_names.add(
            DefinedName(name, attr_text=f"'{ws.title}'!${col}${row}"))
        for r in range(row, row + 3):
            ws.row_dimensions[r].height = 22
    lines = [
        f"兩個按鈕都只處理{which}自己的序列（其他目錄不受影響、也不會被關閉或重開）；七份目錄共用匯率序列。",
        "「更新當日價格」：每日／不定期價格，另每天檢查一次 Methanex、Eurostat、World Bank 月價／季價；"
        "其他月度來源留給完整更新。",
        "「更新當月價格」：立即檢查本目錄全部已啟用來源，含月度海關；來源限流時可能需半小時。",
        "流程：關閉本目錄（不存檔，未存的編輯會捨棄）→ 跳出黑色 cmd 視窗、每完成一個序列印一行 → "
        "完成後自動重開本目錄。請勿關閉黑色視窗，關掉就等於中止。",
        "首次開檔若出現黃色列「安全性警告」，先點「啟用內容」（或在 Excel 信任中心把 docs 資料夾設為信任位置）。",
        "驗證：總覽將「人民幣計價／美金計價」與原始單位分欄，漲跌預設比較原幣上次報價。"
        "月價放「總覽(當月)」，季價另列季度與有效期間；成功抓取不代表當日發布新價。",
        "背景排程依此電腦的已啟用設定執行；全套更新會重建七本明細與跨產業總表。按鈕可立即更新本目錄。",
        "日誌：%LOCALAPPDATA%\\Feedstock\\logs\\refresh.log。點了沒反應或找不到啟動器：命令列執行 "
        "uv run feedstock button install。",
        f"本檔產生時間：{generated_at:%Y-%m-%d %H:%M}",
    ]
    first_line = 11
    for i, line in enumerate(lines, first_line):
        ws.cell(i, 1, _t(line)).font = Font(name="Arial", size=10)
    launcher_row = first_line + len(lines)
    grey = Font(name="Arial", size=9, color="808080")
    # The macro reads these two cells through their names (LauncherPath, CatalogScope).
    ws.cell(launcher_row, 1, _t("啟動器：")).font = grey
    ws.cell(launcher_row, 2, str(launcher)).font = grey
    ws.cell(launcher_row + 1, 1, _t("目錄範圍：")).font = grey
    ws.cell(launcher_row + 1, 2, catalog).font = grey
    ws.parent.defined_names.add(
        DefinedName("LauncherPath", attr_text=f"'{ws.title}'!$B${launcher_row}"))
    ws.parent.defined_names.add(
        DefinedName("CatalogScope", attr_text=f"'{ws.title}'!$B${launcher_row + 1}"))
    for col, width in (("A", 26), ("B", 22), ("C", 22), ("D", 22)):
        ws.column_dimensions[col].width = width


def _attach_macros(wb: Workbook) -> None:
    """Embed the committed VBA template so the saved file is a working macro-enabled .xlsm.

    openpyxl cannot write VBA, but with `vba_archive` set its writer copies the template's
    xl/vbaProject.bin verbatim, adds the vbaProject relationship, and flips the workbook's
    content type to macroEnabled (openpyxl 3.1 writer/excel.py `_merge_vba`). The template
    must be a complete .xlsm zip — the writer also reads its root rels and content types."""
    if not _VBA_TEMPLATE.is_file():
        raise FileNotFoundError(
            f"macro template missing: {_VBA_TEMPLATE} — regenerate it with "
            "pwsh -NoProfile -ExecutionPolicy Bypass -File scripts/make_catalog_macros.ps1")
    wb.vba_archive = zipfile.ZipFile(BytesIO(_VBA_TEMPLATE.read_bytes()))
    wb.code_name = "ThisWorkbook"                       # the event module's document name


def _prev_point(series_usd: dict[str, float], day: str | None = None
                ) -> tuple[str | None, float | None, float | None]:
    """The product's previous data point and the latest-vs-previous % change, read off its
    {date: USD/MT} series — the one-click 更新 button's sanity check: today's number sits
    next to yesterday's so a bad scrape (a spike, a stale carry) is obvious at a glance."""
    if not series_usd:
        return None, None, None
    latest = day or max(series_usd)
    earlier = [d for d in series_usd if d < latest]
    if not earlier:
        return None, None, None
    prev = max(earlier)
    latest_v, prev_v = series_usd.get(latest), series_usd[prev]
    change = round((latest_v - prev_v) / prev_v * 100, 2) if latest_v is not None and prev_v else None
    return prev, round(prev_v, 2), change


# Green up / red down / plain flat — a scan-at-a-glance verification of the latest move.
_PCT_FORMAT = '[Red]+0.00"%";[Green]-0.00"%";0"%"'      # 紅漲綠跌 (台／中市場慣例)
# 總覽 columns kept for the 漲跌% audit trail but hidden by default (取消隱藏 to see them).
_HIDDEN_COLUMNS = frozenset({"序列代碼", "當日USDCNY", "前一日日期", "前一日USD/MT", "前一日美金計價", "較上次報價％（美元）"})
# 總覽 number formats keyed on the header — the desk reorders these columns by hand, so
# nothing about a column may depend on its index.
_OVERVIEW_FORMAT = {"CNY/MT": "#,##0.00", "USD/MT": "#,##0.00", "前一日USD/MT": "#,##0.00",
                    "當日USDCNY": "0.0000", "漲跌%": _PCT_FORMAT}


def _overview_quote_units(ws, conn, *, origins, series_key_fn):
    """Display original quote quantities in overviews; category grids stay normalized.

    Use the observation's versioned unit, including the actual history-fill source.
    Currency conversion remains as-of; only the quantity/cent scaling is reversed.
    """
    headers = [cell.value for cell in ws[3]]
    index = {name: i + 1 for i, name in enumerate(headers)}
    code_to_key = {series_key_fn(k): k for k in origins}
    factors = {code: factor for code, factor in (*PROXY.values(), *TWD_PROXY.values())}
    stored_keys = {row[0] for row in conn.execute("SELECT series_key FROM series")}

    def stored_key(key):
        return key if key in stored_keys else series_key_fn(key)

    def basis(code, day):
        key = code_to_key.get(code)
        origin = origins.get(key, {}).get(day) if key is not None else None
        # A suffix-mode book can use dotted column keys such as
        # ``cn.stearic_acid_sci``. Dots therefore cannot distinguish a full database
        # key from a book-local key; resolve against the registered series instead.
        actual = stored_key(origin) if origin else code
        # LPG notices confirm an existing quote; an adjustment event's unit is
        # not a replacement price. Retain the price series' latest quoted unit.
        if actual == "tw.event.lpg_industrial_cpc":
            actual = code
        units = conn.execute(
            "SELECT DISTINCT unit FROM v_price WHERE series_key=? AND obs_date="
            "(SELECT max(obs_date) FROM v_price WHERE series_key=? AND obs_date<=?"
            " AND value_num IS NOT NULL) AND value_num IS NOT NULL",
            (actual, actual, day)).fetchall()
        if len(units) != 1 or not units[0][0] or "/" not in units[0][0]:
            raise ValueError(f"Cannot identify original quote unit: {actual} {day}")
        unit = units[0][0]
        raw = conn.execute(
            "SELECT value_num FROM v_price WHERE series_key=? AND obs_date=?"
            " AND value_num IS NOT NULL ORDER BY point_key", (actual, day)).fetchall()
        native = float(raw[0][0]) if len(raw) == 1 else None
        return unit.split("/", 1)[1], factors.get(actual, factors.get(code, 1.0)), unit, native

    units_by_row = {}
    for row in range(4, ws.max_row + 1):
        code = ws.cell(row, index["序列代碼"]).value
        ws.cell(row, index["序列代碼"]).alignment = Alignment(shrink_to_fit=True)
        day = ws.cell(row, index.get("資料日期", index.get("最新日期"))).value
        quantity, factor, raw_unit, native = basis(code, day)
        # A source quoted in US cents keeps its original cents in the USD column.
        usd_ccy = "UScent" if raw_unit.startswith("UScent/") else "USD"
        units_by_row[row] = {"CNY/MT": f"CNY/{quantity}", "USD/MT": f"{usd_ccy}/{quantity}"}
        for header in ("CNY/MT", "USD/MT"):
            if header in index:
                cell = ws.cell(row, index[header])
                if cell.value is not None:
                    cell.value = round(cell.value / factor, 6)
                    native_ccy = raw_unit.split("/", 1)[0]
                    if native is not None and native_ccy in {"USD", "UScent"} and header == "USD/MT":
                        cell.value = round(native, 4)
        prev = ws.cell(row, index["前一日USD/MT"])
        prev_day = ws.cell(row, index["前一日日期"]).value
        if prev.value is not None and prev_day:
            prev_quantity, prev_factor, prev_unit, prev_native = basis(code, prev_day)
            if prev_quantity == quantity and prev_unit.startswith("UScent/") == raw_unit.startswith("UScent/"):
                prev.value = round(prev.value / prev_factor, 6)
                if prev_native is not None and prev_unit.split("/", 1)[0] in {"USD", "UScent"}:
                    prev.value = round(prev_native, 4)
                latest = ws.cell(row, index["USD/MT"]).value
                if prev_factor != factor and prev.value and latest is not None:
                    ws.cell(row, index["漲跌%"]).value = round((latest / prev.value - 1) * 100, 2)
            else:
                # Different historical quote bases cannot be compared as a price move.
                prev.value = None
                ws.cell(row, index["漲跌%"]).value = None

    old_widths = {h: ws.column_dimensions[get_column_letter(i)].width
                  for h, i in index.items()}
    for header in ("USD/MT", "CNY/MT"):
        if header not in index:
            continue
        col = index[header]
        ws.insert_cols(col + 1)
        ws.cell(3, col).value = "人民幣計價" if header == "CNY/MT" else "美金計價"
        ws.cell(3, col + 1, "單位")
        for row in range(3, ws.max_row + 1):
            price, unit_cell = ws.cell(row, col), ws.cell(row, col + 1)
            unit_cell._style = copy(price._style)
            unit_cell.number_format = "General"
            if row > 3:
                price.number_format = "#,##0.0000" if price.value is not None and abs(price.value) < 10 else "#,##0.00"
                if price.value is not None:
                    unit_cell.value = units_by_row[row][header]
    # Column dimensions do not move with insert_cols in openpyxl.
    ws.column_dimensions.clear()
    renamed = {"人民幣計價": "CNY/MT", "美金計價": "USD/MT"}
    for col, cell in enumerate(ws[3], 1):
        original = renamed.get(cell.value, cell.value)
        dim = ws.column_dimensions[get_column_letter(col)]
        dim.width = 14 if cell.value in (*renamed, "單位") else old_widths[original]
        dim.hidden = original in _HIDDEN_COLUMNS
        if original == "前一日USD/MT":
            cell.value = "前一日美金計價"
            for row in range(4, ws.max_row + 1):
                cell = ws.cell(row, col)
                cell.number_format = "#,##0.0000" if cell.value is not None and abs(cell.value) < 10 else "#,##0.00"
    ws.auto_filter.ref = f"A3:{get_column_letter(ws.max_column)}{ws.max_row}"
    ws["A1"] = ws["A1"].value.replace("統一 USD/MT", "依原始報價單位")


def _hide_columns(ws, headers: tuple[str, ...]) -> None:
    """Hide the overview columns named in _HIDDEN_COLUMNS (by header, not by index)."""
    for i, h in enumerate(headers, 1):
        if h in _HIDDEN_COLUMNS:
            ws.column_dimensions[get_column_letter(i)].hidden = True


def _write_legend(ws, lines: list[str], width: int = 100) -> None:
    """Render a 說明 sheet's lines — one function shared by all three books' legends
    (mainline `_legend` keeps its own bespoke text but writes it through this helper too)."""
    for i, line in enumerate(lines, 1):
        ws.cell(i, 1, _t(line)).font = Font(name="Arial", size=12 if i == 1 else 10,
                                        bold=(i == 1), color=_NAVY if i == 1 else "000000")
    ws.column_dimensions["A"].width = width


def _overview(ws, names, snap, usd, source_of, display_of, en_by_head,
              cny: dict[str, dict[str, float]] | None = None, *,
              freq_of: dict[str, str] | None = None, monthly_sheet: bool = False) -> None:
    """One overview sheet. `monthly_sheet=False` lists the products whose series cadence is
    daily / irregular / weekly — exactly what the 更新當日價格 button refreshes; True lists
    the monthly-cadence ones (customs, UN Comtrade, e-Stat, World Bank …) that only move
    with 更新當月價格. Cadence comes from the store's v_health (series_version.frequency)."""
    cny = cny or {}
    freq_of = freq_of or {}
    ws.title = "總覽(當月)" if monthly_sheet else "總覽(當日)"
    ws["A1"] = _t("Feedstock 石油化學 · 雙幣 · 最新價並列前一日以供驗證 · "
                  + ("月度更新的產品（海關、UN Comtrade、e-Stat 等，按『更新當月價格』才刷新）"
                     if monthly_sheet else
                     "每日／不定期更新的產品（『更新當日價格』的範圍）· 每日 USD 時序見各分類分頁"))
    ws["A1"].font = Font(name="Arial", size=14, bold=True, color=_NAVY)
    raw_headers = ("分類", "品項", "產品", "英文名稱", "產地／條件", "序列代碼",
                   "CNY/MT", "當日USDCNY", "USD/MT", "前一日日期", "前一日USD/MT", "漲跌%",
                   "資料日期", "來源")
    headers = [_t(h) for h in raw_headers]
    for col, text in enumerate(headers, 1):
        cell = ws.cell(3, col, text)
        cell.font = Font(name="Arial", bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=_NAVY)
        cell.alignment = Alignment(horizontal="center")
    row = 4
    for cat, keys in TREE:
        for k in keys:
            s = snap.get(k)
            if s is not None:             # China spot: dual-currency (CNY + USD)
                code = "cn.spot." + k
                name = _ov_name(k, names.get(k, k))
                obs_date = s["obs_date"]
                cny_v, usdcny, usdmt = (round(s["cny_mt"], 2), round(s["usdcny"], 4),
                                        round(s["cny_mt"] / s["usdcny"], 2))
            elif (k in PROXY or k in PROXY_JPY or k in TWD_PROXY) and usd.get(k):   # int'l proxy: USD only
                code = PROXY[k][0] if k in PROXY else PROXY_JPY.get(k) or TWD_PROXY[k][0]
                name = _ov_name(k, names.get(k, k))
                obs_date = max(usd[k])
                cny_v, usdcny, usdmt = (None, None, usd[k][obs_date])
            elif k in CNY_PROXY and usd.get(k):          # exchange settlement: CNY + USD
                code = CNY_PROXY[k]
                name = _ov_name(k, names.get(k, k))
                obs_date = max(usd[k])
                cny_v, usdmt = cny[k][obs_date], usd[k][obs_date]
                usdcny = round(cny_v / usdmt, 4) if usdmt else None
            else:
                continue                  # a configured product with no stored value yet
            if (freq_of.get(code, "B") == "M") != monthly_sheet:
                continue                  # the other overview sheet lists this one
            fam = _t(FAMILY.get(k, ""))
            prev_date, prev_usd, change = _prev_point(usd.get(k, {}), obs_date)
            values = [_t(cat), fam, name, _pick_en(display_of.get(code, ""), en_by_head, k),
                      _basis(k, names.get(k, k)), code,
                      cny_v, usdcny, usdmt, prev_date, prev_usd, change, obs_date,
                      source_of.get(code, "")]
            for col, (head, value) in enumerate(zip(raw_headers, values, strict=True), 1):
                cell = ws.cell(row, col, value)
                cell.font = Font(name="Arial", size=10)
                cell.border = _BORDER
                if fam.startswith("★"):
                    cell.fill = PatternFill("solid", fgColor=_STAR)
                if fmt := _OVERVIEW_FORMAT.get(head):
                    cell.number_format = fmt
            row += 1
    for i, width in enumerate([18, 18, 22, 26, 14, 26, 11, 11, 11, 12, 13, 10, 12, 12], 1):
        ws.column_dimensions[get_column_letter(i)].width = width
    _hide_columns(ws, raw_headers)
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:N{row - 1}"


def _series_key_of(k: str) -> str:
    """The store's series_key behind a mainline catalog column (a merged column: its spine)."""
    if k in PROXY:
        return PROXY[k][0]
    if k in CNY_PROXY:
        return CNY_PROXY[k]
    if k in PROXY_JPY:
        return PROXY_JPY[k]
    if k in TWD_PROXY:
        return TWD_PROXY[k][0]
    return "cn.spot." + k


_FILL_CAP = {"W": 7, "M": 31, "Q": 92, "I": 31}   # as-of carry per cadence; daily (B/D): none
_MONTH_POINT_CAP = 31                        # a 生意社 月板 point is monthly data: one month
_MONTH_BRIDGE_CAP = 61                       # …and bridges a missing next month, flagged (user 2026-09-05)
# Price types that are a standing quote rather than a day's assessment — a producer's list /
# auction price, a 鋼聯 text bulletin — stay valid until the next one: carried one month
# (user 2026-09-05: fill the blanks; the 金陵 daily 卓創 posts confirm a list price holds).
_STANDING_QUOTE_TYPES = frozenset({"producer_bulletin", "assessment_text"})


def _carry_cap(frequency: str, price_type: str) -> int:
    """Days a column may carry its last value on the daily grid."""
    cap = _FILL_CAP.get(frequency, 0)
    if price_type in _STANDING_QUOTE_TYPES:
        cap = max(cap, _MONTH_POINT_CAP)
    return cap


def _cell_value(dates_asc: list[str], vals_asc: list[float], day: str, cap: int,
                month_points: frozenset[str] | set[str] = frozenset(),
                monthly_grid: bool = False, carry_days: int = 0, *,
                valid_through: dict[str, str] | None = None) -> tuple[float | None, bool]:
    """(value, carried) for a category-sheet cell on `day` — user 2026-09-04: no market, no
    number; user 2026-09-05: bridge the gaps, but show which cells are a carried value.

    Saturdays and Sundays are blank, full stop — even when a portal posted a number (金投
    repeats Friday's reference on Saturday; no Chinese spot market trades). On a weekday an
    observation dated that very day shows; otherwise a weekly / monthly cadence carries its
    last value forward for at most its own period (`cap` days) and a daily or irregular
    cadence carries nothing — a holiday, a source outage or an ingest gap is a blank, not
    yesterday's price. Two carries reach beyond a source's own period and come back flagged
    `carried=True` (grey italic on the sheet): a 生意社 月板 point carries its month unflagged
    and, when the next month's board never came (2026-05), bridges up to 61 days flagged;
    a series with `carry_days` (MPOB official FOB, quoted only on transaction days) repeats
    its last done for up to that many days, every repeated day flagged. On the monthly
    deep-history grid every row is a month-end and shows that month's last quote."""
    when = date.fromisoformat(day)
    if not monthly_grid and when.weekday() >= 5:
        return None, False
    i = bisect.bisect_right(dates_asc, day) - 1          # as-of: last quote on/before day
    if i < 0:
        return None, False
    last = dates_asc[i]
    if valid_through and last in valid_through and day > valid_through[last]:
        return None, False
    if last == day:
        return vals_asc[i], False
    age = when.toordinal() - date.fromisoformat(last).toordinal()
    if monthly_grid:
        return (vals_asc[i] if age <= _MONTH_POINT_CAP else None), False
    if last in month_points:
        if age <= max(cap, _MONTH_POINT_CAP):
            return vals_asc[i], False
        return (vals_asc[i], True) if age <= _MONTH_BRIDGE_CAP else (None, False)
    if age <= cap:
        return vals_asc[i], False
    if age <= carry_days:
        return vals_asc[i], True
    return None, False


def _category_sheet(ws, cat, keys, names, series, grid,
                    family: dict[str, str] = FAMILY, short: dict[str, str] = SHORT, *,
                    cap_of: dict[str, int] | None = None,
                    month_points: set[tuple[str, str]] | None = None,
                    monthly_grid: bool = False,
                    carry_of: dict[str, int] | None = None,
                    unit_override: str | None = None,
                    valid_through_of: dict[str, dict[str, str]] | None = None) -> None:
    cap_of = cap_of or {}
    month_points = month_points or set()
    carry_of = carry_of or {}
    valid_through_of = valid_through_of or {}
    present = [k for k in keys if k in series]
    # crude trades per barrel; coalchem overrides to CNY/MT (that book's own currency,
    # unlike the mainline/grease books' USD/MT sheets — see build_coalchem_catalog).
    unit = unit_override or ("USD/bbl" if "原油" in cat else
                             "USD/MMBtu" if "天然氣" in cat else "USD/MT")
    ws.cell(1, 1, _t(f"{cat} — 每日 {unit}（近→遠；未開市／無報價日留空，週評／月度序列於其週期內延續）")).font = Font(
        name="Arial", size=12, bold=True, color=_NAVY)
    head = ws.cell(3, 1, _t("日期"))
    head.font = Font(name="Arial", bold=True, color="FFFFFF")
    head.fill = PatternFill("solid", fgColor=_NAVY)
    head.alignment = Alignment(horizontal="center")
    # Row 4 is the fixed 產地／條件 band under each product name (frozen with row 3), so the
    # basis of every column is always on screen; the date grid starts one row lower, at row 5.
    basis_font = Font(name="Arial", size=9, italic=True, color=_NAVY)
    basis_fill = PatternFill("solid", fgColor="E7E6E6")
    a4 = ws.cell(4, 1, _t("產地／條件"))
    a4.font, a4.fill = basis_font, basis_fill
    a4.alignment = Alignment(horizontal="center")
    for col, k in enumerate(present, 2):
        starred = family.get(k, "").startswith("★")
        # names.get: a coal spine may have fills with data before the spine itself is registered
        # in `series` (the toml author adds fills first); the label then comes from `short`.
        cell = ws.cell(3, col, _grade(k, names.get(k, k), short))
        cell.font = Font(name="Arial", bold=True, color=(_NAVY if starred else "FFFFFF"))
        cell.fill = PatternFill("solid", fgColor=(_STAR if starred else _NAVY))
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
        length = sum(2 if east_asian_width(ch) in {"W", "F"} else 1 for ch in cell.value)
        ws.row_dimensions[3].height = max(ws.row_dimensions[3].height or 30, 8 + math.ceil(length / 10) * 15)
        basis = ws.cell(4, col, _basis(k, names.get(k, k), short))
        basis.font, basis.fill = basis_font, basis_fill
        basis.alignment = Alignment(horizontal="center", wrap_text=True)
    body = Font(name="Arial", size=9)
    carried_font = Font(name="Arial", size=9, italic=True, color="808080")   # a carried value
    month_days = {k: frozenset(d for (p, d) in month_points if p == k) for k in present}
    for r, day in enumerate(grid, 5):
        d = ws.cell(r, 1, day)
        d.font = body
        d.alignment = Alignment(horizontal="center")
        for col, k in enumerate(present, 2):
            dates_asc, vals_asc = series[k]
            value, carried = _cell_value(dates_asc, vals_asc, day, cap_of.get(k, 0), month_days[k],
                                         monthly_grid, carry_of.get(k, 0),
                                         valid_through=valid_through_of.get(k))
            if value is not None:
                cell = ws.cell(r, col, value)
                cell.number_format = "#,##0.00"
                cell.font = carried_font if carried else body
    ws.freeze_panes = "B5"
    ws.column_dimensions["A"].width = 12
    for col in range(2, len(present) + 2):
        ws.column_dimensions[get_column_letter(col)].width = 11


def _legend(ws, window_days: int, monthly: bool = False) -> None:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，近 {window_days} 日）"
    lines = [
        "Feedstock 石油化學 — 說明", "",
        "• 總覽頁：中國現貨最新快照（可篩選）；★=同一產品多牌號（液蠟、PP）。『產地／條件』欄"
        "（英文名稱右側）標出每列的計價基準（中國EXW 含稅域內／出口FOB／進口CIF／期貨）。",
        f"• 十二個分類分頁：最左欄=日期（{axis}），其餘每欄=該分類一個產品。",
        "• 各分頁第 3 列＝產品／牌號，第 4 列（與標題一同凍結）＝該欄的產地／條件；同一產品多來源"
        "（航煤中國掛牌 vs 韓FOB vs 新加坡FOB）名稱同、基準列不同，比價前先看基準別，勿把 EXW 與 FOB/CIF 直接比。",
        "• 分類一「原油」：Brent／WTI／Dubai 國際基準，用原始 USD/bbl（原油以桶計價）——",
        "  總覽原油列的 USD 欄亦為 bbl（同族標「原油·bbl」）。",
        "• 分類十二「天然氣」（2026-09-06 新增）：Henry Hub 期貨（NYMEX）、World Bank 美國／歐洲天然氣、"
        "日本LNG（月均）— 用原始 USD/MMBtu（天然氣以熱值計價），與原油同為非 USD/MT 分頁；"
        "總覽天然氣列的 USD 欄亦為 MMBtu（同族標「天然氣·MMBtu」）。",
        "• 格子＝該日的報價 USD/MT；沒開市就留空（2026-09-04 起）：",
        "  ── 週六／週日一律留空（金投等入口網站週六重貼週五參考價，不算開市）。",
        "  ── 日頻序列（交易所結算、商務部、生意社日板、金投、卓創日報）只在當天有觀測值時才填；",
        "     假日、來源停更、灌檔缺口都顯示空白，不再以前一價延續。",
        "  ── 不定期序列與「掛牌／起拍／文字快訊」類（鋼聯廠家快訊、全馏分文字評估、乙烯報價快照）視為",
        "     持續有效的掛牌，以最近一筆延續至多 31 天（2026-09-05 起）。",
        "  ── 周評（卓創周評）在 7 天內、月度序列（海關、e-Stat、生意社月板、當月類）在 31 天內以最近一筆延續，",
        "     超過週期即留空；生意社月板點（每月 1 日）視為月度資料，在該月內延續。",
        "  ── 灰色斜體＝「沿用值」（2026-09-05 起）：月板點在下一個月板缺席時（生意社 2026-04 後停牌，日板 05-27 才起）",
        "     可再延續到第 61 天，例 2026-05-06→05-26 顯示的是 4 月月板值；設定 carry_days 的序列（MPOB 官方 FOB，",
        "     只在有成交日刊登）以最後成交價延續至多 7 天。算區間均價時可依字體排除沿用格。",
        "  ── 因此區間均價請以有值的格子計算（空格＝無交易，不是零）。",
        "• USD/MT = CNY/MT ÷ 當日 USDCNY（as-of 匯率）。深史空格=該產品當時尚未建序列。",
        "• 產地／條件寫法＝產地＋交易條件：中國EXW＝全國口徑的國內市場／出廠價（生意社、金投、鋼聯）；華東EXW／江蘇EXW／江浙EXW",
        "  ＝卓創地區市場價；撫順掛牌／錦西掛牌／中國掛牌／台灣掛牌＝廠商或官方掛牌；韓國FOB／韓國CIF／日本CIF／日本FOB＝海關單價；",
        "  新加坡FOB／日本C&F／美灣FOB／中東FOB＝國際現貨；ICE期貨／NYMEX期貨／SGX期貨／大商所期貨／鄭商所近月／上期所近月／",
        "  上海INE近月＝期貨欄。不寫發布機構（見「來源」欄）；牌號寫在產品名。",
        "• 換算模式（以航煤為例：六個視角原始單位各異，全部換成 USD/MT 才能並列）：",
        "  ── 中國掛牌 CNY/MT ÷ 當日 USDCNY；韓FOB 海關單價原本就是 USD/MT，不換算。",
        "  ── 新加坡FOB／日本C&F（商務部報價）USD/bbl × 7.88——BP 統計年鑑煤油／航煤近似係數：",
        "     每噸 7.88 桶（密度約 0.80）。",
        "  ── 美灣（EIA 現貨）USD/gal × 330.96（7.88 桶 × 42 加侖）；台灣中油牌價 USD/L × 1,252.87",
        "     （330.96 × 3.78541 公升/加侖，即 0.798 kg/L）。三個體積係數同出一源。",
        "  ── 其他桶價同法：汽油 × 8.35、柴油 × 7.46（BP）、石腦油 × 8.90（業界慣例，密度約 0.71）；",
        "     SGX 橡膠 UScent/kg × 10。係數是近似密度，實際批次密度可差 1-2%，比趨勢無妨，算絕對價差請留意。",
        "• 來源：生意社(100ppi)/上海鋼聯。匯率：Yahoo USDCNY(CNY=X)。",
        "• 「·韓FOB」「·韓CIF」「·美灣」「·日FOB」為國際代理欄（USD 原生）：",
        "  韓國關稅廳 HSK 10 位碼月度海關單價（2000-01 起）、EIA 美灣、UN Comtrade 日本。",
        "  與中國域內欄並列成★族——口徑不同（FOB/CIF vs 出廠含稅），比趨勢不比絕對價差。",
        "  MTBE·韓關為出口/進口自動取大邊（韓國 2025-10 由出口國轉進口國）。",
        "• 航煤·官方連續＝一條連續的中國官方航煤出廠價：中石化掛牌通知(2023-09→今)為主幹，",
        "  中石油通知優先補足主幹缺月，發改委官方定價史(2005-2017)回補更早年份；僅 2017-12→2023-08",
        "  核定缺檔且沒有官方實價的月份，以公開發改委機制推導",
        "  （上月(韓FOB+美灣)均值×當月匯率×(1+增值稅期別)，零擬合參數，盲測 2020-05 誤差 -1.2%）。",
        "  官方實價優先於推估；總覽日期、價格、前價與漲跌皆取同一合併序列，來源標示最新值的實際供應者。",
        "• 氯化石蠟52#＝一條連續 2019→今 全國參考：金投价格网全國參考價(2024-03→今，2025-07 起日度)"
        "為脊柱，生意社基準(2019-2024，免費月板已停牌)回補更早年份；右鄰「·生意社報價中位」欄＝",
        "  生意社頻道多家商 52# 要價的中位數(2026-08-24 起，混品級)，基準不同，另立一欄不併。",
        "• 生意社脊柱＋金投／卓創日價回補（DOP、DBP、丙酮、甲苯…二十餘品）：生意社月板點（每月 1 日、"
        "當月月末值）在月初已有日價回補的月份讓位——當日有日價用日價，沒有則依原週期／效期規則留空或延續；",
        "  更早沒有日價的年份仍保留月板與其月度標記；日板點（2026-05-27 起）不受影響。",
        "• 尼龍6＝生意社基準為脊柱（日板 2026-05-27 起、之前為月板），卓創價格評估日度報告「华东常规纺中粘有光市场价」",
        "  區間中點（2025 年措辭「中国常规纺…」）自 2025-09-04 起逐日回補；重疊 71 日中位差 -1.6%，脊柱有值時以脊柱為準。",
        "• 尼龍66·華東卓創＝卓創價格評估日度報告三段口徑接成一欄：2026-04 前「华东EPR27主流成交价格」單值、",
        "  2026-03～04「华东工塑级主流成交价格」區間中點、之後「华东工塑级工厂出厂价格」區間中點；與左鄰生意社基準",
        "  差約 -7%，故不併、獨立成欄。",
        "• 純MDI·華東卓創＝卓創 pu 站「市场快讯」欄每日一篇「华东(地区)纯MDI市场…（日期）」貼，取摘要開頭的華東現貨",
        "  參考價：區間「现货参考A-B元/吨」（含「现货主流参考价为」「现货参考在」的舊措辭）取中點，單值「N元/吨附近」取 N；",
        "  價格條件含稅、現款現匯、自提、桶裝；當日日期、2025-09-04 起逐日，休市日留空。未採用「本网观察」日度報告，因其",
        "  華東價格句在 200 字摘要之外，約半數抓不到。生意社無純MDI 板：此欄無脊柱、無重疊檢查、自成一欄，與左鄰聚合MDI",
        "  （金投全國參考價，PM200）是不同產品，不可互填。",
        "• 四氫呋喃桶裝·華東卓創＝卓創 pu 站 THF 日評（2025-09→2026-04 題為「THF市场动态」、之後「THF市场价格评估日度报告」）",
        "  每篇都有的「THF桶装华东市场主力成交价格为A-B元/吨」取中點（含稅、承兌、送到），當日、2025-09-04 起逐日。散水句",
        "  只有新貼才有且約三成抓得到、對生意社差 -16%，不用；桶裝對生意社脊柱差 -6.4%，過不了 gate，故獨立成欄不併。",
        "• MMA·華東一級（卓創早間提示）：2026-01 整月摘要被方法論調整公告佔滿、抓不到價格，為真實缺口；且自 2026-01-01 起",
        "  口徑由「送到」改「自提」、交貨地改張家港／泰興／上海／江陰／連雲港，前後兩段不完全同基準。",
        "• 丙烯酰胺晶體·江浙卓創＝卓創 ochem 站「丙烯酰胺、聚丙烯酰胺市场早间提示」的「江浙主流工厂晶体报盘N元/吨」，",
        "  早間提示報上一交易日故日期回推一個工作日，2025-09-03 起逐日；晶體對生意社丙烯酰胺基準高約 33%（不同型態），",
        "  獨立成欄不併。聚丙烯酰胺同頁只有各廠快訊與精酸動態，無單一每日參考價，未接。",
        "• 液蠟輕/重蠟：中國各廠快訊(金陵/撫順/伊泰等)僅近期(廠家掛牌無免費深史，故該欄空多)；",
        "  深史骨幹用海關月度：重蠟·韓FOB(韓 HSK 유동파라핀)、輕蠟·韓FOB(韓 HSK n-paraffin",
        "  C10-13)提供 2002→今；日本 e-Stat 品別国別表 9 位碼再精準拆輕(≥95%直鏈)/重(liquid",
        "  paraffin)，重蠟·日純CIF 2010→今每月、輕蠟·日純CIF 為高純特殊品(量薄，僅有貨月見值)。",
        "• 「·期貨」欄＝大商所/鄭商所/上期所/INE 期貨結算價（CNY，按當日 USDCNY 換算），與生意社現貨成★同族：",
        "  交易所直抓的品種（INE 原油/低硫燃料油、上期所燃料油/橡膠、鄭商所 PTA/甲醇）每天取「近月」合約＝",
        "  交割月晚於觀察月的最近一個合約（已進入交割月、倉位變薄的合約跳過）；新浪 K 線的品種為主力連續。",
        "  獨立於生意社的官方日頻，歷史深（聚乙烯 2007、PTA 2006 起）。「·新加坡FOB/·日本C&F/·ICE/·SGX」＝",
        "  中國商務部國際商品報價（免費政府源，日度）：石腦油/汽油/柴油/航煤/阿曼原油/天然橡膠，桶價以密度係數換算 USD/MT。",
        "• 台灣中油 牌價史（92/95/98無鉛汽油、超級柴油、海運輕柴油、船用燃油MF-380、低硫船用燃油MF-180、",
        "  低硫燃料油0.5%、丙烷、丁烷、丙丁烷）：vipmbr.cpc.com.tw 歷史牌價表，均為含稅牌價 TWD（零售／",
        "  國內批售基準，非國際貿易 FOB/CIF），與航煤·台灣中油（國際線 USD/公升免稅）計價基礎不同，不可",
        "  直接互比。事件式調價，obs_date=調價日期；一般牌價最多延續 31 天。三項工業用 LPG 另依逐月",
        "  不調價公告確認：既有牌價加上完整公告鏈，僅在明示生效日至月底顯示；缺公告月份不外推，",
        "  真實調價優先。公告調整額 0 不作商品價格；確認日依當日歷史匯率換算，來源欄標示公告確認。",
        "  USD/MT 由當日 USD/TWD（Yahoo TWD=X）換算 TWD/MT 再除以密度係數：汽油 0.74 kg/L(1351.35 L/MT)、",
        "  柴油 0.84 kg/L(1190.48 L/MT)、TWD/KL 商品(甲種漁船油/海運輕重柴油/低硫燃料油0.5%/低硫船用",
        "  燃油MF-180) 0.94 kg/L(1.0638 KL/MT)、船用燃油MF-380 0.99 kg/L(1.0101 KL/MT)、LPG(丙烷/丁烷/",
        "  丙丁烷) TWD/kg×1000=TWD/MT。「低硫鍋爐油(1%)(KL)」欄中油牌價表雖仍保留欄名，但整份歷史從未",
        "  出現非空報價，故未建此序列。",
        "• 基礎油二類150N·中國EXW：百川盈孚(baiinfo.com)產品頁當日評語，免登入僅此一句帶價，往前逐日",
        "  累積（無歷史存檔，本欄從建置日起算，非深史）。",
        "",
        "2026-09-06 更新（S1 主線補充）：",
        "• 新增產品：二基礎能源／油品（石油焦、石油瀝青＋上期所瀝青期貨、硫磺、國統局旬均 LNG／LPG／",
        "  汽油95#／柴油0#，及卓創 sci99 白油／石蠟FOB與煉廠／微晶蠟／LNG江蘇／石油醚廠報／烷基化油／",
        "  船用油180／丁烷異丁烷／基礎油150SN再生／正己烷金陵／硫磺固液／乙烷／丙烷）；三烯烴（異丁烯、",
        "  間戊二烯）；四芳烴（國統局純苯旬均、三甲苯、鄰二甲苯OX）；五醇醚（二乙醇胺、三乙醇胺、辛醇",
        "  2-EH、正丙醇、叔丁醇、新戊二醇、二丙二醇、國統局乙醇旬均、乙二醇丁醚系列、NPG加氫）；",
        "  六溶劑酮酯（醋酸、國統局醋酸旬均、冰醋酸FOB中國、醋酐、溶劑油D40/D80、正己烷、正庚烷、",
        "  石油醚、DMF、DMAC、三乙胺、環己胺＋卓創伴生、異佛爾酮、DAA、NMP）；七酸酸酐中間體（甲酸＋",
        "  卓創99%伴生、丙酸、異丁酸、丁二酸酐、富馬酸、異丁醛、C5石油樹脂、酚醛樹脂）；八增塑劑石蠟",
        "  （國統局石蠟旬均、DINP）；九聚合物樹脂（國統局LLDPE／PP旬均、EPS＋卓創伴生、有機矽DMC、",
        "  PVA、POM、PBT、POE、PETG、PBAT、PVC糊、PP粉）；十聚氨酯（軟／硬泡聚醚、POP聚醚、PTMEG、",
        "  TPU）；十一橡膠（INE 20號膠期貨、國統局順丁膠／天然橡膠旬均、丁基橡膠、異戊二烯橡膠SKI-3、",
        "  SBS、氯丁橡膠CR244、天然乳膠、World Bank TSR20／RSS3天然橡膠月均）；新增分類十二天然氣",
        "  （Henry Hub 期貨、World Bank 美國／歐洲天然氣、日本LNG 月均）。",
        "• 卓創 sci99 欄一律「閘門待評」：與同名脊柱重疊天數 <20（多為新序列，快照期間 0 筆重疊），",
        "  依規則不併，各自成獨立欄；地區價（山東／華東／江蘇／華北／陝西 EXW）與全國口徑本質不同，",
        "  即使日後重疊天數足夠也多半過不了 ±1.5% 中位差閘門（規則預期如此）。",
        "• 金投回補閘門結果（重疊天數 n、中位差%）：硫磺 vs 金投全國參考價 n=70、中位差 0.00% → 併入",
        "  HISTORY_FILL（sulfur ← sulfur_cngold）。2026-09-07 重評：醋酸 n=70、醋酐 n=70、DMF n=66、",
        "  乙二醇 n=171，四者中位差皆 0.00%（金投精確鏡射生意社脊柱）→ 過閘併入，不再是獨立欄。",
        "• 「·大連EXW」「·陝西EXW」「·山東EXW」「·江蘇EXW」「·華東EXW」「·華北EXW」「·河北EXW」「·福建EXW」",
        "  「·西北EXW」「·河南EXW」＝卓創地區市場價；「·大連FOB」「·中國FOB」＝卓創外盤報告；用法與既有",
        "  「華東EXW」（卓創伴生欄）一致，見上方「產地／條件寫法」段。",
        "• 無免費來源（暫緩，需付費 PRA）：EPDM、PTFE、TOTM、乙苯、硝基苯、環己醇、對甲酚、苯甲酸、",
        "  水楊酸、壬基酚、乙醛、IPDI、電子級溶劑。",
        "• GBL（卓創 pu 週度報告「華東評估價中點(下週預測)」）未收錄：該序列是下週價格預測區間，",
        "  非當週已成交的現貨評估，性質上不是即期報價，故不列入 TREE。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export` 產生（--window 可調天數，--monthly 出每月一列的深史版），",
        "  資料庫更新後可一鍵重生。",
    ]
    _write_legend(ws, lines, width=96)
