"""化肥農化 (fertilizer / agrochemical) book: SCOPE + VIEW for export.build_book_catalog.

S4 new book (2026-09-06) — same shape as books.chloralkali/coalchem, plus one addition:
`usd_native` lists the World Bank Pink Sheet keys whose value is already USD/MT (no as-of
FX division needed) — export.build_book_catalog reads it via `getattr(view, "usd_native",
())` so grease/coalchem/chloralkali (no such attribute) are unaffected. For those keys CNY
is *derived* from USD (CNY = USD x as-of USDCNY), the mirror image of every other "full"
key_mode series (CNY native, USD derived)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("fertilizer")

TREE: list[tuple[str, list[str]]] = [
    ("一、氮肥",
     ["fert.cn.spot.ammonia", "fert.cn.spot.ammonia_sci",
      "fert.cn.spot.urea", "fert.cn.idx.nbs_urea",
      "fert.cn.spot.urea_baiinfo",
      "fert.cn.fut.czce.urea", "fert.intl.wb.urea",
      "fert.cn.spot.ammonium_nitrate", "fert.cn.spot.melamine", "fert.cn.spot.melamine_sci",
      "fert.cn.spot.ammonium_chloride_sci", "fert.cn.spot.ammonium_bicarbonate_shandong_sci",
      "fert.cn.spot.nitric_acid",
      "fert.cn.spot.nitric_acid_shandong_sci"]),
    ("二、磷硫",
     ["cn.spot.sulfur", "cn.spot.sulfur_cngold",                       # 硫磺（主線擁有，共用欄）
      "coal.cn.spot.ammonium_sulfate_cngold", "coal.cn.spot.ammonium_sulfate_sci",  # 硫酸銨（煤化工，共用欄）
      "fert.cn.spot.sulfuric_acid",
      "fert.cn.idx.nbs_sulfuric_acid", "fert.cn.spot.sulfuric_acid_shandong_sci",
      "fert.intl.wb.phosphate_rock", "fert.cn.spot.phosphate_rock_sci",
      "fert.cn.spot.yellow_phosphorus",
      "fert.cn.spot.yellow_phosphorus_sci",
      "fert.cn.spot.phosphoric_acid",
      "fert.cn.spot.map", "fert.cn.idx.nbs_map",
      "fert.cn.spot.map_baiinfo", "fert.cn.spot.map_sci",
      "fert.cn.spot.dap_cngold", "fert.intl.wb.dap",
      "fert.intl.wb.tsp", "fert.cn.spot.phosphorus_pentachloride",
      "fert.cn.spot.dcp_sci", "fert.cn.spot.pcl3_sci"]),
    ("三、鉀肥／複合肥",
     ["fert.cn.spot.potassium_chloride",
      "fert.cn.idx.nbs_potassium_chloride", "fert.intl.wb.potassium_chloride",
      "fert.cn.spot.potassium_chloride_sci",
      "fert.cn.spot.potassium_sulfate",
      "fert.cn.spot.potassium_sulfate_sci",
      "fert.cn.spot.potassium_nitrate", "fert.cn.spot.potassium_carbonate",
      "chlor.cn.spot.potassium_hydroxide",                              # 氫氧化鉀（氯鹼書擁有，共用欄）
      "fert.cn.idx.nbs_compound_fertilizer", "fert.cn.spot.compound_fertilizer_sci"]),
    ("四、農藥",
     ["fert.cn.idx.nbs_glyphosate"]),
]

# 重疊閘門重評（2026-09-07）：n>=20 且 |中位差|<=1.5% 併入脊柱；磷酸二銨無自身內貿脊柱，以
# dap_cngold（金投全國參考價）為脊柱回補 dap_sci。ammonia_sci／urea_sci／phosphate_rock_sci／
# yellow_phosphorus_sci／map_sci／potassium_chloride_sci／potassium_sulfate_sci／melamine_sci／
# compound_fertilizer_sci 皆未過閘（|中位差|>1.5% 或 n<20 或不同基準），維持獨立成欄，見 legend_lines。
HISTORY_FILL: dict[str, list[str]] = {
    "fert.cn.spot.ammonia": ["fert.cn.spot.ammonia_cngold"],
    "fert.cn.spot.urea": ["fert.cn.spot.urea_cngold", "fert.cn.spot.urea_sci"],  # sci 重評 n=209 +1.01% 過閘（2026-09-08 sf 深化後）
    "fert.cn.spot.nitric_acid": ["fert.cn.spot.nitric_acid_cngold"],
    "fert.cn.spot.sulfuric_acid": ["fert.cn.spot.sulfuric_acid_cngold"],
    "fert.cn.spot.yellow_phosphorus": ["fert.cn.spot.yellow_phosphorus_cngold"],
    "fert.cn.spot.phosphoric_acid": ["fert.cn.spot.phosphoric_acid_cngold",
                                     "fert.cn.spot.phosphoric_acid_sci"],
    "fert.cn.spot.map": ["fert.cn.spot.map_cngold"],
    "fert.cn.spot.dap_cngold": ["fert.cn.spot.dap_sci"],
    "fert.cn.spot.potassium_chloride": ["fert.cn.spot.potassium_chloride_cngold"],
    "fert.cn.spot.potassium_sulfate": ["fert.cn.spot.potassium_sulfate_cngold"],
}

# World Bank Pink Sheet series: value_num is already USD/MT (monthly), not CNY — see the
# module docstring and export.build_book_catalog's usd_native branch.
USD_NATIVE: frozenset[str] = frozenset({
    "fert.intl.wb.urea", "fert.intl.wb.phosphate_rock", "fert.intl.wb.dap",
    "fert.intl.wb.tsp", "fert.intl.wb.potassium_chloride",
})

FAMILY: dict[str, str] = {
    "fert.cn.spot.urea": "★尿素",
    "fert.cn.idx.nbs_urea": "★尿素", "fert.cn.spot.urea_baiinfo": "★尿素",
    "fert.cn.fut.czce.urea": "★尿素", "fert.intl.wb.urea": "★尿素", "fert.cn.spot.urea_sci": "★尿素",
    "fert.cn.spot.ammonia": "液氨",
    "fert.cn.spot.ammonia_sci": "液氨",
    "fert.cn.spot.nitric_acid": "硝酸",
    "fert.cn.spot.nitric_acid_shandong_sci": "硝酸",
    "fert.cn.spot.sulfuric_acid": "硫酸",
    "fert.cn.idx.nbs_sulfuric_acid": "硫酸", "fert.cn.spot.sulfuric_acid_shandong_sci": "硫酸",
    "coal.cn.spot.ammonium_sulfate_cngold": "硫酸銨", "coal.cn.spot.ammonium_sulfate_sci": "硫酸銨",
    "fert.cn.spot.yellow_phosphorus": "黃磷",
    "fert.cn.spot.yellow_phosphorus_sci": "黃磷",
    "fert.cn.spot.phosphoric_acid": "磷酸",
    "fert.cn.spot.map": "磷酸一銨MAP",
    "fert.cn.idx.nbs_map": "磷酸一銨MAP", "fert.cn.spot.map_baiinfo": "磷酸一銨MAP",
    "fert.cn.spot.map_sci": "磷酸一銨MAP",
    "fert.cn.spot.dap_cngold": "磷酸二銨DAP", "fert.intl.wb.dap": "磷酸二銨DAP",
    "fert.intl.wb.phosphate_rock": "磷礦石", "fert.cn.spot.phosphate_rock_sci": "磷礦石",
    "fert.cn.spot.potassium_chloride": "氯化鉀",
    "fert.cn.idx.nbs_potassium_chloride": "氯化鉀", "fert.intl.wb.potassium_chloride": "氯化鉀",
    "fert.cn.spot.potassium_chloride_sci": "氯化鉀",
    "fert.cn.spot.potassium_sulfate": "硫酸鉀",
    "fert.cn.spot.potassium_sulfate_sci": "硫酸鉀",
    "fert.cn.idx.nbs_compound_fertilizer": "複合肥", "fert.cn.spot.compound_fertilizer_sci": "複合肥",
}

SHORT: dict[str, str] = {
    "fert.cn.spot.ammonia": "液氨",
    "fert.cn.spot.urea": "尿素中小顆粒",
    "fert.cn.idx.nbs_urea": "尿素中小顆粒（旬均）·中國EXW",
    "fert.cn.spot.urea_baiinfo": "尿素（現貨均價）·中國EXW",
    "fert.cn.fut.czce.urea": "尿素·鄭商所近月",
    "fert.intl.wb.urea": "尿素·黑海FOB",
    "fert.cn.spot.ammonium_nitrate": "硝酸銨",
    "fert.cn.spot.melamine": "三聚氰胺",
    "fert.cn.spot.nitric_acid": "硝酸98%濃硝酸",
    "fert.cn.spot.sulfuric_acid": "硫酸98%濃硫酸",
    "fert.cn.idx.nbs_sulfuric_acid": "硫酸98%（旬均）·中國EXW",
    "fert.intl.wb.phosphate_rock": "磷礦石·摩洛哥FOB",
    "fert.cn.spot.yellow_phosphorus": "黃磷優等品",
    "fert.cn.spot.phosphoric_acid": "磷酸工業級85%",
    "fert.cn.spot.map": "磷酸一銨55%粉狀",
    "fert.cn.idx.nbs_map": "磷酸一銨55%（旬均）·中國EXW",
    "fert.cn.spot.map_baiinfo": "磷酸一銨55%粉銨（現貨均價）·中國EXW",
    "fert.cn.spot.dap_cngold": "磷酸二銨總養分≥64%（全國參考價）·中國EXW",
    "fert.intl.wb.dap": "磷酸二銨·美灣FOB",
    "fert.intl.wb.tsp": "磷酸三鈣TSP·突尼西亞FOB",
    "fert.cn.spot.phosphorus_pentachloride": "五氯化磷",
    "fert.cn.spot.potassium_chloride": "氯化鉀62%（進口牌號）·中國CFR",
    "fert.cn.idx.nbs_potassium_chloride": "氯化鉀港口62%白色（旬均）·中國EXW",
    "fert.intl.wb.potassium_chloride": "氯化鉀·溫哥華FOB",
    "fert.cn.spot.potassium_sulfate": "硫酸鉀",
    "fert.cn.spot.potassium_nitrate": "硝酸鉀",
    "fert.cn.spot.potassium_carbonate": "碳酸鉀",
    "chlor.cn.spot.potassium_hydroxide": "氫氧化鉀",
    "fert.cn.idx.nbs_compound_fertilizer": "複合肥硫酸鉀型氮磷鉀45%（旬均）·中國EXW",
    "fert.cn.idx.nbs_glyphosate": "草甘膦95%原藥（旬均）·中國EXW",
    # 共用欄（他書擁有，見 catalogs._FERTILIZER_SHARED）
    "cn.spot.sulfur": "硫磺",
    "cn.spot.sulfur_cngold": "硫磺工業級（全國參考價）·中國EXW",
    "coal.cn.spot.ammonium_sulfate_cngold": "硫酸銨N20.5%（全國參考價）·中國EXW",
    "coal.cn.spot.ammonium_sulfate_sci": "硫酸銨己內醯胺級·山東EXW",
    # 卓創 sci99 companion（S4b）
    "fert.cn.spot.urea_sci": "尿素中小顆粒（全國市場均價）·中國EXW",
    "fert.cn.spot.ammonia_sci": "液氨（中國市場均價）·中國EXW",
    "fert.cn.spot.sulfuric_acid_shandong_sci": "硫酸冶煉酸98%（市場成交價）·山東EXW",
    "fert.cn.spot.phosphate_rock_sci": "磷礦石30%品位（全國市場均價）·中國EXW",
    "fert.cn.spot.yellow_phosphorus_sci": "黃磷優等品（國內市場均價）·中國EXW",
    "fert.cn.spot.map_sci": "磷酸一銨55%粉（全國市場均價）·中國EXW",
    "fert.cn.spot.dcp_sci": "磷酸氫鈣飼料級17%粉（國內市場均價）·中國EXW",
    "fert.cn.spot.potassium_chloride_sci": "氯化鉀進口62%白鉀（全國市場均價）·中國CFR",
    "fert.cn.spot.potassium_sulfate_sci": "硫酸鉀52%粉（國內成交意向均價）·中國EXW",
    "fert.cn.spot.compound_fertilizer_sci": "複合肥硫基45%（15-15-15，工廠出廠均價）·中國EXW",
    "fert.cn.spot.ammonium_chloride_sci": "氯化銨干銨（市場主流成交價）·華東華中EXW",
    "fert.cn.spot.ammonium_bicarbonate_shandong_sci": "碳酸氫銨（市場主流成交價）·山東EXW",
    "fert.cn.spot.melamine_sci": "三聚氰胺（全國市場均價）·中國EXW",
    "fert.cn.spot.nitric_acid_shandong_sci": "硝酸濃硝酸（市場主流承兌成交價）·山東EXW",
    "fert.cn.spot.pcl3_sci": "三氯化磷PCl3（國內市場價）·中國EXW",
}

EN: dict[str, str] = {
    "fert.cn.spot.ammonia": "Liquid Ammonia",
    "fert.cn.spot.urea": "Urea",
    "fert.cn.idx.nbs_urea": "Urea (NBS)",
    "fert.cn.spot.urea_baiinfo": "Urea",
    "fert.cn.fut.czce.urea": "Urea (Futures)",
    "fert.intl.wb.urea": "Urea (Black Sea FOB, World Bank)",
    "fert.cn.spot.ammonium_nitrate": "Ammonium Nitrate",
    "fert.cn.spot.melamine": "Melamine",
    "fert.cn.spot.nitric_acid": "Nitric Acid 98%",
    "fert.cn.spot.sulfuric_acid": "Sulfuric Acid 98%",
    "fert.cn.idx.nbs_sulfuric_acid": "Sulfuric Acid 98% (NBS)",
    "fert.intl.wb.phosphate_rock": "Phosphate Rock (Morocco FOB, World Bank)",
    "fert.cn.spot.yellow_phosphorus": "Yellow Phosphorus",
    "fert.cn.spot.phosphoric_acid": "Phosphoric Acid 85%",
    "fert.cn.spot.map": "Monoammonium Phosphate (MAP) 55%",
    "fert.cn.idx.nbs_map": "Monoammonium Phosphate (MAP) 55% (NBS)",
    "fert.cn.spot.map_baiinfo": "Monoammonium Phosphate (MAP) 55%",
    "fert.cn.spot.dap_cngold": "Diammonium Phosphate (DAP)",
    "fert.intl.wb.dap": "Diammonium Phosphate (US Gulf FOB, World Bank)",
    "fert.intl.wb.tsp": "Triple Superphosphate (Tunisia FOB, World Bank)",
    "fert.cn.spot.phosphorus_pentachloride": "Phosphorus Pentachloride",
    "fert.cn.spot.potassium_chloride": "Potassium Chloride (imported) 62%",
    "fert.cn.idx.nbs_potassium_chloride": "Potassium Chloride 62% (NBS)",
    "fert.intl.wb.potassium_chloride": "Potassium Chloride (Vancouver FOB, World Bank)",
    "fert.cn.spot.potassium_sulfate": "Potassium Sulfate",
    "fert.cn.spot.potassium_nitrate": "Potassium Nitrate",
    "fert.cn.spot.potassium_carbonate": "Potassium Carbonate",
    "chlor.cn.spot.potassium_hydroxide": "Potassium Hydroxide",
    "fert.cn.idx.nbs_compound_fertilizer": "Compound Fertilizer (NPK 45%, NBS)",
    "fert.cn.idx.nbs_glyphosate": "Glyphosate 95% Technical (NBS)",
    "cn.spot.sulfur": "Sulfur",
    "cn.spot.sulfur_cngold": "Sulfur",
    "coal.cn.spot.ammonium_sulfate_cngold": "Ammonium Sulfate",
    "coal.cn.spot.ammonium_sulfate_sci": "Ammonium Sulfate (caprolactam grade, Shandong)",
    "fert.cn.spot.urea_sci": "Urea",
    "fert.cn.spot.ammonia_sci": "Liquid Ammonia",
    "fert.cn.spot.sulfuric_acid_shandong_sci": "Sulfuric Acid 98% (Shandong)",
    "fert.cn.spot.phosphate_rock_sci": "Phosphate Rock 30% Grade",
    "fert.cn.spot.yellow_phosphorus_sci": "Yellow Phosphorus",
    "fert.cn.spot.map_sci": "Monoammonium Phosphate (MAP) 55%",
    "fert.cn.spot.dcp_sci": "Dicalcium Phosphate (DCP), Feed Grade 17%",
    "fert.cn.spot.potassium_chloride_sci": "Potassium Chloride (imported) 62%",
    "fert.cn.spot.potassium_sulfate_sci": "Potassium Sulfate 52%",
    "fert.cn.spot.compound_fertilizer_sci": "Compound Fertilizer (Sulfur-based NPK 45%, 15-15-15)",
    "fert.cn.spot.ammonium_chloride_sci": "Ammonium Chloride (East/Central China)",
    "fert.cn.spot.ammonium_bicarbonate_shandong_sci": "Ammonium Bicarbonate (Shandong)",
    "fert.cn.spot.melamine_sci": "Melamine",
    "fert.cn.spot.nitric_acid_shandong_sci": "Nitric Acid, Concentrated (Shandong)",
    "fert.cn.spot.pcl3_sci": "Phosphorus Trichloride (PCl3)",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 化肥農化 — 說明", "",
        "• 獨立於主線／油脂／煤化工／氯鹼目錄；總覽與各分類分頁皆為 CNY/MT，總覽另列 USD/MT 供跨目錄比較"
        "（以當日 USDCNY 換算）。",
        f"• 分頁：四個產品分類（氮肥／磷硫／鉀肥複合肥／農藥）。最左欄=日期（{axis}），其餘每欄=一個產品。",
        "• 各分頁第 3 列＝產品，第 4 列（凍結）＝產地／條件；總覽亦有此欄。",
        "• 格子＝該日的報價；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，"
        "旬報在 11 天內、周評在 7 天內、World Bank 月度在 31 天內以最近一筆延續，超過即留空。",
        "• World Bank Pink Sheet（尿素／DAP／TSP／氯化鉀／磷礦石）月度、USD 原生：CNY/MT 由當月 as-of "
        "USDCNY 反推（USD × 當日匯率），與其餘序列「CNY 原生、USD 反推」方向相反，同一張總覽仍雙幣並列；"
        "月度序列進總覽(當月)，不進總覽(當日)。",
        "• 共用欄（本書借用他書的既有序列，不重建）：硫磺／硫酸銨N20.5%／硫酸銨己內醯胺級（主線／煤化工）、"
        "氫氧化鉀（氯鹼書）——這些欄同時被兩本書的『更新價格』按鈕各抓一次，屬設計如此。",
        "• 產地／條件寫法：中國EXW＝全國口徑（生意社基準價、金投全國參考價、百川現貨均價、國統局旬均）；"
        "黑海FOB／美灣FOB／突尼西亞FOB／溫哥華FOB／摩洛哥FOB＝World Bank Pink Sheet 各商品自身報價口岸；"
        "期貨欄標交易所近月。牌號（55%粉狀、98%濃硫酸、62%）寫在產品名。",
        "• 重疊閘門重評結果（2026-09-07，n=重疊天數、中位差%）：液氨／尿素／硝酸／硫酸／黃磷／磷酸一銨／"
        "氯化鉀／硫酸鉀各自的金投全國參考價候選 n=64、中位差 0.00% → 過閘併入；磷酸另有卓創候選"
        "（金投 0.00%、卓創 -0.20%）兩者皆併入同一脊柱。磷酸二銨本身無內貿脊柱，改以金投全國參考價"
        "（dap_cngold）為脊柱，卓創候選 n=50、0.00% → 過閘併入。未過閘、維持獨立成欄：液氨卓創 "
        "n=64、-3.39%；尿素卓創 n=60、+1.54%；磷礦石卓創 vs World Bank 脊柱基準不同（USD 國際 vs "
        "CNY 內貿）n=4、+568%；黃磷卓創 n=64、-1.53%；磷酸一銨卓創 n=13（<20，重疊不足）；氯化鉀"
        "卓創 n=25、-10.65%；硫酸鉀卓創 n=64、+5.22%；三聚氰胺卓創 n=64、-5.69%；複合肥卓創 vs 國統局"
        "旬均 n=4（重疊不足，且旬均依慣例本就不參與併欄）。",
        "• 磷酸一銨（MAP）與磷酸二銨（DAP）是兩個不同商品（NP/NPK 配比不同），各自成一個同族分組，"
        "不可互相替代比價。",
        "• S4b（2026-09-06）已用卓創 sci99 早間提示／市場快訊／週評補上磷酸氫鈣（DCP）、氯化銨、"
        "碳酸氫銨（山東）、三氯化磷（PCl3）四項原本無免費源的缺口，另補尿素／液氨／硫酸（山東）／磷礦石／"
        "黃磷／磷酸／磷酸一銨／磷酸二銨／氯化鉀／硫酸鉀／複合肥／三聚氰胺／硝酸（山東）等既有序列的卓創口徑"
        "companion。已探但未建欄：硝酸鉀／硝酸銨（agrimat 產品頁無任何 infocolumn 分頁）、草甘膦（僅"
        "herbicide 大分類頁混雜多品項，NBS 已覆蓋）、除草劑／殺蟲劑／殺菌劑三個分類索引頁（budget 內未逐一"
        "探測，留待後續切片）。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --book fertilizer` 產生（--window 可調），資料庫更新後可一鍵重生。",
    ]


@dataclass(frozen=True)
class _FertilizerView:
    key_mode: str = "full"
    sheet_unit: str = "CNY/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 化肥農化"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    en: dict = None
    history_fill: dict = None
    usd_native: frozenset = USD_NATIVE

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _FertilizerView(tree=TREE, sheet_only=[], short=SHORT, family=FAMILY, en=EN,
                       history_fill=HISTORY_FILL)
