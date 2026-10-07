# 原料海巡雷達 0.3.14，本機完整交付

2026-10-07。程式來源提交 `ab0e94d2c280b3b68625508ae75315362b28abf3`；本次為 Windows x64 完整資料版，**未推送 GitHub、未建立標籤或更新線上 Release**。Mac 安裝檔未建置。

## 交付與安裝

桌面單檔：`C:\Users\user\Desktop\MateriaRadar-0.3.14-Windows-x64-Full-Data-Setup.exe`，93,561,428 bytes（89.23 MiB）。直接執行即可安裝，無須另外下載資料庫、Python 或 Excel。

完整交付檔位於 `dist/release-0.3.14/`。全新使用者首次開啟時匯入內附快照；既有使用者升級沿用本機資料與設定，不覆蓋其歷史。0.3.13 桌面安裝檔與交付資料夾保留。舊建置種子備份於 `build/seed-backup-20261007-before-0.3.14/`。

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaRadar-0.3.14-windows-x64-setup.exe | 93,561,428 bytes | `4d953d1abf972367dc6eb6560cfcf4ee9cbbbef7957e8b369ab53bc027b9813a` |
| MateriaRadar-0.3.14-windows-x64-full-seed.zip | 107,784,103 bytes | `b904dcd96d61e12d50af46727602af140f47813027ced4e68a422a2964e94068` |
| MateriaRadar-0.3.14-database.db.xz | 49,483,584 bytes | `89c558d4029551ae672c6ece4cf21920904a4d0029353a61f18246805b19edd2` |
| MateriaRadar-0.3.14-database-manifest.json | 964 bytes | `681a79dd32db940b591af0d37cf545fb23f27147416160ab94248aa484c36481` |
| MateriaRadar-0.3.14-windows-x64-full-seed-smoke.json | 11,597 bytes | `c5b9185d75a478133c90ed88b25103e4950cad2404c8957b9dfd0c0922551aba` |
| MateriaRadar-0.3.14-SHA256SUMS.txt | 554 bytes | `ad478eb58b7ccff934f329433c563dd17ff259f90df2174bdde1c47c90b7bd17` |

桌面單檔與上表安裝檔內容相同。所有校驗碼均於最後交付檔生成後重算。

## 本版行為

- 七產業的上漲、下跌清單取消十筆上限，新增持平清單，保留日報價近三天／月報價近一個日曆月條件。所有符合條件的產品可捲動查看，不把持平價格當成漲跌。
- 商品詳情的「價格走勢」「報價與來源」切換按鈕保持固定大小。
- 商品走勢及最多四商品比較的起訖日期都有年月日日曆；上下限由真正歷史報價決定，包含核定回填，不含撤回、舊修訂與未來日期。手動輸入也需符合範圍；無歷史資料時停用控制。多商品採資料範圍聯集，自訂日期在增減商品時保留於新範圍內。
- 審核來源後，五個早已移除設定的舊項目退出商品目錄；2017 年截止的航空煤油歷史源與不可靠乙烯彙整源停止日常輪詢。日常商品由 702 項整理為 695 項。正常發布間隔、休市與 Census 待設定金鑰不列為永久停更。詳見[來源審核](source-audit-2026-10-07.md)。

## 最新完整快照

此次以正式庫唯讀一致快照重新製作發行種子 `0bfe736c292a4237a9ef861bce47b523`，建立於 `2026-10-07T07:45:18.306739+00:00`，schema v9。

| 資料表 | 筆數 |
|---|---:|
| observation | 501,803 |
| series | 708 |
| series_version | 1,320 |
| fetch | 438,840 |
| blob | 85,134 |
| parse_result | 435,926 |

保留全部歷史及修訂鏈，包括退出日常清單的系列與六條匯率。種子副本經完整性檢查與診斷資料清理；不含來源金鑰、使用者收藏／設定或舊 raw 正文。原始資料庫及正式 Excel 沒有寫入。

獨立資料庫 manifest 的 filename 指向同資料夾的 `MateriaRadar-0.3.14-database.db.xz`，已以封裝後 CLI 在隔離資料夾實際匯入，六表筆數全部一致；內嵌種子 manifest 維持其獨立的原始檔名。

## 驗證

691 tests、Ruff 與 doctor 通過。繁中／英文實際資料介面核對七產業榜單及四條真正歷史走勢。封裝驗證包括首次種子匯入、六表筆數、八份 Excel、三輪 GUI（en／zh-TW／en）、TkAgg、日曆限制、固定頁籤尺寸、無上限與持平榜、歷史匯率換算及排程 preview。

GUI／CLI 內嵌的 market、market_views、dashboard、date_picker、window 五個模組與來源相同。兩個內嵌查價模組的隔離資料核對均為 695 個日常商品、七項退出清單、零匯率商品、六條匯率歷史保留；699 條歷史上下限均對照首尾真正觀測。ZIP 2,166 項 CRC 與私密檔案排除通過。

本機證據：`build/rebuild-0.3.14-20261007.log`、`build/rebuild-0.3.14-20261007-verification.json`、`build/standalone-database-0.3.14-verification.json`、`build/delivery-0.3.14-20261007.json`。沒有執行使用者正式安裝或改動排程。
