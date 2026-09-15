"""鋰電光伏 (lithium-battery / photovoltaic) book: SCOPE + VIEW for export.build_book_catalog.

S5 new book (2026-09-06) — same shape as books.chloralkali/fertilizer/coalchem: key_mode
"full", sheet_unit CNY/MT, overview_style "dual". Same-grade history sources are merged;
industrial-grade lithium carbonate remains separate from battery-grade prices.
One quirk flagged in the legend rather than silently "fixed": the shared 多晶矽 NBS series
(cn.idx.nbs_polysilicon) is quoted CNY/**KG** on its own board, not CNY/MT like every other
column on this sheet — shown as-is (≈40-50, two orders of magnitude below its neighbours),
never rescaled, so the number always matches what a re-query of that series would show."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("battery")

TREE: list[tuple[str, list[str]]] = [
    ("一、鋰鈷鎳",
     ["batt.cn.spot.lithium_carbonate", "batt.cn.spot.lithium_carbonate_cngold",
      "batt.cn.fut.gfex.lithium_carbonate",
      "batt.cn.spot.lithium_hydroxide",
      "batt.cn.spot.spodumene_sci",
      "batt.cn.spot.cobalt", "batt.cn.spot.nickel", "batt.cn.fut.shfe.nickel",
      "batt.cn.spot.electrolytic_manganese"]),
    ("二、正極材料",
     ["batt.cn.spot.lfp", "batt.cn.idx.nbs_lfp", "batt.cn.spot.lfp_sci",
      "batt.cn.spot.iron_phosphate_sci", "batt.cn.spot.ncm_sci",
      "batt.cn.spot.lco_sci", "batt.cn.spot.lmo_sci",
      "cn.spot.nmp_east_china_sci"]),                       # NMP（主線擁有，共用欄）
    ("三、光伏矽",
     ["cn.idx.nbs_polysilicon",                                # 多晶矽旬報（主線擁有，共用欄；CNY/KG）
      "batt.cn.spot.polysilicon", "batt.cn.fut.gfex.polysilicon",
      "batt.cn.spot.metal_silicon", "batt.cn.fut.gfex.silicon",
      "batt.cn.fut.czce.glass"]),
]

# 工業級金投與電池級不是同規格，獨立成欄；2026-09-08 全部每日重疊 n=268、
# 中位差 -1.9438%，亦未過數值閘門。保留同為電池級的卓創補值與氫氧化鋰金投補值。
HISTORY_FILL: dict[str, list[str]] = {
    "batt.cn.spot.lithium_carbonate": ["batt.cn.spot.lithium_carbonate_sci"],
    "batt.cn.spot.lithium_hydroxide": ["batt.cn.spot.lithium_hydroxide_cngold"],
}

FAMILY: dict[str, str] = {
    "batt.cn.spot.lithium_carbonate": "★碳酸鋰",
    "batt.cn.spot.lithium_carbonate_cngold": "★碳酸鋰",
    "batt.cn.fut.gfex.lithium_carbonate": "★碳酸鋰",
    "batt.cn.spot.lithium_hydroxide": "氫氧化鋰",
    "batt.cn.spot.spodumene_sci": "鋰輝石",
    "batt.cn.spot.lfp": "磷酸鐵鋰", "batt.cn.idx.nbs_lfp": "磷酸鐵鋰", "batt.cn.spot.lfp_sci": "磷酸鐵鋰",
    "batt.cn.spot.iron_phosphate_sci": "磷酸鐵",
    "batt.cn.spot.ncm_sci": "三元材料",
    "batt.cn.spot.lco_sci": "鈷酸鋰",
    "batt.cn.spot.lmo_sci": "錳酸鋰",
    "cn.spot.nmp_east_china_sci": "NMP",
    "cn.idx.nbs_polysilicon": "多晶矽", "batt.cn.spot.polysilicon": "多晶矽",
    "batt.cn.fut.gfex.polysilicon": "多晶矽",
    "batt.cn.spot.metal_silicon": "工業矽", "batt.cn.fut.gfex.silicon": "工業矽",
}

SHORT: dict[str, str] = {
    "batt.cn.spot.lithium_carbonate": "碳酸鋰電池級",
    "batt.cn.spot.lithium_carbonate_cngold": "碳酸鋰工業級",
    "batt.cn.fut.gfex.lithium_carbonate": "碳酸鋰·廣期所近月",
    "batt.cn.spot.lithium_hydroxide": "氫氧化鋰電池級",
    "batt.cn.spot.cobalt": "電解鈷",
    "batt.cn.spot.nickel": "鎳",
    "batt.cn.fut.shfe.nickel": "鎳·上期所近月",
    "batt.cn.spot.electrolytic_manganese": "電解錳",
    "batt.cn.spot.lfp": "磷酸鐵鋰普通動力型",
    "batt.cn.idx.nbs_lfp": "磷酸鐵鋰普通動力型（旬均）·中國EXW",
    "cn.idx.nbs_polysilicon": "多晶矽致密料（旬均，CNY/KG）·中國EXW",
    "batt.cn.spot.polysilicon": "多晶矽",
    "batt.cn.fut.gfex.polysilicon": "多晶矽·廣期所近月",
    "batt.cn.spot.metal_silicon": "金屬矽／工業矽",
    "batt.cn.fut.gfex.silicon": "工業矽·廣期所近月",
    "batt.cn.fut.czce.glass": "浮法玻璃·鄭商所近月",
    # 卓創 sci99 companion／缺口補建（S5b）
    "batt.cn.spot.spodumene_sci": "鋰輝石6.0%（到岸價）·中國CIF",
    "batt.cn.spot.iron_phosphate_sci": "磷酸鐵新月長協價（本網觀察）·中國EXW",
    "batt.cn.spot.ncm_sci": "三元材料NCM（全國市場周均價）·中國EXW",
    "batt.cn.spot.lfp_sci": "磷酸鐵鋰（全國市場周均價）·中國EXW",
    "batt.cn.spot.lco_sci": "鈷酸鋰（全國市場周均價）·中國EXW",
    "batt.cn.spot.lmo_sci": "錳酸鋰（全國市場周均價）·中國EXW",
    # 共用欄（主線擁有，見 catalogs._BATTERY_SHARED）
    "cn.spot.nmp_east_china_sci": "NMP（華東主流成交中點）·華東EXW",
}

EN: dict[str, str] = {
    "batt.cn.spot.lithium_carbonate": "Lithium Carbonate (Battery Grade)",
    "batt.cn.spot.lithium_carbonate_cngold": "Lithium Carbonate (Industrial Grade)",
    "batt.cn.fut.gfex.lithium_carbonate": "Lithium Carbonate (Futures)",
    "batt.cn.spot.lithium_hydroxide": "Lithium Hydroxide (Battery Grade)",
    "batt.cn.spot.cobalt": "Cobalt (Electrolytic)",
    "batt.cn.spot.nickel": "Nickel",
    "batt.cn.fut.shfe.nickel": "Nickel (Futures)",
    "batt.cn.spot.electrolytic_manganese": "Electrolytic Manganese",
    "batt.cn.spot.lfp": "Lithium Iron Phosphate (LFP)",
    "batt.cn.idx.nbs_lfp": "Lithium Iron Phosphate (LFP, NBS)",
    "cn.idx.nbs_polysilicon": "Polysilicon (dense chunk, NBS)",
    "batt.cn.spot.polysilicon": "Polysilicon",
    "batt.cn.fut.gfex.polysilicon": "Polysilicon (Futures)",
    "batt.cn.spot.metal_silicon": "Metal/Industrial Silicon",
    "batt.cn.fut.gfex.silicon": "Industrial Silicon (Futures)",
    "batt.cn.fut.czce.glass": "Float Glass (Futures)",
    "batt.cn.spot.spodumene_sci": "Spodumene 6.0% (CIF China)",
    "batt.cn.spot.iron_phosphate_sci": "Iron Phosphate",
    "batt.cn.spot.ncm_sci": "Ternary Material (NCM)",
    "batt.cn.spot.lfp_sci": "Lithium Iron Phosphate (LFP, weekly)",
    "batt.cn.spot.lco_sci": "Lithium Cobalt Oxide (LCO)",
    "batt.cn.spot.lmo_sci": "Lithium Manganate (LMO)",
    "cn.spot.nmp_east_china_sci": "NMP (East China)",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 鋰電光伏 — 說明", "",
        "• 獨立於主線／油脂／煤化工／氯鹼／化肥目錄；總覽與各分類分頁皆為 CNY/MT，總覽另列 USD/MT"
        "（以當日 USDCNY 換算）。",
        f"• 分頁：三個產品分類（鋰鈷鎳／正極材料／光伏矽）。最左欄=日期（{axis}），其餘每欄=一個產品。",
        "• 各分頁第 3 列＝產品，第 4 列（凍結）＝產地／條件；總覽亦有此欄。",
        "• 格子＝該日的報價；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，"
        "旬報在 11 天內以最近一筆延續，超過即留空。",
        "• 多晶矽致密料（國統局旬報，共用欄）單位為 CNY/**KG**，與本分頁其餘 CNY/MT 欄不同單位"
        "（原始值直接顯示，未換算——與獨立查詢該序列所見數字一致，比價時務必留意，較鄰欄小兩個數量級屬正常）。",
        "• 共用欄：多晶矽旬報（主線擁有，見上）——本欄同時被主線／鋰電兩本書的『更新價格』按鈕各抓一次。",
        "• 產地／條件寫法：中國EXW＝全國口徑（生意社基準價、金投全國參考價、國統局旬均）；期貨欄標交易所近月。",
        "• 碳酸鋰電池級與工業級分欄：牌號不同不可互補。電池級保留同牌號卓創早間提示歷史；"
        "氫氧化鋰保留同牌號金投歷史。磷酸鐵鋰與國統局旬均／卓創周評維持獨立成欄。",
        "• S5b（2026-09-06）已用卓創 sci99 早間提示／本網觀察／周評補上碳酸鋰現貨companion、磷酸鐵、"
        "鋰輝石6.0%CIF中國到岸價（USD/MT，本分頁唯一美元欄）、三元材料、鈷酸鋰、錳酸鋰，以及磷酸鐵鋰的"
        "周評口徑companion；另借用主線 NMP（cn.spot.nmp_east_china_sci）為本書共用欄。",
        "• 目前仍無免費來源、故未建欄的品項：氯化鋰、鎳鹽／硫酸鎳／硫酸鈷、六氟磷酸鋰、電解液、PVDF、"
        "負極材料、隔膜、多晶矽／工業矽／矽片的卓創口徑companion（本網觀察欄200字內純敘述無數字）、"
        "電池片／組件（卓創有數字但單位為元/瓦，非本書 CNY/MT 慣例）、光伏玻璃（sci99 slug 死連結）、"
        "氫氣（卓創早間提示為元/立方米體積單位且為預測語氣，不併入 CNY/MT／CNY/KG 慣例）——待日後找到"
        "免費源或可換算單位再補上。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --book battery` 產生（--window 可調），資料庫更新後可一鍵重生。",
    ]


# USD-native series: the value is already USD/MT — export.build_book_catalog derives the CNY
# column as USD × as-of USDCNY instead of dividing (fertilizer/coalchem precedent).
USD_NATIVE: frozenset[str] = frozenset({"batt.cn.spot.spodumene_sci"})


@dataclass(frozen=True)
class _BatteryView:
    key_mode: str = "full"
    sheet_unit: str = "CNY/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 鋰電光伏"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    en: dict = None
    history_fill: dict = None
    usd_native: frozenset = USD_NATIVE

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _BatteryView(tree=TREE, sheet_only=[], short=SHORT, family=FAMILY, en=EN,
                    history_fill=HISTORY_FILL)
