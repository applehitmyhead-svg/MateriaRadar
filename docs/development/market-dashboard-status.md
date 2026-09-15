# 跨市場比較版 0.3.0 交付紀錄

使用者於 2026-09-12 核定 B 版完整目標。本輪包含雙語查價儀表板、最多四序列比較、國際官方來源及七本明細加跨產業總表；RAG、C 版提醒另行規劃。Census 使用者尚無金鑰，已確認先建置來源設定。

開發分支：`codex/market-dashboard`；獨立工作目錄避免正式排程載入未驗證程式。使用方式見[跨市場比較版指南](market-dashboard-guide.md)。

## 已驗證

- 共用查價服務保留原幣、原單位、原始觀測、報價日期、修訂及取得時間；圖表不插值、不製造每日報價。
- 使用既有 FAMILY／EN_OVERRIDE 與已核定 HISTORY_FILL。不同規格及口徑不自動合併；單位或版本變動時不算不可靠的漲跌與價差。
- 原油／加侖／噸、as-of 匯率、月／季有效期、假日缺價、中油不調價確認、比較共同起點、隱藏資料頁圖表及公式注入防護均有測試。
- 英文桌面實際操作確認搜尋 Methanol、單品走勢、已儲存原油比較與來源金鑰狀態。繁中／英文 smoke 實際繪製四條 TkAgg 曲線並檢查對話框翻譯。
- 七本及總表同一快照匯出成功；總表最近 400 日分析明細約 11 萬列。Excel 比較圖已核對日期橫軸與可讀取隱藏資料頁，來源與價格單位分欄已渲染檢查。
- 驗證資料庫暖讀取約 0.193 秒、篩選約 0.0014 秒、四商品一年 992 點資料約 0.010 秒，符合 1／2 秒目標。數據為此電腦測量，不保證所有硬體相同。
- 最終完整測試 597 項通過，包含調價事件排除與 USD 幣別下美分報價的正確換算；Ruff、doctor 通過。

## 國際來源與正式資料

正式寫入前建立一致 SQLite 備份。正式路徑為 `%LOCALAPPDATA%/Feedstock/feedstock.db`，不使用 repo 根舊 DB。

2026-09-12 正式 run 1139：23 個新增序列全部成功，觀測從 482,868 增為 488,939，新增 6,071 筆（5,961 筆有效報價、110 筆來源明示無報價的紀錄），既有觀測修訂 0。包含 6 條 EIA/FRED、4 條 Methanex、10 條 Eurostat、2 條 MPOB 與 EUR/USD。新增來源保留各自市場與條件，未當作既有現貨歷史的替代品。

- EIA/FRED 保留 USD/bbl、USD/gal、USD/MMBtu。Brent 官方 ID 是 `DCOILBRENTEU`；錯誤來源 404 現會回報抓取失敗，而非休市。
- Methanex 亞洲／中國／北美按月，歐洲按季；北美採原始 USD/gal。歐洲只接入驗證後的 2016 年起季度資料。
- Eurostat 五個 HS6 商品分別進口與出口，使用 EUR 金額與淨重 100 kg，精甘油為 290545。無有效數量不計價。
- MPOB 精煉棕櫚油本地交貨 MYR/MT、出口 FOB USD/MT 獨立保存。
- Census 十條月度來源設定及純解析測試完成；沒有金鑰，尚未聲稱線上取價成功。進口使用 CIF、出口為 FAS，僅以明確 KG 商品數量計算。

正式 raw、完整 DB、金鑰與備份留在本機。安裝種子只含清理診斷 metadata 後的完整價格資料庫，不含 raw、source-keys.json、個人收藏或比較組合。

## 正式 Excel 寫回與資料保留

八份報表已由快照 `303776` 寫回正式 `docs/`，沒有待重建檔案。七本總覽共 592 列、總表 703 列最新狀態及 110,741 筆分析明細逐列核對通過；明細的原始序列、日期、價格、單位、頻率、修訂、取得時間、來源、定位及雜湊均可對回 SQLite。

七本原 VBA 位元組及原分類分頁保留。217,537 個原分類儲存格中，兩格原油補上本輪開始前已在正式 DB 的 2026-09-11 報價（Brent 104.61、WTI 100.05）；其他值不變。正式 DB 原有 482,868 筆觀測逐筆雜湊前後完全相同，沒有改寫舊觀測。

