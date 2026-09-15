"""煤化工 (coal chemicals) book: SCOPE + VIEW for export.build_book_catalog.

TREE/HISTORY_FILL/FAMILY/SHORT/EN and the legend text moved verbatim out of export.py's
COAL_* module constants and `_coalchem_legend` (S0 registry refactor, 2026-09-06) —
export.py keeps `COAL_TREE = books.coalchem.TREE` etc. as re-export aliases so every
existing test/import keeps working unchanged. Everything on this book is CNY/MT (this
desk's own currency); USD/MT rides along on the 總覽 only, as a secondary as-of conversion.

No prefix trick: TREE lists FULL series keys — both this book's own coal.* series and the
mainline series it reuses unchanged (catalogs.COAL_SHARED, i.e. SCOPE.shared) — so the
column-key -> series_key mapping is the identity everywhere (unlike the mainline/grease
"cn.spot."+k / "grease."+k prefix convention)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("coalchem")

TREE: list[tuple[str, list[str]]] = [
    ("一、煤炭",
     ["coal.cn.idx.cctd_bohai_5500", "coal.cn.spot.thermal_coal_sci", "coal.cn.idx.nbs_anthracite",
      "coal.cn.fut.dce.coking_coal", "coal.cn.idx.nbs_coking_coal", "coal.cn.spot.coking_coal_ppi",
      "coal.cn.spot.coking_coal_sci",
      # World Bank Pink Sheet 國際煤炭基準（USD-native，S1d，2026-09-06 自主線目錄移入）
      "coal.intl.wb.coal_australia", "coal.intl.wb.coal_south_africa"]),
    ("二、煤焦化",
     ["coal.cn.fut.dce.coke", "coal.cn.idx.nbs_coke", "coal.cn.spot.coke_ppi", "coal.cn.spot.coke_sci",
      "coal.cn.spot.semi_coke_sci", "coal.cn.spot.crude_benzene_cngold",
      "coal.cn.spot.ht_coal_tar_cngold", "coal.cn.spot.mt_coal_tar_sci",
      "coal.cn.spot.ammonium_sulfate_cngold", "coal.cn.spot.ammonium_sulfate_sci"]),
    ("三、粗苯精製",
     ["coal.cn.spot.hydro_benzene_cngold", "cn.spot.toluene", "cn.spot.mixed_xylene",
      "coal.cn.spot.heavy_benzol_sci", "cn.spot.ma", "coal.cn.spot.maleic_anhydride_sci"]),
    ("四、煤焦油深加工",
     ["coal.cn.spot.coal_tar_pitch_sci", "coal.cn.spot.industrial_naphthalene_sci",
      "coal.cn.spot.refined_naphthalene_ppi", "coal.cn.spot.refined_naphthalene_sci",
      "coal.cn.spot.beta_naphthol_sci", "cn.spot.pa",
      "coal.cn.spot.anthracene_oil_sci", "coal.cn.spot.wash_oil_sci", "coal.cn.spot.carbolic_oil_sci",
      "coal.cn.spot.light_oil_sci"]),   # 粗酚: 卓創有欄無報價 (2026-09-05) → 說明頁 無免費來源
    ("五、甲醇及下游",
     ["cn.fut.czce.methanol", "cn.spot.methanol", "coal.cn.idx.nbs_methanol",
      "coal.cn.spot.formaldehyde_cngold", "coal.cn.spot.formaldehyde_sci",
      "coal.cn.spot.dme_ppi", "coal.cn.spot.dme_sci",
      "coal.cn.spot.methylal_ppi", "coal.cn.spot.methylal_sci", "coal.cn.spot.dcm_cngold",
      "coal.cn.spot.dichloropropane_sci", "coal.cn.spot.chloroform_cngold",
      "coal.cn.spot.paraformaldehyde_cngold", "coal.cn.spot.paraformaldehyde_sci",
      "coal.cn.spot.hexamine_sci", "coal.cn.spot.pentaerythritol_sci"]),
    # 蒽油／高溫煤焦油 repeat here on purpose (user's product list places them in both the
    # coal-tar chain and the carbon-black feedstock view) — the same series_key appears on
    # two sheets; export._category_sheet's per-sheet `present` filter tolerates that fine,
    # and the overview dedupes so the product still gets exactly one 總覽 row.
    ("六、炭黑及原料",
     ["coal.cn.spot.carbon_black_cngold", "coal.cn.spot.carbon_black_sci",
      "coal.cn.spot.anthracene_oil_sci", "coal.cn.spot.ht_coal_tar_cngold"]),
]
# Spine -> free archives behind it, finalised by the S3/S4 overlap gate (|median diff| <= 1.5%
# => merge as a fill here; a wider gap kept the archive as its own TREE column instead — see
# the fill-vs-column split recorded in legend_lines). A spine whose only archives failed the
# gate has no entry left in this dict (煉焦煤/焦炭 futures, 甲醇 NBS, 精萘, 甲醛 卓創, 二甲醚,
# 甲縮醛, 多聚甲醛, 炭黑 卓創 all moved out to their own columns instead).
HISTORY_FILL: dict[str, list[str]] = {
    "coal.cn.idx.cctd_bohai_5500": ["coal.cn.idx.nbs_thermal_5500", "coal.cn.spot.thermal_coal_ppi"],
    "coal.cn.idx.nbs_anthracite": ["coal.cn.spot.anthracite_sci"],
    "coal.cn.spot.crude_benzene_cngold": ["coal.cn.spot.crude_benzene_sci"],
    "coal.cn.spot.ht_coal_tar_cngold": ["coal.cn.spot.ht_coal_tar_sci"],
    "coal.cn.spot.ammonium_sulfate_cngold": ["coal.cn.spot.ammonium_sulfate_ppi"],
    # 甲醇現貨 is now the real 生意社 脊柱 cn.spot.methanol (feedstock.generated.toml) —
    # 金投 backs it up (卓創 甲醇 12608 summaries carry no numbers; 國統局旬報 failed the
    # gate at -5.7% and became its own column instead); no coal.cn.spot.methanol_ppi (it
    # would re-scrape the same 生意社 board as the spine itself).
    "cn.spot.methanol": ["coal.cn.spot.methanol_cngold"],
    "coal.cn.spot.formaldehyde_cngold": ["coal.cn.spot.formaldehyde_ppi"],
    "coal.cn.spot.dcm_cngold": ["coal.cn.spot.dcm_ppi", "coal.cn.spot.dcm_sci"],
    "coal.cn.spot.chloroform_cngold": ["coal.cn.spot.chloroform_ppi", "coal.cn.spot.chloroform_sci"],
    "coal.cn.spot.carbon_black_cngold": ["coal.cn.spot.carbon_black_ppi"],
    # The four shared 生意社 spines each get their 金投 column as a fill (SCOPE.shared lists
    # both the spine and its *_cngold column; only the spine is a TREE column). 順酐's
    # 卓創液酐欄 (maleic_anhydride_sci) failed the gate at -7% and is its own column instead.
    "cn.spot.toluene": ["cn.spot.toluene_cngold"],
    "cn.spot.mixed_xylene": ["cn.spot.mixed_xylene_cngold"],
    "cn.spot.pa": ["cn.spot.pa_cngold"],
    "cn.spot.ma": ["cn.spot.ma_cngold"],
}
# 同族 stars mirror the mainline convention: a family gets a star when it pairs a futures
# spine with spot vantages (煉焦煤/焦炭/甲醇); a family of spot-only vantages (動力煤, 硫酸銨,
# 順酐, 精萘, 甲醛, 二甲醚, 甲縮醛, 多聚甲醛, 炭黑) stays unstarred, like mainline 聚乙烯PE/二醇EG.
FAMILY: dict[str, str] = {
    "coal.cn.idx.cctd_bohai_5500": "動力煤", "coal.cn.spot.thermal_coal_sci": "動力煤",
    "coal.cn.fut.dce.coking_coal": "★煉焦煤", "coal.cn.idx.nbs_coking_coal": "★煉焦煤",
    "coal.cn.spot.coking_coal_ppi": "★煉焦煤", "coal.cn.spot.coking_coal_sci": "★煉焦煤",
    "coal.cn.fut.dce.coke": "★焦炭", "coal.cn.idx.nbs_coke": "★焦炭",
    "coal.cn.spot.coke_ppi": "★焦炭", "coal.cn.spot.coke_sci": "★焦炭",
    "coal.cn.spot.ammonium_sulfate_cngold": "硫酸銨", "coal.cn.spot.ammonium_sulfate_sci": "硫酸銨",
    # the 石油級 mainline spines stand in for the hydrogenated grades that have no free quote
    "cn.spot.toluene": "加氫甲苯代理", "cn.spot.mixed_xylene": "加氫二甲苯代理",
    "cn.spot.ma": "順酐", "coal.cn.spot.maleic_anhydride_sci": "順酐",
    "coal.cn.spot.refined_naphthalene_ppi": "精萘", "coal.cn.spot.refined_naphthalene_sci": "精萘",
    "cn.fut.czce.methanol": "★甲醇", "cn.spot.methanol": "★甲醇", "coal.cn.idx.nbs_methanol": "★甲醇",
    "coal.cn.spot.formaldehyde_cngold": "甲醛", "coal.cn.spot.formaldehyde_sci": "甲醛",
    "coal.cn.spot.dme_ppi": "二甲醚", "coal.cn.spot.dme_sci": "二甲醚",
    "coal.cn.spot.methylal_ppi": "甲縮醛", "coal.cn.spot.methylal_sci": "甲縮醛",
    "coal.cn.spot.paraformaldehyde_cngold": "多聚甲醛", "coal.cn.spot.paraformaldehyde_sci": "多聚甲醛",
    "coal.cn.spot.carbon_black_cngold": "炭黑", "coal.cn.spot.carbon_black_sci": "炭黑",
}
# World Bank Pink Sheet coal series: value_num is already USD/MT (monthly), not this book's
# native CNY — see export.build_book_catalog's usd_native branch (fertilizer book precedent).
USD_NATIVE: frozenset[str] = frozenset({
    "coal.intl.wb.coal_australia", "coal.intl.wb.coal_south_africa",
})
# SHORT = "產品·產地／條件" (the ·tail is row 4 / 總覽's 產地／條件 via export._basis).
# Conventions (plan "COAL_TREE" section): NBS 旬報 tail "國統局旬報"; CCTD tail "環渤海5500現貨";
# 卓創 tail "卓創"; 金投 tail "金投"; 生意社 tail "生意社"; the shared 甲苯/二甲苯 spines use a
# SINGLE ·separator with a parenthesised note — "甲苯·石油級（代理）" — because `_ov_name` (via
# `_strip_source`) only strips the LAST ·segment while `_basis`/`_grade` split on the FIRST: a
# second ·separator ("甲苯·石油級·代理") would leave a stray "·石油級" in the 總覽 產品 column.
# 順酐/苯酐 are now the shared 生意社 spines too, so their tail is "生意社" like every other
# 生意社-backed row, not "金投" (their 金投 columns are fills, not tree columns).
# Label = 產品·產地／條件. The ·tail is 產地＋交易條件 in the trade-desk style (中國EXW, 山東EXW,
# 環渤海FOB, 大商所期貨, 鄂爾多斯坑口, 榮信掛牌) and never names the publisher — the 來源 column does
# that. A bare label is a national China spot and falls back to 中國EXW; grades ride on the product
# (硫酸銨N20.5%, 炭黑N330); a （note） on the product shows on the sheets and is dropped in the 總覽.
SHORT: dict[str, str] = {
    "coal.cn.idx.cctd_bohai_5500": "動力煤·環渤海FOB",
    "coal.cn.spot.thermal_coal_sci": "動力煤Q5500·鄂爾多斯坑口",
    "coal.cn.idx.nbs_anthracite": "無煙煤洗中塊",
    "coal.cn.fut.dce.coking_coal": "焦煤·大商所期貨",
    "coal.cn.idx.nbs_coking_coal": "主焦煤",
    "coal.cn.spot.coking_coal_ppi": "煉焦煤",
    "coal.cn.spot.coking_coal_sci": "主焦煤·呂梁EXW",
    "coal.cn.fut.dce.coke": "焦炭·大商所期貨",
    "coal.cn.idx.nbs_coke": "準一級冶金焦",
    "coal.cn.spot.coke_ppi": "焦炭",
    "coal.cn.spot.coke_sci": "準一級乾熄焦·山西EXW",
    "coal.cn.spot.semi_coke_sci": "蘭炭中料·陝西EXW",
    "coal.cn.spot.crude_benzene_cngold": "粗苯加工用",
    "coal.cn.spot.ht_coal_tar_cngold": "高溫煤焦油",
    "coal.cn.spot.mt_coal_tar_sci": "中溫煤焦油·陝西EXW",
    "coal.cn.spot.ammonium_sulfate_cngold": "硫酸銨N20.5%",
    "coal.cn.spot.ammonium_sulfate_sci": "硫酸銨己內醯胺級·山東EXW",
    "coal.cn.spot.hydro_benzene_cngold": "加氫苯",
    "cn.spot.toluene": "甲苯",
    "cn.spot.mixed_xylene": "混二甲苯",
    "coal.cn.spot.heavy_benzol_sci": "重苯·榮信掛牌",
    "cn.spot.ma": "順酐",
    "coal.cn.spot.maleic_anhydride_sci": "順酐液酐·江浙EXW",
    "coal.cn.spot.coal_tar_pitch_sci": "煤瀝青",
    "coal.cn.spot.industrial_naphthalene_sci": "工業萘",
    "coal.cn.spot.refined_naphthalene_ppi": "精萘",
    "coal.cn.spot.refined_naphthalene_sci": "精萘（周評報盤）",
    "coal.cn.spot.beta_naphthol_sci": "2-萘酚",
    "cn.spot.pa": "苯酐",
    "coal.cn.spot.anthracene_oil_sci": "蒽油·山西EXW",
    "coal.cn.spot.wash_oil_sci": "洗油·山東EXW",
    "coal.cn.spot.carbolic_oil_sci": "酚油·山東EXW",
    "coal.cn.spot.light_oil_sci": "輕油·金源拍賣",
    "cn.fut.czce.methanol": "甲醇·鄭商所近月",
    "cn.spot.methanol": "甲醇現貨",
    "coal.cn.idx.nbs_methanol": "甲醇優等品",
    "coal.cn.spot.formaldehyde_cngold": "甲醛37%",
    "coal.cn.spot.formaldehyde_sci": "甲醛·山東EXW",
    "coal.cn.spot.dme_ppi": "二甲醚",
    "coal.cn.spot.dme_sci": "二甲醚·河南EXW",
    "coal.cn.spot.methylal_ppi": "甲縮醛",
    "coal.cn.spot.methylal_sci": "甲縮醛·山東EXW",
    "coal.cn.spot.dcm_cngold": "二氯甲烷優等品",
    "coal.cn.spot.dichloropropane_sci": "二氯丙烷·魯達EXW",
    "coal.cn.spot.chloroform_cngold": "三氯甲烷優等品",
    "coal.cn.spot.paraformaldehyde_cngold": "多聚甲醛96%",
    "coal.cn.spot.paraformaldehyde_sci": "多聚甲醛·華北EXW",
    "coal.cn.spot.hexamine_sci": "烏洛托品·華北EXW",
    "coal.cn.spot.pentaerythritol_sci": "季戊四醇95級·華東EXW",
    "coal.cn.spot.carbon_black_cngold": "炭黑N220",
    "coal.cn.spot.carbon_black_sci": "炭黑N330·山東EXW",
    "coal.intl.wb.coal_australia": "澳洲煤NEWC6000（月均）·澳洲FOB",
    "coal.intl.wb.coal_south_africa": "南非煤RB6000（月均）·南非FOB",
}
# English names, keyed by full series key — essential for the coal.* series (no mainline
# display_name to extract from until S3 seeds them); the shared cn.* keys are omitted
# where export._en_name already extracts their English from the mainline display_name
# (甲苯/混二甲苯/順酐), and given explicitly for 苯酐 (mainline display carries no English).
EN: dict[str, str] = {
    "coal.cn.idx.cctd_bohai_5500": "Thermal Coal 5500 (Bohai-Rim spot)",
    "coal.cn.spot.thermal_coal_sci": "Thermal Coal (Ordos Q5500 mine-mouth)",
    "coal.cn.idx.nbs_anthracite": "Anthracite (washed lump)",
    "coal.cn.fut.dce.coking_coal": "Coking Coal (DCE)",
    "coal.cn.idx.nbs_coking_coal": "Coking Coal (NBS 10-day)",
    "coal.cn.spot.coking_coal_ppi": "Coking Coal (SunSirs)",
    "coal.cn.spot.coking_coal_sci": "Coking Coal (SCI99)",
    "coal.cn.fut.dce.coke": "Coke (DCE)",
    "coal.cn.idx.nbs_coke": "Met Coke (NBS 10-day)",
    "coal.cn.spot.coke_ppi": "Coke (SunSirs)",
    "coal.cn.spot.coke_sci": "Coke (SCI99)",
    "coal.cn.spot.semi_coke_sci": "Semi-coke",
    "coal.cn.spot.crude_benzene_cngold": "Crude Benzene",
    "coal.cn.spot.ht_coal_tar_cngold": "High-Temperature Coal Tar",
    "coal.cn.spot.mt_coal_tar_sci": "Medium-Temperature Coal Tar",
    "coal.cn.spot.ammonium_sulfate_cngold": "Ammonium Sulfate",
    "coal.cn.spot.ammonium_sulfate_sci": "Ammonium Sulfate (caprolactam grade, Shandong)",
    "coal.cn.spot.hydro_benzene_cngold": "Hydrogenated Benzene",
    "coal.cn.spot.heavy_benzol_sci": "Heavy Benzol",
    "cn.spot.ma": "Maleic Anhydride",
    "coal.cn.spot.maleic_anhydride_sci": "Maleic Anhydride (molten, SCI99)",
    "coal.cn.spot.coal_tar_pitch_sci": "Coal Tar Pitch",
    "coal.cn.spot.industrial_naphthalene_sci": "Industrial Naphthalene",
    "coal.cn.spot.refined_naphthalene_ppi": "Refined Naphthalene",
    "coal.cn.spot.refined_naphthalene_sci": "Refined Naphthalene (SCI99)",
    "coal.cn.spot.beta_naphthol_sci": "2-Naphthol",
    "cn.spot.pa": "Phthalic Anhydride",
    "coal.cn.spot.anthracene_oil_sci": "Anthracene Oil",
    "coal.cn.spot.wash_oil_sci": "Wash Oil",
    "coal.cn.spot.carbolic_oil_sci": "Carbolic Oil",
    "coal.cn.spot.light_oil_sci": "Light Oil",
    "cn.fut.czce.methanol": "Methanol (Futures)",
    "cn.spot.methanol": "Methanol (spot)",
    "coal.cn.idx.nbs_methanol": "Methanol (NBS 10-day)",
    "coal.cn.spot.formaldehyde_cngold": "Formaldehyde",
    "coal.cn.spot.formaldehyde_sci": "Formaldehyde (SCI99)",
    "coal.cn.spot.dme_ppi": "Dimethyl Ether",
    "coal.cn.spot.dme_sci": "Dimethyl Ether (SCI99)",
    "coal.cn.spot.methylal_ppi": "Methylal",
    "coal.cn.spot.methylal_sci": "Methylal (SCI99)",
    "coal.cn.spot.dcm_cngold": "Dichloromethane",
    "coal.cn.spot.dichloropropane_sci": "Dichloropropane",
    "coal.cn.spot.chloroform_cngold": "Chloroform",
    "coal.cn.spot.paraformaldehyde_cngold": "Paraformaldehyde",
    "coal.cn.spot.paraformaldehyde_sci": "Paraformaldehyde (SCI99)",
    "coal.cn.spot.hexamine_sci": "Hexamine",
    "coal.cn.spot.pentaerythritol_sci": "Pentaerythritol",
    "coal.cn.spot.carbon_black_cngold": "Carbon Black",
    "coal.cn.spot.carbon_black_sci": "Carbon Black (N330, SCI99)",
    "coal.intl.wb.coal_australia": "Coal Australian Newcastle",
    "coal.intl.wb.coal_south_africa": "Coal South African Richards Bay",
}


def legend_lines(window_days: int, monthly: bool = False) -> list[str]:
    span = "全歷史" if window_days <= 0 else f"近 {window_days} 日"
    axis = f"每月一列（月末，{span}深史）" if monthly else f"每日一列（近→遠，{span}）"
    return [
        "Feedstock 煤化工 — 說明", "",
        "• 獨立於主線／油脂目錄；總覽與各分類分頁皆為 CNY/MT（本鏈報價慣例），總覽另列 USD/MT 供跨目錄比較"
        "（以當日 USDCNY 換算）。",
        f"• 分頁：六個產品分類（煤炭／煤焦化／粗苯精製／煤焦油深加工／甲醇及下游／炭黑及原料）。最左欄=日期"
        f"（{axis}），其餘每欄=一個產品；蒽油／高溫煤焦油同時列於「煤焦油深加工」與「炭黑及原料」（同一序列，兩處對照）。",
        "• 各分頁第 3 列＝產品，第 4 列（凍結）＝產地／條件；總覽亦有此欄。",
        "• 格子＝該日的報價 CNY/MT；沒開市就留空：週六／週日一律留空，日頻序列只在當天有觀測值時才填，"
        "周評在 7 天內、月度序列在 31 天內以最近一筆延續，超過即留空。",
        "• 旬報口徑：國統局（NBS）流通领域重要生产资料市场价格変动情况為每旬（上/中/下旬）發布一次的均價，"
        "頻率沿用既有的 I（不定期）代碼——未新增排班字母——並以序列設定 cap_days=11 讓其延續視窗比照",
        "  10 天一旬：期末日算起 11 天內視為當旬有效不加註記，第 12 天起留空；沒有設 cap_days 的 I 序列仍用",
        "  舊制的 31 天延續（與 W/M/Q 同一張表，_carry_cap）。",
        "• CCTD 環渤海 5500 現貨口徑：中国煤炭市场网首頁 Echarts 逐日數據，2018-08-01 起，日頻無延續。",
        "• 卓創滾動一年：卓創資訊 product-page 摘要式日報，僅保留最近約一年的歷史（早於此無免費來源）。",
        "• 生意社 92 天／14 天／11 天：依各板塊既有週期（見各系列設定），逾期留空。",
        "• 金投日報價：金投价格网(jiage.cngold.org) 全國參考價，日更。",
        "• 焦炭／焦煤：COAL_FUT 期貨結算（大商所 j/jm 主力連續，經新浪免費 K 線）— 每天取「近月」/主力連續合約，",
        "  按當日 USDCNY 換算 USD/MT；本表原始欄位即 CNY/MT，與現貨序列同一單位可直接比較。",
        "• 煤焦油鏈「二萘酚」即 2-萘酚（β-萘酚）— 卓創站上的品項名稱，非另一種萘酚。",
        "• 甲苯／二甲苯（粗苯精製分頁）以石油級生意社基準價（金投全國參考價回補）作為加氫甲苯／加氫二甲苯的代理欄——這兩個氫化",
        "  產品目前無免費報價來源，比價時請留意口徑（石油級 vs 加氫級）不同、僅供趨勢參考。",
        "• 灰色斜體＝沿用值：週期內的延續照舊規則，逾週期後在 carry_days 設定範圍內延續且標記灰色斜體，",
        "  逾 carry_days 才留空（與主線目錄同一套規則，見 _cell_value）。",
        "• USD/MT（總覽限定）= CNY/MT ÷ 當日 USDCNY（as-of 匯率）。",
        "• 產地／條件寫法：中國EXW＝全國口徑的國內市場／出廠價（生意社基準價、金投全國參考價、國統局旬均）；省名EXW",
        "  （山東EXW、陝西EXW、河南EXW、華北EXW…）＝該地區市場／出廠價；鄂爾多斯坑口＝礦口價；環渤海FOB＝環渤海港口",
        "  5500 大卡平倉價；榮信掛牌＝廠報、金源拍賣＝拍賣成交；期貨欄標交易所。牌號（N330、37%、己內醯胺級）寫在產品名。",
        "• 目前無免費來源、故未建欄的品項（全 45 項煤化工產品中的 7 項）：加氫甲苯、加氫二甲苯、非芳烴、"
        "混合苯、減水劑、煤化燃料油、粗酚（卓創有粗酚欄位但只有停產／開工消息、無報價）——待日後找到免費源"
        "或使用者核准代理欄再補上。加氫苯與甲醇現貨的卓創欄位同樣無數字，故只由金投／國統局旬報回補。",
        "• 動力煤 ZC（鄭商所動力煤期貨）自 2022-12 起無成交，故不列入本目錄；動力煤脊柱改用 CCTD 環渤海",
        "  5500 現貨（見上）。",
        "• 重疊率檢查（2026-09-05，|中位差| ≤ 1.5% 併入脊柱為 COAL_HISTORY_FILL 回補欄，否則自成一欄）——",
        "  併入：CCTD 環渤海5500←國統局旬報(+0.18%)／生意社(+1.39%)；無煙煤←卓創(+0.93%，22 重疊日)；",
        "  粗苯·金投←卓創(0%)；高溫煤焦油·金投←卓創(+0.24%)；硫酸銨·金投←生意社(0%)；甲醇現貨←金投(0%)；",
        "  甲醛·金投←生意社(0%)；二氯甲烷·金投←生意社(0%)／卓創(-1.36%)；三氯甲烷·金投←生意社(0%)／卓創(0%)；",
        "  炭黑·金投←生意社(0%)；甲苯／混二甲苯／苯酐／順酐各自的金投欄(皆 0%)。",
        "• 獨立成欄（未過 gate，另立 COAL_TREE 欄不併入脊柱）：動力煤·鄂爾多斯Q5500坑口卓創(-26%)；",
        "  煉焦煤 國統局旬報(+24%)／生意社(+45%)／卓創(+34%)，皆對大商所焦煤期貨脊柱；",
        "  焦炭 國統局旬報(-12%)／卓創(-7%)對大商所焦炭期貨，生意社(-0.13% 中位但 MAD 7.2%，現貨對期貨離散大)；",
        "  硫酸銨·己內醯胺級山東卓創(-3.1%)；順酐·液酐卓創(-7%)；精萘·卓創(-7%)；甲醇·國統局旬報(-5.7%)；",
        "  甲醛·卓創(-4%)；二甲醚·卓創(-7.9%)；甲縮醛·卓創(+11%)；多聚甲醛·卓創(-20%)；",
        "  炭黑·N330卓創(-11%，對照左鄰金投 N220)。",
        "• 硫酸銨·己內醯胺級山東卓創口徑：卓創「硫酸铵市场早间预测」標題下的己內醯胺級山東成交均價，",
        "  與硫酸銨·金投的全國參考價非同一口徑，比價請留意。",
        "• 動力煤·鄂爾多斯Q5500坑口卓創口徑：卓創早間提示標題日在「烟煤」／「动力煤」間交替措辭，同一鄂爾多斯",
        "  Q5500 坑口報價序列不變。",
        "• 煉焦煤·卓創：2025-11-17 前的早間提示無價格句，該區間留白（真實缺口，非延續）。",
        "• 甲醇現貨·金投：2025-11-26 前牌號為「优等品」，之後改「合格品」，同一序列口徑銜接。",
        "• 生意社 2026-05 為其月板停更後、日度走勢圖上線前的自身缺口（與主線目錄同一段缺口）。",
        "• 卓創週評／廠報類序列筆數偏少：重苯 9 筆、粗苯（盛發）2026-04 起、輕油為不定期拍賣價、",
        "  煉焦煤·卓創僅 197 天。",
        "• 國統局旬報再述：旬均價、日期記在旬末，cap_days=11 顯示 11 天後留空，資料自 2022-01 起。",
        "• CCTD 環渤海 5500 自 2018-08-01 起；新浪 J0／JM0（焦炭／焦煤主力連續）分別自 2011／2013 起。",
        "• 最左『更新價格』分頁：點藍色格即一鍵更新（關閉目錄→抓取全部來源→重生→自動重開）。",
        "• 由 `feedstock export --coalchem` 產生（--window 可調），資料庫更新後可一鍵重生。",
        "• 澳洲煤NEWC6000／南非煤RB6000：World Bank Pink Sheet 月度基準，USD/MT native（無需 FX",
        "  換算），CNY 欄由當日 USDCNY 反推——與本表其餘序列（CNY 原生、USD 反推）方向相反，",
        "  比價時留意。皆為國際離岸現貨基準，總覽(當月) 顯示；2026-09-06 自主線目錄移入本書。",
    ]


@dataclass(frozen=True)
class _CoalchemView:
    key_mode: str = "full"
    sheet_unit: str = "CNY/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 煤化工"
    tree: list = None
    sheet_only: list = None
    short: dict = None
    family: dict = None
    en: dict = None
    history_fill: dict = None
    usd_native: frozenset = USD_NATIVE

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        return legend_lines(window_days, monthly)


VIEW = _CoalchemView(tree=TREE, sheet_only=[], short=SHORT, family=FAMILY, en=EN,
                     history_fill=HISTORY_FILL)
