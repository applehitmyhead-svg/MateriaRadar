# MateriaRadar 0.3.17 本地交付

交付日期：2026-10-07。程式來源：`8515281fe7c3875d794e9ca2a477dbe8df4c525b`。

商品查詢表格預設顯示至「報價日期」，產品欄寬 180 像素；在 1440 × 800 視窗的 1215 像素內容區，表格寬 574 像素，約佔一半。完整商品名稱與品項縮寫維持兩行；使用者可拖曳欄寬及左右分隔線，刷新資料不重設調整。

設定中的每日排程改為逐行編輯，舊版三個時間預設保留為三行。每行提供左側刪除、可手動輸入 HH:MM 或捲動選擇的時間欄、右側啟用開關；下方「＋」新增，最少一行、最多五行。儲存時驗證所有時間不重複，間距至少 60 分鐘，包括跨午夜的間距；儲存成功立即將啟用時間套用至背景排程。全部時間關閉時移除程式自己的排程，保留設定行供日後重新啟用。系統排程套用失敗不寫入新設定；設定檔寫入失敗會復原先前排程。既有非桌面版管理的排程仍需沿用明確切換流程，不直接覆蓋。

中英文商品名稱將牌號、濃度、產地及報價條件放進括號，EXW／FOB／CFR／CIF 等貿易條件使用獨立括號，例如 `高密度聚乙烯（5000S）（天津）（FOB）`、`High-Density Polyethylene (5000S) (Tianjin) (FOB)`。化學名稱定位數字及分子式內部括號保留，純 MDI／聚合 MDI 保持獨立。此為顯示格式，不改價格識別、規格、來源口徑或修訂鏈。完整規則見 [名稱設計](commodity-display-names.md)。

七本正式 `docs/*-price.xlsm` 同步括號格式，518 個文字儲存格更新；246,653 個其他儲存格的值、公式與樣式相同，VBA 及非工作表 ZIP 部件逐位元一致。只調整必要列高，FAMILY／EN_OVERRIDE 與原有本機價格改動保留；本輪未重跑正式七本價格匯出，也未提交活頁簿的既有價格變更。修改前副本、逐格比對與前後視覺檢查在 `build/ui-schedule-20261007/names/`。

## 安裝檔與完整資料

- 桌面單檔：`C:\Users\user\Desktop\MateriaRadar-0.3.17-Windows-x64-Full-Data-Setup.exe`
- 大小：93,801,496 bytes（89.46 MiB）
- SHA-256：`dda6d6927a28d33a1b7a011dc065ec4f625ff97badf6103a246a70afe12e7cad`
- 可攜 ZIP SHA-256：`917e53b87774e3dfe6c0e0bc15fb0c67062378775486c4bb579c22c7e52342c2`
- 完整交付資料夾：`dist/release-0.3.17/`，六份檔案包含安裝檔、可攜完整包、獨立壓縮資料庫、manifest、驗證及校驗碼。
- 內附 2026-10-07 20:20（Asia/Taipei）製作的正式資料庫一致快照，種子 `851a6f57130941f6b53629196aabc636`，501,810 筆歷史價格與修訂、708 條資料庫序列、schema 9。只清理發布副本的六項主機／診斷欄位，不附 raw、金鑰或個人設定；正式資料庫未重寫，已有資料庫不被安裝種子覆蓋。
- 獨立資料庫 `MateriaRadar-0.3.17-database.db.xz`：49,614,924 bytes，SHA-256 `bc5bbe98d7b6bb375d6eafb68e2c45d4776b48f20f005f5bac928b776b719bc5`；manifest 的別名一致，封裝後 CLI 隔離匯入並核對六表筆數通過。
- 0.3.16 桌面安裝檔及交付保留；舊安裝檔 SHA-256 仍為 `fc0e4edc758654675ad57238954356aeb924e99b734935d2c2365fb55eee1b65`。

## 已完成驗證

- 760 tests、Ruff、doctor 通過，測試記錄 `build/ui-schedule-20261007/pytest.xml`。
- 695 項實際商品在繁中與英文介面檢查名稱括號、價格日期可見、初始半幅表格及手動欄寬／分隔線保留；名稱重複格式化一致。
- 實際 Tk 時間下拉選單包含 96 個選項，可展開並捲動；支援手動分鐘輸入，五行在畫面內完整顯示。逐行開關、新增／刪除上下限、重複／過近時間保留設定視窗及儲存回呼套用排程通過。系統排程變更及失敗復原以隔離設定與模擬系統呼叫驗證，未改使用者正式排程。
- 封裝後 CLI 完整種子匯入、init、doctor、七本 Excel 加總表、三輪 GUI（en／zh-TW／en）、TkAgg、排程 preview 通過。GUI 驗收包含 `compact-commodity-table`、`resizable-commodity-columns`、`bracketed-name-qualifiers`、`schedule-time-rows`、`schedule-row-switches`、`schedule-row-limits`。
- GUI／CLI 共 18 個內嵌模組與來源碼相同；ZIP 2,166 項 CRC 通過，私密設定檔排除。695 項商品、0 項匯率商品、699 條歷史首尾、週月平均與歷史匯率換算通過；淘汰來源歷史仍保留。
- 七本 Excel 修改前後均完成範圍渲染與視覺核對；價格、公式、樣式與 VBA 比對通過。
- 桌面交付副本與安裝產物 SHA-256 相同，交付資料夾校驗清單已依最終檔案重新產生。

最終證據：`build/delivery-0.3.17-20261007.json`、`build/rebuild-0.3.17-20261007-verification.json`、`build/standalone-database-0.3.17-verification.json`、`build/ui-schedule-20261007/real-data-ui.json`。

本輪只存本機，未推送 GitHub、建立標籤或更新線上 Release。沒有在使用者正式環境執行安裝、修改正式排程或重跑全量來源；Mac 排程契約有離線測試，本輪未建置 Mac 安裝檔。八項既有文件搬移與 output／tmp 等本機內容保留。