本機證據保存在開發工作目錄的 `build/release-0.3.0/`：`before-international.db`、`workbook-backup/manifest.json`、`formal-ingest.json`、`retained-history-audit.json`、`formal-workbook-audit.json`、`summary-lineage-audit.json`。生成的完整 DB、備份及本機報告不加入 Git。

既有正式排程繼續使用主專案的 `pythonw.exe` 無視窗入口與 07:00／11:00／15:00 時間；主專案程式與桌面相依環境已升至 0.3.0。新版全套刷新會產生七本 XLSM 與總表。沒有安裝或解除安裝使用者電腦上的正式應用程式。

## 發行

原始碼 `beb9249d64fa8c7710936fa65f69f0cf52414624` 已合併並推至 `main`。完整種子建置 [34693200189](https://github.com/madeofroc-arch/feedstock/actions/runs/34693200189) 四項全部成功；同一原始碼的 [main 分支驗證 34693510317](https://github.com/madeofroc-arch/feedstock/actions/runs/34693510317) 三平台成功，種子工作按無種子分支驗證設定略過。上一輪 [34692273571](https://github.com/madeofroc-arch/feedstock/actions/runs/34692273571) 四項已通過；中途的 `34692866121` 因美分換算修正主動取消，不作為發行包。

種子 `1d26358b24884734ab3e4aa6eb8a005a`，私有草稿 `seed-2026-09-12-1d26358b`、Release ID `387555794`；manifest SHA-256 為 `dad0bad2002a5ba818c0cb74887db121a1e1d25894d536274351606ce123aee5`。內容為 488,939 observation、708 series、1,320 series_version、303,776 fetch、60,406 blob、301,578 parse_result。只清理發布副本的六項診斷欄位，不附 raw 或金鑰。

本機與 CI 自動驗證不等於同事實機驗收；此版沒有沿用舊版的人工作業宣稱。

三平台下載成品的 SHA-256、ZIP 完整性、內附設定、種子雜湊及觀測數已核對。各平台 frozen 程式均驗證八份無巨集 Excel、搜尋／排序／詳情／四條曲線及繁中／英文介面。Windows 在隔離 CI runner 實際英／中文安裝均正確使用對應語言；Mac 以無採價的測試工作驗證排程註冊、啟動、退出與移除，未宣稱 Mac 排程已抓完全部來源。

另以下載的 Windows frozen 程式及本輪開始前的 DB 副本驗證升級：種子拒絕覆蓋既有 DB，初始化與 GUI 啟動成功，482,868 筆原有觀測完全相同，測試設定、收藏與金鑰檔雜湊均不變。證據在主專案 `build/upgrade-0.3.0/verification.json`；正式安裝與使用者資料不受此隔離測試影響。

成品在主專案 `dist/ci/34693200189/`，核對摘要為 `verified-installers.json`。發行檔在 `dist/release-0.3.0/`；[0.3.0 下載頁](https://github.com/madeofroc-arch/feedstock/releases/tag/v0.3.0)另附當次跨產業總表與 `SHA256SUMS.txt`，完整說明見 [release-0.3.0.md](release-0.3.0.md)。

| 安裝檔 | SHA-256 |
|---|---|
| Windows x64 | `0877b6c9877c5ca08536233cdc7d86fa59c2a589cdd229e14e45bace7fe10e6a` |
| Mac ARM | `7c4bb0d17d7b8d9e40a90fdbbd5eca6c0724fa459bc0c5fc3eee50fac5486e24` |
| Mac Intel | `eff3f0eff20b9b157c100e45a346877b88aa52a1f568fc73b7005aafc76e87ab` |

## 0.3.1 接續操作優化（2026-09-13）

市場總覽已改成各產業上漲／下跌前十，查詢順序與品項欄名、單擊大星星收藏、移除來源按鈕均完成；比較改成直接選品、逐項移除、個別首筆起點及可存含圖例圖片的大視窗。真實規格／單位變動仍驗證，純設定版本及發布頻率變動不再阻擋同口徑走勢；本段更新前文 0.3.0 的保守版本／共同起點行為。

使用者最新要求只存本機。最終程式、Windows 完整安裝包與八份報表在主專案 `dist/release-0.3.1/`，沒有發布此版 GitHub Release 或 Mac DMG。601 tests、雙語 frozen GUI、687 項有一年資料商品、703 項總表最新報價、舊資料副本保留均核對通過。詳細狀態與人工畫面驗收限制見[0.3.1 交付紀錄](dashboard-usability-status.md)。
