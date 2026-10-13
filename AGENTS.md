# Feedstock 專案工作指引

## 接續工作

- 先讀 `docs/development/codex-handoff.md` 的目前狀態與待辦；桌面軟體方案在 `docs/development/desktop-app-plan.md`。
- 本指引整合 Claude Code 中仍有效的專案慣例。`.codex/legacy/` 是本機原始歷史備份，不進 Git；其中舊任務、已過時數字與 Claude 專用流程只作歷史證據，不當成現行指令。
- 回覆與使用者文件用繁體中文；程式碼及識別字維持英文。顯示用「矽」，來源比對用的 commodity/product/regex 與 fixture 保留原字「硅」。

## 執行與驗證

- Python >= 3.14，套件與指令使用 uv；維持核心最小依賴及延遲載入匯出套件。
- 已有完整環境時使用 `uv run --frozen --no-sync pytest`、`uv run --frozen --no-sync ruff check src tests`、`uv run --frozen --no-sync feedstock doctor`。新環境先 `uv sync --extra export`。
- Windows 終端測試輸出可設定 `$env:PYTHONUTF8='1'`；呼叫 Windows 原生工具仍需按其輸出碼頁解碼。
- 確認當前環境的 `feedstock.db.db_path()` 再操作資料；預設正式資料在 `%LOCALAPPDATA%\Feedstock\feedstock.db`，repo 根另有舊 DB，不能混用。
- Windows 資料操作用 PowerShell。正式資料庫寫入工作串行；狀態檢查用唯讀連線。不因舊 Claude Bash 的 MSIX 路徑問題就假定目前環境也被重導。

### Windows 實際版面檢查的專案持續授權（2026-10-12）

- 使用者已明確授權本專案後續使用既有 Windows Python 3.14／uv，執行實際介面啟動、版面與互動檢查及其必要測試；此授權持續有效，直到使用者撤回，不需每次再次詢問。
- 上述檢查可透過 Windows 終端啟動既有工具，使用隔離測試資料、測試視窗與必要截圖。Local Workspace MCP 的 Docker 缺少 Python 3.14／Tk 時，直接沿用此項授權。
- 其他檔案修改與資料處理仍走 Feedstock Local Workspace MCP；其他操作依其既有授權與原規則執行。這項專案授權優先於先前僅限當次的版面檢查例外紀錄。

## 資料與價格口徑

- 保留雙時間、append-only 設計及完整修訂鏈。knowledge time 取 fetch 時間；不可覆寫歷史、虛構價格或用今天匯率代替歷史 as-of 匯率。
- Adapter 的 plan/parse/follow 保持純函式，無網路、檔案、SQLite 或系統時鐘 I/O；結構異常用 ParseError 明確呈現。解析行為改變須升 parser_version。
- 不以數值相近就合併不同產地、規格、交貨條件。HISTORY_FILL 須確認同口徑，至少 20 筆重疊且中位差絕對值 <= 1.5%，並保留驗證依據。
- 非交易日不假造每日報價；期貨沿用既有近月選擇。月總覽只收 frequency=M；國統局旬報 frequency=I、cap_days=11 屬當日總覽。
- 顯示的產地／條件採地點加 EXW/FOB/CFR 或交易所；來源名稱放來源欄；進口品沿用已核定 CFR，牌號留在產品名稱。
- 先用免費公開來源；使用者提供的付費匯出依既有注入流程處理。來源歷史有限就保留空白，不繞過付費或存取限制。

## 活頁簿與協作

- 七本正式名稱：石油化學、油脂化工、煤化工、氯鹼氟矽、化肥農化、鋰電光伏、無機鹽氣體。控制檔是 `docs/原物料價格一鍵更新.xlsm`。
- 不關閉或終止使用者的 Excel；遇佔檔先處理其他工作，待可寫再匯出。保留使用者的 FAMILY/EN_OVERRIDE 修訂。
- `docs/backup/` 中八個由 docs 根搬入的文件，是使用者要求「只許移動不能刪除」的成果；不要為清理 Git 狀態擅自還原、刪除或提交這些移動。
- 七本 `docs/*-price.xlsm` 自 2026-09-08 起依使用者要求納入版控。`bin/`、正式 DB、raw、secrets、原始對話備份留在本機。
- 共用檔案編輯前重讀並協調所有權；保留既有改動，只提交本次明確範圍內的檔案。
