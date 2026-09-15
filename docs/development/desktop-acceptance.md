# Feedstock 0.2.0 桌面版驗收

本文件保留 0.2.0 開發階段的歷史記錄。後續使用者已確認驗收及合併 main；現行版本請見 [0.3.0 交付紀錄](market-dashboard-status.md)，不要將下方舊版待辦當作目前狀態。

日期：2026-09-08。原始碼分支 `codex/desktop-app`，本機 Windows 候選程式 commit `e3a84d44800d7eb0705b9293f063d803f4f19e01`；後續 CI 修正與完整包另列結果。這是交付前的候選版本，尚未發布正式 Release。

**最新完整建置已全部通過**：[34207619951](https://github.com/madeofroc-arch/feedstock/actions/runs/34207619951)，commit `d0d7abb8abdfa31291cd9070db9ce4b3d02f9a06`。Verify pinned build seed、Windows x64、Mac arm64、Mac x86_64 四個工作皆 success。同 commit 的[分支驗證 34207622656](https://github.com/madeofroc-arch/feedstock/actions/runs/34207622656)也全部成功。

## 已驗證

| 範圍 | 結果 |
|---|---|
| Windows 離線完整回歸 | 本機與最新 CI 各 477 passed；ruff 與 workflow actionlint 全部通過 |
| Mac 可攜測試 | Apple Silicon 與 Intel 各 132 passed、1 skipped |
| Windows frozen | 完整 seed 匯入、init、doctor、七本 Excel、無 VBA、桌面操作說明、Tk 開窗、排程預覽通過 |
| Windows 真實連線 | Frozen CLI Yahoo USDCNY HTTPS dry-run 通過 |
| Windows 安裝／移除 | 個人帳戶安裝 exit 0；移除 exit 0；DB、設定、七本 Excel 共九檔 SHA-256 全部不變 |
| Windows 背景排程 | 獨立任務抓取四個真實 FX 序列、零失敗、重建七本表，Task Scheduler exit 0；測試任務已移除 |
| 原有資料與排程 | 正式 DB 僅供唯讀備份；原 `Feedstock\\daily-ingest` XML SHA-256 前後一致 |
| Mac Apple Silicon／Intel 完整包 | macOS 15.7.9 原生建置、完整 seed 匯入、簽章驗證、七本匯出及 Tk 開窗通過，兩份 DMG 已產出 |
| Mac 原生排程 | 唯一測試 LaunchAgent 註冊、執行 frozen CLI --version、exit 0、status、移除均通過；App 未修改，job／plist 已清理 |

跨平台小樣 CI：[初輪](https://github.com/madeofroc-arch/feedstock/actions/runs/34203003528)、[桌面說明修正](https://github.com/madeofroc-arch/feedstock/actions/runs/34203464484)、[加入原生排程驗證](https://github.com/madeofroc-arch/feedstock/actions/runs/34206726135)均成功。

完整種子 CI 初次失敗是唯讀 token 無法取得私有草稿，三平台都顯示 `release not found`。改用固定 Release ID 後，獨立 seed 工作實際回 `403 Resource not accessible by integration`，確認需要草稿存取權。僅給 GET 種子工作 `contents: write` 後，[34206914217](https://github.com/madeofroc-arch/feedstock/actions/runs/34206914217)的種子驗證、兩份 Mac 完整 DMG 與原生排程均成功；該次 Windows 因 Chocolatey 缺少 Inno Setup 6.7.3 套件失敗，後續改用官方固定安裝檔並驗證 SHA-256／Authenticode。

最後一輪確認以上兩個失敗點都已修復。官方編譯器安裝完成後，Windows 實際執行 PyInstaller、完整 seed smoke 與 Inno Setup 編譯成功；未將失敗步驟改成略過或容許失敗。CI 的真實 HTTP 來源檢查未啟用；Windows 本機曾另外通過 HTTPS 與四個 FX 背景更新，Mac 排程 CI 使用無資料副作用的 `--version`，不宣稱已測全來源抓價或同事重新登入。

Windows 安裝與排程測試使用 `build/install-acceptance`、`build/ui-acceptance` 與唯一測試任務名稱。只在安裝副本暫時將來源範圍縮至四個 FX，完成後恢復所有 TOML。沒有在正式 DB 重抓 670 個來源。證據在本機 `build/installer-acceptance.json`、`build/scheduler-acceptance.json`、`build/desktop-final-verified.log`。

## 固定種子與發送清理

Seed ID：`9c479f8ddf0e4d33a954d44f0494ba28`。來源程式 commit `3645f7bd23737f8897198f894a5518dfbfc9cfc4`，schema 9，479,839 observations、684 series、1,056 series_version、283,699 fetch、55,237 blob 記錄及 281,540 parse_result。

發送版解壓 348,712,960 bytes、XZ 39,361,824 bytes。保留所有價格、修訂、設定、原 URL 與 hash；沒有 raw HTTP 回應檔。僅在暫存備份清理主機名稱、執行參數、診斷細節，以 secure_delete + VACUUM 清除殘留頁面；原 DB 不變。

| 發送快照欄位 | 清理列數 |
|---|---:|
| run.host | 1,102 |
| run.argv | 1,102 |
| run.error | 0 |
| run_series.error_msg | 518 |
| fetch.error_detail | 0 |
| parse_result.error_detail | 0 |

已清理的種子暫存在私有 GitHub 草稿 `seed-2026-09-08-9c479f8d`，供指定 manifest SHA-256 的原生完整建置使用。草稿未發布，不使用 `latest`，歷史對話、secrets、raw 與未清理種子未上傳。

## 本機 Windows 候選安裝檔

`dist/artifacts/Feedstock-0.2.0-windows-x64-setup.exe`：52,749,899 bytes。

SHA-256：`74dc7edc1a9823bbef5ecdb92e132a0618c4d34f1a885493aae726f70863f280`。

同目錄有可攜完整 ZIP、smoke JSON 及 `full-seed-SHA256SUMS.txt`。以上是本機建置的實際安裝／移除驗收版本；CI 的編譯產物另附自身 SHA，兩次編譯不假定逐位元相同。

## 最新 CI 完整安裝檔

以下三份均來自成功的完整建置 `34207619951`，已下載至本機 `dist/ci/34207619951/`。每個平台子目錄均核對其 `full-seed-SHA256SUMS.txt` 所列的安裝檔、可攜 ZIP、smoke JSON；三份報告的種子 ID、manifest SHA、七本無 VBA 匯出及開窗結果全部相符。Mac 另外核對原生排程成功、退出碼 0、清理完成與 App 未變動。核對摘要在同目錄 `verified-installers.json`。

| 平台／子目錄 | 安裝檔 | 大小（bytes） | SHA-256 |
|---|---|---:|---|
| `Feedstock-windows-x64-full-seed` | `Feedstock-0.2.0-windows-x64-setup.exe` | 53,329,289 | `16e77e6e4b3397154bc75ec48704ee117ed10b8ef5cbf030670d3d9542fa0506` |
| `Feedstock-macos-arm64-full-seed` | `Feedstock-0.2.0-macos-arm64.dmg` | 61,304,040 | `41612137a9049c9a86a02b162118d4d61ac992c3b8971bb25815114045237792` |
| `Feedstock-macos-x86_64-full-seed` | `Feedstock-0.2.0-macos-x86_64.dmg` | 61,815,776 | `8ceb94dd1f6f247e19776ee486cc3cca9c1388a1574cb8fac204bfa954964012` |

Windows 編譯器下載的有效 Authenticode 簽章屬於官方 Inno Setup；Feedstock 安裝檔本身尚未加上正式程式簽章。

## 尚需同事驗收

- 從實際下載的安裝包，在沒有 Python 的帳戶完成首次啟動、七本 Excel、更新、佔檔提示與資料夾切換。
- Mac 在同事 OS／CPU 上完成 DMG 拖入 Applications、首次開啟、背景排程、登出再登入與資料保留；CI 開窗不等於這些實機步驟通過。
- 依已確認選擇，目前無付費 Windows 程式簽章或 Apple Developer ID／公證；Mac 使用 ad-hoc 簽章。
- 免費來源即時健康與價格口徑問題仍按交接待辦處理，不把離線測試或少數 FX 連線通過當成全來源已驗證。

以上驗收通過後再發布正式版本；目前不合併 main，不發布正式 Release，也不切換開發機原排程。

## 0.3.1 本機 Windows 建置驗證（2026-09-13）

前文是早期 0.2.0 候選版紀錄；0.3.0 的合併及發行另見 [market-dashboard-status.md](market-dashboard-status.md)。本次使用者最新要求只存本機，最終 `ac44672` 已合併本機 main，Windows 安裝包在 `dist/release-0.3.1/`，沒有發布 GitHub v0.3.1。

- 601 tests、Ruff、doctor 通過；中英文 Tk／TkAgg 與 frozen GUI 檢查包括產業排行、搜尋排序、單擊星星、選品、逐項移除、四線、放大圖、獨立查詢。
- Windows PyInstaller／Inno Setup 6.7.3 原生完整建置成功；種子匯入、八份無 VBA Excel、GUI、排程預覽成功，沒有啟用 live HTTPS 檢查。完整 ZIP CRC、manifest／XZ SHA、安裝用種子外未附本機 DB／個人設定／收藏／金鑰檔及最新附圖例存圖功能已核對。
- 最終安裝檔 83370091 bytes，SHA-256 `d42410330d4247280469df60eb16a089ed4fefdee3f54b88a9c1166a242c0270`；全套雜湊在交付資料夾 `SHA256SUMS.txt`。
- 舊 DB 副本 482868 筆觀測逐筆雜湊不變，種子拒絕覆蓋 DB；設定、收藏及測試金鑰檔不變。未在使用者正式安裝位置安裝／解除安裝，未註冊測試系統任務，原無視窗排程保留。
- Windows 桌面操作被拒絕，重新選取後仍回傳全黑及 `Access is denied`，停止手動操作；此版沒有人工畫面驗收宣稱。最新程式只在本機，Mac DMG 未製作；此前 Mac ARM CI 因 GitHub 帳戶計費限制未啟動。

完整證據、種子筆數與歷史 CI 狀態見 [dashboard-usability-status.md](dashboard-usability-status.md)。
