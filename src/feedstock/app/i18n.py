"""Desktop translations and installer-language selection; data labels stay stable."""
from __future__ import annotations

import locale
import os
import re
import sys
from pathlib import Path

from .translations import EXTRA_EN, JA, KO

LANGUAGE = "zh-TW"
LANGUAGE_NAMES = {"zh-TW": "繁體中文", "en": "English", "ja": "日本語", "ko": "한국어"}
SUPPORTED_LANGUAGES = tuple(LANGUAGE_NAMES)
EN = {
    "字體大小": "Text size", "小": "Small", "中": "Medium", "大": "Large",
    '介面外觀': 'Appearance',
    '白天模式': 'Day mode',
    '夜間模式': 'Night mode',
    "保留一至五行。": "Keep one to five times.",
    "重置設定": "Reset settings",
    "要恢復原始出廠設定嗎？\n價格資料、Excel、收藏與來源金鑰會保留。": "Restore factory settings?\nPrices, Excel files, favorites and source keys will be retained.",
    "立即更新": "Update prices", "日常更新": "Routine update",
    "完整更新": "Full update",
    "檢查來源": "Check sources", "已運行 {v0}": "Elapsed {v0}",
    "背景排程略過剛已成功檢查的來源": "Scheduled runs skip recently checked sources",
    "更新範圍：可用 {v0} 項，檢查 {v1} 項，略過剛已成功檢查的 {v2} 項。": "Update scope: {v0} available, {v1} to check, {v2} recently checked and skipped.",
    "來源尚未到檢查時間；沿用既有價格重建報表。": "Sources are not due yet. Rebuilding reports from stored prices.",
    "先完成第一輪，等待較久的來源會排到最後重試。": "Finish the first pass, then retry slower sources at the end.",
    "[{v0}/{v1}] 第二輪重試 {v2}/{v3}：{v4}：請求 {v5}/{v6}（{v7}）；{v8} {v9}/{v10}；來源已用 {v11} 秒。": "[{v0}/{v1}] Retry pass {v2}/{v3}: {v4}: request {v5}/{v6} ({v7}); {v8} {v9}/{v10}; source elapsed {v11}s.",
    "[{v0}/{v1}] {v2}：已暫緩，第一輪完成後重試。": "[{v0}/{v1}] {v2}: deferred until the first pass completes.",
    "已暫緩，第一輪完成後重試。": "Deferred until the first pass completes.",
    "準備重試": "Preparing retry",
    "[{v0}/{v1}] {v2}：請求 {v3}/{v4}（{v5}）；{v6} {v7}/{v8}；來源已用 {v9} 秒。": "[{v0}/{v1}] {v2}: request {v3}/{v4} ({v5}); {v6} {v7}/{v8}; source elapsed {v9}s.",
    "準備請求": "Preparing request", "連線中": "Connecting",
    "等待回應": "Waiting for response", "重試等待": "Waiting before retry",
    "開啟價格總表": "Open price summary",
    "暫停": "Pause", "繼續": "Resume", "暫停中": "Pausing", "已暫停": "Paused",
    "目前請求完成後暫停；按繼續可接著剩餘工作執行。": "Pausing after the current request. Resume continues the remaining work.",
    "工作已暫停。按繼續接著執行，或取消停止工作。": "Paused. Resume to continue, or cancel to stop.",
    "接續剩餘來源與報表；已完成的來源不重跑。": "Continuing remaining sources and reports. Completed sources are not repeated.",
    "使用既有價格重建選定範圍；不抓取新價格。": "Rebuild the selected reports from stored prices, without fetching new quotes.",
    "自動更新已停用。": "Automatic updates are disabled.",
    "已產出 {v0}：{v1}": "Exported {v0}: {v1}",
    "{v0} 待重建：請關閉該 Excel 檔後重試。原檔已保留。({v1})": "{v0} needs rebuilding. Close the workbook and try again. The original is retained. ({v1})",
    "開始更新 {v0} 個序列（{v1}）": "Updating {v0} series ({v1})",
    "資料庫更新完成：{v0} 序列，{v1} 失敗。": "Database updated: {v0} series, {v1} failed.",
    "已取消；已完成的價格仍保留。": "Cancelled. Completed prices are retained.",
    "另一個活頁簿匯出正在執行；本次所有表格均待重建，請稍後重新匯出。": "Another export is running. Try again after it completes.",
    "當日": "daily", "含月度": "including monthly",
    "市場價格資訊中心": "Market Price Information Center",
    "原料海巡雷達": "MateriaRadar",
    "原料海巡雷達｜市場價格資訊中心": "MateriaRadar | Market Price Information Center",
    "七本產業目錄 · 公開來源價格 · Excel 活頁簿": "Seven industry catalogs. Public market data. Your Excel workbooks.",
    "設定": "Settings", "原料海巡雷達設定": "MateriaRadar settings",
    "Excel 活頁簿": "Excel workbook", "Excel 輸出資料夾": "Excel output folder",
    "Excel 資料夾：{v0}": "Excel folder: {v0}", "Excel 資料夾：讀取中…": "Excel folder: loading…",
    "原料海巡雷達 {v0} · 資料與 Excel 保存在此電腦": "MateriaRadar {v0} · Data and workbooks stay on this computer",
    "查價介面與全套報表已載入；本次不抓價、不修改資料。": "The dashboard and reports are loaded. Preview only; no data changes.",
    "介面操作失敗：{v0}": "Interface operation failed: {v0}", "介面驗收模式": "Interface preview",
    "作業完成。本次產生 {v0} 本 Excel。": "Completed. {v0} Excel workbooks generated.",
    "停用排程": "Disable schedule", "儲存設定": "Save settings", "全套報表": "All reports",
    "切換背景排程": "Replace schedule", "取消": "Cancel", "取消中": "Cancelling",
    "可開啟": "Ready to open", "啟用／套用排程": "Enable / apply schedule",
    "套用時間：{v0}（此電腦當地時間）": "Run at: {v0} (this computer's local time)",
    "完整更新（含月度）": "Full update", "尚未啟用": "Not enabled", "尚未建立": "Not created",
    "尚無紀錄": "No records yet", "就緒": "Ready", "工作進行中": "Job in progress",
    "已停止後續工作；完成的資料會保留，表格可能需要重建。": "Stopped. Completed data is retained; workbooks may need rebuilding.",
    "已取消": "Cancelled", "已啟用": "Enabled", "已完成": "Completed",
    "已有其他原料海巡雷達工作進行中；本次未執行。": "Another MateriaRadar job is running. This job was skipped.",
    "已有其他排程": "Another schedule exists", "已略過": "Skipped", "待檢查": "Checking",
    "排程會抓價並重建八份報表；電腦需開機且使用者已登入。": "Updates prices and all eight reports. Keep this computer on and signed in.",
    "排程狀態：{v0}": "Schedule status: {v0}", "排程設定": "Schedule",
    "更新當日價格": "Update daily prices",
    "更新範圍：{v0}\nExcel 資料夾：{v1}\n活頁簿：七本明細與跨產業總表；遇到 Excel 佔用的表格會保留原檔並記錄待重建。\n執行條件：電腦開機且使用者已登入；關機期間無法抓價。": "Scope: {v0}\nExcel folder: {v1}\nSeven industry reports and a combined summary. Open files are retained and flagged for rebuilding.\nThis computer must be on and signed in to update prices.",
    "有 {v0} 項未完成；請查看日誌，部分表格可能仍為舊版。": "{v0} items did not complete. Check the log; some workbooks may be out of date.",
    "檢查中…": "Checking…", "正在更新價格與 Excel…": "Updating prices and workbooks…",
    "正在準備使用者資料與八份報表…": "Preparing your data and eight reports…",
    "正在準備歷史資料與活頁簿…": "Preparing historical data and workbooks…",
    "正在準備歷史資料；既有資料庫會繼續保留。": "Preparing historical data. Your existing database will be retained.",
    "正在用既有價格重建 Excel…": "Rebuilding Excel from stored prices…",
    "偵測到 Excel 待重建，先使用既有價格重建報表，再更新價格。": "Excel rebuild is pending. Rebuilding reports from stored prices before updating prices.",
    "部分 Excel 仍被占用，原檔已保留；繼續更新價格，完成後再嘗試重建。": "Some Excel files are still open and have been retained. Updating prices, then retrying the reports.",
    "等待手動關閉 Excel 活頁簿：{v0}": "Waiting for you to close the Excel workbook: {v0}",
    "等待關閉 Excel": "Waiting for Excel to close",
    "請先關閉 Excel 活頁簿": "Close the Excel workbook first",
    "請儲存並手動關閉活頁簿，再按「重試」接續。": "Save and close the workbook, then select Retry to continue.",
    "無法寫入此活頁簿，可能仍在 Excel 中開啟：\n\n{v0}\n\n請先儲存並手動關閉此檔案，再按「重試」接續。\n按「取消」會停止後續工作；原檔與已完成資料會保留。": "This workbook cannot be replaced. It may still be open in Excel:\n\n{v0}\n\nSave and close the file, then select Retry to continue.\nCancel stops the remaining work; the original file and completed data are retained.",
    "正在重試 Excel 寫入…": "Retrying the Excel save…",
    "正在處理設定…": "Applying settings…", "正在讀取排程設定…": "Reading schedule settings…",
    "此本最近重建": "Last rebuilt", "此本活頁簿尚未建立，請先按「重建 Excel」。": "This workbook does not exist yet. Choose Rebuild Excel first.",
    "每日排程時間（24 小時制；以逗號或頓號分隔）": "Daily times (24-hour HH:MM, separated by commas)",
    "每次排程會更新價格與八份報表。既有版本的排程需確認後才會切換。": "Each run updates prices and all eight reports. Replacing an existing schedule requires confirmation.",
    "準備中": "Getting ready", "瀏覽…": "Browse…", "無法讀取": "Unavailable",
    "現有 uv／其他版本排程將備份，並切換到此桌面版。\n要套用上方時間與更新範圍嗎？": "The existing schedule will be backed up and replaced with this desktop version.\nApply the times and scope shown above?",
    "產業目錄": "Industry catalog", "日常更新（含定期參考價）": "Daily + periodic references",
    "等待目前來源請求結束後停止；已完成的資料會保留。": "Stopping after the current request. Completed data will be retained.",
    "背景排程": "Automatic updates", "背景排程採用日常更新（含定期參考價）": "Scheduled runs use daily + periodic updates",
    "處理中": "Working", "處理中…": "Working…", "表格最近重建": "Last Excel export",
    "要取消目前工作並在安全停止後關閉程式嗎？": "Cancel the current job and close after it stops safely?",
    "設定已儲存，排程時間與開關已套用。": "Settings saved. Schedule times and switches are now applied.",
    "設定需要修正": "Check your settings", "請查看日誌。": "Check the activity log.", "讀取中…": "Loading…",
    "資料庫最近抓價": "Last price fetch", "選擇 Excel 輸出資料夾": "Choose Excel output folder",
    "選擇全套或單本，更新價格後會一併重建 Excel。": "Choose all catalogs or one. Updating prices also rebuilds Excel.",
    "選擇更新範圍": "Your price catalogs", "部分完成": "Partially completed", "重建 Excel": "Rebuild Excel",
    "開啟資料夾": "Open folder", "關閉": "Close", "需要處理": "Needs attention",
    "首次使用此資料夾，正在產生七本明細與跨產業總表。": "First use of this folder. Creating seven industry reports and a combined summary.",
    "使用預設資料夾": "Use default folder", "活動紀錄": "Activity", "介面語言（重新開啟後套用）": "Interface language (applies after restart)",
    "石油化學": "Petrochemicals", "油脂化工": "Oleochemicals", "煤化工": "Coal chemicals",
    "氯鹼氟矽": "Chlor-alkali, fluorine & silicon", "化肥農化": "Fertilizers & agrochemicals",
    "鋰電光伏": "Batteries & photovoltaics", "無機鹽氣體": "Inorganic salts & gases",
    "自動更新尚未啟用。": "Automatic updates are not enabled.", "自動更新已啟用。": "Automatic updates are enabled.",
    "已有其他安裝／uv 版排程；啟用桌面版時需明確切換。": "An existing installation has a schedule. Confirm replacement to use this version.",
    "已有其他安裝的排程。": "Another installation has a schedule.", "排程檔案存在但未載入。": "The schedule exists but is not loaded.",
    "此系統不支援自動排程。": "Automatic scheduling is not supported on this system.",
    "既有排程內容無法解析，請檢查系統排程器。": "Cannot read the existing schedule. Check the system scheduler.",
    "既有排程檔案無法解析，請檢查後再切換。": "Cannot read the existing schedule file. Check it before replacing.",
    "Excel 資料夾必須是有效路徑。": "Enter a valid Excel folder path.", "Excel 資料夾必須使用完整路徑。": "Use an absolute Excel folder path.",
    "請設定至少一個每日排程時間。": "Enter at least one daily schedule time.", "每日排程最多 24 個時間。": "At most 24 daily times are allowed.",
    "排程時間請使用 24 小時制 HH:MM，例如 07:00。": "Use 24-hour HH:MM times, for example 07:00.", "排程時間不能重複。": "Schedule times must be unique.",
    "每日排程時間（24 小時制）": "Daily schedule (24-hour times)",
    "可輸入或下拉選擇時間；保留一至五行，時間間隔至少一小時。": "Type or select times. Keep 1–5 rows, at least one hour apart.",
    "每日排程最多五個時間。": "At most five daily times are allowed.",
    "每日排程時間間隔至少一小時（包含跨午夜）。": "Daily times must be at least one hour apart, including across midnight.",
    "每個排程時間都必須有開啟或關閉設定。": "Each schedule time needs an on/off setting.",
    "請先開啟至少一個排程時間。": "Turn on at least one schedule time first.",
    "已有 uv 或另一安裝版本的排程。請確認切換後再啟用桌面版。": "Another installation has a schedule. Confirm replacement in Schedule before enabling this version.",
    "新增時間": "Add time", "啟用": "On", "停用": "Off", "全部停用": "All off",
}


