"""氯鹼氟矽 (chlor-alkali / fluorosilicon) book: SCOPE + VIEW for export.build_book_catalog.

S3 new book (2026-09-06) — same shape as books.coalchem: key_mode "full" (TREE lists full
series keys, including shared keys borrowed unchanged from petrochem/coalchem/battery),
sheet_unit CNY/MT, overview_style "dual". HISTORY_FILL re-run 2026-09-07 (S7 overlap-gate
re-evaluation): 8 companions (每個金投全國參考價 + 溴素卓創) cleared the |median diff| <=1.5%
gate against their same-basis spine and were merged in; the remaining sci99 columns are
regional/different-grade quotes and stay their own columns (see legend_lines)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("chloralkali")

TREE: list[tuple[str, list[str]]] = [
    ("一、氯鹼",
     ["chlor.cn.spot.caustic_soda",
      "chlor.cn.idx.nbs_caustic_soda", "chlor.cn.fut.czce.caustic_soda",
      "chlor.cn.spot.caustic_soda_lz_shandong", "chlor.cn.spot.caustic_soda_lz_jiangsu",
      "chlor.cn.spot.caustic_flake",
      "coal.cn.spot.calcium_carbide",                        # 電石（煤化工書擁有，共用欄）
      "cn.spot.pvc", "cn.fut.dce.pvc",                       # PVC（主線擁有，共用欄）
      "chlor.cn.spot.liquid_chlorine_lz_shandong", "chlor.cn.spot.liquid_chlorine_lz_jiangsu",
      "chlor.cn.spot.liquid_chlorine_shandong_sci",
      "chlor.cn.spot.hydrochloric_acid",
      "chlor.cn.spot.sodium_hypochlorite", "chlor.cn.spot.tetrachloroethylene",
      "chlor.cn.spot.tce_sci", "chlor.cn.spot.edc_jiangyin_sci",
      "chlor.cn.spot.allyl_chloride_shandong_sci", "chlor.cn.spot.chloroacetic_acid_shandong_sci",
      "cn.spot.ech", "cn.spot.po",                           # 環氧氯丙烷／環氧丙烷（主線，共用欄）
      "cn.spot.chlorinated_paraffin_cngold",                 # 氯化石蠟（主線，共用欄）
      "chlor.cn.spot.potassium_hydroxide"]),
    ("二、純鹼／溴",
     ["chlor.cn.spot.soda_ash_light", "chlor.cn.spot.soda_ash_heavy",
      "chlor.cn.spot.soda_ash_light_baiinfo",
      "chlor.cn.spot.soda_ash_heavy_baiinfo", "chlor.cn.fut.czce.soda_ash",
      "chlor.cn.spot.sodium_bicarbonate", "chlor.cn.spot.sodium_bicarbonate_henan_sci",
      "chlor.cn.spot.bromine",
      "chlor.cn.spot.sodium_bromide", "chlor.cn.spot.hydrobromic_acid",
      "chlor.cn.spot.n_butyl_bromide"]),
    ("三、氟化工",
     ["chlor.cn.spot.hydrofluoric_acid",
      "chlor.cn.spot.hydrofluoric_acid_baiinfo",
      "chlor.cn.spot.fluorite",
      "chlor.cn.spot.r22", "chlor.cn.spot.r22_baiinfo",
      "chlor.cn.spot.r134a", "chlor.cn.spot.r134a_baiinfo", "chlor.cn.spot.r32_baiinfo",
      "chlor.cn.spot.aluminum_fluoride", "chlor.cn.spot.cryolite", "chlor.cn.spot.tfa"]),
    ("四、矽化工",
     ["cn.spot.silicone_dmc",                                # 有機矽DMC（主線，共用欄）
      "chlor.cn.spot.silica_white",
      "chlor.cn.spot.silicone_rubber_sci", "chlor.cn.spot.silicone_oil_sci",
      "batt.cn.spot.metal_silicon", "batt.cn.fut.gfex.silicon"]),  # 金屬矽／工業矽（鋰電新書擁有，共用欄）
]

# 重疊閘門重評（2026-09-07）：n>=20 且 |中位差|<=1.5% 的候選併入脊柱，見 legend_lines 逐項紀錄。
# soda_ash_light_cngold（純鹼；n=64、中位差 0.00%）也過閘，因純鹼脊柱另有 baiinfo 現貨均價候選共存
# 一族——本輪僅評估「金投／卓創同基準」候選，baiinfo 維持獨立欄不變。
HISTORY_FILL: dict[str, list[str]] = {
    "chlor.cn.spot.caustic_soda": ["chlor.cn.spot.caustic_soda_cngold"],
    "coal.cn.spot.calcium_carbide": ["coal.cn.spot.calcium_carbide_cngold"],
    "chlor.cn.spot.hydrochloric_acid": ["chlor.cn.spot.hydrochloric_acid_cngold"],
    "chlor.cn.spot.soda_ash_light": ["chlor.cn.spot.soda_ash_light_cngold"],
    "chlor.cn.spot.bromine": ["chlor.cn.spot.bromine_cngold", "chlor.cn.spot.bromine_sci"],
    "chlor.cn.spot.hydrofluoric_acid": ["chlor.cn.spot.hydrofluoric_acid_cngold"],
    "chlor.cn.spot.fluorite": ["chlor.cn.spot.fluorite_cngold"],
}

FAMILY: dict[str, str] = {
    "chlor.cn.spot.caustic_soda": "★燒鹼",
    "chlor.cn.idx.nbs_caustic_soda": "★燒鹼", "chlor.cn.fut.czce.caustic_soda": "★燒鹼",
    "chlor.cn.spot.caustic_soda_lz_shandong": "★燒鹼", "chlor.cn.spot.caustic_soda_lz_jiangsu": "★燒鹼",
    "chlor.cn.spot.soda_ash_light": "★純鹼", "chlor.cn.spot.soda_ash_heavy": "★純鹼",
    "chlor.cn.spot.soda_ash_light_baiinfo": "★純鹼",
    "chlor.cn.spot.soda_ash_heavy_baiinfo": "★純鹼", "chlor.cn.fut.czce.soda_ash": "★純鹼",
    "chlor.cn.spot.liquid_chlorine_lz_shandong": "液氯", "chlor.cn.spot.liquid_chlorine_lz_jiangsu": "液氯",
    "chlor.cn.spot.liquid_chlorine_shandong_sci": "液氯",
    "chlor.cn.spot.hydrochloric_acid": "鹽酸",
    "chlor.cn.spot.bromine": "溴素",
    "chlor.cn.spot.sodium_bicarbonate": "小蘇打", "chlor.cn.spot.sodium_bicarbonate_henan_sci": "小蘇打",
    "chlor.cn.spot.hydrofluoric_acid": "氫氟酸",
    "chlor.cn.spot.hydrofluoric_acid_baiinfo": "氫氟酸",
    "chlor.cn.spot.fluorite": "螢石",
    "chlor.cn.spot.r22": "製冷劑R22", "chlor.cn.spot.r22_baiinfo": "製冷劑R22",
    "chlor.cn.spot.r134a": "製冷劑R134a", "chlor.cn.spot.r134a_baiinfo": "製冷劑R134a",
}

# SHORT = "產品·產地／條件"（見 books.coalchem 同一慣例）：生意社／金投／國統局／百川全國口徑一律不寫
# 發布機構，落在 _basis 的中國EXW 缺省（無 ·tail）或以 （note）·中國EXW 標明口徑差異；隆众區域價與期貨
# 直接寫「·省名EXW」／「·交易所近月」尾段。
SHORT: dict[str, str] = {
    "chlor.cn.spot.caustic_soda": "燒鹼32%液鹼",
    "chlor.cn.idx.nbs_caustic_soda": "燒鹼32%液鹼（旬均）·中國EXW",
    "chlor.cn.fut.czce.caustic_soda": "燒鹼·鄭商所近月",
    "chlor.cn.spot.caustic_soda_lz_shandong": "燒鹼32%液鹼·山東EXW",
    "chlor.cn.spot.caustic_soda_lz_jiangsu": "燒鹼32%液鹼·江蘇EXW",
    "chlor.cn.spot.caustic_flake": "片鹼99%",
    "chlor.cn.spot.liquid_chlorine_lz_shandong": "液氯·山東EXW",
    "chlor.cn.spot.liquid_chlorine_lz_jiangsu": "液氯·江蘇EXW",
    "chlor.cn.spot.liquid_chlorine_shandong_sci": "液氯（魯西北槽車）·山東EXW",
    "chlor.cn.spot.hydrochloric_acid": "鹽酸31%min",
    "chlor.cn.spot.sodium_hypochlorite": "次氯酸鈉",
    "chlor.cn.spot.tetrachloroethylene": "四氯乙烯",
    "chlor.cn.spot.tce_sci": "三氯乙烯（企業快報）·中國EXW",
    "chlor.cn.spot.edc_jiangyin_sci": "二氯乙烷EDC·江蘇EXW",
    "chlor.cn.spot.allyl_chloride_shandong_sci": "氯丙烯·山東EXW",
    "chlor.cn.spot.chloroacetic_acid_shandong_sci": "氯乙酸（主流意向價）·山東EXW",
    "chlor.cn.spot.potassium_hydroxide": "氫氧化鉀",
    "chlor.cn.spot.soda_ash_light": "純鹼輕質",
    "chlor.cn.spot.soda_ash_heavy": "純鹼重質",
    "chlor.cn.spot.soda_ash_light_baiinfo": "純鹼輕質（現貨均價）·中國EXW",
    "chlor.cn.spot.soda_ash_heavy_baiinfo": "純鹼重質（現貨均價）·中國EXW",
    "chlor.cn.fut.czce.soda_ash": "純鹼·鄭商所近月",
    "chlor.cn.spot.sodium_bicarbonate": "小蘇打",
    "chlor.cn.spot.sodium_bicarbonate_henan_sci": "小蘇打食品級·河南EXW",
    "chlor.cn.spot.bromine": "溴素",
    "chlor.cn.spot.sodium_bromide": "溴化鈉",
    "chlor.cn.spot.hydrobromic_acid": "氫溴酸",
    "chlor.cn.spot.n_butyl_bromide": "1-溴丁烷",
    "chlor.cn.spot.hydrofluoric_acid": "氫氟酸99.95%",
    "chlor.cn.spot.hydrofluoric_acid_baiinfo": "氫氟酸（無水送到價）·中國EXW",
    "chlor.cn.spot.fluorite": "螢石",
    "chlor.cn.spot.r22": "製冷劑R22",
    "chlor.cn.spot.r22_baiinfo": "製冷劑R22（出廠參考價）·中國EXW",
    "chlor.cn.spot.r134a": "製冷劑R134a",
    "chlor.cn.spot.r134a_baiinfo": "製冷劑R134a（出廠參考價）·中國EXW",
    "chlor.cn.spot.r32_baiinfo": "製冷劑R32（出廠參考價）·中國EXW",
    "chlor.cn.spot.aluminum_fluoride": "氟化鋁",
    "chlor.cn.spot.cryolite": "冰晶石",
    "chlor.cn.spot.tfa": "三氟乙酸",
    "chlor.cn.spot.silica_white": "白炭黑",
    "chlor.cn.spot.silicone_rubber_sci": "矽橡膠沉澱混煉膠50-70度·華東EXW",
    "chlor.cn.spot.silicone_oil_sci": "矽油二甲基（國產）·中國EXW",
    # 共用欄（他書擁有，見 catalogs._CHLORALKALI_SHARED）
    "coal.cn.spot.calcium_carbide": "電石",
    "cn.spot.pvc": "PVC",
    "cn.fut.dce.pvc": "PVC·大商所期貨",
    "cn.spot.ech": "環氧氯丙烷",
    "cn.spot.po": "環氧丙烷",
    "cn.spot.chlorinated_paraffin_cngold": "氯化石蠟52%",
    "cn.spot.silicone_dmc": "有機矽DMC",
    "batt.cn.spot.metal_silicon": "金屬矽／工業矽",
    "batt.cn.fut.gfex.silicon": "工業矽·廣期所近月",
}

EN: dict[str, str] = {
    "chlor.cn.spot.caustic_soda": "Caustic Soda 32% Liquid",
    "chlor.cn.idx.nbs_caustic_soda": "Caustic Soda 32% Liquid (NBS)",
    "chlor.cn.fut.czce.caustic_soda": "Caustic Soda (Futures)",
    "chlor.cn.spot.caustic_soda_lz_shandong": "Caustic Soda 32% Liquid (Shandong)",
    "chlor.cn.spot.caustic_soda_lz_jiangsu": "Caustic Soda 32% Liquid (Jiangsu)",
    "chlor.cn.spot.caustic_flake": "Caustic Soda Flake 99%",
    "chlor.cn.spot.liquid_chlorine_lz_shandong": "Liquid Chlorine (Shandong)",
    "chlor.cn.spot.liquid_chlorine_lz_jiangsu": "Liquid Chlorine (Jiangsu)",
    "chlor.cn.spot.liquid_chlorine_shandong_sci": "Liquid Chlorine (Shandong, sci99)",
    "chlor.cn.spot.hydrochloric_acid": "Hydrochloric Acid 31%",
    "chlor.cn.spot.sodium_hypochlorite": "Sodium Hypochlorite",
    "chlor.cn.spot.tetrachloroethylene": "Tetrachloroethylene",
    "chlor.cn.spot.tce_sci": "Trichloroethylene",
    "chlor.cn.spot.edc_jiangyin_sci": "Ethylene Dichloride (EDC, Jiangyin)",
    "chlor.cn.spot.allyl_chloride_shandong_sci": "Allyl Chloride (Shandong)",
    "chlor.cn.spot.chloroacetic_acid_shandong_sci": "Chloroacetic Acid (Shandong)",
    "chlor.cn.spot.potassium_hydroxide": "Potassium Hydroxide",
    "chlor.cn.spot.soda_ash_light": "Soda Ash Light",
    "chlor.cn.spot.soda_ash_heavy": "Soda Ash Heavy",
    "chlor.cn.spot.soda_ash_light_baiinfo": "Soda Ash Light",
    "chlor.cn.spot.soda_ash_heavy_baiinfo": "Soda Ash Heavy",
    "chlor.cn.fut.czce.soda_ash": "Soda Ash (Futures)",
    "chlor.cn.spot.sodium_bicarbonate": "Sodium Bicarbonate",
    "chlor.cn.spot.sodium_bicarbonate_henan_sci": "Sodium Bicarbonate, Food Grade (Henan)",
    "chlor.cn.spot.bromine": "Bromine",
    "chlor.cn.spot.sodium_bromide": "Sodium Bromide",
    "chlor.cn.spot.hydrobromic_acid": "Hydrobromic Acid",
    "chlor.cn.spot.n_butyl_bromide": "1-Bromobutane",
    "chlor.cn.spot.hydrofluoric_acid": "Hydrofluoric Acid",
    "chlor.cn.spot.hydrofluoric_acid_baiinfo": "Hydrofluoric Acid (anhydrous)",
    "chlor.cn.spot.fluorite": "Fluorite",
    "chlor.cn.spot.r22": "R22 Refrigerant",
    "chlor.cn.spot.r22_baiinfo": "R22 Refrigerant",
    "chlor.cn.spot.r134a": "R134a Refrigerant",
    "chlor.cn.spot.r134a_baiinfo": "R134a Refrigerant",
    "chlor.cn.spot.r32_baiinfo": "R32 Refrigerant",
    "chlor.cn.spot.aluminum_fluoride": "Aluminum Fluoride",
    "chlor.cn.spot.cryolite": "Cryolite",
    "chlor.cn.spot.tfa": "Trifluoroacetic Acid",
    "chlor.cn.spot.silica_white": "Precipitated Silica",
    "chlor.cn.spot.silicone_rubber_sci": "Silicone Rubber (50-70 Compound, East China)",
    "chlor.cn.spot.silicone_oil_sci": "Silicone Oil, Dimethyl (Domestic)",
    "coal.cn.spot.calcium_carbide": "Calcium Carbide",
    "cn.spot.pvc": "Polyvinyl Chloride",
    "cn.fut.dce.pvc": "PVC (Futures)",
    "cn.spot.ech": "Epichlorohydrin",
    "cn.spot.po": "Propylene Oxide",
    "cn.spot.chlorinated_paraffin_cngold": "Chlorinated Paraffin 52#",
    "cn.spot.silicone_dmc": "Silicone DMC",
    "batt.cn.spot.metal_silicon": "Metal/Industrial Silicon",
    "batt.cn.fut.gfex.silicon": "Industrial Silicon (Futures)",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 氯鹼氟矽 — 說明", "",
        "• 獨立於主線／油脂／煤化工目錄；總覽與各分類分頁皆為 CNY/MT，總覽另列 USD/MT 供跨目錄比較"
        "（以當日 USDCNY 換算）。",
        f"• 分頁：四個產品分類（氯鹼／純鹼溴／氟化工／矽化工）。最左欄=日期（{axis}），其餘每欄=一個產品。",
        "• 各分頁第 3 列＝產品，第 4 列（凍結）＝產地／條件；總覽亦有此欄。",
        "• 格子＝該日的報價 CNY/MT；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，"
        "旬報在 11 天內、周評在 7 天內以最近一筆延續，超過即留空。",
        "• 共用欄（本書借用他書的既有序列，不重建）：電石／PVC／PVC期貨（煤化工／主線）、環氧氯丙烷／"
        "環氧丙烷／氯化石蠟52#／有機矽DMC（主線）、金屬矽工業矽／工業矽期貨（鋰電光伏）——這些欄同時被"
        "兩本書的『更新價格』按鈕各抓一次，屬設計如此。",
        "• 產地／條件寫法：中國EXW＝全國口徑（生意社基準價、金投全國參考價、百川現貨均價、國統局旬均）；"
        "山東EXW／江蘇EXW＝隆众區域市場價；期貨欄標交易所近月。牌號（32%液鹼、99.95%、FC-97）寫在產品名。",
        "• 重疊閘門重評結果（2026-09-07，n=重疊天數、中位差%）：燒鹼32%液鹼 vs 金投全國參考價 n=64、"
        "0.00%；電石 vs 金投一級品 n=69、0.00%；鹽酸31%min vs 金投全國參考價 n=64、0.00%；純鹼輕質 vs "
        "金投99.20% n=64、0.00%；溴素 vs 金投工業純 n=64、0.00%、vs 卓創主流成交價 n=64、-0.45%；氫氟酸"
        "99.95% vs 金投全國參考價 n=64、0.00%；螢石 vs 金投FC-97濕態 n=64、0.00%——七項八欄皆過閘"
        "（n≥20 且 |中位差|≤1.5%），併入 HISTORY_FILL，companion 不再單獨成欄。其餘 sci99/baiinfo 欄"
        "為地區價或不同牌號（河南小蘇打、山東三氯乙烯／EDC／氯丙烯／氯乙酸／矽橡膠／矽油、R22/R134a/R32 "
        "baiinfo），依規則維持獨立成欄。",
        "• 隆众市场价（燒鹼／液氯）widget 目前只回當日、無歷史 API，需逐日前向累積；山東／江蘇兩檔外的"
        "其餘省份（遼寧／河北／四川／福建／河南／西南／東北）暫未建欄，日後如需可擴充。",
        "• S3b（2026-09-06）已用卓創 sci99 企業快報／早間提示／週報補上液氯（全國，魯西北槽車）、三氯"
        "乙烯、EDC（江陰）、氯乙酸（山東）、氯丙烯（山東）、矽橡膠、矽油七項原本無免費源的缺口，另補溴素／"
        "小蘇打的卓創口徑companion；氟化鋁／冰晶石／氫氟酸／螢石／製冷劑已探過 sci99，因其欄為預測式月評"
        "或多牌號雜訊快報、邊際價值低於既有日頻源而未建欄。目前仍無免費來源的品項：PTFE。",
        "• 工業氣體／特氣分頁：六氟化硫（ig.sci99.com）已探且可解析（企業快報，山東主流出廠價），因本書"
        "尚未建立獨立的特氣分頁，留給後續切片再建欄；卓創 ig 主機其餘序列建置同樣留待該切片。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --book chloralkali` 產生（--window 可調），資料庫更新後可一鍵重生。",
    ]


@dataclass(frozen=True)
class _ChloralkaliView:
    key_mode: str = "full"
    sheet_unit: str = "CNY/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 氯鹼氟矽"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    en: dict = None
    history_fill: dict = None

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _ChloralkaliView(tree=TREE, sheet_only=[], short=SHORT, family=FAMILY, en=EN,
                        history_fill=HISTORY_FILL)
