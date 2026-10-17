# Feedstock：Claude Code → Codex 交接

## 2026-10-17 0.3.21 安全修補完整版：已安裝、發布與匿名下載驗證

- 最新建置為 `v0.3.21-build.20261017.1`，版本維持 **0.3.21**；來源 `b6a93a9d34c41f7e11acf880ded2ea7a4ec29cce`，內嵌 build_id `3d4e6aed339a44c2986ecd092491a091`。
- 正式 DB 一致唯讀快照 **496629**：**512,838** 筆歷史／修訂、713 條 DB 序列，八份同快照 Excel 已封入。最近成功取得為台灣時間 **2026-10-17 07:38**，各商品日期仍依來源頻率；材料完整歷史 4,815 列。全部 observation 欄位與正式快照逐筆雜湊一致。
- 已實際更新本機程式，Windows 安裝資訊兩個登錄檢視均為 0.3.21，僅移除兩個已知雜湊的淘汰 OpenSSL DLL。實際載入的新 DLL 為 3.5.9。正式 DB、設定、正式 Excel 與 OS 排程定義均未改寫；七本 XLSM 與八份受保護文件移動保留。
- 既有排程仍執行原路徑 `.venv\Scripts\pythonw.exe`，現已重建為 Python 3.14.8／OpenSSL 3.5.9／Expat 2.8.5，完整舊環境備份保留。排程 XML 位元組不變，未替換命令或擴大防火牆到共用 Python。
- 已安裝 worker 實測公開 HTTP／HTTPS 正常；11 項 URL 由程式政策阻擋，另 1 項數字別名在此 Windows 因 DNS 無法解析而安全結束。自建 IPv4／IPv6 loopback 靶機及隱含代理收到 **零次請求**。兩個安裝路徑的 516 條專屬 Windows 規則仍有效，ActiveStore 全機預設值未變。
- 1,199 項來源測試、另 131 項更新／排程重測、七項原生清理驗證與安裝版 GUI 69 項互動檢查通過。最終來源的 Windows、Mac ARM、Mac Intel [CI](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38989425414) 成功。本次僅發布新版 Windows 安裝檔。
- 桌面 `MateriaRadar-0.3.21-Windows-x64-Full-Data-Setup.exe` 已備份後覆蓋，111,563,294 bytes；SHA-256 `f9b24b4feb335395c31e01e85b025d303119025952bb664e8d165abdad0b6ec6`。
- [主儲存庫 Release](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.21-build.20261017.1) 與 [公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.21-build.20261017.1) 各七份資產已發布且核對大小、SHA-256，皆標記 latest；公開 README 已同步。
- 預設安全更新器已真正匿名下載完整安裝檔，無 Authorization／Proxy-Authorization 或 GitHub API 呼叫，雜湊與桌面一致。同建置為 current、舊 0.3.21 建置為 new_build、0.3.13／0.3.20 為 new_version。
- 本機證據：`build/repack-0.3.21-security-20261017/completion.json`；可分享報告：`exports/security-audit-20261017/Release-Verification.json` 與 `.txt`；修補說明見 [security-release-20261017.md](security-release-20261017.md)。下方「尚未封裝」僅描述先前審計階段。
- 驗證界線：應用層限制隨安裝交付；本機額外 Windows 規則不會自動更改其他電腦。沒有外部 IPv6 路由，未宣稱完成 OS 層 IPv6 拒絕實測。本輪未重抓全部來源價格。

## 2026-10-17 安全審計：本地修補完成、尚未封裝／發布

- 使用者已授權本次 Windows 安全工具、隔離靶機及正式日誌／防火牆唯讀稽核；Codex Security 啟動因舊測試符號連結失敗後，另已明確授權改用獨立工具及人工查核。完整結果在本機 `exports/security-audit-20261017/Audit-Report.txt`、`audit-results.json` 與 `security-fixes.patch`。
- 新增共用公開網路政策：僅 HTTP80／HTTPS443，逐跳檢查、DNS 固定數字位址、封鎖非公開網路與隱含代理，更新器保留 GitHub 白名單。下載／解壓／ZIP／XML／來源累計與快取均加上限，拒絕 DTD、ZIP64 與非 Excel 壓縮方式。Worldbank／Methanex parser_version 為 2。
- 日誌、排程輸出、例外、資料庫錯誤與追溯 URL 共用憑證／合成個資遮罩；正式日誌／歷史資料未改寫。exports/output/tmp 已排除版控。
- 專案、CI 與封裝最低版本改為 Python 3.14.8。原 `.venv` 是 3.14.2，未置換；本次隔離環境是 `build/security-audit-venv-3.14.8`，確認 OpenSSL 3.5.9、Expat 2.8.5、Tk 9.0.4。舊 uv 下載表不含 3.14.8，已用暫存工具 `uv tool run --from uv==0.13.1 uv` 建置／驗證；沒有更換全域 uv。後續封裝須使用已修補環境。
- 全套 1,199 測試、ruff、鎖檔一致性、隔離 doctor、實際 Tk smoke 通過。FRED、Methanex（含歷史 Excel）、世界銀行及公開更新通道實際連線／解析通過。pip-audit 的 29 個鎖定套件與 28 個安裝第三方套件均無已知 CVE。
- Windows 防火牆已依使用者授權實際套用：`Set-MateriaRadarEgress.ps1` 的 516 條規則在 PersistentStore／ActiveStore 均一致、兩個安裝執行檔各 258 條、255 種非 TCP 協定／私有位址／其他 TCP 連接埠／所有設定檔均已核對。前兩次 Hidden 的 UAC 未顯示且取消，改用可見的 Windows 內建 PowerShell 後已成功。其他 623 條規則與全機設定檔摘要不變；回復紀錄在 `%LOCALAPPDATA%\Feedstock\Security\egress-state.json`，副本在本機審計資料夾。需管理員執行 Rollback，僅刪除同次已記錄規則。
- 防火牆實測：公開 HTTP80／HTTPS443 回應 200；10/8、172.16/12、192.168/16 及非公開 IPv4 範例立即被 Windows 10013 拒絕，公開 TCP444 同樣拒絕。但是已安裝 Win32 程式仍可到達自建 127.0.0.1 的 80 與臨時連接埠，不能宣稱本機 loopback 完整隔離；Plan 已改為明示此限制。修補原始碼的 loopback／私有 DNS／代理／轉址另重跑 30 項全部通過，仍須重新封裝安裝後才會保護現有安裝版。IPv6 範例是 10051 無路由，僅核對規則／程式層測試，未將不可達寫成防火牆通過。此政策只綁兩個目前安裝路徑，不是任意子程序／共用 Python 或其他電腦的沙箱。見 `Firewall-Verification.txt` 與實測 JSON；後續交付須保留這些驗證界線。
- 正式 DB、正式八份 Excel、使用者設定與排程未寫入；原七本工作簿改動及八份受保護文件移動保留。版本仍 0.3.21。此次尚未重新封裝、安裝或推送 GitHub；已安裝／已發布二進位檔不會自動取得本次原始碼與 Python 修補。