def resolve_language(preference="auto", *, install_dir=None, system_locale=None):
    if preference in SUPPORTED_LANGUAGES:
        return preference
    env = os.environ.get("FEEDSTOCK_LANGUAGE")
    if env in SUPPORTED_LANGUAGES:
        return env
    folder = Path(install_dir) if install_dir else Path(sys.executable).parent
    if install_dir or getattr(sys, "frozen", False):
        try:
            chosen = (folder / "ui-language.txt").read_text(encoding="utf-8-sig").strip()
            if chosen in SUPPORTED_LANGUAGES:
                return chosen
        except OSError:
            pass
    detected = system_locale if system_locale is not None else locale.getlocale()[0]
    code = (detected or "zh").lower().replace("-", "_").split("_")[0]
    return {"zh": "zh-TW", "chinese": "zh-TW", "ja": "ja", "japanese": "ja",
            "ko": "ko", "korean": "ko"}.get(code, "en")


EN = {**EXTRA_EN, **EN}
TRANSLATIONS = {"en": EN, "ja": JA, "ko": KO}


def set_language(language):
    global LANGUAGE
    LANGUAGE = language if language in SUPPORTED_LANGUAGES else "en"


def tr(text, language=None):
    return TRANSLATIONS.get(language or LANGUAGE, {}).get(text, text)


def message(text, language=None):
    """Translate displayed messages; stored logs and embedded data stay unchanged."""
    selected = language or LANGUAGE
    translations = TRANSLATIONS.get(selected, {})
    if text in translations:
        return translations[text]
    for template, translated in translations.items():
        if "{v" not in template:
            continue
        pattern = re.escape(template)
        names = re.findall(r"\{(v\d+)\}", template)
        for name in names:
            pattern = pattern.replace(re.escape("{" + name + "}"), "(.+?)")
        match = re.fullmatch(pattern, text, re.DOTALL)
        if match:
            return translated.format(**{
                name: tr(value, selected)
                for name, value in zip(names, match.groups(), strict=True)
            })
    return text


def translate_pair(zh, en, language=None):
    selected = language or LANGUAGE
    if selected == "zh-TW":
        return zh
    if selected == "en":
        return en
    translated = message(zh, selected)
    return translated if translated != zh or zh in TRANSLATIONS.get(selected, {}) else en
