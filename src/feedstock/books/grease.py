"""油脂化工 (oleochemicals) book: SCOPE + VIEW for export.build_book_catalog.

TREE/HISTORY_FILL/SHEET_ONLY/FAMILY/SHORT and the legend text moved verbatim out of
export.py's GREASE_* module constants and `_grease_legend` (S0 registry refactor,
2026-09-06) — export.py keeps `GREASE_TREE = books.grease.TREE` etc. as re-export aliases
so every existing test/import keeps working unchanged. All columns are USD/MT; suffix =
series_key minus the "grease." prefix."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("grease")

# Star-families group one product's several vantages (World Bank int'l price vs Korea
# customs CIF vs 生意社 China spot). The SE-Asia origin FOBs are filed under their own
# product category (so the 總覽 groups each by product, next to its WB/韓 vantages), AND
# still collected together on a retained 東南亞產地FOB sheet for the regional basis-ladder
# view (SHEET_ONLY, sheets only).
TREE: list[tuple[str, list[str]]] = [
    ("一、大宗油脂",
     ["my.cpo_local", "cn.fut.palm_oil", "intl.palm_oil", "intl.palm_oil_cif_rotterdam", "cn.palm_oil", "id.cpo_fob",
      "id.cpo_reference", "th.cpo_fob", "my.rbd_olein_local", "my.rbd_olein_fob", "my.rbd_olein_fob_lz",
      "id.rbd_palm_fob", "my.pk_local", "my.cpko_local", "my.rbd_pko_fob",
      "intl.palm_kernel_oil", "intl.pko_cif_rotterdam", "kr.pko_refined", "id.pko_fob", "my.pko_fob", "my.pke_fob",
      "intl.coconut_oil", "ph.cno_millgate", "intl.cno_cif_rotterdam", "intl.cno_cif_rotterdam_daily", "ph.copra",
      "cn.fut.soybean_oil", "intl.soybean_oil", "cn.soybean_oil",
      "cn.fut.rapeseed_oil", "cn.rapeseed_oil"]),
    ("二、脂肪酸／棕櫚提煉",
     ["kr.stearic_acid", "cn.stearic_acid", "id.stearic_acid_fob", "kr.oleic_acid", "cn.oleic_acid", "cn.oleic_acid_sciw", "cn.oleic_acid_pko",
      "id.oleic_acid_fob", "cn.palmitic_acid", "cn.palmitic_acid_sciw", "my.pfad_fob", "my.palm_fatty_acid_fob", "id.pfad_fob",
      "kr.acidified_oil", "my.rbd_stearin_local", "my.rbd_stearin_fob", "my.rbd_stearin_fob_lz", "kr.palm_stearin",
      "kr.hydrogenated_palm", "my.hydrogenated_palm_fob"]),
    ("三、甘油／脂肪醇",
     ["kr.glycerin_refined", "cn.glycerin_95_east_sci", "cn.glycerin_995_east_sci", "cn.glycerin_995_south_sci",
      "cn.glycerin_usp_cnf", "cn.glycerin_995_cif_sci", "id.glycerin_refined_fob", "my.glycerin_refined_fob",
      "kr.glycerin_crude", "cn.glycerin_80_cnf", "id.glycerin_crude_fob", "my.glycerin_crude_fob",
      "kr.fatty_alcohol_c12", "cn.fatty_alcohol_c1214", "id.fatty_alcohol_fob", "my.fatty_alcohol_fob"]),
    ("四、表面活性劑",
     ["cn.las_surfactant_sci", "cn.lauric_acid", "cn.lauric_acid_cif_sci", "cn.monoglyceride", "cn.monoglyceride_sciw", "kr.las_surfactant", "cn.aes_surfactant", "cn.aes_surfactant_sci", "kr.soap_noodles", "cn.soap_noodles", "cn.soap_noodles_sciw",
      "my.soap_noodles_fob", "cn.epoxidized_soybean_oil", "cn.epoxidized_soybean_oil_sci"]),
    ("五、脂肪胺／金屬皂",
     ["kr.fatty_amine", "cn.fatty_amine", "kr.zinc_stearate"]),
]
# 油脂 spines and the 卓创 archives behind them (2026-09-03): same setdefault merge as
# HISTORY_FILL, gated by the overlap check — a fill whose level disagrees with its spine
# is listed in TREE as its own basis column instead.
HISTORY_FILL: dict[str, list[str]] = {
    "cn.stearic_acid": ["cn.stearic_acid_sci"],
    "cn.fatty_alcohol_c1214": ["cn.fatty_alcohol_c1214_sci"],
    "cn.lauric_acid": ["cn.lauric_acid_sci"],
    "cn.fatty_amine": ["cn.fatty_amine_sciw"],
}
# Sheet-only (NOT in the 總覽): the regional grouping of every SE-Asia origin FOB, one
# sheet so the 產地→CIF→中國 basis ladder stays viewable in one place.
SHEET_ONLY: list[tuple[str, list[str]]] = [
    ("東南亞產地 FOB（海關月度出口）",
     ["id.cpo_fob", "id.cpo_reference", "th.cpo_fob", "id.rbd_palm_fob",
      "id.pko_fob", "my.pko_fob", "id.pfad_fob", "id.stearic_acid_fob",
      "id.oleic_acid_fob", "id.fatty_alcohol_fob", "my.fatty_alcohol_fob",
      "id.glycerin_refined_fob", "id.glycerin_crude_fob", "my.glycerin_refined_fob",
      "my.glycerin_crude_fob", "my.soap_noodles_fob"]),
]
FAMILY = {
    "intl.palm_oil": "★棕榈油CPO", "cn.palm_oil": "★棕榈油CPO",
    "intl.palm_kernel_oil": "★棕榈仁油PKO", "kr.pko_refined": "★棕榈仁油PKO",
    "intl.soybean_oil": "★大豆油SBO", "cn.soybean_oil": "★大豆油SBO",
    "kr.oleic_acid": "★油酸", "cn.oleic_acid": "★油酸",
    "intl.coconut_oil": "★椰子油CNO", "kr.fatty_alcohol_c12": "★脂肪醇FA",
    "kr.las_surfactant": "表面活性劑", "cn.aes_surfactant": "表面活性劑",
    # 產地 FOB 分頁：與 World Bank/韓國 CIF 同族並列，看產地→下游的基差階梯。
    "id.cpo_fob": "★棕榈油CPO", "th.cpo_fob": "★棕榈油CPO", "id.cpo_reference": "★棕榈油CPO",
    "my.cpo_local": "★棕榈油CPO",
    "id.pko_fob": "★棕榈仁油PKO", "my.pko_fob": "★棕榈仁油PKO",
    "id.oleic_acid_fob": "★油酸",
    "id.fatty_alcohol_fob": "脂肪醇FOB", "my.fatty_alcohol_fob": "脂肪醇FOB",
    "kr.glycerin_refined": "★精甘油", "id.glycerin_refined_fob": "★精甘油",
    "my.glycerin_refined_fob": "★精甘油",
    "kr.glycerin_crude": "★粗甘油", "id.glycerin_crude_fob": "★粗甘油",
    "my.glycerin_crude_fob": "★粗甘油",
    "cn.glycerin_usp_cnf": "★精甘油", "cn.glycerin_80_cnf": "★粗甘油",
    "cn.glycerin_95_east_sci": "★精甘油", "cn.glycerin_995_east_sci": "★精甘油",
    "cn.glycerin_995_south_sci": "★精甘油", "cn.glycerin_995_cif_sci": "★精甘油",
    "kr.hydrogenated_palm": "★硬化棕榈", "my.hydrogenated_palm_fob": "★硬化棕榈",
    # 日頻補強（2026-09-02）：期貨結算與 MPOB 官方日度，與同產品的月度視角並列。
    "cn.fut.palm_oil": "★棕榈油CPO", "cn.fut.soybean_oil": "★大豆油SBO",
    "cn.fut.rapeseed_oil": "★菜籽油RSO", "cn.rapeseed_oil": "★菜籽油RSO",
    "my.cpko_local": "★棕榈仁油PKO", "my.rbd_pko_fob": "★棕榈仁油PKO",
    "my.rbd_olein_local": "★RBD軟脂", "my.rbd_olein_fob": "★RBD軟脂", "my.rbd_olein_fob_lz": "★RBD軟脂",
    "my.rbd_stearin_local": "★RBD硬脂", "my.rbd_stearin_fob": "★RBD硬脂", "my.rbd_stearin_fob_lz": "★RBD硬脂",
    "my.pfad_fob": "★PFAD", "id.pfad_fob": "★PFAD",
    "cn.las_surfactant": "表面活性劑",
    "ph.cno_millgate": "★椰子油CNO", "intl.cno_cif_rotterdam": "★椰子油CNO",
    "intl.palm_oil_cif_rotterdam": "★棕榈油CPO",
    "intl.cno_cif_rotterdam_daily": "★椰子油CNO",
    "intl.pko_cif_rotterdam": "★棕榈仁油PKO",
    "my.palm_fatty_acid_fob": "★PFAD",
    # 同族 codes for the rows that had none (user request 2026-09-03), house style: ★ where
    # a product has several vantages, bare trade acronym otherwise.
    "id.rbd_palm_fob": "RBDPO",
    "my.pk_local": "PK",
    "my.pke_fob": "PKE",
    "ph.copra": "Copra",
    "kr.stearic_acid": "★硬脂酸SA",
    "id.stearic_acid_fob": "★硬脂酸SA",
    "cn.palmitic_acid": "★棕榈酸PA",
    "kr.acidified_oil": "AO",
    "kr.palm_stearin": "★RBD硬脂",
    "kr.soap_noodles": "★皂粒SN",
    "my.soap_noodles_fob": "★皂粒SN",
    "cn.epoxidized_soybean_oil": "★環氧大豆油ESBO",
    "kr.fatty_amine": "★脂肪胺",
    "kr.zinc_stearate": "ZnSt",
    "cn.stearic_acid": "★硬脂酸SA",
    "cn.oleic_acid_pko": "★油酸",
    "cn.fatty_alcohol_c1214": "★脂肪醇FA",
    "cn.soap_noodles": "★皂粒SN",
    "cn.fatty_amine": "★脂肪胺",
    "cn.lauric_acid": "LA", "cn.lauric_acid_cif_sci": "LA", "cn.monoglyceride": "GMS",
    "cn.epoxidized_soybean_oil_sci": "★環氧大豆油ESBO",
    "cn.las_surfactant_sci": "表面活性劑",
    "cn.aes_surfactant_sci": "表面活性劑",
    "cn.oleic_acid_sciw": "★油酸",
    "cn.palmitic_acid_sciw": "★棕榈酸PA",
    "cn.monoglyceride_sciw": "GMS",
    "cn.soap_noodles_sciw": "★皂粒SN",
}
SHORT = {
    "intl.palm_oil": "棕榈油·WB", "cn.palm_oil": "棕榈油·中國",
    "intl.palm_kernel_oil": "棕榈仁油·WB", "kr.pko_refined": "棕榈仁油·韓CIF",
    "intl.coconut_oil": "椰子油·WB", "intl.soybean_oil": "大豆油·WB",
    "cn.soybean_oil": "大豆油·中國",
    "kr.stearic_acid": "硬脂酸·韓CIF", "kr.oleic_acid": "油酸·韓CIF", "cn.oleic_acid": "油酸·中國",
    "cn.palmitic_acid": "棕榈酸·中國", "kr.acidified_oil": "酸化油·韓關",
    "kr.palm_stearin": "棕榈硬脂·韓CIF", "kr.hydrogenated_palm": "硬化棕榈·韓CIF",
    "kr.glycerin_refined": "精甘油·韓CIF", "kr.glycerin_crude": "粗甘油·韓關",
    "cn.glycerin_usp_cnf": "甘油USP·東南亞CNF", "cn.glycerin_80_cnf": "甘油80%·東南亞CNF",
    "cn.glycerin_95_east_sci": "甘油95%散水·華東自提", "cn.glycerin_995_east_sci": "甘油99.5%散水·華東自提",
    "cn.glycerin_995_south_sci": "甘油99.5%散水·華南自提", "cn.glycerin_995_cif_sci": "甘油99.5%液袋·東南亞CIF",
    "kr.fatty_alcohol_c12": "脂肪醇C12·韓CIF",
    "kr.las_surfactant": "LAS·韓FOB", "cn.aes_surfactant": "AES·中國",
    "kr.soap_noodles": "皂粒·韓CIF", "cn.epoxidized_soybean_oil": "環氧大豆油·中國",
    "kr.fatty_amine": "脂肪胺·韓CIF", "kr.zinc_stearate": "硬脂酸鋅·韓關",
    "my.cpo_local": "棕榈油·馬官方日度",
    "id.cpo_fob": "棕榈油·印尼FOB", "th.cpo_fob": "棕榈油·泰FOB",
    "id.cpo_reference": "棕榈油·印尼官方", "id.rbd_palm_fob": "精煉棕榈·印尼FOB",
    "id.pko_fob": "棕榈仁油·印尼FOB", "my.pko_fob": "棕榈仁油·馬FOB",
    "id.pfad_fob": "PFAD·印尼FOB", "id.stearic_acid_fob": "硬脂酸·印尼FOB",
    "id.oleic_acid_fob": "油酸·印尼FOB", "id.fatty_alcohol_fob": "脂肪醇·印尼FOB",
    "my.fatty_alcohol_fob": "脂肪醇·馬FOB", "id.glycerin_refined_fob": "精甘油·印尼FOB",
    "id.glycerin_crude_fob": "粗甘油·印尼FOB", "my.glycerin_refined_fob": "精甘油·馬FOB",
    "my.glycerin_crude_fob": "粗甘油·馬FOB", "my.soap_noodles_fob": "皂粒·馬FOB",
    "my.hydrogenated_palm_fob": "硬化棕榈·馬FOB",
    # 日頻補強（2026-09-02）
    "cn.fut.palm_oil": "棕榈油·大商所期貨", "cn.fut.soybean_oil": "豆油·大商所期貨",
    "cn.fut.rapeseed_oil": "菜籽油·鄭商所期貨", "cn.rapeseed_oil": "菜籽油·中國",
    "cn.las_surfactant": "LAS·中國",
    "my.pk_local": "棕榈仁·馬官方日度", "my.cpko_local": "棕榈仁油·馬官方日度",
    "my.rbd_olein_local": "RBD軟脂·馬官方日度", "my.rbd_stearin_local": "RBD硬脂·馬官方日度",
    "my.rbd_olein_fob": "RBD軟脂·馬官方FOB", "my.rbd_stearin_fob": "RBD硬脂·馬官方FOB",
    "my.rbd_olein_fob_lz": "棕榈液油·隆众馬FOB", "my.rbd_stearin_fob_lz": "棕榈硬脂·隆众馬FOB",
    "my.pfad_fob": "PFAD·馬官方FOB", "my.rbd_pko_fob": "RBD棕榈仁油·馬官方FOB",
    "my.pke_fob": "棕榈仁粕·馬官方FOB",
    "ph.cno_millgate": "椰子油·菲廠價", "intl.cno_cif_rotterdam": "椰子油·CIF鹿特丹",
    "ph.copra": "椰乾·菲國內",
    "intl.palm_oil_cif_rotterdam": "棕榈油·CIF鹿特丹", "intl.cno_cif_rotterdam_daily": "椰子油·CIF鹿特丹日",
    "intl.pko_cif_rotterdam": "棕榈仁油·CIF鹿特丹", "my.palm_fatty_acid_fob": "棕榈脂肪酸·馬FOB",
    "cn.stearic_acid": "硬脂酸·中國", "cn.oleic_acid_pko": "棕榈仁油酸·中國",
    "cn.fatty_alcohol_c1214": "脂肪醇C12-14·中國", "cn.soap_noodles": "皂粒·中國",
    "cn.fatty_amine": "脂肪胺·中國", "cn.lauric_acid": "月桂酸·中國", "cn.lauric_acid_cif_sci": "月桂酸·CIF中國卓創", "cn.monoglyceride": "單甘酯·中國",
    "cn.epoxidized_soybean_oil_sci": "環氧大豆油·華東卓創",
    "cn.las_surfactant_sci": "LAS·華東卓創",
    "cn.aes_surfactant_sci": "AES·華東卓創",
    "cn.oleic_acid_sciw": "豆油酸·卓創周",
    "cn.palmitic_acid_sciw": "棕榈酸·華東卓創周",
    "cn.monoglyceride_sciw": "單甘酯·華東卓創周",
    "cn.soap_noodles_sciw": "皂粒78%·華東卓創周",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 油脂化工 — 說明", "",
        "• 獨立於主線產品目錄；全欄統一 USD/MT。★=同一產品的多個視角（國際/海關/中國）。",
        f"• 分頁：五個產品分類＋『東南亞產地FOB』彙總頁。最左欄=日期（{axis}），其餘每欄=一個產品視角；"
        "各欄第 3 列＝產品，第 4 列（凍結）＝產地／條件（印尼FOB／馬來西亞FOB／韓國CIF／鹿特丹CIF／中國EXW…），總覽亦有此欄。",
        "• 產地／條件寫法＝產地＋交易條件（中國EXW、華東EXW、印尼FOB、韓國CIF、鹿特丹CIF、馬來西亞DAP、大商所期貨），"
        "  不寫發布機構（發布機構見「來源」欄）；牌號寫在產品名。「韓國CIF／FOB」＝該序列依當月主流向自動取進口或出口單價。",
        "  東南亞產地 FOB 已同時歸入其產品分類（大宗油脂/脂肪酸/甘油醇/表面活性劑），彙總頁供基差階梯對照。",
        "• 格子＝該日的報價 USD/MT；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，",
        "  周評在 7 天內、月度序列（海關、Comtrade、World Bank、生意社月板）在 31 天內以最近一筆延續，超過即留空。",
        "• 灰色斜體＝沿用值（2026-09-05 起）：MPOB 官方 FOB（RBD 軟脂／硬脂、PFAD、RBD 棕櫚仁油、棕櫚仁粕）只在有成交日",
        "  刊登，空白日以最後成交價延續至多 7 天；生意社月板點在下一月板缺席時可延續到第 61 天。算均價時可依字體排除。",
        "• 三層來源（皆免費、已逐一與行情核對，2026-08-28）：",
        "  ── World Bank Pink Sheet 官方月度（棕榈油 1960 起、棕榈仁油 1996 起，唯一免費深史）：產地／條件標其報價口徑"
        "     （棕榈油 馬來西亞BMD期貨、棕榈仁油／椰子油 鹿特丹CIF、大豆油 荷蘭FOB）。",
        "  ── 韓國CIF／韓國FOB＝韓國關稅廳 HSK-10 月度海關單價（2000 起，多數 product-specific）。",
        "  ── 中國EXW＝生意社 100ppi 基准价（CNY，按當日 USDCNY 換算 USD/MT）；華東EXW／華南EXW＝卓創地區市場價。",
        "  ── 大商所期貨／鄭商所期貨＝棕榈油 p、豆油 y、菜籽油 OI 主力連續結算價（新浪免費 K 線，2007 起）。",
        "  ── 馬來西亞DAP／馬來西亞EXW／馬來西亞FOB（MPOB 官方日度）：CPO、CPKO、RBD 軟脂/硬脂為 Local Delivered（馬國內送達買方，含內陸運費，",
        "     非 EXW；Incoterm 以 DAP 表示），棕榈仁為 Ex-Mill（＝馬來西亞EXW），以上皆本地 RM；另有",
        "     RBD 軟脂/硬脂/PFAD/RBD PKO/PKE（出口 FOB USD），2015 起——油脂化工原料鏈的日頻領先指標。",
        "  ── 菲律賓EXW／鹿特丹CIF＝ICC 國際椰子共同體週報（週六定價，只給最新一週，逐週累積）：",
        "     椰子油菲律賓廠價、椰子油 CIF 鹿特丹賣方、椰乾——月桂鏈的國際基準。",
        "  ── 印尼FOB／馬來西亞FOB／泰國FOB＝馬/印尼/泰海關月度出口單價（UN Comtrade，產地離岸價，",
        "     2010-2013 起），位在其他所有源的上游；印尼參考價＝Kemendag 官方 CPO 參考價（設出口稅用）；",
        "     馬來西亞DAP＝MPOB 官方 CPO Local Delivered 實體現貨（RM/MT，日度 2008 起，按 USDMYR 換算）。",
        "• 口徑不同（產地 FOB < 進口 CIF < 中國域內含稅），同族並列比趨勢與基差階梯、不比絕對價差。",
        "• 免費天花板（未建）：月桂酸/單甘酯/二聚酸/工業級混合油——HS6 籃子污染、生意社無板、",
        "  國際指數無；油酸酰胺韓碼籃子污染嚴重故未建。椰子油/棕榈仁油可作月桂鏈原料代理。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --grease` 產生（--window 可調），資料庫更新後可一鍵重生。",
    ]


@dataclass(frozen=True)
class _GreaseView:
    key_mode: str = "suffix"
    sheet_unit: str = "USD/MT"
    overview_style: str = "usd_only"
    title: str = "Feedstock 油脂化工"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    history_fill: dict = None

    @property
    def en(self):
        from .. import export
        return export.EN_OVERRIDE

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _GreaseView(tree=TREE, sheet_only=SHEET_ONLY, short=SHORT, family=FAMILY,
                   history_fill=HISTORY_FILL)
