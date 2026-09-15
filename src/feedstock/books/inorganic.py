"""無機鹽氣體 (inorganic salts / industrial gas) book: SCOPE + VIEW for export.build_book_catalog.

S6 new book (2026-09-06) — same shape as the other three chemical-chain books: key_mode
"full", sheet_unit CNY/MT, overview_style "dual". HISTORY_FILL re-run 2026-09-07 (S7 overlap-
gate re-evaluation): 雙氧水／鈦白粉 cleared the gate against their 金投 candidates and were
merged in (see legend). S6a shipped only two
sheets (the plan's third sheet, 工業氣體／特氣, had no series yet and was OMITTED rather than
kept empty). S6b (same day) used 卓創 sci99 to find 5 usable gas series (氧氣／氮氣／二氧化碳／
乙炔／六氟化硫) and adds the 二、工業氣體／特氣 sheet between 一 and 三, plus two companions
(雙氧水, 氧化鋅) folded into the existing sheets — see legend_lines for what stayed out."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("inorganic")

TREE: list[tuple[str, list[str]]] = [
    ("一、無機酸鹼鹽",
     ["inorg.cn.spot.hydrogen_peroxide",
      "inorg.cn.spot.hydrogen_peroxide_sci",
      "inorg.cn.spot.sodium_sulfate_anhydrous", "inorg.cn.spot.sodium_sulfide",
      "inorg.cn.spot.sodium_nitrite", "inorg.cn.spot.zinc_chloride",
      "inorg.cn.spot.borax", "inorg.cn.spot.iodine",
      "inorg.cn.spot.sodium_pyrophosphate", "inorg.cn.spot.trisodium_phosphate",
      "inorg.cn.spot.sodium_persulfate", "inorg.cn.spot.ammonium_persulfate",
      "inorg.cn.spot.calcium_hydroxide", "inorg.cn.spot.activated_carbon",
      "inorg.cn.spot.diatomite", "inorg.cn.spot.pac",
      "inorg.cn.spot.copper_sulfate", "inorg.cn.spot.zinc_sulfate",
      "inorg.cn.spot.calcium_chloride",
      "fert.cn.spot.sulfuric_acid", "fert.cn.spot.nitric_acid", "fert.cn.spot.ammonia",
      "chlor.cn.spot.caustic_soda", "chlor.cn.spot.hydrochloric_acid",
      "chlor.cn.spot.soda_ash_light", "coal.cn.spot.calcium_carbide"]),
    ("二、工業氣體／特氣",
     ["inorg.cn.spot.oxygen_sci", "inorg.cn.spot.nitrogen_sci",
      "inorg.cn.spot.carbon_dioxide_sci", "inorg.cn.spot.acetylene_sci",
      "inorg.cn.spot.sf6_sci"]),
    ("三、顏料填料",
     ["inorg.cn.spot.titanium_dioxide",
      "inorg.cn.spot.titanium_dioxide_sulfate_rutile_baiinfo",
      "inorg.cn.spot.titanium_dioxide_anatase_baiinfo",
      "inorg.cn.spot.titanium_dioxide_chloride_baiinfo",
      "inorg.cn.spot.titanium_dioxide_lz_shandong", "inorg.cn.spot.titanium_dioxide_lz_huadong",
      "inorg.cn.spot.zinc_oxide_sci",
      "chlor.cn.spot.silica_white",                              # 白炭黑（氯鹼書擁有，共用欄）
      "coal.cn.spot.carbon_black_cngold", "coal.cn.spot.carbon_black_sci"]),  # 炭黑（煤化工，共用欄）
]

# 重疊閘門重評（2026-09-07，n=重疊天數、中位差%）：雙氧水 vs 金投27.5%min n=48、0.00% → 過閘併入；
# 鈦白粉 vs 金投硫酸法金紅石型 n=64、0.00% → 過閘併入。雙氧水卓創27.5%min（全國均價）n=65、+20.62%，
# 未過閘，維持獨立成欄。
HISTORY_FILL: dict[str, list[str]] = {
    "inorg.cn.spot.hydrogen_peroxide": ["inorg.cn.spot.hydrogen_peroxide_cngold"],
    "inorg.cn.spot.titanium_dioxide": ["inorg.cn.spot.titanium_dioxide_cngold"],
}

FAMILY: dict[str, str] = {
    "inorg.cn.spot.titanium_dioxide": "★鈦白粉",
    "inorg.cn.spot.titanium_dioxide_sulfate_rutile_baiinfo": "★鈦白粉",
    "inorg.cn.spot.titanium_dioxide_anatase_baiinfo": "★鈦白粉",
    "inorg.cn.spot.titanium_dioxide_chloride_baiinfo": "★鈦白粉",
    "inorg.cn.spot.titanium_dioxide_lz_shandong": "★鈦白粉", "inorg.cn.spot.titanium_dioxide_lz_huadong": "★鈦白粉",
    "inorg.cn.spot.hydrogen_peroxide": "雙氧水",
    "inorg.cn.spot.hydrogen_peroxide_sci": "雙氧水",
    "coal.cn.spot.carbon_black_cngold": "炭黑", "coal.cn.spot.carbon_black_sci": "炭黑",
}

SHORT: dict[str, str] = {
    "inorg.cn.spot.hydrogen_peroxide": "雙氧水27.5%min",
    "inorg.cn.spot.hydrogen_peroxide_sci": "雙氧水27.5%min（全國均價）·中國EXW",
    "inorg.cn.spot.sodium_sulfate_anhydrous": "元明粉",
    "inorg.cn.spot.sodium_sulfide": "硫化鈉",
    "inorg.cn.spot.sodium_nitrite": "亞硝酸鈉",
    "inorg.cn.spot.zinc_chloride": "氯化鋅",
    "inorg.cn.spot.borax": "硼砂",
    "inorg.cn.spot.iodine": "碘",
    "inorg.cn.spot.sodium_pyrophosphate": "焦磷酸鈉",
    "inorg.cn.spot.trisodium_phosphate": "磷酸三鈉",
    "inorg.cn.spot.sodium_persulfate": "過硫酸鈉",
    "inorg.cn.spot.ammonium_persulfate": "過硫酸銨",
    "inorg.cn.spot.calcium_hydroxide": "氫氧化鈣",
    "inorg.cn.spot.activated_carbon": "活性炭",
    "inorg.cn.spot.diatomite": "矽藻土",
    "inorg.cn.spot.pac": "聚合氯化鋁",
    "inorg.cn.spot.copper_sulfate": "硫酸銅五水",
    "inorg.cn.spot.zinc_sulfate": "硫酸鋅七水",
    "inorg.cn.spot.calcium_chloride": "氯化鈣無水",
    "inorg.cn.spot.titanium_dioxide": "鈦白粉",
    "inorg.cn.spot.titanium_dioxide_sulfate_rutile_baiinfo": "鈦白粉硫酸法金紅石型（現貨均價）·中國EXW",
    "inorg.cn.spot.titanium_dioxide_anatase_baiinfo": "鈦白粉銳鈦型（現貨均價）·中國EXW",
    "inorg.cn.spot.titanium_dioxide_chloride_baiinfo": "鈦白粉氯化法（現貨均價）·中國EXW",
    "inorg.cn.spot.titanium_dioxide_lz_shandong": "鈦白粉·山東EXW",
    "inorg.cn.spot.titanium_dioxide_lz_huadong": "鈦白粉·華東EXW",
    # 卓創 sci99 companion／缺口補建（S6b）
    "inorg.cn.spot.oxygen_sci": "氧氣液氧·黑龍江EXW",
    "inorg.cn.spot.nitrogen_sci": "氮氣液氮·黑龍江EXW",
    "inorg.cn.spot.carbon_dioxide_sci": "二氧化碳·吉林EXW",
    "inorg.cn.spot.acetylene_sci": "乙炔工業級（CNY/KG）·江蘇EXW",
    "inorg.cn.spot.sf6_sci": "六氟化硫工業級·山東EXW",
    "inorg.cn.spot.zinc_oxide_sci": "氧化鋅鋅錠產·山東EXW",
    # 共用欄（他書擁有，見 catalogs._INORGANIC_SHARED）
    "fert.cn.spot.sulfuric_acid": "硫酸98%濃硫酸",
    "fert.cn.spot.nitric_acid": "硝酸98%濃硝酸",
    "fert.cn.spot.ammonia": "液氨",
    "chlor.cn.spot.caustic_soda": "燒鹼32%液鹼",
    "chlor.cn.spot.hydrochloric_acid": "鹽酸31%min",
    "chlor.cn.spot.soda_ash_light": "純鹼輕質",
    "coal.cn.spot.calcium_carbide": "電石",
    "chlor.cn.spot.silica_white": "白炭黑",
    "coal.cn.spot.carbon_black_cngold": "炭黑N220",
    "coal.cn.spot.carbon_black_sci": "炭黑N330·山東EXW",
}

EN: dict[str, str] = {
    "inorg.cn.spot.hydrogen_peroxide": "Hydrogen Peroxide 27.5%",
    "inorg.cn.spot.hydrogen_peroxide_sci": "Hydrogen Peroxide 27.5%",
    "inorg.cn.spot.sodium_sulfate_anhydrous": "Sodium Sulfate (Anhydrous)",
    "inorg.cn.spot.sodium_sulfide": "Sodium Sulfide",
    "inorg.cn.spot.sodium_nitrite": "Sodium Nitrite",
    "inorg.cn.spot.zinc_chloride": "Zinc Chloride",
    "inorg.cn.spot.borax": "Borax",
    "inorg.cn.spot.iodine": "Iodine",
    "inorg.cn.spot.sodium_pyrophosphate": "Sodium Pyrophosphate",
    "inorg.cn.spot.trisodium_phosphate": "Trisodium Phosphate",
    "inorg.cn.spot.sodium_persulfate": "Sodium Persulfate",
    "inorg.cn.spot.ammonium_persulfate": "Ammonium Persulfate",
    "inorg.cn.spot.calcium_hydroxide": "Calcium Hydroxide",
    "inorg.cn.spot.activated_carbon": "Activated Carbon",
    "inorg.cn.spot.diatomite": "Diatomite",
    "inorg.cn.spot.pac": "Polyaluminum Chloride",
    "inorg.cn.spot.copper_sulfate": "Copper Sulfate Pentahydrate",
    "inorg.cn.spot.zinc_sulfate": "Zinc Sulfate Heptahydrate",
    "inorg.cn.spot.calcium_chloride": "Calcium Chloride (Anhydrous)",
    "inorg.cn.spot.titanium_dioxide": "Titanium Dioxide",
    "inorg.cn.spot.titanium_dioxide_sulfate_rutile_baiinfo": "Titanium Dioxide (Sulfate, Rutile)",
    "inorg.cn.spot.titanium_dioxide_anatase_baiinfo": "Titanium Dioxide (Anatase)",
    "inorg.cn.spot.titanium_dioxide_chloride_baiinfo": "Titanium Dioxide (Chloride Process)",
    "inorg.cn.spot.titanium_dioxide_lz_shandong": "Titanium Dioxide (Shandong)",
    "inorg.cn.spot.titanium_dioxide_lz_huadong": "Titanium Dioxide (East China)",
    "inorg.cn.spot.oxygen_sci": "Oxygen (Liquid, Heilongjiang)",
    "inorg.cn.spot.nitrogen_sci": "Nitrogen (Liquid, Heilongjiang)",
    "inorg.cn.spot.carbon_dioxide_sci": "Carbon Dioxide (Jilin)",
    "inorg.cn.spot.acetylene_sci": "Acetylene (Jiangsu)",
    "inorg.cn.spot.sf6_sci": "Sulfur Hexafluoride (Industrial Grade, Shandong)",
    "inorg.cn.spot.zinc_oxide_sci": "Zinc Oxide (Zinc-Ingot Grade, Shandong)",
    "fert.cn.spot.sulfuric_acid": "Sulfuric Acid 98%",
    "fert.cn.spot.nitric_acid": "Nitric Acid 98%",
    "fert.cn.spot.ammonia": "Liquid Ammonia",
    "chlor.cn.spot.caustic_soda": "Caustic Soda 32% Liquid",
    "chlor.cn.spot.hydrochloric_acid": "Hydrochloric Acid 31%",
    "chlor.cn.spot.soda_ash_light": "Soda Ash Light",
    "coal.cn.spot.calcium_carbide": "Calcium Carbide",
    "chlor.cn.spot.silica_white": "Precipitated Silica",
    "coal.cn.spot.carbon_black_cngold": "Carbon Black",
    "coal.cn.spot.carbon_black_sci": "Carbon Black (N330, SCI99)",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 無機鹽氣體 — 說明", "",
        "• 獨立於主線／油脂／煤化工／氯鹼／化肥／鋰電目錄；總覽與各分類分頁皆為 CNY/MT，總覽另列 USD/MT"
        "（以當日 USDCNY 換算）。",
        f"• 分頁：三個產品分類（無機酸鹼鹽／工業氣體特氣／顏料填料）。最左欄=日期（{axis}），其餘每欄"
        "=一個產品。",
        "• S6b（2026-09-06）已用卓創 sci99 補上『二、工業氣體／特氣』分頁：氧氣／氮氣（黑龍江市場口徑）、"
        "二氧化碳（吉林市場口徑）、六氟化硫（山東市場，工業級，不定期發文）皆 CNY/MT；乙炔（江蘇市場）"
        "為本書唯一 CNY/KG 欄，比價時留意單位。另補雙氧水（全國均價）companion 併入分頁一、氧化鋅"
        "（鋅錠產，山東市場）companion 併入分頁三。",
        "• 工業氣體／特氣分頁未建品項（記錄理由，供日後查核）：氬氣（本網觀察／早間提示的絕對值句型皆被"
        "長串省份漲跌列表擠出 200 字 summary 截斷範圍外）、氦氣（單位為元/瓶或元/立方米，非本書 CNY/MT／"
        "CNY/KG 慣例）、氫氣（體積單位，未探頁）、一氧化碳／三氟化氮／矽烷／超純氨（產品頁存在但 0 個"
        "文字報告分頁）、氖／氙／氪（元/立方米體積單位）——待日後找到可換算單位或非卓創來源再補上。",
        "• 各分頁第 3 列＝產品，第 4 列（凍結）＝產地／條件；總覽亦有此欄。",
        "• 格子＝該日的報價；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，超過延續"
        "週期即留空。",
        "• 共用欄（本書借用他書的既有序列，不重建）：硫酸／硝酸／液氨（化肥書）、燒鹼／鹽酸／純鹼輕質"
        "（氯鹼書）、白炭黑（氯鹼書）、炭黑（煤化工書）——這些欄同時被兩本書的『更新價格』按鈕各抓一次。",
        "• 產地／條件寫法：中國EXW＝全國口徑（生意社基準價、金投全國參考價、百川現貨均價、卓創全國均價）；"
        "山東EXW／華東EXW＝隆众或卓創區域市場價；江蘇EXW＝卓創市場快訊江蘇口徑。牌號（27.5%min、硫酸法"
        "金紅石型、五水、七水、工業級、鋅錠產）寫在產品名。",
        "• 重疊閘門重評結果（2026-09-07，n=重疊天數、中位差%）：雙氧水 vs 金投27.5%min n=48、0.00% → "
        "過閘併入；鈦白粉 vs 金投硫酸法金紅石型 n=64、0.00% → 過閘併入。雙氧水卓創27.5%min（全國均價）"
        "n=65、+20.62%，未過閘，維持獨立成欄。",
        "• 鈦白粉四個口徑（硫酸法金紅石型／銳鈦型／氯化法／隆众區域價）互不相同，比價時請留意各自口徑。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --book inorganic` 產生（--window 可調），資料庫更新後可一鍵重生。",
    ]


@dataclass(frozen=True)
class _InorganicView:
    key_mode: str = "full"
    sheet_unit: str = "CNY/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 無機鹽氣體"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    en: dict = None
    history_fill: dict = None

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _InorganicView(tree=TREE, sheet_only=[], short=SHORT, family=FAMILY, en=EN,
                      history_fill=HISTORY_FILL)
