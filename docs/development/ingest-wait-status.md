# 0.3.2 更新等待修正與本機交付

使用者回報 `[338/694] sa.trade.lab_export: ok new=0 revised=0 unchanged=8` 久等，後續明示先跳過較慢來源，其他來源全部完成後再重試。

唯讀正式 DB 證據顯示 SA 已完成，下一條 `es.trade.lab_export` 才是耗時來源。最後觀測日期 `2017-12-01`，舊版每次要求 `201705` 至 `202608` 的 112 個月份。run 1143 花 617270 ms，run 1142 花 1997249 ms；使用者 GUI run 1144 本次花 2149902 ms，即 35.8317 分鐘，之後已前進到其他來源。

程式 commit `ea683c433ac14c9f3da5aeb715341b0cbc4651e8`、背景 pythonw 修正 `443786fca9d100057a02d5d13f410ee935eee003` 均在本機 main。沒有推 GitHub。第一輪每次 HTTP 請求 10 秒、每來源 60 秒，暫緩可重試的連線異常；完成全體後，第二輪 30 秒、最多三次、每來源 300 秒。同頁商品共用每輪的成功或失敗結果，第二輪會清除第一輪失敗記錄並真正重新請求。最終 ledger 與價格統計只保留每序列一次結果。

HTTP 專用程序負責 DNS、連線、TLS 及完整讀取；由父程序設定總期限，逾時／取消時結束及回收，Windows 設定 `CREATE_NO_WINDOW`。憑證走 stdin，不放命令參數或暫存檔。回應取得的 UTC 保留為 knowledge time，Cookie、大小寫不敏感 headers、304 與 TLS 驗證保留。長 Retry-After 本輪列出原因並保留價格，不提早打同一來源。

Comtrade 增量以同一設定版本成功、連續相接的檢查區間計算 lookback；不改 `cursor_obs_date`，不跳過未連續檢查的缺口。失敗、取消、dry-run、backfill、口徑改變不會前推檢查範圍。年度序列保留上一完整年度與修訂年度，明確指定期間的歷史操作維持原期間。

## 驗證與資料

626 tests（33.36 秒）、Ruff、doctor 通過。新增 25 項涵蓋 112→7 個月份、空回應、年度遲發布、口徑改變、期間斷點、取消、逾時、不寫部分價格、兩輪順序、統計不重複、共用頁面故障、慢速持續讀取、10 秒進度、限流及真實 pythonw 背景入口。唯讀正式 DB 核對 27 條 Comtrade 的範圍，西班牙計畫約 0.026 秒；原 2017 報價日期不動。

實際唯讀 HTTP 驗證西班牙 7 個月份全數 200 成功，沒有新觀測；連同另一匯率來源共 10.48 秒。此為當次測量，不保證所有來源同樣耗時。

Windows PyInstaller／Inno Setup 完整建置成功。Frozen CLI HTTPS、完整種子匯入、八份 Excel、繁中／英文 GUI、四商品 TkAgg 與排程預覽通過，共 14 項 smoke checks；GUI 與 CLI 內四個改動模組的編譯雜湊完全一致，ZIP 2151 檔 CRC、manifest／XZ SHA、私密設定排除核對通過。沒有操作使用者的 Excel、執行安裝器或終止使用者 GUI。Mac 此版未建置。

seed `d304f7acb6e04972b9cacd61f0774f2d`，schema 9，489442 observation、708 series、1320 series_version、314864 fetch、62219 blob、312642 parse_result。從正式 DB 唯讀一致快照封裝，僅清理發送副本的診斷欄位，不附 raw、個人設定或金鑰；既有 DB 保留。manifest SHA `07cf208073f51017b4ffcafe43e405abc7d0116141865732807a7a1ec5445e1c`。

## 交付

主專案 `dist/release-0.3.2/` 包含安裝檔、可攜 ZIP、smoke、`驗證/`、使用說明及 SHA256SUMS。安裝前請讓舊版作業結束或安全取消並關閉資訊站；本機原排程及 uv 環境已是 0.3.2，正在跑的 0.3.1 GUI 不會中途替換。

| 檔案 | bytes | SHA-256 |
|---|---:|---|
| Feedstock-0.3.2-windows-x64-setup.exe | 83732435 | `147afcf850b3b61125689b890974531c58b432f3e010918174e0c5286d0f77ad` |
| Feedstock-0.3.2-windows-x64-full-seed.zip | 96899498 | `465ba0f6d568b047ee8e5e0f47af3647d6e41e3632a29898b7e74ace7586c067` |

本機詳細證據在隔離工作目錄 `build/ingest-validation/`，交付紀錄遮去開發者資料庫完整位置與 PID。七本正式 XLSM 的既有排程更新、八項文件移動、output／tmp 未提交、還原或刪除。
