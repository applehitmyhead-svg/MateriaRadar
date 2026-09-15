# Feedstock Windows／Mac 桌面軟體方案

日期：2026-09-08。狀態：使用者已授權開工；Windows 桌面程式與完整種子安裝檔已實作，正在驗收候選版本。以下保留原方案，實際結果以 [交接紀錄](codex-handoff.md) 與 [建置文件](build-desktop.md) 為準。

## 交付給同事的產品

把既有價格管線包成一個繁體中文小型桌面程式，內附執行環境與完整價格歷史。同事安裝後即可產出、開啟七本 Excel，不需自行安裝 Python、uv、Git，也不需啟用巨集。程式負責更新，Excel 負責看表。

這延續 2026-09-08 Claude 對話中已確認的選擇：公司內少數同事使用、私有 GitHub Releases、暫不購買正式簽章／公證、Tkinter/ttk 介面、內附完整歷史資料庫、兩平台自動排程。開發者沒有 Mac，同事 CPU 尚未確認，因此規劃 Apple Silicon 與 Intel 分別建置。

| 項目 | 首版方案 |
|---|---|
| Windows | x64 安裝程式，Inno Setup；每位使用者安裝，不要求管理員權限 |
| Mac | Apple Silicon、Intel 各一份 DMG；先以 macOS 15 為建置與驗收基線，更舊系統通過測試再承諾 |
| 介面 | 小型 Tkinter/ttk 視窗，繁中；提供全套及單本更新、進度、取消、日誌、排程設定 |
| Excel | 石油化學、油脂化工、煤化工、氯鹼氟矽、化肥農化、鋰電光伏、無機鹽氣體，七本無巨集 `.xlsx` |
| 安裝時資料 | 完整價格與修訂紀錄；不含歷史原始 HTTP 回應 `raw/` |
| 背景更新 | 登入使用者的 Windows Task Scheduler／macOS LaunchAgent；沿用 07:00、11:00、15:00 預設時段 |
| 發布 | 內部私有 Release；下載安裝包需要既有存取權，使用程式不需 GitHub 登入或 token |

首次啟動會匯入種子、產出七本表並讓同事確認輸出資料夾與排程。日常使用只需「更新當日價格」或「完整更新（含月度）」。資料庫已抓到但 Excel 尚未重建時，介面分別顯示兩個時間，避免把舊表當成新表。

## 技術選擇與相容性

沿用 Python 管線、SQLite、openpyxl 與現有七書資料定義，用 PyInstaller onedir 包含 GUI、CLI 及共同依賴。這避免重寫價格抓取與換算規則；既有開發者 uv、xlsm、VBA 路徑繼續可用。