交接日期：2026-09-08（Asia/Taipei）。專案位置 `C:\Users\user\Desktop\Feedstock`，遠端 [madeofroc-arch/feedstock](https://github.com/madeofroc-arch/feedstock)。

## 已接手的範圍

- 直接沿用既有 checkout、Python 環境、七本 xlsm、控制檔、資料庫、原始回應與 Windows 排程，沒有重新建立空專案。
- 本機 HEAD 與 GitHub main 在接手時皆為 `4dbbdf781d2f7d10eff7aba9cb581083b1dbf1b9`；GitHub 沒有開啟中的 issue／PR，也沒有其他本機 worktree。
- 專屬 Claude 歷史已封存至 `.codex/legacy/2026-09-08/`：513 個專案檔案，加上對話引用且仍存在的 4 份計畫，共 517 檔、258,604,930 bytes。每檔複製後比對 SHA-256，清單在 `manifest.json`。原始來源仍保留。
- 專案檔案包含 36 份記憶文件及完整可找到的會話／子工作紀錄；僅封存 Feedstock 的資料，不包含其他專案。原始對話備份以 `.gitignore` 排除，不會隨一般 Git 提交外傳。
- 後續工作使用根目錄 `AGENTS.md` 的現行慣例與本交接摘要。歷史備份提供追查依據；這不是把 Claude 對話匯入成 Codex 原生聊天紀錄。

## 最後未完成的使用者要求

2026-09-08 10:45 使用者要求：「請針對目前七本目錄和原物料價格一鍵更新提出打包成一套軟體方案，讓使用者可以在 windows 或 mac 上安裝後直接使用。」

已選定：公司內少數同事、私有 Release、暫不做正式簽章／公證、小型繁中桌面程式、內附完整價格歷史、Windows／Mac 排程。開發者沒有 Mac，同事架構待確認，因此規劃兩種 Mac CPU。

Claude 完成草案後的審查於 11:18 因帳戶 HTTP 403 中斷。本次接續審查並補完 [桌面軟體方案](desktop-app-plan.md)，使用者隨後以「開工吧」授權實作。目前 Windows 0.2.0 桌面介面、完整歷史種子、安裝程式已完成初步驗收，詳見以下新增紀錄。

歷史證據：

- `.codex/legacy/2026-09-08/project/3c41421e-0d29-47c0-89ab-cc027f843c20.jsonl`：最新需求、10:50／10:56 選項回覆、審查中斷。
- `.codex/legacy/2026-09-08/plans/refactored-honking-bumblebee.md`：原草案。現行方案以本 repo 的 development 文件為準。

## 已完成的產品狀態

| 項目 | 接手確認 |
|---|---|
| 程式 | Python 3.14.2、SQLite 3.50.4；uv 可用 |
| 來源 | 32 個已登記 adapter；設定共 677 序列，670 active |
| 資料庫 | `%LOCALAPPDATA%\Feedstock\feedstock.db`，schema v9；quick_check=ok |
| 歷史數量 | 檢查時 observation 共 479,839 列、series 表 684 列；歷史庫含舊序列，故不同於目前設定數 |
| Excel | 七本 `docs/*-price.xlsm` 與 `docs/原物料價格一鍵更新.xlsm` 已存在、納入 Git |
| 控制檔 | 13 顆按鍵：全套當日／當月 2 顆、分書當日 7 顆、分書當月 4 顆 |
| 頁面規則 | 無 frequency=M 的書不建月總覽；國統局 I/11 旬報留在當日總覽 |
| 排程 | `Feedstock\daily-ingest`，07:00／11:00／15:00；目前指向既有 `bin/ingest.cmd` |

已完成七書擴充、回補、繁體「矽」、進口 CFR、尿素合併及控制檔改名。舊記憶中「四本仍待補完」、「只有三個 adapter」等描述已過期，不應重做。

資料與服務留在同一台電腦，無需搬移正式 SQLite。repo 根的 `feedstock.db` 是另一份檔案；每次操作先檢查 `feedstock.db.db_path()`。沒有新增資料庫 migration、重跑全量抓取或替換既有排程。

## 本次接手修復與驗證

- 修復 Windows 原生 schtasks 輸出 UTF-8，但 Python 以 CP950 解碼而導致 `schedule status` 崩潰的問題；install/status/remove 共用碼頁選擇，涵蓋 UTF-8、CP950 及無 console 的後備碼頁。用真實子程序位元組輸出測試解碼，未在測試中註冊／刪除真實排程。
- 修正 14 個沿用舊產品行為的測試預期：三書名稱、B/I 資料不建月頁、urea_sci 歷史合併及 CFR；六書端到端測試增加 M 路徑並檢查報價只進對應總覽。
- `uv run --frozen --no-sync pytest`：**334 passed**（接手前 305 passed / 14 failed）。
- `uv run --frozen --no-sync ruff check src tests`：全部通過。
- `feedstock doctor` 與 DB quick_check 通過；真實 `feedstock schedule status` 已能正確顯示中文日期。

驗證界線：未重跑 670 序列的網路抓取、未在 Excel 視窗點擊巨集，也未製作或測試 Mac 安裝檔。排程存在不等於最後一次抓取成功：11:00 工作日誌記錄 670 序列中 3 項失敗，15:00 工作末尾為 `^C`，排程最後結果 `-1073741510`。後續完整抓取需另確認，不能將本次離線測試全過視為所有來源即時健康。

## 原有八項 Git 刪除的真相

2026-09-08 08:46 使用者要求整理 docs，「只許移動不能刪除」。Claude 隨後搬入 `docs/backup/`，該目錄被 Git 忽略，因此下列原 tracked 路徑顯示 `D`；備份內的八個檔案都仍在：

`board-matches.json`、`jetfuel-cn-official.md`、`ppi-catalog.json`、`product-taxonomy.csv`、`product-taxonomy.json`、`product-taxonomy.md`、`tracked-series.json`、`trade-analysis.md`。

本次保留這個狀態，沒有還原回根目錄，也沒有提交其刪除。證據在封存的 `project/e0d588b3-faf3-497f-8238-3b26e177fd18.jsonl`（UTC 00:46–00:52）與 `memory/multi-book-expansion-progress.md`。

搬移不影響 ingest/export/refresh。兩支開發用產生器 `scripts/gen_series_config.py`、`scripts/gen_taxonomy_docs.py` 仍硬編碼舊 docs 根路徑，重新使用前需調整輸入位置；不要為跑產生器而撤回使用者的資料夾整理。

## 保留的後續事項

1. 桌面軟體 S1–S5 已實作；Windows 與兩種 Mac 架構的完整歷史安裝包均已產出。最新完整 CI 的四個工作全數成功，安裝檔已下載並核對雜湊；同事實機驗收仍待完成，詳見桌面版驗收記錄。
2. 種子已加入 `--for-distribution`：只清理快照的六項主機／診斷欄位，保留價格、修訂、設定與追溯；正式包拒絕一般未清理的 seed。正式 Release 仍待同事驗收。
3. 既有採價流程：金投失敗月份可針對性重試；已回補後仍淺的 46 欄主要是來源歷史範圍限制，不代表漏抓。
4. 碳酸鋰工業級與電池級已於2026-09-08正式回填階段拆分；移除錯誤HISTORY_FILL，工業級獨立顯示，原始觀測保留。詳見下方正式回填驗收。
5. 八檔搬移的版本控制方式、兩支產生器輸入路徑，於下一次整理開發文件時處理；`bin/` 舊診斷腳本僅供歷史追查。

## 桌面版實作與驗收（開工後）

- `codex/desktop-app` 為獨立開發分支；保留原八個文件移動狀態，未把它們的刪除納入桌面實作。
- 新增 paths、共用 service、OS 資料鎖、整個輸出資料夾的匯出鎖、原子 Excel 替換、settings、Tk 工作佇列／取消及 Windows／macOS 排程。舊 CLI、VBA 輸出與付費 Excel 注入入口沿用並加入共同寫入鎖。
- 桌面版七本輸出為繁中 `.xlsx`。首次匯入只在 DB 不存在時進行，已存在 DB 不被 seed 覆蓋；migration 原子執行，較新 schema 拒絕降版。
- 種子包含 479,839 筆 observation、684 series、1,056 series_version、283,699 fetch、55,237 blob 記錄與 281,540 parse_result；不附 raw 檔。發布副本清理 `run.host/argv/error`、`run_series.error_msg`、`fetch.error_detail`、`parse_result.error_detail`，用 secure_delete + VACUUM 移除舊頁內容；正式 DB 不更動。
- 發布稽核已解析完整歷史設定與九份打包 TOML，沒有偵測到未遮罩憑證或私人檔案依賴。19 個 `path` 參數屬於公開百川網 URL 路徑。原診斷中兩筆本機絕對路徑及主機名稱會由上述清理移除。
- Windows frozen 驗收已通過完整種子匯入、init、doctor、中文／空白路徑、七本無 VBA 匯出、Tk 8.6.15 開窗、排程預覽，以及 Yahoo 匯率 HTTPS dry-run。
- 獨立安裝位置 `build/install-acceptance` 實際安裝成功；解除安裝保留測試 DB、settings 及七本 `.xlsx` 共九檔，雜湊均不變。正式 `Feedstock\\daily-ingest` 保留。
- 獨立測試排程已能執行 frozen headless 入口，抓取四個 FX 序列並重建七本表。測試僅限獨立安裝副本、資料庫及任務，未宣稱 670 來源全數即時可用。
- GitHub Actions 的分支驗證使用無種子 TEST 包。已清理的完整種子另存私有草稿 `seed-2026-09-08-9c479f8d`，ID `384548609`；手動建置固定 tag、ID 與 manifest SHA，沒有發布該草稿。只有 seed 下載工作取得 GitHub 草稿所需權限，三平台編譯工作維持唯讀。

使用者說明在 [desktop-user-guide.md](desktop-user-guide.md)；可重現建置流程、授權與產物界線在 [build-desktop.md](build-desktop.md)。最新測試數、安裝包雜湊與 CI 結果記錄在 [desktop-acceptance.md](desktop-acceptance.md)。

## 七本價格空白檢查（2026-09-08）

使用者接著要求檢查七本空白價格，評估另搭管道回填。已完成現有約 400 天視窗的 587 欄、201,091 格唯讀盤點、來源與匯出語義獨立核對，以及重點公開來源／既有原文的隔離試解析。詳見 [回填評估](price-backfill-assessment-2026-09-08.md) 與 [587 欄清單](price-gap-columns-2026-09-08.csv)；正式資料庫、七本 XLSM、設定與排程尚未變更。

後續優先修復：純 MDI 標題匹配、KCl 同口徑文字別名、合併月報屬性遺失、航煤官方備援被漏用及總覽取價不一致，並拆除碳酸鋰工業級補電池級的錯誤映射。MAP 可重解析 106 個既有原文日價，但模擬會改變 87 個原月報延用格，沒有減少原表空格；不能把新增來源筆數當成補空格數。港口／全國價、不同等級及無成交月份不得為消除空白而混填。

## 正式回填完成（2026-09-08）

使用者已明示授權修正、正式寫回與管道建置。上節列出的解析／匯出問題均已修正，另加中油工業LPG不調價公告來源與可續作的 `feedstock backfill --plan … --export`。17個回填工作成功，正式DB新增286筆價格及66筆事件、既有價格修訂0；8個金投漏月份的173筆新價逐份raw核對通過。備份、run、原文、SHA與版本保留。

七本 `docs/*-price.xlsm` 已重建至2026-09-08。共同201,091格：補入613、更新259、清除7個工業級誤填電池級值；新增工業級碳酸鋰欄282格有值，總欄數588。七本VBA完全不變、沒有刪除舊日期。航煤官方/估算優先、總覽日期價格來源、月末值標記與中油有限有效期均經獨立驗證。

完整本機測試556項通過、Ruff/DB健康檢查通過。原07:00／11:00／15:00排程啟動檔已改為完整 `feedstock refresh`，採價後重建七本並保留退出狀態。沒有把歷史回填加入每次排程；失敗月份按清單續作，日常保留增量抓取。原八項文件移動仍不提交。

最新驗收：[price-recovery-acceptance-2026-09-08.md](price-recovery-acceptance-2026-09-08.md)；操作：[backfill/README.md](../../backfill/README.md)。受限歷史、不同牌號與無報價空白仍不得造值；桌面新安裝包／更新種子屬後續發行工作，不能將本機七本寫回當成已更新所有同事電腦。

正式回填程式與七本檔案commit `1610c56`；GitHub分支驗證[34217570454](https://github.com/madeofroc-arch/feedstock/actions/runs/34217570454)三平台全數成功，seed工作按未啟用帶種子建置的設定略過。匯出鎖檔 `docs/.*.lock`屬本機執行狀態，保留inode供互斥鎖使用並由Git忽略。

## 安裝包更新至 0.2.1（2026-09-08）

使用者要求同步安裝檔與 GitHub。版本 commit `b4a3193` 已推至 `codex/desktop-app`，分支驗證 `34222075655` 通過。完整資料建置 [34222337876](https://github.com/madeofroc-arch/feedstock/actions/runs/34222337876) 四工作全數成功；三平台下載產物均核對 SHA-256、版本與種子 manifest，完整種子匯入／doctor／七本 XLSX／GUI 驗證通過，Mac 原生排程驗證通過。

新種子 `78b53fc322644666885d9fa7b2d33db6`，私有草稿 tag `seed-2026-09-08-78b53fc3`、Release ID `384681556`；manifest SHA `74d1340ec82ae7f617e36da88b8168b6668c780451a00dda61e19b7233802997`。內容為 480501 observation、685 series、1067 series_version、285764 fetch、55828 blob、283605 parse_result。清理六項診斷欄位，不附 raw，未更動正式資料庫。

安裝包存於 `dist/ci/34222337876/`，GitHub 預覽版下載頁為 [v0.2.1](https://github.com/madeofroc-arch/feedstock/releases/tag/v0.2.1)。版本說明見 [release-0.2.1.md](release-0.2.1.md)。種子只供首次建立 DB；既有 DB 不被安裝覆寫，其他電腦歷史回填需另行執行。尚無同事實機驗收，故維持預覽版；未合併 main。

安裝檔 SHA-256：

- Windows：`9dc8d2178890aa7515ecf58e0d3e3f09f9e0d91c0463e9dda4d7084d17dd0147`
- Mac arm64：`d100746f1746235933c0b621202d36bb978d12a71f6b0d37a5e189be53c723b7`
- Mac x86_64：`dc05e8f03ea0b5bb112c78d26a597c1573ffeeb149281fc15cf02c726672a207`

## 使用者驗收完成與 main 合併（2026-09-08）

使用者明確確認實機驗收完成，授權合併與將完整既有正式資料庫植入新版安裝檔。已透過 [PR #1](https://github.com/madeofroc-arch/feedstock/pull/1) 合併 `codex/desktop-app` 至 `main`，merge commit `4fd7a900c96c7ed302d82072cde5f4a53bbb645e`；本機亦切至 main。上述「待同事驗收、未合併 main」為歷史狀態，已完成。八項既有文件移動仍未提交。

0.2.2 從合併 commit 重建，並啟用 main push 分支驗證。main 分支建置 `34225627120` 成功；完整種子建置 [34225872994](https://github.com/madeofroc-arch/feedstock/actions/runs/34225872994) 四項全數成功，含三平台完整 DB 匯入、doctor、七本 XLSX、GUI 及 Mac 原生排程驗證。

正式 DB 快照種子 `db439f8b906c409ea4e1168b14a4dd53`，私有草稿 tag `seed-2026-09-08-db439f8b`、ID `384707892`，manifest SHA `dc14440d58bce233677dc450bb784603dac1abeae31c051f282f082b1e2491ee`。480501 observation、685 series、1067 series_version、285764 fetch、55828 blob、283605 parse_result；與 0.2.1 資料內容相同，未新增或混入 repo 根舊 DB。僅發布經診斷欄位清理的快照，不附 raw。

成品目錄 `dist/ci/34225872994/`；正式版 [v0.2.2](https://github.com/madeofroc-arch/feedstock/releases/tag/v0.2.2)，版本說明 [release-0.2.2.md](release-0.2.2.md)。完整歷史種子用於首次建立資料庫，安裝不覆寫既有使用者資料。

## 總覽價格與原始單位拆欄（2026-09-09）

依使用者要求，七本既有「總覽(當日)／總覽(當月)」的價格欄改名「人民幣計價／美金計價」，右側各增「單位」。總覽還原來源報價數量基準（bbl、MT、kg、L、KL、gal、MMBtu 等），保留 as-of 匯率；分類歷史分頁沿用原口徑。INE 原油 703.3 為 CNY/bbl，Brent 99.33 為 USD/bbl。非人民幣／美金來源仍以美金欄換匯顯示，保留原數量單位；美分來源標 UScent。

共 11 個總覽頁寫回七本正式 XLSM；石油化學原先佔檔，使用者關閉後已完成。寫回前備份 `build/overview-units/writeback-backup/`，其餘分頁值／公式與 VBA 核對不變；驗證報告 `build/overview-units/verification.json`。匯出程式已同步修正，完整 558 項測試通過。此次未重新發布 GitHub 安裝檔，v0.2.2 不包含本次排版變更。

## 0.2.3 資訊站介面、中英文與新版安裝檔（2026-09-09）

使用者確認總覽拆欄後授權重發安裝檔，再補充介面美化、英文安裝應使用英文，以及更名「原物料價格資訊站」。以上均納入 0.2.3。介面增加目錄斑馬紋、統一間距／配色／字級、可捲動版面；英文為 Commodity Price Information Hub。安裝器將語言寫入安裝目錄 ui-language.txt；Settings.language（auto/en/zh-TW）允許使用者明示選擇，重新啟動套用。舊設定檔相容，輸出檔名、活頁簿及來源原文保持原語言，不因 UI 語言改名。

建置 commit `f557c6ef647424d2520f8ec0c5a0b7434f48c078`；[完整 CI 34315481372](https://github.com/madeofroc-arch/feedstock/actions/runs/34315481372) 四項全數成功，562 tests 通過。三平台 frozen 程式均核對總覽新欄位、每筆價格附單位，以及中英文主畫面／設定／排程。Windows 在拋棄式 runner 實際以英文、繁中各安裝一次，未使用語言環境變數，確認安裝選擇正確延續到程式；證據 installer-language-smoke.json。下載成品再次核對三平台 SHA、版本、種子及雙語 smoke。

新種子 `9a65e34699f8429db245c3a7895d8e97`，tag `seed-2026-09-09-9a65e346`、Release ID `385248283`；manifest SHA `1075f8eda34e137426328acf8b53d75a2c18f9355976c12f84e2da0546a3c408`。480741 observation、685 series、1297 series_version、288213 fetch、56551 blob、286046 parse_result；包含完整正式歷史，僅清理發布副本診斷欄位，無 raw。

成品在 `dist/ci/34315481372/`；[正式版 v0.2.3](https://github.com/madeofroc-arch/feedstock/releases/tag/v0.2.3)。安裝後用「重建 Excel」套用新版總覽，既有使用者 DB 與設定保留。Windows SHA `96c860ba8166ac5fd3411988ae1145fb320f16fd496216188d520819a0eb53c1`；Mac arm64 `7c6aecfdc8ff61de950dac850f97539b12345d5c74034a853ab14d3d5b597dec`；Mac x86_64 `324ff86590b6e21bd66cee5771ad053deb1096b1c33467ed070df7c1d9f32146`。原八項文件移動仍不提交。

## Windows 自動排程無視窗執行（2026-09-12）

使用者要求時段爬蟲在背景執行、不跳出 CLI 及留下命令視窗。確認本機 `Feedstock\daily-ingest` 原先直接啟動 `bin/ingest.cmd`；今日 15:00 最後結果為 `0xC000013A`，日誌末尾為 `^C`。已只替換正式排程的 Action，改成目前 uv 環境的絕對 `pythonw.exe -m feedstock.app --headless --data-dir <正式資料位置> refresh`，工作目錄維持本 repo；七本正式 XLSM 更新範圍保留。07:00／11:00／15:00 觸發器、使用者權限、IgnoreNew、電池與補跑設定均逐段核對不變。2026-09-12 16:49 狀態 Ready，下次為 2026-09-13 07:00。

排程產生器與 preview 同步修改，重新 `feedstock schedule install` 不會改回批次檔；`bin/ingest.cmd` 仍保留為手動相容入口。開發版桌面排程若找不到 pythonw.exe 會明確報錯，不再退回會開命令視窗的 python.exe。已安裝的 Windows 桌面版原本就使用無視窗 Feedstock.exe，本次沒有更換安裝檔。

無視窗入口將進度、錯誤、開始時間及退出狀態附加到資料位置的 `logs/headless.log`；完成或失敗均自動退出。舊 `scheduled-refresh.log` 保留。正式排程及原啟動檔備份位於 `%LOCALAPPDATA%\Feedstock\scheduler\windowless-cd65f918ca5848b89628f3d7dce2303f\`；驗證證據在 `build/scheduler-windowless-20260912/verification.json`。

571 tests 與 Ruff 通過。Windows 真實 pythonw 子程序測得 console handle 為 0、stdout/stderr 為 None，成功／非零／例外均自動退出並保留中文日誌。另以隔離資料位置註冊臨時系統排程，驗證 CLI help 結束結果 0、無效命令結果 2，均回到 Ready，測試排程已移除。未重跑全套網路採價，也未將今日七本更新、原八檔移動、output／tmp 等既有改動納入本次提交。

程式 commit `97e9b03d2430a31ca17a008a4a57f74b6d7de85c` 已推送 main；[分支驗證 CI 34684300912](https://github.com/madeofroc-arch/feedstock/actions/runs/34684300912) 的 Windows、Mac ARM、Mac Intel 三項建置與各自檢查全數成功。本次為不含種子的分支驗證，種子工作依設定略過，沒有發布新版安裝檔。

## 0.3.0 查價儀表板、國際來源及跨產業總表（2026-09-12）

使用者核定完整 B「跨市場比較版」，不含 RAG 與 C 版提醒。`codex/market-dashboard` 的原始碼已合併至 main，建置 commit 為 `beb9249d64fa8c7710936fa65f69f0cf52414624`。沿用 Tk／ttk，新增繁中／英文查價儀表板、搜尋與篩選、收藏、最多四條走勢比較、來源設定及共用唯讀價格服務。核心爬蟲不載入 Matplotlib。

已加入 6 條 EIA/FRED、4 條 Methanex、10 條 Eurostat、2 條 MPOB 與 EUR/USD，正式 run 1139 全數成功。新增 5,961 筆有效報價與 110 筆來源明示無報價紀錄；正式 DB 共 488,939 observation、708 series。原有 482,868 筆觀測逐筆雜湊不變，沒有修訂或覆蓋。Census 十條月度來源完成設定及純解析測試；使用者明示「尚無，先建好來源設定」，保留待金鑰，未冒稱線上取價成功。

七本正式 XLSM 與新總表由同一快照 `303776` 寫回。總覽價格與原始單位分欄，增加價格類型、更新狀態、原幣漲跌與來源追溯，月價及季價分頁。592 列七本總覽、703 列跨產業總覽及 110,741 筆分析明細核對通過。七本 VBA 不變；原分類只補上兩格本輪前已在 DB 的原油更新，其餘 217,535 格不變。FAMILY／EN_OVERRIDE、既有修訂與核定回填保留。

597 tests、Ruff、doctor 通過；暖查詢約 0.193 秒，四商品一年資料約 0.010 秒。[完整種子 CI 34693200189](https://github.com/madeofroc-arch/feedstock/actions/runs/34693200189) 四項成功；[main 分支 CI 34693510317](https://github.com/madeofroc-arch/feedstock/actions/runs/34693510317) 三平台成功。已下載核對三平台 SHA、種子、八份 Excel、雙語 GUI 與排程報告；Windows 額外以隔離舊 DB 副本驗證新版保留所有原觀測、設定、收藏及金鑰。

新版內附完整歷史種子 `1d26358b24884734ab3e4aa6eb8a005a`，私有草稿 tag `seed-2026-09-12-1d26358b`、ID `387555794`，manifest SHA `dad0bad2002a5ba818c0cb74887db121a1e1d25894d536274351606ce123aee5`。只清理發布副本的六個診斷欄位，不附 raw、金鑰或個人收藏；既有 DB 不被 seed 覆寫。

安裝檔與跨產業總表見 [v0.3.0](https://github.com/madeofroc-arch/feedstock/releases/tag/v0.3.0)，[交付紀錄](market-dashboard-status.md)列出證據、SHA 與限制，[操作指南](market-dashboard-guide.md)說明使用方式。原八項文件移動、output／tmp 等既有本機內容仍未提交。正式排程沿用主專案無視窗入口與原時間，主專案相依環境已升至 0.3.0；未在使用者機器安裝／移除正式應用程式，也未宣稱同事已驗收此新版。

## 0.3.1 排行榜與比較操作優化，本機交付（2026-09-13）

使用者要求市場總覽獨立為七大產業上漲／下跌前十、指定查詢產業順序、改名品項、移除原始來源按鈕、放大星星單擊收藏及改善比較。最終程式 `ac44672d288815c799cee5f4158341f49b4001cc` 已合併到本機 main，主專案與隔離工作目錄環境皆為 0.3.1。新的比較頁直接搜尋選品、逐項移除、四線、三年期間、個別首筆起點、逐項缺價原因及獨立縮放／存圖大視窗；存圖保留完整圖例與起點日期。修正同口徑版本／發布頻率改變阻擋走勢與單品查詢取消比較圖；真實單位、規格及條件仍驗證，價差維持嚴格群組限制。

七本正式 XLSM 共 12 個總覽欄名改成品項，修改前備份保留；其餘 XML／VBA parts 位元組不變，價格、公式、巨集、FAMILY／EN_OVERRIDE 未修改。這項欄名 commit `7a8664e` 也包含此前排程已產生的正式七本更新，沒有還原那些價格。正式 DB 本輪只做唯讀快照，不寫舊報價；原排程繼續運作。八個文件既有移動與 output／tmp 仍保留且不提交。

亦同步設定報表資料夾 `C:\Users\user\Documents\原物料價格` 七份既有 XLSX 與 docs 根總表的 12 個標題儲存格，非標題 package parts 完全一致。這些生成 XLSX 未納入 Git；本機修改前備份及 audit 在隔離工作目錄 `build/dashboard-usability/existing-xlsx-backup/`、`existing-xlsx-header-audit.json`。

最終 601 tests（29.70 秒）、Ruff、doctor、中英文 Tk／TkAgg／frozen GUI 通過。近一年 703 項商品中 687 項有可繪製資料，其餘 16 項缺期內報價；四商品暖資料查詢 0.003–0.035 秒。八份 XLSX 由同一種子快照 `309749` 產生，703 項最新總表與查價服務核對、單位／品項欄名核對、待重建為零；舊 DB 副本 482868 筆原觀測及設定、收藏、測試金鑰雜湊不變。

本機 Windows 完整 PyInstaller／Inno Setup 建置成功，完整 ZIP／manifest／種子 SHA 及 bundled 私密檔案排除均核對。種子 `35672ff690a24b38965dd91c7bfde716`，489220 observation；安裝檔與可攜 ZIP、八份報表、驗證報告及說明在主專案 `dist/release-0.3.1/`。詳見[交付紀錄](dashboard-usability-status.md)與[0.3.1 本機說明](release-0.3.1.md)。未在使用者正式安裝位置執行安裝／解除安裝；Windows 桌面擷取全黑、操作在重選後仍 `Access is denied`，人工畫面驗收仍待可操作桌面。

**使用者最新指示：先不要推 GitHub，只存本機。** `c0e9c92` 及之前程式在此指示之前曾推 main，私有種子草稿已建立但未發布。最後 seeded CI 因 GitHub 帳戶付款或支出上限未啟動；此前 main TEST CI 的 Windows／Mac Intel 成功，Mac ARM 同樣因計費限制未啟動。最終 `ac44672` 及本段文件只在本機；沒有發布 v0.3.1，也沒有製作此版 Mac DMG。後續應遵守本機交付指示，不能因歷史發布授權就自行恢復推送或建置。Census 仍按既有答覆等待金鑰，不再詢問。

## 0.3.2 較慢來源延後重試，本機交付（2026-09-14）

使用者回報 338/694 SA 後久等，並要求先跳過較慢來源，其他來源完成後再重試。唯讀證據確認下一條西班牙 LAB 才是主要原因：觀測 cursor 仍在 2017，舊版每輪重抓 112 個月份，GUI run 1144 花 35.8317 分鐘。新版保留近 200 日修訂檢查，只需 7 個月份，觀測日期及舊價格不動；按同口徑的連續成功區間查詢，不跳過失敗、取消、未連續檢查或歷史操作。

本機 main 程式 `443786fca9d100057a02d5d13f410ee935eee003`，主專案 uv／原無視窗排程入口已更新為 0.3.2。桌面、舊 CLI／Excel 及背景更新均兩輪：第一輪每請求 10 秒、每來源 60 秒；完成全體後再重試較慢來源，第二輪 30 秒、最多三次、每來源 300 秒。同頁商品共用各輪等待結果，最終不重複統計。HTTP 專用程序有完整等待期限、10 秒進度及可取消／回收；Windows 無視窗，pythonw 父程序使用隱藏 python.exe HTTP 子程序。長限流等待不提早重試。原始 knowledge time、append-only 修訂與實際觀測 cursor 保留。

626 tests、Ruff、doctor 通過；實際唯讀 7 月份與另一匯率來源共 10.48 秒，西班牙沒有發布新價。Windows 完整建置、完整種子、八份 Excel、雙語 frozen GUI、TkAgg、HTTPS 及排程 preview 通過。GUI／CLI 改動模組編譯一致，ZIP CRC 及 private files 排除通過。內附正式 DB 唯讀一致快照 489442 observation，seed `d304f7acb6e04972b9cacd61f0774f2d`；發送副本清理六項診斷欄位，不附 raw／個人設定／金鑰。

安裝檔與可攜 ZIP 在主專案 `dist/release-0.3.2/`，詳見[交付紀錄](ingest-wait-status.md)及[0.3.2 操作](release-0.3.2.md)。使用者 GUI 修正時仍是跑中的 0.3.1；未執行正式安裝／解除安裝或終止該程序。安裝新版前須完成／安全取消並關閉舊版。正式 DB 本輪只做診斷及快照，原排程仍可自行寫入；七本 XLSM 的既有排程 M、八項文件 D 與 output／tmp 保留不提交。**仍只存本機，沒有 GitHub 推送或發布，Mac 0.3.2 未建置。Census 不再詢問金鑰。**

## 0.3.3 總覽頻率與到期更新，本機交付（2026-09-14）

使用者要求簡化較少使用的旬／週／季選項，並調整每次立即更新都檢查 694 項的行為。市場總覽主列改成日報價／月報價；其他頻率只列所選產業有可比較報價的旬、週、季，沒有資料則隱藏，切換後不適用時回到日報價。價格頻率仍分開排行。

立即更新改為到期檢查：日價成功檢查後一小時內略過，其他頻率為 24 小時。所有亞洲／國際月度參考納入；失敗、取消、新來源及設定／解析／價格口徑變更仍可重試，完整檢查另保留。舊無視窗 `refresh` 預設改為相同規則，`refresh --full` 可明確完整檢查；未改系統排程、觸發時間或正式 XLSM 輸出位置。沒有到期來源時只重建既有報表，不啟動 HTTP／新增空白 run／推進成功抓價時間。

程式 commit `fe786417e13118f850f07dd0ea8ff8f2d5dd0117` 已本機合併 main，主專案 uv 版本 0.3.3。659 tests、Ruff、doctor 與雙語 Tk 通過；Windows 完整種子建置 14 項檢查、八份報表、雙語 frozen GUI、頻率／兩種更新按鈕、TkAgg、排程 preview、HTTPS、GUI／CLI 十一模組及 ZIP 2151 檔 CRC／複製 SHA 均通過。正式 DB 當次唯讀試算 694 可用、245 待查、449 可略過，0.051 秒；數量隨時間與狀態改變。

安裝檔在主專案 `dist/release-0.3.3/`，詳見[操作說明](release-0.3.3.md)與[交付紀錄](update-usability-status.md)。seed `d731188b5d554526b78c99868f2ab85d`，489659 observation、708 series、1320 series_version、319153 fetch，完整正式 DB 唯讀一致快照；傳送副本清理診斷欄位，沒有 raw／個人設定／金鑰。安裝檔 SHA `2b4f23c1548de07654738bd56a6903a8bf07f744098a6a95ce44b08fcc5bc185`。沒有執行正式安裝或關閉舊程式；七本既有 M、八項檔案搬移 D 與 output／tmp 保留。**只存本機，沒有 GitHub 推送／發布或 Mac 0.3.3；Census 金鑰依既有答覆保留待設定，不再詢問。**

## 0.3.4 月報價排行日期限制，本機交付（2026-09-14）

使用者要求市場總覽月報價排行榜不列超過兩個月的資料。七大產業採最新實際報價日期的近兩個日曆月範圍，包含起始日；先篩選再排行與計算漲跌家數。2026-09-14 查看時，2026-07-14 起可列入，更早排除。月底／閏年／跨年正確；抓取或有效期確認不刷新舊報價日期，月排行顯示原報價日期及近兩個月說明。上次比較報價、商品查詢、完整歷史及其他頻率保留。

程式 commit `c1fdad4f48f2dcf02b252a6c55b653f6449fb098` 已合併到本機 main，主專案 uv 版本 0.3.4。665 tests（39.84 秒）、Ruff、隔離 doctor 與雙語 Tk 通過；正式 DB 唯讀核對排除石油化學 39、油脂化工 31 項過期月報價，暖排行 0.0023 秒。Windows 完整種子建置 14 項檢查、八份報表、雙語 frozen GUI 的新日期規則／空白說明、TkAgg、排程 preview、HTTPS、GUI／CLI 十一模組一致、ZIP 2151 檔 CRC／複製 SHA／私密檔案排除均通過。

成品在主專案 `dist/release-0.3.4/`，詳見[0.3.4 本機說明](release-0.3.4.md)。安裝檔 SHA `a8922fa9b520e269868430b5613c713c359388290f3b1326aea39ade39ee58d7`。沿用當日 0.3.3 的完整種子 `d731188b5d554526b78c99868f2ab85d`（2026-09-14 15:06，489659 observation）；已有 DB 不覆蓋。未執行正式安裝、關閉使用者程式、修改系統排程或寫入正式價格資料；七本既有 M、八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.4 未建置；Census 金鑰依既有答覆保留待設定。**

## 0.3.5 原料羅盤品牌，本機交付（2026-09-14）

使用者核定 N3／P3／D3 並授權實作：繁中「原料羅盤」、英文 MateriaCompass，副標保留「原物料價格資訊站」。藍金羅盤中央加入附件的 π 造型，並放大中央六角形與 π。主介面、標題列、視窗／工作列圖示、設定及提示對話框、Windows 安裝程式／檔案屬性／開始功能表／桌面捷徑已更新。舊捷徑只在仍指向同一安裝位置時轉換；Windows AppId、安裝／資料位置、Feedstock.exe、CLI 與排程識別保留。Mac 新建置設定使用 MateriaCompass.app 與核定 ICNS，本輪未建置 Mac。

GUI 建置 commit `44c88c820a47f4b54e8e063ea1397fb1312b4559`。665 tests（40.28 秒）、Ruff、隔離 doctor、雙語來源／frozen GUI、Windows 完整種子 14 項檢查、八份報表、TkAgg、排程 preview、HTTPS、ZIP 2166 檔 CRC 及複製 SHA 通過。獨立 AppId 與捷徑資料夾的隔離安裝，驗證繁中／英文、舊捷徑遷移、未勾桌面選項時遷移、其他程式舊同名捷徑保留及解除安裝清理；完整測試 DB 與設定三次安裝及解除安裝前後 SHA 不變。

成品在主專案 `dist/release-0.3.5/`，詳見[0.3.5 本機交付](release-0.3.5.md)。安裝檔 `MateriaCompass-0.3.5-windows-x64-setup.exe`，SHA `0559815099599011036f7c796411b370154d56e3d1d3de0ef995e507f65598b5`。最新正式 DB 一致唯讀快照 seed `635dbe8aa3fa4a01a3f9dc8c4f1b20ba`（2026-09-14 16:13，489781 observation）內附完整價格與修訂，不附 raw／個人設定／金鑰，已有 DB 不覆蓋。核定圖稿及內建 imagegen 提示詞在 `src/feedstock/assets/branding/`。

未執行使用者正式安裝、關閉使用者程式、修改正式系統排程或寫入正式價格資料。七本既有 M、八項搬移 D、output／tmp 保留。**只存本機，不推 GitHub／發布；Census 依既有答覆保留待設定，不再詢問金鑰。**

## 0.3.6 商品／品項短名稱，本機交付（2026-09-14）

使用者要求新增商品名稱沿用原命名排版，金投、卓創、生意社、中國商務部、MOEA／路透等來源不要重複寫入商品／品項。新增顯示用短名稱、來源註記清理及國際進出口名稱，套用共用查價服務與英文匯出；不改商品鍵、牌號、地區、報價條件、頻率、來源、解析設定或價格修訂鏈。完整唯讀盤點 712 條序列，中文名稱 160、英文 62 處調整，其他身份欄位無差異；繁中／英文來源仍可搜尋。

七本正式 docs/*-price.xlsm 與 docs/原物料價格總表.xlsx 已寫回，共 4,481 處名稱文字修改。其餘儲存格、價格、單位、日期、公式、樣式、凍結列、來源連結、圖表與 VBA 封裝內容核對相同。原檔在 output/product-names-20260914/backups/171938/。FAMILY／EN_OVERRIDE 與既有排程價格更新保留，七本既有 M 不混入程式提交；Documents/原物料價格/ 的既有副本沒有覆寫，新版重建會套用新名稱。

程式 commit fe71be7 已合併本機 main，主專案 uv 版本 0.3.6。675 tests（37.12 秒）、Ruff、隔離 doctor、雙語來源／frozen GUI、完整種子 14 項建置檢查、八份 Excel、TkAgg、HTTPS dry-run、排程 preview、六項 GUI／CLI 內嵌改動模組一致、ZIP 2,166 檔 CRC／私密檔案排除及複製 SHA 通過。

安裝檔與可攜 ZIP 在 dist/release-0.3.6/，詳見[0.3.6 本機交付](release-0.3.6.md)。安裝檔 SHA 8598a429ec237ff6009952c9fb38965de1440d92774f5c405eb5b5b065976b65。seed b4f0032c089046e4836c6159533f0fc1 為 2026-09-14 17:15 正式 DB 一致唯讀快照，489,793 observation、708 series、1,320 series_version、319,853 fetch；僅清理發送副本診斷欄位，不附 raw／設定／金鑰，已有 DB 不覆蓋。

沒有執行正式安裝、關閉使用者程式、修改系統排程或寫入正式價格資料。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.6 未建置；Census 依既有答覆保留待設定，不再詢問。**

## 0.3.7 原料海巡引擎與更新時間修正，本機交付（2026-09-15）

依使用者要求，繁中品牌改為「原料海巡引擎」，副標改為「市場價格資訊中心」；英文為 MateriaCompass／Market Price Information Center。移除頂部宣傳文字、市場總覽與商品查詢的統計副標；設定按鈕移至左側導覽下方、本機資料說明上方。Windows 安裝標題、程式屬性及捷徑同步更名，既有 AppId、安裝／資料位置、Feedstock.exe、CLI 與排程識別維持相容。

市場總覽的「最近成功更新」原本只看整批 run 的 `ok` 完成時間；704 個來源只要一個失敗就成為 `partial`，因此大多數來源成功也不更新畫面。新版改讀啟用序列的 `last_success_utc` 最大值，部分更新完成後即可顯示實際最近成功檢查時間，失敗或未執行來源不會推進。正式 DB 唯讀驗證由舊值 2026-09-12 19:40 改為實際值 2026-09-15 11:22（台灣時間）。另修正油脂來源含點號的 HISTORY_FILL key 在新版正式資料匯出時被誤判完整 key 的問題；七本與跨產業總表來源匯出全數成功，正式活頁簿未覆寫。

程式 commit `677525a` 已進入 0.3.7 安裝檔。677 tests（39.65 秒）、Ruff、doctor、來源八份 Excel 匯出、Windows 完整種子建置、雙語 frozen GUI、TkAgg、HTTPS dry-run 與排程 preview 通過。隔離實際安裝另驗證繁中／英文、舊 Feedstock／原料羅盤捷徑遷移、非本程式捷徑保留、語言升級、資料庫與設定保留及解除安裝清理。ZIP 2,166 項 CRC、種子 SHA 與私密檔案排除通過。

成品在主專案 `dist/release-0.3.7/`，詳見[0.3.7 本機交付](release-0.3.7.md)。安裝檔 SHA `925e410e85863a34a12f6678510f2e9018c5df14521f2ae8355306128227d54f`。seed `56e37a900f6e4ffab146c246ed2d7931` 是 2026-09-15 11:34 正式 DB 一致唯讀快照，490,378 observation、708 series、1,320 series_version、324,330 fetch；已清理發布副本診斷欄位，不附 raw／設定／金鑰，既有 DB 不覆蓋。

沒有執行使用者正式安裝、關閉程式、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.7 未建置；Census 依既有答覆保留待設定。**

## 0.3.8 圖表提示精簡與防閃爍，本機交付（2026-09-15）

商品查詢、走勢比較及放大比較圖表共用的滑鼠提示改為固定兩行，只顯示報價日期及原始價格／單位；移除商品名稱、來源、地區、價格類型與修訂編號。商品與來源識別仍保留於表格、比較清單及報價詳情。提示框不再參與 Matplotlib constrained layout，依圖中最長日期／價格預留固定尺寸；同一資料點與顯示方位不重複重畫，避免游標移動時圖表或文字框大小閃爍。

程式 commit `1cc90a5` 已進入 0.3.8 安裝檔。677 tests（43.39 秒）、Ruff、雙語來源 GUI、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run 與排程 preview 通過。來源及 frozen smoke 均確認提示只含日期／價格、不同長度價格的提示框尺寸與圖表軸位置固定、同一點只重畫一次；ZIP 2,166 項 CRC 及私密檔案排除通過。隔離實際安裝另驗證雙語、舊捷徑遷移、語言升級、資料庫／設定保留及解除安裝清理。

成品在主專案 `dist/release-0.3.8/`，詳見[0.3.8 本機交付](release-0.3.8.md)。安裝檔 SHA `17243b9812d35c7498474d12c0b56ea050f2a909402bbd151a826eefa39bf4a8`；可攜 ZIP SHA `43fc2bac54ce775f2bbf9d17cbdc6d3f49c8ea8e76f170003f749541ee4c4c97`。沿用 0.3.7 同日正式 DB 一致唯讀快照 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），既有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.8 未建置；Census 依既有答覆保留待設定。**

## 0.3.9 價格欄位與報價詳情精簡，本機交付（2026-09-15）

市場總覽及商品查詢的「原價／原幣價格」統一改為「價格」，「較上次%／漲跌％」統一改為「漲跌」並置中；畫面上的 TWD 改顯示 NTD，底層原始單位不變。「只看收藏」改為「顯示收藏」。來源下拉選單不再顯示括號內部代碼，同名來源會合併其底層管道；品項下拉選單隱藏 FAMILY 左側星號。

報價與來源頁移除頻率、修訂編號與資料取得時間，只顯示報價日期；來源移到有效期間下方。USD 換算價補上完整數量單位，匯率另行顯示 `USD/CNY = rate`，不再露出 `intl.fx.*` 與匯率資料日期。正式 DB 唯讀核對 703 項報價、32 個來源代碼／29 個顯示名稱、150 個品項名稱均符合新顯示規則。

程式 commit `1a1ef54` 已進入 0.3.9 安裝檔。677 tests、Ruff、doctor、雙語來源 GUI、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run、排程 preview、ZIP 2,166 項 CRC 與私密檔案排除通過。成品在主專案 `dist/release-0.3.9/`，詳見[0.3.9 本機交付](release-0.3.9.md)。安裝檔 SHA `57871d800fa4628b12ab5f0b43ce34208fda359c7d0e597ae50a4abecc2879dc`；可攜 ZIP SHA `9f56f996423d89bf3f63abea660d845d50027d9c6e6a8a1c6e53311180e3d3f2`。沿用正式 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），既有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.9 未建置；Census 依既有答覆保留待設定。**

## 0.3.10 原料海巡雷達品牌，本機交付（2026-09-15）

依使用者指定，繁中品牌由「原料海巡引擎」改為「原料海巡雷達」，英文品牌由 MateriaCompass（含使用者訊息中的 MateriaCampass 拼法）改為 MateriaRadar。主視窗、設定、提示、Windows 安裝資訊與雙語捷徑同步更新；核定的中央 π 藍金羅盤圖示及「市場價格資訊中心」副標維持不變。既有 Feedstock／原料羅盤／原料海巡引擎／MateriaCompass／MateriaCampass 捷徑只有在指向本程式時才會於升級後改名。AppId、安裝／資料位置、Feedstock.exe、CLI 與排程識別保留相容。Mac 封裝名稱也已更新，但本輪沒有建置 Mac。

程式 commit `b4e15938d242bd3304cb5d5803b819f75ae2acd1` 已進入本機 0.3.10 安裝檔。677 tests、Ruff、雙語來源 GUI、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run、排程 preview、ZIP 2,166 項 CRC 與私密檔案排除均通過。安裝檔產品名稱為「原料海巡雷達 / MateriaRadar」，版本 0.3.10。

成品在主專案 `dist/release-0.3.10/`，詳見[0.3.10 本機交付](release-0.3.10.md)。安裝檔 SHA `45f45fbb8fdd628effe1e6c42fd7717d98206011852f9f99af5695a132a4dbba`；可攜 ZIP SHA `1e0017e5bf09884c72808c9a7ce6bb6a7ec0b98e1c2c3d3538b1862a9fce10dd`。沿用正式 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），已有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.10 未建置；Census 依既有答覆保留待設定。**

## 0.3.11 走勢比較移除按鈕，本機交付（2026-09-15）

走勢比較選取清單的移除控制已由表格小字元改成 16 點粗體「×」獨立按鈕，採深紅字及淡紅停留底色，完整覆蓋移除儲存格。按鈕會隨視窗及欄位重排，點擊只移除所在列；Delete 鍵、清空選取及左側商品切換保留。

程式 commit `9fc5a2255c7ad3167d6ed69c4d175ef8f30a88d0` 已進入本機 0.3.11 安裝檔。677 tests、Ruff、雙語來源 GUI、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run、排程 preview、ZIP 2,166 項 CRC 與私密檔案排除均通過；三輪 frozen GUI 都實際核對按鈕可見、字級／粗體及點擊移除。

成品在主專案 `dist/release-0.3.11/`，詳見[0.3.11 本機交付](release-0.3.11.md)。安裝檔 SHA `4e6458c91404fb0289c50561d26d21a868c6742e517ae5c95b3c1917911e33be`；可攜 ZIP SHA `066b438c228dd5da42a43b6c1d68e20913ebabc81f274223ad2a511b731b1655`。沿用正式 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），已有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。**只存本機，不推 GitHub／發布，Mac 0.3.11 未建置；Census 依既有答覆保留待設定。**

## 0.3.12 放大打勾勾選框，本機交付（2026-09-15）

商品查詢及走勢比較的兩個「顯示收藏」，以及設定中的背景排程勾選框，已改為 24 × 24 像素。未選為白底灰框，選取後為青綠底白色「✓」；提供停留／停用狀態、較大內距及手形游標。自繪圖示不受 Windows 主題原生符號影響，收藏篩選、排程設定及鍵盤切換功能保留。

程式 commit `f30e3f96513375022a66a70b6cecf6c0e75989f0` 已進入本機 0.3.12 安裝檔。677 tests、Ruff、雙語來源 GUI、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run、排程 preview、ZIP 2,166 項 CRC 與私密檔案排除均通過；三輪 frozen GUI 都實際核對放大打勾樣式與切換。

成品在主專案 `dist/release-0.3.12/`，詳見[0.3.12 本機交付](release-0.3.12.md)。安裝檔 SHA `409386d8b75427a266a8bc1c91f024281a75bbb4fab91db1c7fec00a87a46a75`；可攜 ZIP SHA `270dff09836eedff8e214609682a93742e3b211b046e0536df2fab1f560dcb4b`。沿用正式 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），已有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。私人 `applehitmyhead-svg/MateriaRadar` 保持沒有舊 Git 歷史的 0.3.12 單一快照，並以 [GitHub Release v0.3.12](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.12)提供 Windows 安裝檔、可攜完整版、獨立壓縮資料庫、manifest、驗證報告及 SHA-256 給授權使用者。Windows x64 與兩種 Mac 分支驗證成功，但沒有 Mac 0.3.12 完整種子安裝檔；Census 依既有答覆保留待設定。Repo 目前沒有開源授權，未來公開程式碼與資料庫再散布需分開決定。

## 0.3.13 介面視覺與圖表操作，本機交付（2026-09-16）

依 PlayStation Design.md 的三層表面與清楚互動狀態重新整理桌面介面，保留原料海巡雷達自身的深藍、藍色與青綠品牌。一般按鍵、主要操作、產業／頻率選項、下拉選單及頁籤不再使用難辨識的白底；加入滑鼠停留、按下及停用狀態。左側導覽增加藍色選取與停留回饋，走勢比較控制項集中在淡藍控制區。

「↗ 放大圖表」已移入價格走勢卡片右上角，隨圖表可用狀態啟用；移除按鍵改為淡紅底，未選取勾選框改為淡藍底。繁中與英文介面共用同一視覺規則。Windows 原始畫面已逐頁核對市場總覽、商品查詢與走勢比較。

程式 commit `ff0ebee4fdd70b4f5517f435db569eb03b0035ef` 已進入本機 0.3.13 安裝檔。677 tests、Ruff、doctor、Windows 完整種子建置、八份 Excel、三輪 frozen GUI、TkAgg、雙語介面、排程 preview、ZIP 2,166 項 CRC 與私密檔案排除均通過；三輪 frozen GUI 均包含 `chart-corner-expand` 與 `high-contrast-buttons`。

成品在主專案 `dist/release-0.3.13/`，詳見[0.3.13 本機交付](release-0.3.13.md)。安裝檔 SHA `9aeedc0194053249f7f3a3b31a087f85c28adef468429ea52427a3c35ed03856`；可攜 ZIP SHA `fb616e58fae143b9befab055bf6f7b7a9250757353c51a3ef160d68a02e5975e`。沿用正式 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），已有 DB 不覆蓋。

沒有執行使用者正式安裝、修改正式排程、寫入正式資料庫或覆寫正式活頁簿。八項搬移 D 與 output／tmp 保留。原始碼與完整交付檔已發布至私人 [GitHub Release v0.3.13](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.13)，供已授權的協作者使用。Mac 0.3.13 未建置；Census 依既有答覆保留待設定。

## 市場總覽頻率與三日漲跌榜，本機程式更新（2026-09-30）

市場總覽的報價頻率固定為「日報價、週報價、月報價」三個直接按鈕，移除原本的「其他頻率」選單及旬報價、季報價入口。底層旬價與季價資料、商品查詢、走勢比較及 Excel 頻率口徑都沒有刪除或改寫。

日報價漲跌榜只收最新實際報價日在畫面日期往前 3 個日曆日內的 B／D 序列，邊界日納入，未來日期排除；週一仍可保留上週五報價。月報價依使用者後續指示由兩個月縮為一個日曆月，週報價邏輯維持不變；標題與空白提示會明示近三天或近一個月。

678 tests、Ruff、doctor，以及繁中／英文 Tk／TkAgg GUI smoke 均通過。正式資料庫只讀核對 703 項報價；2026-09-30 的日榜下限為 2026-09-27，實際進榜最早報價日為 2026-09-28；月榜下限為 2026-08-30，實際進榜最早報價日為 2026-08-31。沒有寫入正式資料庫、修改正式 Excel、重建安裝檔或推送 GitHub；既有七本 M、八項搬移 D 與 output／tmp 均保留。

## 0.3.13 Release 安裝檔重建（2026-09-30）

依使用者要求，以已推送的 `46caee583d8347630f38c12ee3f39cb626b6a451` 重建 Windows 完整資料版，版本維持 0.3.13；市場總覽只有日／週／月選項，日榜三天、月榜一個月。既有 v0.3.13 tag 保留，Release 註明重建來源提交與日期，替換安裝檔、可攜 ZIP、驗證報告與校驗清單。

沿用已發布的 2026-09-15 完整正式快照 seed `56e37a900f6e4ffab146c246ed2d7931`（490,378 observation），獨立資料庫及 manifest 相同。種子匯入、schema／六個資料表筆數、八份 Excel、三輪 frozen GUI（en／zh-TW／en）、TkAgg 與排程 preview 全部通過。GUI 與 CLI 中的 market、market_views、dashboard 內嵌程式碼與來源逐一相同；ZIP 2,166 項 CRC 通過，私密檔案排除。詳細驗證在 `build/rebuild-0.3.13-20260930-verification.json`；完整交付資訊見 [0.3.13 交付紀錄](release-0.3.13.md)。

新版安裝檔 SHA `53b9f1b13bb6d17c0b8d5db35c13308a19cdff61b4b70c7c36ac6bcad6e6e97c`，可攜 ZIP SHA `3e44cc533dd09bc27345c68258749fb8483cc7d8d603b1484a2f570724fe5a11`。已更新桌面單檔 `C:\Users\user\Desktop\MateriaRadar-0.3.13-Windows-x64-Full-Data-Setup.exe`；舊 Release 與桌面安裝檔備份在 `dist/release-0.3.13-backup-20260930-213905/`。

本輪未在使用者正式安裝位置執行安裝／解除安裝，沒有改動正式資料庫、排程或 Excel；七本既有 M、八項搬移 D 與 output／tmp 保留。沒有建置新版 Mac。

## 匯率排除商品與漲跌榜，本機程式更新（2026-10-05）

查價服務原本只排除 `intl.fx.*`，漏掉 `tw.fx.usdtwd`（中央銀行美元兌台幣）。現在所有地區的 `.fx.` 序列都只作換算輸入，不進入商品目錄、商品／品項選單、商品查詢、比較商品清單或市場總覽漲跌榜。搜尋與排行榜另有相同的排除檢查，避免既有報價清單重新帶入匯率；未抓取的設定序列也不再顯示成空白商品。

匯率來源、更新設定與歷史資料保留；美元換算仍依報價日期使用歷史匯率。新增回歸測試涵蓋已存／未抓取匯率、收藏篩選、既有比較組合、日／週／月排行榜與台幣／人民幣換算。683 tests、Ruff、doctor 均通過。正式 DB 唯讀及繁中／英文 Tk 實際資料介面核對均確認 702 項商品、0 項匯率商品，七產業三頻率榜與比較選單無匯率；正式 DB 六條匯率仍有原始紀錄，台幣商品換算正常。

本輪只更新本機程式與交接紀錄，未推送 GitHub 或重建安裝檔；已發布的 0.3.13 安裝檔尚未包含此修正。正式資料庫、排程與七本 Excel 沒有寫入；既有七本 M、八項搬移 D 與 output／tmp 保留。

## 0.3.13 匯率排除修正安裝檔，本機交付（2026-10-06）

依使用者「先修正安裝檔案，還不要推 GitHub」要求，以 `271e1820e0ee46f700687a831774fa2973d7a6a4` 重建 Windows 完整資料版，版號維持 0.3.13。修正版在 `dist/release-0.3.13/`，桌面單檔 `C:\Users\user\Desktop\MateriaRadar-0.3.13-Windows-x64-Full-Data-Setup.exe` 已替換並核對相同，86,391,519 bytes（82.39 MiB），SHA `2b7a7fed7595af0a494c913d606079289bc005bf31935ecac50d2e87e4ac03c5`。舊交付檔及桌面單檔已備份於 `dist/release-0.3.13-backup-20261006-fx/`。

沿用完整正式快照 seed `56e37a900f6e4ffab146c246ed2d7931`，2026-09-15 建立、490,378 筆 observation；種子匯入、六表筆數、八份 Excel、三輪 frozen GUI（en／zh-TW／en）、TkAgg、排程 preview 全部通過。GUI／CLI 的 market、market_views、dashboard 內嵌程式碼均與來源相同，兩個內嵌查價模組的隔離資料實測均為 702 項商品、0 項匯率商品、六條匯率保留；搜尋、收藏、比較、日／週／月榜與台幣／人民幣歷史換算通過。ZIP 2,166 項 CRC、私密檔案排除、安裝檔版本及交付校驗清單通過。

詳見 [0.3.13 交付紀錄](release-0.3.13.md) 與 `build/rebuild-0.3.13-20261006-fx-verification.json`。**沒有推送 GitHub 或更新線上 Release。**沒有執行使用者正式安裝、改動正式資料庫／排程／Excel；既有七本 M、八項搬移 D 與 output／tmp 保留。新版 Mac 未建置。

## 0.3.14 全產業榜單、日曆與來源審核，本機交付（2026-10-07）

來源提交 `ab0e94d2c280b3b68625508ae75315362b28abf3`。七產業榜單移除十筆上限，另列持平報價；六產業看似空白的主要原因是舊畫面隱藏持平。日榜近三天、月榜近一個日曆月保留。商品詳情兩個切換按鈕固定大小，商品走勢與比較四個起訖欄位新增年月日日曆，上下限由有效歷史及核定回填決定，排除未來、撤回、舊修訂。比較資料範圍取聯集；一般期間以最新實際資料日倒推，自訂期間增減商品時維持在可用範圍內。

來源審核停用 2005–2017 航空煤油靜態歷史源與不可靠乙烯彙整頁；已從設定移除的五個舊項目不再被舊 DB active=1 帶回日常清單。日常商品由 702 項整理為 695 項，歷史完整保留。Census 十項待設定金鑰、月／季資料、正常發布間隔與中國國慶休市不誤判停更。詳細依據見 [來源審核](source-audit-2026-10-07.md)。

已重製 2026-10-07 完整發行種子 `0bfe736c292a4237a9ef861bce47b523`，501,803 筆 observation、708 條序列及完整修訂。桌面單檔 `C:\Users\user\Desktop\MateriaRadar-0.3.14-Windows-x64-Full-Data-Setup.exe`，93,561,428 bytes（89.23 MiB），SHA `4d953d1abf972367dc6eb6560cfcf4ee9cbbbef7957e8b369ab53bc027b9813a`。完整交付在 `dist/release-0.3.14/`；獨立 DB manifest 已指向正確別名檔案並以 frozen CLI 隔離匯入驗證。

691 tests、Ruff、doctor、繁中／英文實際資料介面、八份 Excel、三輪 frozen GUI、TkAgg、排程 preview、699 條歷史首尾、五個內嵌模組與來源一致、ZIP CRC／私密檔案排除及最終校驗碼均通過。詳細見 [0.3.14 交付紀錄](release-0.3.14.md)。**本輪沒有推送 GitHub、建立標籤或更新線上 Release。**未執行使用者正式安裝，正式 DB／排程／七本 Excel 未寫入，七本既有 M、八項搬移 D 與 output／tmp 保留；0.3.13 安裝檔及舊種子保留，Mac 本輪未建置。

## 0.3.15 期間平均、小日曆與任務暫停，本機交付（2026-10-07）

程式來源提交 `fc7930e919fbae0eb8206dbfd799552c52ec1385`。市場總覽週／月榜以真正同口徑報價計算上一完整週（一至五）／曆月的平均價，漲跌比較再前一期，顯示平均價與報價區間。2026-10-07 週區間為 `2026-09-28 ~ 2026-10-02`，月區間為 `2026-09-01 ~ 2026-09-30`。每日現行修訂、期貨近月與核定回填規則保留；不同單位／規格／價格性質／頻率不混算，缺價日不填值，季度不攤成月價，生意社舊月末快照不作均價。缺前期值列在持平與待比較，以「—」表示漲跌。衍生平均不寫回觀測，也不改寫 Excel 真正月價總覽。

商品走勢起訖同列；商品／比較四個日期欄位共用單一緊湊日曆，實測 263 × 268 像素。再次點擊、點外部或 Escape 收回，位置不超出可見視窗，範圍仍由真正歷史決定。外點收回的事件優先於既有表格點擊處理，避免事件被攔截時留住日曆。

Excel 報表「完整檢查所有來源」改為「完整更新」，取消左側新增「⏸ 暫停／▶ 繼續」，同一任務可於來源、請求及重試間暫停；繼續只跑剩餘請求，暫停時間不耗用來源逾時。活動中的 HTTP 請求／短資料提交先完成再停，暫停中仍可取消。控制視窗發起的更新，不控制另一獨立排程程序。「重建 Excel」移到設定的 Excel 輸出資料夾下方，只儲存該路徑並依報表範圍重建；總表按鈕改「開啟價格總表」。來源頁改為「來源管理」，移除完整檢查及排程按鍵，更新舊文字說明。

沿用同日 15:45 製作的完整發行種子 `0bfe736c292a4237a9ef861bce47b523`，501,803 筆價格歷史與修訂。桌面單檔 `C:\Users\user\Desktop\MateriaRadar-0.3.15-Windows-x64-Full-Data-Setup.exe`，93,596,498 bytes（89.26 MiB），SHA `e0435a087abc8839b2e4442215259c23ee6e5e360c0fea7ae4f4587f6d5a2160`。完整交付在 `dist/release-0.3.15/`；獨立 DB manifest 正確指向新版別名，已用 frozen CLI 隔離匯入並核對六表筆數。

711 tests、Ruff、doctor、繁中／英文實際資料介面、八份 Excel、三輪 frozen GUI（en／zh-TW／en）、TkAgg、排程 preview、699 條歷史首尾、12 個 GUI／CLI 內嵌模組與來源相同、ZIP 2,166 項 CRC、私密檔案排除與最終校驗碼均通過。七產業週、月榜均有可列資料；暖平均計算約 0.39 秒，切換七產業共約 0.05 秒。完整驗證見 [0.3.15 交付紀錄](release-0.3.15.md)。

**本輪只存本機，未推送 GitHub、建立標籤或更新線上 Release。**未執行正式安裝、改動正式 DB／排程／七本 Excel 或重跑全量網路抓取；七本既有 M、八項搬移 D 與 output／tmp 保留，0.3.14 桌面單檔與交付檔保留。Mac 本輪未建置。

## 0.3.16 商品完整名稱與英文品項縮寫，本機交付（2026-10-07）

程式來源 `0e717101228392ed229a67aa4abae601c14d4a2f`。商品查詢同一表格列顯示兩行：完整中文／英文商品名稱及英文縮寫。搜尋加入完整名稱、縮寫，品項篩選同步改用縮寫。共用純 Python 顯示對照補齊 MEG／MDI／PETG／LAB 等名稱，保留牌號、濃度、方向與交貨條件，不改價格識別或修訂鏈；FAMILY／EN_OVERRIDE 保留。規則與官方名稱來源見 [名稱設計](commodity-display-names.md)。

七本正式 XLSM 已寫回名稱與必要列高：930 個文字儲存格更新，246,234 個其他儲存格逐格一致，VBA／樣式／定義名稱及其他非工作表部件逐位元一致。修改前副本在 `build/names-20261007/templates-before/`。本機七本原有價格改動沒有提交，八項搬移 D 與 output／tmp 保留。

桌面 `C:\Users\user\Desktop\MateriaRadar-0.3.16-Windows-x64-Full-Data-Setup.exe`，93,647,754 bytes（89.31 MiB），SHA `fc0e4edc758654675ad57238954356aeb924e99b734935d2c2365fb55eee1b65`。完整交付 `dist/release-0.3.16/`，沿用同日完整種子 `0bfe736c292a4237a9ef861bce47b523`，501,803 筆歷史價格與修訂。722 tests、Ruff、doctor、695 商品雙語兩行顯示／完整名稱搜尋、八份封裝 Excel、三輪 frozen GUI、15 個內嵌模組來源比對、ZIP CRC、私密檔案排除及獨立 DB 別名匯入通過。

**本輪沒有推送 GitHub、建立標籤或更新線上 Release。**未執行正式安裝、改動正式 DB／排程或重跑全量抓取。0.3.15 桌面單檔及交付保留。完整記錄見 [0.3.16 交付](release-0.3.16.md)。

## 0.3.17 半幅商品表格、逐行排程與名稱括號，本機交付（2026-10-07）

程式來源 `8515281fe7c3875d794e9ca2a477dbe8df4c525b`。商品查詢預設表格顯示至「報價日期」，產品欄寬 180 像素、表格約佔頁面一半；完整名稱與英文縮寫維持兩行，使用者調整欄寬／分隔線後，刷新不重設。每日排程改成預設三行，每行左側刪除、中間手動 HH:MM／可捲動下拉選單、右側啟用開關；下方「＋」新增，保留一至五行。時間不可重複，間距至少 60 分鐘，包含跨午夜；儲存即套用啟用時間，全部關閉移除程式自己的排程，系統或設定檔寫入失敗會保持／復原先前狀態。

中英文名稱將牌號、濃度、產地與報價條件括起，貿易條件使用獨立括號；化學名稱內部定位數字與分子式括號不變。七本正式 XLSM 同步 518 個文字儲存格，246,653 個其他儲存格值／公式／樣式一致，巨集與非工作表部件逐位元相同；修改前副本與渲染核對在 `build/ui-schedule-20261007/names/`。未重寫正式價格，FAMILY／EN_OVERRIDE 與既有本機價格改動保留。

桌面完整安裝檔 `C:\Users\user\Desktop\MateriaRadar-0.3.17-Windows-x64-Full-Data-Setup.exe`，93,801,496 bytes（89.46 MiB），SHA `dda6d6927a28d33a1b7a011dc065ec4f625ff97badf6103a246a70afe12e7cad`。完整交付 `dist/release-0.3.17/`，新版正式快照種子 `851a6f57130941f6b53629196aabc636`，501,810 筆價格歷史與修訂、708 條序列；獨立 DB 別名隔離匯入及六表筆數核對通過，既有 DB 不被覆蓋。0.3.16 桌面及交付保留，舊種子亦有本機備份。

760 tests、Ruff、doctor、695 商品雙語介面、時間下拉捲動、五行顯示、儲存回呼、八份封裝 Excel、三輪 frozen GUI、18 個內嵌模組來源比對、ZIP CRC、私密檔案排除、週月平均／歷史匯率與最終校驗碼通過。系統排程寫入及復原以隔離設定／模擬系統呼叫驗證，沒有在開發驗證中變更正式排程。完整記錄見 [0.3.17 本地交付](release-0.3.17.md)。

**本輪只存本機，未推送 GitHub、建立標籤或更新線上 Release。**未執行正式安裝、改動正式資料庫／排程或重跑全量來源；Mac 本輪未建置。八項既有文件搬移 D、七本未提交的本機價格改動與 output／tmp 保留。

## 0.3.18 設定滑動開關、報價篩選與海關管道，本機交付（2026-10-07）

程式來源 `20a7a1971ffad3b2a6b4eeb8427b21bbd51dc1b3`。每日排程使用窄幅 HH:MM、右側粗體 ×、最右側滑動開關與圈住的 ＋；背景略過選項同樣改滑動開關。商品查詢表格預設顯示至漲跌，超過六個曆月未報價暫時隱藏（681 顯示、14 隱藏），Excel／歷史保留。補齊剩餘牌號括號，金投溴為「溴（工業級 · 罐裝）」；兩處日期選擇使用日曆圖示。七本正式範本 28 個名稱格更新，247,143 個其他格、樣式與 VBA 比對通過，原有本機價格改動未提交。

六種海關管道核對總金額／淨數量加權、商品碼與進出口口徑，日本自動找最新資料、韓國 auto 防止跨口徑漲跌，Census HS10 保留官方公斤／公升單位與總計範圍。66 項公開海關完成一次正式更新，新增 9 筆、0 修訂（run 1225、1226）；Census 10 項因無金鑰預設停用且未請求。正式 DB 更新前備份及完整來源證據在 `build/v18-20261007/`，詳見 [海關核對](customs-pipeline-audit.md)。

桌面單檔 `C:\Users\user\Desktop\MateriaRadar-0.3.18-Windows-x64-Full-Data-Setup.exe`，93,803,149 bytes（89.46 MiB），SHA `6db9be755b34d30c193741e4053dcdf0281f2157cafab6799c4e3c94a884876a`。完整交付 `dist/release-0.3.18/`；新種子 `7aa0a191adaa47ad92ab11198e3861d9`，501,819 筆價格歷史與修訂。786 tests、Ruff、doctor、實際雙語 Tk、八份封裝 Excel、三輪 frozen GUI、GUI／CLI 28 模組來源比對、ZIP CRC、私密檔案排除及獨立 DB 隔離匯入通過。

**本輪僅存本機，未推送 GitHub、建立標籤或更新線上 Release。**沒有執行正式安裝、改使用者正式排程或重跑全部來源；舊 0.3.17 桌面單檔、交付及種子保留，Mac 本輪未建置。七本既有價格變更、八項搬移 D、output／tmp 保留。完整交付與驗證界線見 [0.3.18 記錄](release-0.3.18.md)。

## 0.3.19 來源開關、任務進度與圖表操作，本機交付（2026-10-08）

程式來源 `bf65bda002c60215eb94477bf959e4a4e56e5f4c`。完整更新改名「檢查來源」並移至來源管理；來源列表改用逐列開關，Census 開啟時自動顯示遮罩 API KEY 輸入，取消／留白／儲存失敗保持停用，右側保留需要金鑰提示。移除獨立啟用／停用、設定來源按鍵。來源管理與報表共用條內百分比、下方 HH:MM:SS 計時、暫停／繼續與取消；進度按已完成來源及報表計算，延後與重試不虛增，暫停停止計時，終止後保留結果。

商品查詢及走勢比較的日期移除套用按鍵，日曆或有效手動編輯自動更新，未完成／超界日期不查圖；既有單一小日曆及歷史範圍保留。商品查詢移除立即更新，圖表右上角放大改用放大鏡。比較預設原價；不同幣別／單位自動起點＝100，移除不相容項後恢復原價；明確手動選擇及舊儲存組合模式保留。全介面開關及符號改透明抗鋸齒圖像，無符號按鍵外框，支援縮放與停用狀態。

桌面完整版 `C:\Users\user\Desktop\MateriaRadar-0.3.19-Windows-x64-Full-Data-Setup.exe`，94,749,137 bytes（90.36 MiB），SHA `a39e43087aa2747fd25de95cbb760ea0c8d6464abe18cd7fde3a6c639a18f4d2`。六份完整交付在 `dist/release-0.3.19/`。新版一致快照 `53a5fc9c82f2486abfb735403c56eaff`，台灣 2026-10-08 01:04 建立，502,001 筆歷史價格與修訂、708 條資料庫序列；不附 raw、金鑰或個人設定，既有 DB 不覆蓋。舊 0.3.18 桌面安裝檔、交付及種子保留，舊檔雜湊確認相同。

801 tests、Ruff、doctor、繁中／英文實際 Tk、100–200% 縮放控制項、八份封裝 Excel、三輪 frozen GUI、GUI／CLI 各 31 模組來源比對、ZIP 2,167 項 CRC、私密檔排除、699 條歷史首尾、週月平均與獨立 DB 隔離匯入通過。控制項圖示及實際設定視窗已視覺核對，沒有宣稱完整主視窗截圖驗收。詳細證據與功能規則見 [0.3.19 交付紀錄](release-0.3.19.md)。

**本輪僅存本機，未推送 GitHub、建立標籤或更新線上 Release。**沒有正式安裝、改正式排程／資料庫／Excel 或重跑來源；Census 測試採隔離設定與模擬金鑰輸入，不發出請求。Mac 本輪未建置。七本原有價格改動、八項搬移 D、output／tmp 保留。

## 0.3.20 前期報價與更新前重建，本機交付（2026-10-08）

程式來源 `9018941f46f5bf86a3fe8ff40ca5f6746847dff6`。市場總覽改成上漲、下跌、持平、前期報價四張等寬表格；日價列出前一實際報價日，週、月列出相鄰已完成期間平均價及完整日期區間。前期表直接使用漲跌百分比的同一分母，同幣別／單位／口徑比較；缺前期保留空缺，休市不補造日價。

立即更新偵測所選範圍有 Excel 待重建時，先使用既有價格重建，再抓價及最後重建；同一任務的進度／暫停／繼續／取消接續執行。桌面任務遇到活頁簿仍被占用，主介面彈出檔案位置並等待手動儲存、關閉後「重試」。重試接續替換已驗證的報表，取消停止後續任務並保留舊檔／完成資料；等待停止計時，不終止 Excel。無介面排程保留舊檔、記錄待重建，不等待對話框。

桌面完整版 `C:\Users\user\Desktop\MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe`，94,873,213 bytes，SHA `e496bb108e0be519f83285a238f708118f54db62fb5c2d2dd6e3d609cc2d6847`。六份交付在 `dist/release-0.3.20/`。台灣 2026-10-08 10:56 一致快照 `f52f2fabcb8841da982f82238940a98d`，502,214 筆歷史與修訂、708 條序列；既有 DB 不覆蓋，不含 raw／金鑰／個人設定。快照來源 `3aabd9c` 與之後新增占用提示的程式來源分別保留。舊 0.3.19 桌面、交付及 build 種子保留，舊檔雜湊相同。

825 tests、Ruff、doctor、42 組實際雙語／三頻率／七產業 Tk、1,420 項報價比較核對、Windows 原生分享鎖重試／取消、八份封裝 Excel、三輪 frozen GUI、GUI／CLI 各 31 模組來源比對、ZIP CRC、私密檔排除與獨立 DB 六表匯入通過。完整規則及證據見 [0.3.20 交付紀錄](release-0.3.20.md)。

**本輪只存本機，未推送 GitHub、建立標籤或更新線上 Release。**未正式安裝、改正式排程／資料庫／Excel 或重跑來源，Mac 未建置。七本原有價格改動、八項搬移 D、output／tmp 保留。

## 0.3.20 同版覆蓋更新：榜單連動與視窗位置（2026-10-08）

程式來源 `a7c6dbe21017416f1eb73ba869cd4c7b200a4363`。使用者確認「單擊反白、雙擊跳頁」：點任一上漲／下跌／持平商品，同頁前期表同步反白並捲到對應列；點前期表則反向定位到所屬榜單。配對使用報價序列鍵，避免同名異規格誤配，改選清除其他反白，重點同一商品也會重新定位；刷新保留仍存在的選取。雙擊四表任一商品維持商品查詢跳轉。四表下方的比較說明及空表敘述全部移除，主程式與設定視窗開啟時置中；設定內容仍可隨排程行數增長。

依要求保持版本 0.3.20，覆蓋桌面 `C:\Users\user\Desktop\MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe` 與 `dist/release-0.3.20/`，新版 94,877,558 bytes，SHA `22817466349712543b9521d734c5f7400273d788782e8cbbca959c9ae3231e90`。原同版安裝檔、六份交付及驗證記錄先保存在 `build/v20-linked-20261008/before/`，原檔 SHA `e496bb108e0be519f83285a238f708118f54db62fb5c2d2dd6e3d609cc2d6847`。完整資料庫沿用 `f52f2fabcb8841da982f82238940a98d`，502,214 筆歷史與修訂、708 序列、台灣 2026-10-08 10:56 快照；資料更新管道與既有 DB 保留規則不變。

825 tests、Ruff、doctor、42 組實際雙語／三頻率／七產業、240 次雙向定位、重複點選與捲動可見性、雙擊跳頁、四表無頁腳及兩處視窗置中通過。繁中週榜雙向反白、英文設定置中已視覺核對。八份封裝 Excel、三輪 frozen GUI、31 個 GUI／CLI 模組來源比對、ZIP CRC／私密檔排除、獨立 DB 六表匯入及最終校驗碼通過；證據在 `build/v20-linked-20261008/` 與 [更新後的 0.3.20 交付紀錄](release-0.3.20.md)。

**本次仍只存本機，未推送 GitHub、建立標籤或更新線上 Release。**未正式安裝、改正式排程／資料庫／Excel 或重跑來源。既有七本價格改動、八項搬移 D、output／tmp 保留。

## 0.3.20 GitHub 發行：完整版與跨平台驗證（2026-10-08）

使用者授權將本版推送到 `applehitmyhead-svg/MateriaRadar`，解除前次本機交付限制；目標保持私人儲存庫，不推舊 `origin`。遠端 main 是本機歷史祖先，以 fast-forward 推送，保留既有 0.3.12／0.3.13 發行；本機 main 改追蹤 `materiaradar/main`。

封裝程式來源 `afd2433b00e4b32ba913eaa44d8bcbc47d8b8185`。GitHub 首次驗證發現跨平台排程 fixture 呼叫原生 Windows 編碼 API、小螢幕日期欄位擠壓，以及 Aqua 框架／內容座標差異；保留驗收並修正。Windows、Mac ARM、Mac Intel 原生測試／建置／GUI／隔離排程全部通過：[執行 37755823483](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/37755823483)。此自動建置為無種子測試包，pinned seed job 依條件略過；Windows 完整資料交付另經本機驗證。

[v0.3.20 下載頁](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.20)提供六份檔案：Windows x64 安裝檔、可攜完整 ZIP、獨立壓縮 DB、資料 manifest、封裝驗證報告及 SHA256SUMS。安裝檔 94,882,783 bytes，SHA-256 `5f410faec5b0c2e93c171622ce739aff26d45b6e9fc2e08aca1bd18919919d99`，桌面同名完整安裝檔同步覆蓋。種子維持 `f52f2fabcb8841da982f82238940a98d`，台灣 2026-10-08 10:56，502,214 筆歷史與修訂、708 條序列；各產品報價日依來源不同，既有 DB 不被覆蓋。

825 tests、Ruff、16 組繁中／英文小螢幕配置、最終來源 GUI／CLI 各 31 模組比對、三輪 frozen GUI、八份 Excel、ZIP CRC／私密檔排除及獨立 DB 六表筆數核對通過。發行前本地連動版保存在 `build/v20-github-20261008/before-ci-fix/`，候選包保存在 `before-final-source/`；最終資料與校驗記錄見 `build/delivery-0.3.20-20261008.json` 及 [0.3.20 交付紀錄](release-0.3.20.md)。兩份使用指南與雙語 README 更新為現行操作。

本輪未執行正式安裝、改正式排程／資料庫／Excel 或重跑價格來源；七本既有價格改動、八項保護搬移及 output／tmp 保留，未提交這些既有變更。完整資料安裝檔本次提供 Windows，Mac 未提供新版完整資料 DMG。

## 產品識別碼與價格幣別切換（2026-10-12，本機修改）

使用者選擇 HS 國際 6 碼與台灣 CCC 完整 11 碼同時顯示。新增 `product_identifiers.py` 與隨程式打包的 `assets/product-identifiers.json`；按既有系列鍵辨識產品，321 個產品族、38 個規格專屬定義，保留來源連結、適用條件、查核日期與待確認原因，不改資料庫價格、系列身分或修訂鏈。分類參考來自 WTO／WCO 與台灣官方 CCC 查詢；CAS／UN 以 ILO/WHO ICSC、廠商 SDS／產品資料及政府識別資料核對。台灣 CCC 保留標點與檢查碼，所有號碼作文字寫入。

正式 `docs/原物料價格總表.xlsx` 新增「產品識別碼」分頁，包含全部 695 筆報價；693 筆有 HS6／CCC11 參考，552 筆有 CAS 參考，249 筆列 UN。LMO 與未註明成分的 NCM 的 HS／CCC 尚無足夠分類證據；其餘 CAS 空白主要是混合物、製程油品、礦物與未指定結晶水／牌號。UN 空白分別保留 SDS 非危險品與仍待核對的原因，不由來源沒有列 UN 推定非危險品。資料為參考對應，條件不同者保持分開；未確認號碼不補零、不編造。

新分頁使用既有七本明細的中文名稱、既有總表英文名稱，並列品項、查核來源與日期，凍結 A-D 與標題，來源可點擊，完整查核連結留在隱藏 O 欄、系列鍵留 N 欄。程式往後重建總表亦會產生此頁。現有總表以 OOXML 串流加入新頁，不從 repo 舊 DB 重建價格；原四頁、來源關係等 9 個既有 OOXML 成員逐項 SHA-256 完全相同，舊樣式索引保留。備份與驗證證據位於 `build/product-identifiers-20261012/`，正式總表 SHA-256：`802915780b2dfdc0188a507c9a9d74a5e4b5782e3219390f05679ab351f983ba`。

商品查詢移除右側重複的收藏／取消按鍵，保留表格星星。價格右側增加透明、高解析上下箭頭；非 USD 報價依現有歷史匯率切換 USD，UScent 可轉 USD，原始桶／噸／公斤等單位保持。無可靠匯率／本來已是 USD 時停用。換算隨報價快照取得，不依賴圖表日期有效與否；換商品或價格修訂時回到原價，同商品改查詢期間保留切換選擇。下方顯示 HS6、CCC11、CAS、UN，詳情提供適用條件。

Docker Python 3.12.14 的 109 項資料／名稱／市場／Excel 測試通過，變更檔案語法檢查通過；LibreOffice 實際渲染新分頁樣本並核對標題、號碼、行高、換行與交錯底色。Docker 缺少專案規定的 Python 3.14／uv 與 Tk 動態庫，完整測試、Ruff 與 Windows 雙語版面檢查仍等待本次明確工具例外授權；新增 `test_detail_price.py` 已備妥，尚未聲稱已通過。

本次未正式安裝、重建安裝檔、推送 GitHub、改排程或寫正式 DB。七本原有價格改動、八項保護搬移及其他未追蹤檔保留，不提交既有工作。

### 產品識別碼：Windows 原生驗證完成（2026-10-12）

使用者已明確授權本次必要 Python 3.14／uv 測試、啟動與版面檢查，實際使用 Python 3.14.2；實作、資料與驗證檔案仍透過 Feedstock Local Workspace MCP 寫入。最終完整 853 項 pytest、Ruff 及隔離資料夾的 doctor（schema v9）通過；未操作正式資料庫或正式排程。

原生版面查出新增識別碼會擠掉小視窗的商品走勢圖，另發現放大字體下比較圖高度僅 42px。已讓商品詳情與比較右側各自捲動、商品圖保留 210px、比較圖保留 300px；滾輪只影響所屬面板，左側表格保持原有捲動。商品搜尋併入頁標題同行、比較按鍵併入價格列、識別碼排成兩列並依可用寬度換行。詳情頁保留完整號碼、適用條件及待確認狀態。日期標籤與欄位同列，保留開始／結束同行與單一小日曆行為；切換詳情頁不改變按鍵大小。

Windows 繁中／英文各驗證四組配置（1920×1080、1366×768、1280×720、1366×768 的 144 DPI），共八組；每組 56 項既有互動檢查及七種價格情境通過，包括 CNY／NTD／EUR／UScent／USD、無匯率、四組 CCC 並列。最終沒有繪圖佈局警告或介面 callback 錯誤，資料與圖表滑鼠提示維持原始報價口徑。自有測試視窗截圖已核對，截圖使用測試資料，不代表最新市場報價。證據在 build/product-identifiers-20261012/native-layouts.json、native-validation-summary.json 與 native-{zh,en}-{price-codes,chart}.jpg。

驗證期間正式總表出現較新快照 470788（2026-10-12），保留此最新檔案，不覆寫為先前候選。新檔仍有 695 筆識別碼，693 筆 HS／CCC、552 筆 CAS、249 筆 UN；全數與現行登錄表相符。最新總表 SHA-256：700169aac696f84522dece4523d5503cc41222cad860d82eb923c1cf3964765c。初次串流寫回的舊頁完整性證據保留，最新檔案查核見 latest-workbook-check.json。來源更新與原生測試分開，沒有把測試資料寫入價格表。

本次原生工具例外只適用上述驗證，不構成永久例外。版本仍 0.3.20；本輪未重封裝安裝檔、正式安裝、推送 GitHub 或建立發行標籤。


## 0.3.20 完整安裝檔重新封裝（2026-10-12，本機交付）

使用者已授權本次 Windows Python 3.14／uv 與 Inno Setup 封裝所需操作。桌面同名 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe 已備份後替換，107,276,153 bytes，SHA-256 09ded55c823b8fe4d31114e8bcdc257192f6830584217844056e66dd0711fb6f；六份交付在 dist/release-0.3.20/。此檔包含先前產品識別碼、價格切換與圖表版面修改，版本仍 0.3.20。

正式 DB 唯讀一致備份：種子 84c88f9208bf47768952dd2e0eda58f5，504,846 筆歷史與修訂、708 DB 序列、schema 9、快照 470788，建立於台灣 2026-10-12 20:55。最近成功資料取得為 10 月 12 日 15:36；交付時正式 DB 的快照與歷史筆數相同。八份 Excel 以同一種子生成，直接附在程式 Excel 資料夾；價格總表包含 695 筆產品識別碼（HS／CCC 693、CAS 552、UN 249）。原正式七本 xlsm 與總表保持原檔，程式日常輸出沿用使用者設定。

原始碼已通過 853 tests，封裝前雜湊一致；Ruff、CLI／doctor／八份凍結匯出、三輪繁中／英文 GUI、各 93 模組 bytecode、識別資料 JSON、ZIP CRC、獨立 DB 六表／完整性與隔離既有資料保留驗證通過。舊桌面、交付與種子在 build/repack-0.3.20-20261012/before/native/。詳見 release-0.3.20.md 的 2026-10-12 新節及 build/delivery-0.3.20-20261012.json。

本次只完成本機封裝，未正式安裝、寫正式 DB／排程、重跑來源、推送 GitHub 或建立標籤；Mac 未重新封裝。本次原生例外不延續到後續工作，後續仍走 Feedstock Local Workspace MCP。既有七本價格修改、八項保護搬移及其餘未追蹤工作保留。


## 商品查詢 HS 八碼與分行呈現（2026-10-12，程式修改完成待原生驗證）

使用者要求版本維持 0.3.20；商品查詢顯示 CCC 前八位數字，標題 HS CODE，隱藏 CCC。product_identifiers.hs8 從既有完整 CCC 取前八碼、保留 4.2.2 點號與前導零，合併相同八碼；缺 CCC 時不由 HS6 補造八碼。原 HS6／CCC11 登錄與 Excel 欄位不變。caption 改成 HS CODE／CAS／UN 三行，包含報價與來源頁的識別碼區也不顯示 CCC。

商品、價格各占一行；識別碼用三個獨立列，HS 數值採粗體，長碼可換行。價格與切換箭頭使用不伸展的內層群組、四像素間距，加入比較保留在價格列右端；原有歷史匯率切換與捲動圖表保留。甲基乙基酮顯示 HS CODE: 2914.12.00、CAS: 78-93-3、UN: 1193。

Docker Python 3.12.14 初步核對：53 項識別碼／市場總表／商品名稱測試、359 筆參考定義的八碼／兩語／原資料保留檢查及修改檔案語法檢查通過。pytest 使用掛載內的既有純 Python 套件，仍在 Docker 執行；尚未進行專案指定 Python 3.14、Ruff、真正 Windows Tk 版面驗證。實際版面測試腳本已備妥（逐行、粗體與箭頭間距），已提出本次原生檢查與重新封裝工具例外授權，等待使用者答覆；上一輪授權已於交付結束，不沿用。

目前桌面及 dist/release-0.3.20 安裝檔仍是前節的 107,276,153 bytes／09ded55c 版本，尚未包含此輪 UI 修改。修改前來源與初步證據在 build/ui-hs8-20261012/。本輪未寫正式 DB／價格表／排程，未推送 GitHub。


## HS CODE 八碼版面與 0.3.20 安裝檔完成（2026-10-12，本機同版覆蓋）

使用者授權本次 Windows Python 3.14／uv 實際版面檢查及重新封裝，已完成前節等待事項。商品查詢按商品、價格、HS CODE、CAS、UN 分行；HS CODE 為 CCC 前八碼的 4.2.2 格式，數值粗體，不顯示 CCC；價格切換箭頭與單位保持四像素間距。完整原始 CCC／HS6 參考與 Excel 欄位保留。甲基乙基酮的實際測試視窗為 9,400 CNY/MT、2914.12.00、78-93-3、1193；截圖僅為使用者給定範例的版面驗證，不代表當日市場報價。

Python 3.14.2 完整 856 pytest、Ruff、繁中／英文八組視窗與縮放、64 個價格切換情境及每組 56 項互動檢查通過；無 callback 錯誤或版面警告。兩語截圖已核對。重新封裝後 CLI／doctor／八份 Excel 匯出、三輪 GUI、各 93 模組 bytecode／識別 JSON／ZIP CRC、獨立 DB 六表／完整性及既有資料／設定保留驗證通過。

桌面同名完整版已備份後替換：107,281,880 bytes，SHA-256 3ed21d2e3360c95c2426fb0e2bc70b82b88e99ac17fe8db3e6d89f0c0aa9ea9f。六份交付同步於 dist/release-0.3.20/。沿用本日同一完整種子 84c88f9208bf47768952dd2e0eda58f5、504,846 筆歷史與修訂、快照 470788，以及同快照八份 Excel；交付時正式 DB 的筆數、快照及成功取得時間相同。原 107,276,153 bytes／09ded55c 安裝檔與交付保存在 build/ui-hs8-20261012/before/native/。證據在該資料夾的 native-summary.json、native-{zh,en}-price-codes.jpg、other-layouts.json、full-verification.json、delivery.json；最新交付索引為 build/delivery-0.3.20-20261012.json。

本輪僅本機交付；未真正安裝、寫正式 DB／排程、重跑來源或推送 GitHub。當次原生例外至此完成，不作永久授權；後續仍依 Local Workspace MCP 規則。既有七本價格修改、八項保護搬移及其他工作保留。


## Windows 實際版面檢查持續授權（2026-10-12）

使用者明確要求本專案後續使用既有 Windows Python 3.14／uv 檢查實際版面時，不再重複詢問授權。已寫入根目錄 AGENTS.md：介面啟動、版面與互動檢查及其必要測試可沿用此項持續授權；其他操作依既有授權與 Local Workspace MCP 規則執行。上方「當次原生例外至此完成」等紀錄為歷史任務範圍，本次指示已更新後續版面檢查的授權。


## 圖表原幣／美金同步切換（2026-10-13，本機程式修改）

版本維持 0.3.20。商品查詢的價格切換鍵同步切換整段走勢資料、Y 軸單位與滑鼠價格提示；比較頁在「原價走勢」右側加入同款透明、高解析上下箭頭，表格「原始單位」改為「單位」，切換後顯示「美金走勢」／USD prices。比較表格、主圖與新開的放大圖使用同一顯示幣別；不同數量單位仍採起點＝100，相同數量單位換成 USD 後可恢復價格疊圖。

MarketData.compare 新增選用 display currency 與顯示用價格資料，預設原幣行為相容。每筆歷史報價依既有 as-of FX 換算，保留原 Point、報價日期、原始幣別／數量單位及修訂來源；美分換成 USD，但不推算桶／公斤／噸的數量換算。缺歷史匯率的報價不補零或套用未來匯率，部分缺口明列筆數，整條不可換算者列狀態。不同規格或貿易條件仍不計價差。原幣與 USD 走勢在同一唯讀交易中取得並快取，日期刷新沿用已選幣別，過期工作結果仍依 generation 略過。

實際高縮放檢查發現舊側欄間距會擠掉設定，已按可用高度調整導覽間距；比較說明依面板寬度換行。萬年曆本身大小與互動未改，既有 smoke 的尺寸上限改按顯示縮放檢核。

依專案持續授權，以 Windows Python 3.14.2／uv 驗證：完整 870 pytest、最後 24 項幣別／歷史匯率回歸、Ruff 及隔離種子 doctor（schema v9）通過。繁中／英文各四組視窗與縮放（1920×1080、1366×768、1280×720／96 DPI，1366×768／144 DPI），共八組、120 個商品／比較情境及每組 56 項既有互動檢查通過，無 callback 錯誤或版面警告；最終兩語截圖已核對。唯讀完整種子副本的四商品一年走勢含 1,127 筆實際報價，原幣與 USD 一起首次讀取 0.130 秒、暖查詢 0.008 秒，四條序列均有資料且資料表筆數不變。

證據與修改前備份在 exports/currency-charts-20261013/，包含 verification.json、change.patch、測試報告、native-{zh,en}-1366.json、other-layouts.json、benchmark.json 及兩語實際測試視窗截圖。截圖使用隔離測試報價，不代表當日市場行情。

本輪為本機原始碼修改，未重新封裝或推送 GitHub，未寫正式資料庫、價格表或排程。dist/release-0.3.20 舊安裝檔仍為 10 月 12 日的 SHA-256 3ed21d2e3360c95c2426fb0e2bc70b82b88e99ac17fe8db3e6d89f0c0aa9ea9f，尚不含此輪圖表同步功能；不得將該舊封裝宣稱為本輪已交付安裝檔。既有七本價格修改、八項保護搬移與其他工作保留。


## 0.3.20 圖表幣別同步完整版重新封裝（2026-10-13，本機交付）

使用者要求重新封裝，沿用先前已核准的 Windows Python 3.14／uv 與 Inno Setup 流程，完成上節的待封裝項目。桌面同名 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe 已備份後替換，107,590,414 bytes，SHA-256 dc6f11e8f957a8616247a30b59d83225f1a3433af9812a07c6fdc4b084a274ea；六份交付同步於 dist/release-0.3.20/。此檔包含商品查詢／比較頁的原幣與 USD 圖表同步、單位欄名與高縮放間距修改，版本仍 0.3.20。

正式 DB 唯讀取得一致快照，種子 ba0dd0c40d2945c1885b952b672178d1、schema 9、505,164 筆觀測與修訂、708 DB 序列、快照 473006；最近成功資料取得為台灣 2026-10-13 07:34:47（UTC 2026-10-12T23:34:47.811Z）。交付時正式 DB 的筆數、快照與成功取得時間相同。八份 Excel 全部由同一公開種子生成，位於安裝目錄 Excel；總表含 695 筆識別碼，HS／CCC 693、CAS 552、UN 249。個別來源的報價日期依原始資料保留。

驗證通過：CLI 版本／種子匯入／doctor／八份凍結匯出、三輪凍結 GUI（英／繁中／英）、GUI 與 CLI 各 93 模組 bytecode 和當前來源完全一致、識別 JSON／TOML、ZIP CRC、獨立種子匯入六表／完整性、既有資料與設定保留。505,164 筆 observation 的所有欄位與來源快照逐列雜湊相同（15c61cd975f7f21fa63ee54a453bf14516cdbe9e3172a6c27c1032d335a90d89）。另直接執行 GUI 封裝內 market／dashboard bytecode，以繁中／英文各 15 個情境確認價格、Y 軸、單位表格、滑鼠提示與放大圖同步，沒有 callback 錯誤或版面警告；原始碼既有 870 tests、最終 24 幣別回歸、八組版面／120 情境證據保留。

證據位於 build/repack-0.3.20-20261013/：snapshot.json、workbook-verification.json、full-verification.json、compiled-ui-{zh,en}.json、delivery.json；最新交付索引 build/delivery-0.3.20-20261013.json。10 月 12 日舊安裝檔（107,281,880 bytes／3ed21d2e…）與種子／六份交付保存在 before/native/，覆蓋時的舊交付另保存在 release-at-replacement/。

本次只完成本機封裝，未實際安裝、寫正式 DB／價格表／排程、重跑來源或推送 GitHub，Mac 未重新封裝。既有七本價格修改、八項保護搬移及其他工作保留；沒有將這次明確重新封裝要求擴大為其他工作的永久原生工具授權。

## 設定更新檢查、日夜模式與比較控制列（2026-10-13，本機程式修改）

使用者要求版本保持 0.3.20；設定新增 GitHub 最新版本檢查、下載更新、太陽／月亮日夜模式，主介面設定右側增加高解析透明齒輪。追加要求將比較頁原價／美金走勢、切換鍵、起點＝100 移到結束日期日曆右側；已儲存選擇框最左、儲存組合緊接其右、清空選取最右，均已完成。

Settings 新增 theme=light/dark 並向下相容；夜間採 Discord 風格深灰，表格、圖表、日期／下拉／進度與符號共用動態配色。立即預覽，儲存後記住，未儲存關閉還原；現有圖表在原物件上改色，保留選取、日期、幣別、數據、縮放及滑鼠提示。設定視窗依螢幕限制尺寸並置中，內容可捲動、儲存鍵固定底部。高 DPI 的比較模式減少多餘間距，文字／圖案保留原尺寸。

updates.py 固定 GitHub Repo applehitmyhead-svg/MateriaRadar；僅接受最新正式 Release 的精確 Windows 安裝檔名，檢核 SHA-256 digest、大小、HTTPS 與下載主機，跨主機 redirect 移除 Authorization。下載／雜湊／金鑰及安裝啟動使用既有背景工作佇列；取消清理 partial，失敗不覆蓋既有檔案。每次 build-info 唯一 build_id，加上 built_utc、程式／assets hash 與配置／遷移 hash；同版查核相符 full-seed-smoke.json 的 digest 及建置資訊，避免漏更新、重複安裝或降版。私人 Repo 提供遮罩輸入；Windows 授權以當前使用者 DPAPI 保存在獨立 github-access.json，其他系統僅工作階段保存，沒有資料放入安裝包。

啟動安裝前重新核對檔案並檢查共享 IngestLock。Windows 安裝版關閉目前視窗後安裝到既有程式位置；Inno 等待原 PID 最多 30 秒，成功才重新開啟 GUI，不強制關閉其他程式，不改 DB／設定／Excel 保留規則。Mac 本輪支援日夜介面與檢查結果，但沒有自動安裝檔；沒有適用資產時明示。GitHub 工具對未授權 repo / releases/latest 回覆 404，沒有有效存取權，因此沒有把模擬成功聲稱為私人 Release 線上下載／實際安裝成功。

最終 Windows Python 3.14.2／uv：951 pytest（0 failures/skips）、Ruff 全 src／tests／packaging、隔離小型資料庫 doctor（schema v9）、正式 GUI smoke 通過。先完成 16 組繁中／英文、日／夜、1920×1080／1366×768／1280×720／144 DPI 驗證，每組 56 項既有互動及 15 個幣別情境。最後細部配色與安裝進度修正後，繁中夜間、英文夜間 144 DPI 再驗證 17 個情境，含新控制位置、模式預覽／儲存、真實背景佇列的版本檢查／校驗下載／授權錯誤／安裝啟動（HTTP 與 Popen 為測試替身），沒有 callback 或 constrained-layout 警告；價格表資料前後一致。小視窗繁中與一般英文最終抽查亦通過。兩語夜間設定／比較截圖已目視核對。Inno 隔離編譯 fixture AppId 不同於正式產品，編譯成功；未真正安裝。

來源備份、change.patch、full-tests.xml、native-layouts.json、native-final-*、doctor.txt、final-smoke.json、installer-syntax/result.json 與 verification.json 位於 exports/settings-update-theme-20261013/。修改前 14 個來源／測試備份及後續三份指南備份保留。版本仍 0.3.20；本輪未重新封裝正式安裝檔、替換桌面安裝檔、寫正式 DB／Excel／排程、推送 GitHub 或建立發行標籤。上一輪 10 月 13 日完整安裝檔尚未含本節功能。七本原有價格修改、八項保護搬移與其他工作保留。

## 2026-10-13 0.3.20 完整版：日夜模式、版本檢查與比較控制列已封裝

完成本機 Windows x64 重新封裝並於台灣 2026-10-13 13:22 覆蓋桌面 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe。版本維持 0.3.20，大小 107,779,338 bytes，SHA-256 ed776f5d22e6048a8f9a328f23a93a719951c3e1f40e69f793159d1e039fbd90。包含太陽／月亮模式與深灰夜間配色、設定右側齒輪、GitHub 最新正式版本檢查／驗證下載／Windows 安裝更新功能，以及結束日期日曆右側的原價／美金、幣別箭頭及起點＝100；已儲存組合最左、儲存組合緊接其右、清空選取最右。先前產品識別碼與兩頁圖表幣別同步一併保留。

重新以正式資料庫唯讀備份取得快照 474706；完整 505,275 筆 observation 與修訂、708 序列、六表筆數全部保留。最近成功資料取得台灣 2026-10-13 11:35:42，不代表所有品項都在該日報價。種子 726c933d18dd44f495c04ab5f786e946，新建置 ID e93681847db14a4cb5484b93cd581067。七本產業明細與原物料價格總表共八份由同一快照產生，安裝位置的 Excel 資料夾保有副本；識別碼分頁 695 列、HS6／完整 CCC 各693、CAS552、UN249，原本正式活頁簿未被改寫。

沿用已通過的 951 項來源測試並核對來源雜湊；凍結程式的版本、種子匯入、init、doctor、八份 Excel 匯出、三輪中英文 GUI 通過。GUI 與 CLI 各96個內嵌模組均與最新來源 bytecode 相同，ZIP CRC、私人檔案排除、八份報表雜湊、獨立 DB 種子匯入／完整性、既有資料／設定保留通過；全部 observation 欄位雜湊與來源快照相同。直接執行 GUI 內嵌程式碼的三組雙語／縮放版面各56項基礎檢查及17項功能情境通過，無 Tk 回呼或圖表版面錯誤；夜間設定與高縮放比較列截圖已實際核對。更新器網路與安裝啟動只在隔離 HTTP／Popen fixture 驗證，未實際下載私人 GitHub Release 或執行安裝。

六份成品同步於 dist/release-0.3.20/，證據在 build/repack-0.3.20-settings-20261013/full-verification.json、delivery.json 與 compiled-ui-summary.json。舊桌面安裝檔、舊六份成品與種子已保存在 build/repack-0.3.20-settings-20261013/before/native/；舊版安裝檔 SHA-256 dc6f11e8f957a8616247a30b59d83225f1a3433af9812a07c6fdc4b084a274ea。本次僅交付本機完整版；正式資料／Excel／排程未寫入，GitHub 未推送，Mac 未重建。

## 2026-10-13 0.3.20：夜間設定修正、導覽圖示與字級完成封裝

依使用者回報修正 save_preferences 的一般設定／OS 排程耦合：比較持久化設定的 active_schedule_times，未改變有效時段時直接原子保存偏好，不查核或重建排程。夜間、語言、輸出位置、日常更新偏好與字級可獨立儲存；停用列調整及列排序若不改有效時段，也不影響 OS 任務。真的改變有效時段時，仍保留另一 uv／安裝版本管理權、OS 操作失敗及設定寫入失敗的原還原機制。

設定齒輪已移至文字左側，五個導覽項目分別新增排行、放大鏡、比較趨勢、試算表及來源節點圖案。圖案以既有透明抗鋸齒渲染，字體縮放／雙語標籤不截字。小視窗調整比較商品選擇區初始寬度與多餘間距；大字時比較控制列可依空間換行，日期與幣別仍完整可用。

設定的介面語言下方加入小／中／大，預設中與原字級一致。Settings 新增 font_size=small/medium/large，舊設定缺欄位預設 medium；一般10點文字實測小9、中10、大12。以每個 Tk root 的具名字型及原始尺寸追蹤，所有預設／特定字型、表格列高、日曆、圖表文字隨選擇調整，避免反覆切換累積縮放。字級立即預覽、保存及重開保留，未儲存關閉還原；不重建或改變圖表數據與範圍。還原安排在視窗銷毀後的 idle 階段，避免銷毀期間重入 Tk 繪圖；字型通知完成後再量測導覽寬度，修正實機測試找到的兩個問題。

Windows Python 3.14.2／uv：完整1003項測試、Ruff通過；完整測試以 GUI 測試串行執行，避免其他驗證視窗搶走日期輸入的焦點。四組繁中／英文、1280×720／96 DPI與1366×768／144 DPI實際視窗各56項基礎、20項功能情境通過。涵蓋真實 save_preferences 對另一版本排程的測試替身、夜間及字級儲存／重開、未儲存還原、圖表數據／X範圍／提示維持及導覽／比較選项可見。兩語設定與圖示截圖已目視核對。GUI／CLI封裝各96模組 bytecode與最新來源相同，另以實際 GUI 內嵌程式碼三組雙語／縮放，各20項情境通過，沒有 Tk 回呼或圖表版面錯誤。

本機桌面完整版已於台灣 2026-10-13 14:55 備份後覆蓋：107,799,431 bytes，SHA-256 f87a8574d649635a09105c71d6353088aac0b7c2e15f5558b8d5bf75707b2622，版本仍0.3.20；六份成品同步於 dist/release-0.3.20/。再次以正式 DB 唯讀備份查核，原檔 SHA-256 c344d6ab18fffe0f0ae89cb07355002b02a2ac3b9559a49ab6aa81502367f0a5 與前次來源快照完全一致，因此保留同一完整種子 726c933d18dd44f495c04ab5f786e946、505275筆歷史與修訂、快照474706及同快照八份 Excel，最近成功取得台灣2026-10-13 11:35:42。全部 observation 欄位雜湊與新取得快照相同。獨立 DB 匯入／完整性、既有資料／設定保留、ZIP CRC、報表及六份成品雜湊通過。

證據在 exports/theme-schedule-fix-20261013/、exports/font-size-20261013/ 與 build/repack-0.3.20-font-size-20261013/，包含 source verification、完整測試、native-summary、full-verification、compiled-ui-summary及delivery。最新交付索引 build/delivery-0.3.20-font-size-20261013.json；舊桌面 ed776f5d22e6048a8f9a328f23a93a719951c3e1f40e69f793159d1e039fbd90 與舊成品／資料保存在 before/native/。前一夜間／圖示候選 e00a319f…未覆蓋桌面，已標記 not-delivered，後續字級要求納入本節最終包。

本次沒有真正安裝、修改正式 DB／Excel／使用者偏好／OS排程、重新爬蟲或推送 GitHub；Mac未重建。測試的 HTTP／Popen／排程介面均為隔離替身，不把模擬成功視為私人 GitHub 實際下載或安裝成功。既有價格表修改與八項保護搬移維持。


## 2026-10-13 0.3.20：組合個別刪除、單鍵軟體更新與排版完成封裝

走勢比較的已儲存組合改為可捲動選單，每列名稱右側加入與下方比較表相同的透明、高解析 × 圖示。點名稱載入，點 × 僅移除指定儲存組合，立即原子保存；目前商品選取、圖表及日期不變，收藏與來源設定保留。長名稱可換行，空白處／再次點選／Escape 可收回，空選單有提示；比較表原有移除商品操作維持。

設定側欄下方「本機資料 · 可追溯來源」文字與元件已移除。設定的軟體更新只留「檢查最新版本」一個按鍵：開啟置中視窗，最新時顯示「已是最新版本」；有可驗證新版本／同版新封裝時，自動接續下載、顯示百分比進度、核對並啟動安裝。錯誤可重試，關閉或取消不自動接續；私人 Repo 存取失敗才在視窗內顯示遮罩授權輸入，保存後自動重試。保留既有 SHA-256／大小／HTTPS、同版建置身分、防降版及 IngestLock 檢核；正式安裝版由主視窗輪詢完成事件後安全關閉，避免銷毀時還原未儲存預覽。

依追加要求，排程輸入說明移至最後一行時間的 × 後方，新增／刪除時隨最後一行移動；啟用開關仍在最右，原限制及驗證不變。結束日期日曆與比較模式群組間增加隨顯示縮放的間距，小視窗／大字必要時換行。

Windows Python 3.14.2／uv：最終1017項測試，0錯誤／失敗／略過，Ruff src／tests／packaging 通過。四組雙語／縮放實際視窗各56項基礎及22項功能情境通過；實際編譯 GUI bytecode 三組雙語／日夜／縮放亦各22項通過，無回呼或圖表版面錯誤，兩語最終截圖已核對。更新網路、安裝啟動及外來排程均採隔離替身；沒有把替身成功聲稱為私人 GitHub 實際下載或真正安裝成功。

正式 DB 以唯讀 SQLite 備份取得一致快照476404，schema9、505556筆歷史報價與修訂、708序列；最近成功取得台灣2026-10-13 15:44:05（UTC 2026-10-13T07:44:05.774Z），不代表每個商品均為該日報價。新種子a2bd27946e4b4345a6bafad98ffb039c，八份 Excel 由同一快照生成，識別碼分頁695列、HS6／CCC693、CAS552、UN249。GUI／CLI各97模組 bytecode與來源相同；種子獨立匯入、六表完整性、既有資料／設定保留、ZIP CRC與報表雜湊通過，全部 observation 欄位逐列雜湊b2686a4dd7bd056a9cb0aade7812dea70a62b994131cce68c90310b09624829c相符。

桌面完整版已於台灣2026-10-13 16:33備份後覆蓋：107875384 bytes，SHA-256 b51bde2c0317f3b55367fc7f573a6d3148951c67e35c47c0cc674a5dfbb76f1a，版本仍0.3.20；六份成品同步於 dist/release-0.3.20/。新建置ID 40cefba8269e4d45b6ea806a372f45b8，來源指紋e9cac009067ff4b28a20f5eaec45ee386e9b5fc9d75877280331e973c0a6e27e。交付時正式 DB 筆數、快照及成功取得時間與封裝來源一致。

證據在 exports/preset-update-dialog-20261013/ 與 build/repack-0.3.20-preset-update-20261013/，包含完整測試、verification、native-summary、change.patch、full-verification、compiled-ui-summary及delivery。最新索引 build/delivery-0.3.20-preset-update-20261013.json；舊桌面f87a8574d649635a09105c71d6353088aac0b7c2e15f5558b8d5bf75707b2622與舊六份成品／種子均保存在 before/native/。

本次僅本機完整版交付，未實際安裝、改寫正式 DB／Excel／使用者偏好／OS排程、重跑爬蟲或推送 GitHub，Mac未重建。既有七本正式價格修改、八項保護搬移及其他工作保留。


## 2026-10-13：0.3.20 公開免權杖更新與完整版發行完成

最新程式已推送至 [MateriaRadar main](https://github.com/applehitmyhead-svg/MateriaRadar/tree/main)。此次封裝程式來源為 b54f6d874ccb25eac5b208826c85a24619b422e0；更新器固定讀取獨立公開 [MateriaRadar-Updates 的 0.3.20 發行](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20) 與 releases/latest/download/latest.json，檢查及下載均匿名，不讀取或提示 GitHub 權杖。通道工具與 schema 以 MIT 開放，原應用程式儲存庫維持私人。原私人 v0.3.20 發行頁已加上新版公開下載指引，舊資產保留為歷史。

桌面 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe 已於台灣 2026-10-13 17:51 備份後覆蓋，版本仍 0.3.20，107,873,240 bytes，SHA-256：45f6afd735a5cb9b2b4a28cdc8677ce4a06ce6c745d95c78d4547822dfee1785。建置 ID 19125495e10d4d429763125f1047c317，UTC 建置時間 2026-10-13T09:40:31.425133+00:00，程式 SHA-256 fa16f5d59d94e53da6ba91971075ff5a4adaac5bf0f539ca61e9e763989c46e3。公開發行共七份資產：Windows 完整安裝檔、可攜完整包、獨立資料庫、資料庫 manifest、封裝驗證、SHA256SUMS 與 latest.json；GitHub 的大小與 SHA-256 均和本地相符。

完整種子 a2bd27946e4b4345a6bafad98ffb039c、schema 9、快照 476404，505,556 筆價格歷史與修訂、708 條資料庫序列。正式資料庫於封裝前與交付時以唯讀備份核對一致；最近成功取得資料為台灣 **2026-10-13 15:44:05**（UTC 2026-10-13T07:44:05.774Z）。七本明細與價格總表共八份 Excel 使用相同快照，收錄在安裝位置的 Excel 資料夾；產品識別碼分頁 695 列，HS6／完整 CCC 各 693、CAS 552、UN 249。各商品報價日依來源保留，未補造當日報價。

完整 1,026 項 pytest、Ruff、四組雙語／縮放版面、封裝 CLI／doctor／八份凍結匯出、三輪 GUI、GUI 與 CLI 各 97 個內嵌模組與來源 bytecode、ZIP CRC、獨立資料庫匯入／完整性、全部 observation 欄位與來源快照逐列雜湊，以及既有資料／設定保留驗證通過。三組封裝內介面各 56 項基礎檢查及 22 項功能情境，沒有 callback 或版面警告。GitHub 原生 [驗證 38377865043](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38377865043) 的 Windows x64、Mac ARM、Mac Intel 全數成功；本次發行只提供 Windows 完整安裝檔，Mac 未重新封裝。Aqua 的置中檢查容許原生內容座標八像素取整差異，實際置中行為未改；Windows 仍按兩像素核對。

公開上線後以實際更新器、不附 Authorization、未呼叫 GitHub API 的連線驗證：同封裝回報「已是最新版本」；前一個 0.3.20 封裝辨識為可更新的同版新建置。完整匿名下載 107,873,240 bytes 的安裝檔，SHA-256 與桌面及已發布資產完全相同，沒有殘留 partial。初次請手動下載安裝本版一次，之後在設定按「檢查最新版本」即可免權杖更新。防降版、版本／建置 ID、固定資產 URL、下載大小與雜湊，以及更新前工作鎖與資料保留規則均保留。

證據與舊版備份位於 build/repack-0.3.20-public-final-20261013/，包含 delivery.json、publication.json、anonymous-verification.json、github-ci.json、full-verification.json 及 compiled-ui-summary.json；七份成品同步於 dist/release-0.3.20/。沒有實際啟動安裝檔或寫入正式資料庫、使用者設定、排程及既有工作活頁簿；八項保護文件搬移與本機未追蹤內容保持原狀。

## 2026-10-13：0.3.13 版本判讀、夜間圖示與覆蓋升級修正

使用者回報透過設定更新後，Windows「已安裝應用程式」仍顯示 0.3.13。本機唯讀核對發現 GUI／CLI 的 EXE SHA-256 和先前公開 0.3.20 完全一致、build-info 為 0.3.20，但 _internal 留有 feedstock-0.3.13～0.3.20.dist-info，CLI 實際印出 0.3.13。已確認新版程式存在而套件版本判讀受舊 metadata 影響；本次正常 registry 探查未取得使用者所見的那筆 Windows 清單紀錄，不將隔離測試視為正式電腦已重裝。

凍結程式改以自己的 build-info 為版本依據，開發環境維持套件 metadata；缺失或無效建置資訊保留原有 fallback。安裝版於完成檔案更新後，只清理本安裝資料夾 _internal 下已過期的數字版本 feedstock dist-info，保留目前版本、其他套件與非版本目錄，略過 reparse point 並核對目標父路徑。Inno 必須取得明確 AppVersion，不能回退為舊版常數。凍結 GUI smoke 增加實際版本文字與 build-info 比對。

暫停／繼續改用透明、抗鋸齒的 20 邏輯像素圖案，取消左側新增中止方塊；一般、停用與日夜模式均有對應顏色，切換模式會在原圖片上重新著色。來源管理的操作與進度區先保留底部空間，小螢幕不再被來源表格擠掉。既有暫停、繼續、取消與資料保留行為沿用。

最終 1,035 pytest、Ruff、四組雙語／96與144 DPI、每組56項既有檢查及46項功能情境通過。另以獨立測試 AppId 安裝 0.3.13 後覆蓋為 0.3.20，Windows DisplayVersion、舊13～19 metadata清除、目前／其他檔案及使用者資料保留均通過；fixture 已移除，正式安裝紀錄與排程未修改。來源與證據保存在 exports/upgrade-version-icons-20261013/。

0.3.20 修正版已於台灣2026-10-13 19:55覆蓋桌面同名完整版，108,023,703 bytes，SHA-256 bd4a3fb343eecbbca152a382527c5699f7faba6835f2f391d225b120a274f438；完整七份成品同步於 dist/release-0.3.20/，並發布到[公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261013.2)。發行的 build 後綴識別同版修正版，程式與安裝資訊仍為0.3.20。舊公開與私人0.3.20發行頁已加上修正版指引，舊資產及備份保留。

新唯讀快照476405、505,568筆完整觀測／修訂、708條資料庫序列與同快照八份Excel已封裝；最近成功取得資料為台灣2026-10-13 18:36:57。種子a41f1af218c0408e9b3945a817bd4d9e，建置ID 101b9d2267f04d0286abbd252baa2a5a，程式SHA-256 e0c92b326757ecef99cde68049bf27904c34765013f1c485d3bcb06f20a748f7。三輪真正凍結 GUI／CLI、各97模組bytecode、資料庫與全部修訂、CRC、八份報表及資料／設定保留驗證通過。額外故意在凍結程式旁放入0.3.13 metadata，CLI及實際GUI版本文字均正確為0.3.20；三組GUI內嵌程式碼各56項基本與46項功能驗證通過，兩頁夜間圖示截圖已核對。

程式來源 43357b2991e448a308ee45feec1d5f7c796f1e31 已推送 main；[GitHub原生驗證 38392286497](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38392286497) 的Windows、Mac ARM、Mac Intel全數通過。上線後匿名檢查：舊0.3.13判為新版本、前一0.3.20判為同版新建置、目前封裝判為最新；完整下載108,023,703 bytes，SHA-256與桌面及發行資產一致，全程無權杖或GitHub API。正式安裝、原有排程與工作資料並未由測試操作；用戶可從設定再次更新，或關閉程式後執行桌面修正版安裝檔。

封裝／備份與線上證據在 build/repack-0.3.20-upgrade-fix-20261013/，包括 delivery.json、publication.json、anonymous-verification.json、github-ci.json、frozen-overlay-verification.json、full-verification.json 與 compiled-ui-summary.json。來源檔與價格資料不混用 repo 舊資料庫；既有八項保護搬移及本機未追蹤內容保留。


## 2026-10-14：乙烯公開日價、設定關閉自動儲存與重置

新增隆眾公開晨報的乙烯 CFR 東北亞獨立日價序列（USD/MT、C2H4），專用乙烯日報需會員而未採用。已核對 389 篇文章、57 個日期窗，回填 472 個有效報價日（2024-10-14～2026-10-12），最新 1,130 USD/MT。parser_version=3；價格日期取表格明列日期，週末、休市、空白與不明單位不補造，疑似錯植月份留提示。原韓國海關 FOB 月價與中國域內價保持獨立，沒有跨口徑 HISTORY_FILL。[來源與方法](ethylene-daily-source.md)。

正式 DB 已先備份，再用同一批原始回應與真正取得 UTC 寫回，新增 487 筆價格／修訂，合計 506055 筆、709 序列，快照476851。既有505568筆全部欄位雜湊相同；使用者設定、排程與金鑰保留。石油化學 xlsm、價格總表及 Documents/原物料價格 的兩份 xlsx 使用同快照更新。保留近400日 Excel 呈現與完整 DB 歷史，既有比較圖、隱藏資料分頁及VBA均保留。

設定的排程提示縮成「保留一至五行」，移除外觀預覽敘述。關閉設定視窗與 Escape 自動儲存有變動的欄位；無變動不寫入，保留 auto 語言與預設路徑語義。寫入或排程失敗保留視窗和草稿供修正／重試；背景更新中關閉會等待後儲存。重建 Excel 也先提交所有設定再執行。底部改為「重置設定」，透過確認／取消二次確認恢復 Settings() 原始預設，保留價格、Excel、收藏、比較組合和來源金鑰。設定變更仍沿用 OS 排程管理權檢查及失敗還原。

最終1078 pytest、Ruff、正式只讀doctor通過；四組中英／日夜／96與144 DPI的小中大字級及自動儲存重開、兩語真正UI的一年價格線240點與Y軸USD/MT／識別碼通過，無Tk回呼錯誤。四份Excel ZIP、來源／日期／價格／單位／HS／CAS／UN、巨集雜湊及原生Excel視覺核對通過，無待重建檔案。證據與修改前備份在 exports/ethylene-settings-20261013/。

本次為本機程式、正式 DB 和Excel修改。版本保持0.3.20；尚未重新封裝桌面安裝檔、更新實際已安裝程式、推送GitHub或變更公開更新通道。原有八項保護搬移及其他本機內容保留。


## 2026-10-14：乙烯日價與設定自動儲存完整版已公開發行

版本維持0.3.20，最新[公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261014.1)以v0.3.20-build.20261014.1識別這次封裝；原程式來源 `0fdfbfbdec16032135e3d906a0f1e6d273fe28ad` 已推送 MateriaRadar main。新增乙烯 CFR 東北亞公開日價、472個有效報價日（2024-10-14～2026-10-12，最新1,130 USD/MT），並包含設定關閉自動儲存、確認後重置及簡化排程提示。

桌面 `MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe` 已於台灣2026-10-14 02:51備份後覆蓋，108,218,270 bytes，SHA-256 `cd5e1505ee2975d27362ce42c05a82ab08b934f5552f018d9b4dc987e8c69666`。公開七份資產、桌面與dist/release-0.3.20皆相同；舊桌面安裝檔及資料保留於本次before/native。

正式資料庫唯讀快照476851，完整506,055筆價格歷史與修訂、709條序列；最近成功取得資料為台灣2026-10-14 00:08:49，各商品的報價日依來源保留。內附七本明細及價格總表共八份同快照Excel，識別碼分頁696列。種子983e1407c7cf40b9af0ccede47ffb585，建置ID b469317fa0b64c68b1b6016242472f69。既有安裝升級保留使用者DB、設定與Excel，不以種子覆蓋。

1,078項來源測試及Ruff、GUI/CLI各98個實際內嵌模組比對、完整種子獨立匯入、全部價格／修訂欄位雜湊、ZIP CRC、八份報表與既有資料保留通過。封裝內程式碼三組中英／日夜／96與144 DPI設定版面、43項乙烯與設定功能測試、兩語240點一年乙烯圖表通過；故意加入舊0.3.13 metadata後，真正GUI及CLI仍顯示0.3.20。原生[GitHub檢查](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38448683730)的Windows、Mac ARM、Mac Intel全數成功，本次正式安裝檔只發布Windows x64。

上線後用實際更新器匿名驗證，舊0.3.13辨識為新版本、上一0.3.20辨識為同版新封裝、本次封裝為已是最新版本；完整匿名下載108,218,270 bytes並核對SHA-256與桌面相同，無Authorization或GitHub API，也無殘留partial。未執行真正安裝或改動正式資料庫、使用者設定及排程。

本機證據與備份：build/repack-0.3.20-ethylene-settings-20261014/，包含snapshot、workbook-verification、full-verification、compiled-ui-summary、frozen-overlay-verification、delivery、publication、anonymous-verification與github-ci。原八項保護文件搬移保留。


## 2026-10-14 產業報表名稱與追溯欄位隱藏（本機修改）

- 左側「Excel 報表」更名為「產業報表」，英文為 Industry reports。
- market_export 共用樣式預設隱藏「原始序列／換算依據／來源連結」，保留儲存值與連結。
- docs 七本產業 xlsm 與價格總表已修改，共 36 個欄位；控制檔無相應欄位，保持不變。
- 以 OOXML 欄設定局部修改，逐 ZIP 項目核對欄設定以外內容完全一致，含巨集、公式及比較圖表。備份與核對紀錄：exports/report-columns-20261014/。
- Windows Python 3.14／uv：兩份既有匯出測試共 20 項通過；兩個修改模組 Ruff 通過。Excel 獨立唯讀實例產生修改前後預覽，已檢視修改後總覽與來源頁。
- 使用者已授權同步修改文件\原物料價格；七本產業報表已隱藏 31 欄，逐項驗證欄設定以外內容一致，備份在 exports/report-columns-20261014/documents/before。價格總表已備份且暫存檔通過驗證，但替換時 WinError 5 被占用，待使用者關閉後僅重試該檔；不得重跑已完成七本（備份保護）。此次未重新封裝或發布。


### 2026-10-14 價格總表補寫完成與重新封裝

使用者關閉活頁簿後，文件／原物料價格的價格總表已成功寫回剩餘 5 個隱藏欄位，八份報表全部完成；上述占用待處理狀態已解除。欄設定以外 ZIP 內容逐項核對一致，總表 SHA-256 445e1de74800d4af62cf94e8417939429b56374d7806955b89c13019c726685a。

使用者授權重建 0.3.20 完整版、覆蓋桌面、推送 MateriaRadar main 與公開更新通道。本次快照 480771，506461 筆價格歷史／修訂、709 條序列，最後成功取得台灣 2026-10-14 11:55:06。1078 項測試與 Ruff 通過。封裝／發布驗證在 build/repack-0.3.20-industry-reports-20261014/，後續完成紀錄另附。


## 2026-10-14：產業報表與隱藏追溯欄位完整版發布完成

本節取代前述「待封裝／待寫回」及先前最新交付狀態。版本維持 0.3.20，公開最新建置為 [v0.3.20-build.20261014.2](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261014.2)，程式來源 ea051016aadcd175156b7ac11a692c03ed212a96 已推送 MateriaRadar main。「Excel 報表」改名為「產業報表」，英文 Industry reports；七本明細與價格總表隱藏原始序列、換算依據、來源連結，保留資料與日後取消隱藏能力。

桌面 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe 已於台灣 12:38 備份後覆蓋，108404657 bytes，SHA-256 f6f65c2797e3da09562b0277b8505fb4a04cc30b6964ee0676c31907288833cc。建置 ID ed4806b0cf9f46d2ac302a02107962dd，種子 7078d2fa158d40a0a46ca256e6886027；同快照 480771 含 506461 筆完整價格歷史／修訂、709 條 DB 序列及八份 Excel，最後成功取得台灣 2026-10-14 11:55:06，各商品報價日期依來源保留。正式 DB 未寫入，交付時再次核對仍為同快照。

1078 項來源測試、Ruff、GUI／CLI 各 98 模組內嵌程式碼比對、種子獨立匯入、所有 observation 欄位完整雜湊、六表筆數、資料庫完整性、ZIP CRC、八份報表的 36 個隱藏欄位與同快照雜湊通過。三組中英／日夜／96與144 DPI 設定介面、43項封裝功能測試、兩語實際導航「產業報表／Industry reports」與價格圖表通過；舊 0.3.13 metadata 存在時真正 GUI／CLI 仍顯示 0.3.20。隔離測試確認既有資料與設定保留。

[GitHub 38511567097](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38511567097) Windows x64、Mac ARM 與 Mac Intel 全數成功；本次正式成品僅 Windows x64。公開七份資產逐檔大小與 SHA-256 核對相同，匿名完整下載 108404657 bytes 通過；0.3.13 辨識為新版本、前一 0.3.20 為同版新建置、本次封裝為已是最新版本，無 Authorization 或 GitHub API。使用者可從設定「檢查最新版本」取得；既有 Excel 如需套用欄位隱藏可執行設定中的重建 Excel。

備份、成品及驗證紀錄在 build/repack-0.3.20-industry-reports-20261014/；dist/release-0.3.20 與桌面已同步。此次未執行真正安裝，也未改動使用者設定與排程；八項保護搬移維持。


## 2026-10-14：0.3.21 移除美國 Census（本機完成）

依使用者要求移除 Census adapter、registry 與十條美國進出口月度序列，並阻止舊來源偏好重新啟用；舊 DB 若有相關資料則保留歷史、從 MarketData 展示排除。本機正式 DB 未有 Census 序列，未刪除任何歷史觀測。甲醇、純苯、甲苯、乙二醇與精製甘油其餘管道保留。

主程式／uv 鎖定版本 0.3.21。七本 xlsm 模板移除 Census 說明，其他 ZIP 內容及巨集逐項一致。docs 價格總表、Documents/原物料價格 八份正式 Excel 已完成更新，pending=[]；八本同快照482450，產品識別碼686列。原始序列、換算依據、來源連結仍隱藏（36欄）。

完整版已存桌面 `C:\Users\user\Desktop\MateriaRadar-0.3.21-Windows-x64-Full-Data-Setup.exe`，108559110 bytes，SHA-256 `9f806d27a1638b882814e99a2d0fb9d84c5e9a18f9d81bc2fb988f96f6a9efbc`；六份本機發行成品位於 dist/release-0.3.21。種子 e454a9ab9ce048f686e7987df7539568，506667筆完整觀測／修訂、709條DB序列；最新成功取得台灣2026-10-14 15:44:55。

1076 pytest、Ruff、GUI/CLI各97模組與來源bytecode、種子獨立匯入／完整性／全觀測欄位雜湊、既有資料及設定保留、八份Excel、36隱藏欄、無Census內容、中英文編譯UI及Excel原生預覽通過。舊0.3.13 metadata模擬下實際GUI/CLI顯示0.3.21。

此次已授權本機Windows同步正式Excel與完整封裝，未推送GitHub、未發布公開更新通道、未實際安裝。原0.3.20桌面安裝檔保留。完整證據／備份位於 build/repack-0.3.21-remove-census-20261014/。原八項保護搬移保留，未提交其他本機修改。

## 2026-10-14：0.3.21 正式發布完成

程式提交 `cd4c7f19ab5917dc3d6d0f9a47c8159e475b1484` 已推送 MateriaRadar/main。私有儲存庫與公開更新通道均發布 v0.3.21，七個附件的大小與 SHA-256 均核對一致。

- [公開下載](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.21)
- [專案 Release](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.21)
- [GitHub CI](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38535907144)：Windows x64、Mac ARM、Mac Intel 全部成功；branch validation 的 seed job 按設計略過，本機完整種子驗證已通過。
- 實際匿名下載 108559110 bytes，SHA-256 `9f806d27a1638b882814e99a2d0fb9d84c5e9a18f9d81bc2fb988f96f6a9efbc`；Authorization headers=0、GitHub API calls=0。
- 更新器確認 0.3.13／0.3.20 顯示新版，當前 0.3.21 build 顯示已是最新版。
- 發行包含 Windows 完整安裝檔、完整資料庫與八份同快照 Excel；未發布 Mac 安裝檔，未在本機實際執行安裝。

證據：build/repack-0.3.21-remove-census-20261014/{publication,private-publication,anonymous-verification}.json。


## 2026-10-15 酚醛樹脂漏報修正（本機）
- 2123 河北成豐 SCI 公開摘要由「報價在」變成「報價」導致 9/9 後漏報；value_regex 改為連接字可省略，SCI parser_version 3。
- 正式資料庫已備份於 exports/materials-20261015/before-feedstock.db，run1256 補入 19 筆、修訂 0、原有 7 筆不變。10/15=12500 CNY/MT，10/14=12500，10/13=12200。
- tests/test_phenolic_quote.py 三種寫法通過；產品/液體與固體/產能數字分離。專案 petrochem-price.xlsm 與文件資料夾七本明細／總表均重建成功，無待重建項目；已重新讀取石油化學與總表核對 10/15、12500 CNY/MT。既有 42 筆歷史日期、價值與雙時間區間保留，新增 19 筆；相關測試 14 項及 ruff 通過。尚未封裝或發布，已安裝執行檔內的設定尚未更新。
- 原新增品項任務：順酐與苯酐已有 10/15 價格；DCPD ChemicalBook 公開供應商表可用但 adapter 尚未建；碳纖維 T300/12K 免費公開內容不足以可靠判讀價格及單位，未寫入猜測值。


## 2026-10-15 雙環戊二烯接入／碳纖維查核（本機）
- 新增 chemicalbook_quotes 純函式 adapter 及 cn.spot.dcpd_98_chuanheyuan_cb；精確限定供應商、98% 純度、山東、國產與元/噸，拒絕混合均價、單位變化及同日衝突。
- 正式 ingest run1257 新增 1 筆（2026-10-14，7000 CNY/MT）；run1258、1259 重抓 unchanged=1，分類為 producer 廠商參考價。原始回應保留。
- 新增中英文名稱、DCPD 縮寫、來源標籤及石化報表列。正式七本明細與總表、docs 石化模板及總表重建／同步成功，pending=[]。既有資料庫／報表備份位於 exports/materials-20261015。
- 完整 pytest 通過；追加後新增管道 8 測試及酚醛 3 測試通過，ruff src tests 通過。中文／英文 Tk 實際畫面測試通過，價格 7000、CNY/MT、單一 10/14 點，callback_errors=[]。
- 碳纖維 T300/12K 尚未接入：公開摘要數字黏連、會員正文無法取得，另公開 hot 頁內嵌時間為 2025-02-27，不能冒充 2026 年日期。詳 material-source-review-20261015.md；不使用猜測價格。
- 已準備 build/repack-0.3.21-dcpd-20261015 腳本，尚未執行封裝／本機安裝；已詢問本次 Windows/Inno Setup 工具例外，待用戶答覆。尚未推送 GitHub。

## 2026-10-15 碳纖維原發布站接入、待本機封裝更新

- 使用者改為碳纖維任一國家合格報價皆可，要求全部完備才封裝。本輪沿用已授權資料同步、Windows Python／uv、Inno Setup 與本機更新；不推 GitHub。
- `oilchem_supplier` 直接讀隆眾匿名公開列表，取得國泰大成 T700／12K、山東含稅 EXW 報盤，獨立於原先期望的 T300／12K。日期三方核對、精確規格與單位、拒絕遮罩／分頁截斷；不讀會員正文。
- 正式 run1260 成功新增 82 筆（2026-06-17 至 2026-10-15），均 135 CNY/kg。run1261 增量驗證 new=0 revised=0 unchanged=7。正式 DB `series_id=711`；備份 `exports/materials-20261015/before-carbon.db`，所有其他歷史經濟紀錄 hash 相同。
- 增加可選 `chinese_name` 顯示設定，確保商品畫面保留 T700／12K 與廠商，避免誤當無規格基準價。英文保留同規格。實際 Tk 中文 135 CNY/kg、82 點走勢已驗證。
- 正式八本報表與 repo 石油化學 xlsm／價格總表已更新；核對 CNY/kg／USD/kg、10/15 日期、T700 規格與 VBA 保留。
- 來源查核詳見 `material-source-review-20261015.md`。Mysteel 鏡站批次觸發驗證後已停止，改用原發布站公開 API，10 個時間段全部成功。
- 新完整資料快照 `build/repack-0.3.21-materials-20261015/`，snapshot488154、507494 observations、711 series、1393 series_version；正式資料最後成功抓取 2026-10-15 23:34 台灣時間。
- 本節寫入時：尚在封裝，尚未更新已安裝主程式；舊主程式先前仍開啟，使用者未確認關閉。舊 `repack-0.3.21-dcpd-20261015` 快照不含碳纖維，不可交付。

### 2026-10-15 本機 0.3.21 完整交付完成

- 碳纖維管道完備後才恢復封裝。1103 tests、ruff、doctor 通過；封裝 GUI／CLI 各 99 個來源模組逐一與原始碼比對，兩個新來源均在包內；完整歷史逐列雜湊與原快照相同。
- 新 seed `86d4db6aa7a04a64acc7cf9b0911fd11`，507494 observations；同快照 8 本 Excel；build `64e36cecc6e946bba34d25516ec3bb6b`。
- 桌面 `MateriaRadar-0.3.21-Windows-x64-Full-Data-Setup.exe` 已覆蓋，109057679 bytes，SHA-256 `da0e579befffb9882a23990ddf6c38254f3c96e8ef170f03411246a7b63ee880`。
- 主程式已由實際 Inno Setup 更新至 `%LOCALAPPDATA%/Programs/Feedstock`。Windows 安裝資訊 0.3.21；正式資料庫、使用者設定、報表、排程維持原雜湊；原繁中安裝語言已明確保留。
- 已安裝 CLI 對碳纖維、雙環戊二烯各執行公開連線 dry-run，兩項皆成功；隔離資料的已安裝 GUI smoke 成功。未寫回正式資料或啟動排程。
- 交付及回復證據在 `build/repack-0.3.21-materials-20261015/`（full-verification、delivery、installed-verification、installed-source-verification）。舊安裝檔、已安裝資料夾與正式資料庫備份均保留在 before/native。
- 本次沒有提交或推送 GitHub，也未更新公開通道。


## 2026-10-16 五項材料公開歷史回填（正式資料完成，待封裝發布）

使用者授權本次 Windows 歷史抓取、備份、正式回填與後續 0.3.21 發布。正式 run1262 新增4191筆、修訂0，DB511685 observations、713series、snapshot489060。既有507494筆經濟／修訂欄位hash不變。五項材料完整範圍、獨立廠商、未採用報價及公開來源見 [歷史回補查核](material-history-20261016.md)。

碳纖維710筆有效日價始於2023-11-24；新增成豐隆眾酚醛2123固體1012筆始於2021-09-07，不與SCI條件合併；DCPD恒久98%495筆始於2024-06-03、川禾源68筆始於2026-07-02，兩者最新10/14。順酐、苯酐各新增992筆至2022-08-02，原142日價與100月價保留。衝突恒久2025-06-20未猜測填入。

石化Excel增加「材料完整歷史」4808行，日／月與不同廠商獨立，來源連結／原始序列隱藏。其他分類仍近400日。程式、正式資料及報表驗證後將封裝新build；實際發布狀態以後續紀錄為準。原8項保護搬移、其他未追蹤本機檔案保持不動。

1,123 項最終 pytest、Ruff、doctor 及七條序列繁中／英文真實 Tk 全期間走勢通過，沒有 Tk 回呼錯誤。ChemicalBook 的交貨地舊欄位語義已修正，同廠／同規格可畫圖，其他供應商／等級／地區仍保持隔離。


## 2026-10-16 五項材料歷史完整版正式發布完成

本節取代上述待封裝／待發布狀態。使用者指定五項材料公開可核實歷史已回填正式DB，正式八份Excel、docs七本xlsm及價格總表同步完成；石化新增材料完整歷史4808行。詳細範圍與限制見 [material-history-20261016.md](material-history-20261016.md)。

版本維持0.3.21，新建置 [v0.3.21-build.20261016.1](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.21-build.20261016.1)，私有專案同tag已發布。來源aa30d7b973c0c69b5ea0c256c73000eb408cdd94已推送main。完整Windows安裝檔109565806 bytes，SHA-256 38979f3f7b4f471c29603dc259477291b70b03283ec6221c68bf33a7d52cfaf0，桌面同名檔已備份後覆蓋。

快照489060、511685 observations、713series、1400series_version；seed68a3cc855d8d4be2a6b5226c1d344439；build542ffc4417494e10b683eb11d1d2cf4f。GUI/CLI各101模組、完整觀測hash、獨立種子匯入、資料保留、八份Excel、38隱藏欄、VBA及三頁原生Excel預覽通過。1123 pytest、Ruff、doctor、七條材料序列繁中/英文實際走勢通過。[CI38783153026](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38783153026) Windows、Mac ARM、Mac Intel皆成功。

兩個Release七項資產逐一大小/SHA相同；公開匿名完整下載109565806 bytes、校驗碼相同、Authorization=0、GitHub API=0。舊0.3.13/0.3.20判新版，先前兩個0.3.21判同版新建置，本次判最新。公開README舊0.3.20下載連結也已修正（Updates commit f5d02546c937d98dacc0ae81e2b5cd2e4b7f02c0）。

本次未實際安裝：可從既有程式設定檢查最新版本更新。正式DB/Excel回填已完成，使用者設定/排程未改。封裝、發布證據及舊檔備份在build/repack-0.3.21-history-20261016/；所有八項保護搬移和無關本機未追蹤檔仍保留。