Windows 與 macOS 必須各自在對應系統建置。多支 EXE 可以放在同一 COLLECT，但 `.app` 內資源與執行檔的位置必須由實際產物驗證。[PyInstaller 作業系統與打包說明](https://pyinstaller.org/en/stable/usage.html#supporting-multiple-operating-systems)、[多執行檔打包](https://pyinstaller.org/en/stable/spec-files.html#multipackage-bundles)

CI 規劃 Windows x64、`macos-15` arm64、`macos-15-intel` x64。正式實作時固定依賴與 runner，先驗證 tkinter、sqlite3、tzdata、opencc、HTTPS 憑證及壓縮模組確實可用；不能只由 Python 版本推定。`setup-python` 的 macOS Python 來源也不能視為 python.org 安裝包。[GitHub runner 清單](https://github.com/actions/runner-images)、[setup-python 的 Python 來源](https://github.com/actions/setup-python/blob/main/docs/advanced-usage.md#available-versions-of-python-pypy-and-graalpy)

不把 `LSMinimumSystemVersion` 填成較舊版本就宣稱相容。Mac 支援範圍取決於 Python、Tk、動態函式庫與實機測試；首版最低版本由建置小樣確認後固定。[PyInstaller 相容性限制](https://pyinstaller.org/en/stable/usage.html#supporting-multiple-operating-systems)

## 檔案與資料保護

| 類型 | 位置與原則 |
|---|---|
| 程式資源 | 安裝目錄；只讀，包含 TOML、migration、字典、種子及版本資訊 |
| Windows 使用者資料 | `%LOCALAPPDATA%\Feedstock\` |
| Mac 使用者資料 | `~/Library/Application Support/Feedstock/` |
| Excel 輸出 | 預設使用者 Documents 下的「原物料價格」，可選位置 |
| 設定、日誌、選用金鑰 | 使用者資料目錄；不隨安裝包或 Release 發送 |

`paths.py` 統一路徑解析，支援 `FEEDSTOCK_DATA_DIR`、凍結程式的資源根及 Windows Documents 重導。GUI 與 frozen CLI 都把輸出寫到使用者目錄，不能只有 GUI 避開安裝目錄。[PyInstaller 執行時路徑](https://pyinstaller.org/en/stable/runtime-information.html)

既有資料庫存在時只使用既有資料，不用種子覆蓋。開發機先以獨立暫存資料目錄驗收桌面版；要接用正式 DB 時先以 SQLite backup 取得一致備份，確認沒有舊寫入程序，再升級至支援共同鎖協定的 CLI。遇較新的 schema 應拒絕降版；migration 失敗保留原始備份與可診斷錯誤。

原有 `Feedstock\daily-ingest` 若指向 uv，桌面程式顯示既有排程並讓使用者切換管理權；安裝器本身不偷偷替換。解除安裝只移除仍指向自身安裝路徑的排程，保留使用者 DB、設定與 Excel。

## 種子資料庫

目前正式 DB 約 351 MiB；壓縮後大小與安裝包總大小須實測，不承諾草案中的 60–90 MB 估算。

使用 `VACUUM INTO` 或 SQLite backup 產生一致快照，完成 integrity_check 後串流壓縮。manifest 記錄 seed ID、來源程式 commit、schema、建立時間、觀測筆數、壓縮／解壓 SHA-256、大小及 `raw_included=false`。每個安裝版本固定 seed ID 與雜湊，不無條件下載可變的 `seed-latest`。[SQLite VACUUM INTO](https://sqlite.org/lang_vacuum.html)

首次匯入取得獨占鎖，檢查磁碟空間，解壓到唯一暫存檔，驗證雜湊與 DB 完整性，在暫存 DB 完成必要 migration，再原子安置成正式檔。取消或失敗不得留下被誤認為完整資料庫的半成品；預設不提供強制覆蓋既有 DB 的流程。

完整歷史是指價格、修訂與來源追溯記錄。未附 raw 的歷史仍可查價、匯出、查看原 URL 與 hash，不能重新解析那些原始回應。`doctor`／`reparse` 要明確說明此差異；新抓取的回應仍正常封存並可重播。打包清單不得包含 secrets、使用者設定、原始對話或本機絕對路徑；種子中的請求與日誌欄位須在發布前檢查並處理可能的金鑰值。

## 更新、鎖定與 Excel

共用 service 層提供「選序列 → 抓取 → 儲存 → 匯出」，GUI、CLI、排程共用同一流程。GUI 以背景執行緒與事件佇列回報，不在 Tk 主執行緒跑網路請求；每個工作自行建立 SQLite 連線。

資料庫的 ingest、refresh、reparse、init/migrate、seed import 全部遵守同一 OS 鎖協定，避免只保護新 GUI 而漏掉 CLI。鎖由 OS 隨程序退出釋放；旁邊的 JSON 只提供狀態說明，不能拿殘留檔案或 run 表未完成列判斷程序仍在執行。

純匯出可以使用一致的唯讀快照，但同一輸出目標仍須互斥。活頁簿先寫入同目錄暫存檔、驗證後再替換；Excel 佔用時保留舊檔、記錄待重建，下次重試，不關閉同事的 Excel。

取消在序列之間生效，正在進行的請求受既有 timeout 約束；介面清楚顯示等待目前來源結束。部分來源失敗可繼續其他序列，結束報告要區分成功、部分失敗、取消及仍有舊表，不能統稱全部完成。

## 背景排程

排程呼叫的是 headless refresh 工作：抓價後重生七本 `.xlsx`，並讀取使用者設定的輸出目錄。沿用既有全來源 ingest 的預設範圍；每日／含月度範圍可設定，實際涵蓋範圍寫入日誌。

Windows 使用視窗版執行檔的 `--headless` 入口，將 stdout/stderr 導向日誌，避免主控台黑窗。macOS 使用 LaunchAgent 啟動包內 CLI；拒絕從 DMG 或 AppTranslocation 路徑註冊，提示先拖入 Applications。「立即測試」遇到執行中工作就跳過，不使用會終止現有工作的 `kickstart -k`。

背景排程是本機登入使用者的工作；關機時不會抓價。macOS 的日曆排程可在睡眠喚醒後補執行，但關機錯過的時段不能當成已自動補跑；程式啟動時依上次成功時間提供補更新。[Apple 排程行為](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html)

## 安裝與發布體驗

保留暫不購買正式簽章／公證的選擇。Mac 產物仍需 PyInstaller 的 ad-hoc 簽章與驗證；這不同於 Developer ID 和公證，不能保證下載後直接通過 Gatekeeper。文件以 Apple 的「嘗試開啟 → 系統設定 → 隱私權與安全性 → 強制打開」流程說明，不要求關閉整體系統保護。若公司管理政策不允許例外，先取得公司核准的交付方式。[PyInstaller Mac 簽章](https://pyinstaller.org/en/stable/feature-notes.html#macos-binary-code-signing)、[Apple 安裝放行說明](https://support.apple.com/zh-tw/102445)

先使用手動 CI 與私有 build artifacts 檢查 Windows 和兩種 Mac 架構，不以拋棄式發布 tag 測試。正式版本通過驗收後才建立 Release，附安裝包、版本、SHA-256 與安裝／更新說明；排程註冊、種子上傳、Release 發布為後續交付動作，不是本次方案產物。

## 實作順序與驗收

| 階段 | 範圍 | 完成條件 |
|---|---|---|
| S0 打包小樣 | 最小 GUI/CLI、PyInstaller spec、手動 CI、三平台產物 | Tk 可載入、GUI 可開窗、兩支執行檔與資源路徑正確；HTTPS、opencc、種子解壓、範例 `.xlsx` 通過；未發布 |
| S1 路徑與版本 | paths、config/db/export 預設路徑、`cli.py --version`、排程 XML 參數與同階段測試 | 現有 uv 行為與測試維持；frozen 不寫安裝目錄；中文及空白路徑可用 |
| S2 共用工作流程 | service、取消、全部 DB 寫入入口鎖、匯出鎖／原子替換、日誌 | 第二個寫入工作跳過；取消有界；Excel 佔檔保留原檔；先用既有／測試 DB，不提前依賴 S3 |
| S3 種子與升級 | pack/import/manifest、既有 DB 保護、schema 檢查、seed 初始化接入 service | 完整價格與修訂數一致；竄改、空間不足、中斷、舊 DB 存在、migration 失敗都有可驗證結果；缺 raw 顯示限制 |
| S4 跨平台排程 | Windows／launchd、headless refresh、設定讀取、排程管理權 | 安裝／status／移除使用獨立測試任務；排程抓價後確實更新 Excel；舊 uv 任務可安全切換回去 |
| S5 桌面介面 | controller、settings、Tk UI、首次匯入、七書入口、進度、錯誤與排程開關 | 更新時視窗可操作；忙碌／取消／部分失敗狀態正確；DB 與表格時間分開顯示 |
| S6 安裝包 | Inno Setup、DMG、依賴授權檔、憑證與完整 frozen smoke | 無 Python 的 Windows 使用者可用；Mac 兩種架構包可用；HTTPs 使用可驗證憑證鏈，不因凍結而停用驗證 |
| S7 同事驗收與發布 | 安裝文件、下載／放行、升級／解除安裝、固定 seed 的 Release | 同事從實際下載的安裝包完成首次啟動、七書匯出、抓價、排程與重新登入；資料保留；通過才發布 |

測試分成共用離線測試、平台整合測試與真實來源連線檢查；既有 Windows 路徑快照留在 Windows，共用邏輯在三平台跑。網路來源中斷要記為 live 檢查未通過，不可把它等同安裝包程式損壞或忽略掉。

## 仍需在實作中確認

- 同事的 Mac OS 版本、CPU，以及能否依公司政策放行未公證 App；沒有實機驗收前不宣稱 Mac 安裝流程已完成。
- 完整種子實測壓縮率、首次匯入時間、整體安裝大小與峰值磁碟需求。
- S0 決定實際 Python/Tk/PyInstaller 組合，固定版本；若 Tk GUI 或共用 bundle 不通過，先修打包基線再展開 GUI。
- 開發機既有排程與資料庫的切換在備份、鎖協定與回復流程就緒後才執行。

S1–S5 已實作並通過離線回歸，Windows S0/S6 已建置並進行安裝驗收。Mac 原生 CI 與同事實機驗收分開記錄；S7 正式 Release 必須等實際下載與安裝驗收通過。
