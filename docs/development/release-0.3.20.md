# MateriaRadar 0.3.20 交付與 GitHub 發行

**最新交付：2026-10-14 的0.3.20完整版已發布至[公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261014.1)，下載不需帳號或權杖。** 本文件保留先前交付與回復證據，最後一節記錄目前公開成品。

交付日期：2026-10-08，同版覆蓋更新。Windows 封裝程式來源：`afd2433b00e4b32ba913eaa44d8bcbc47d8b8185`。原始碼與完整套件位於私人儲存庫 [applehitmyhead-svg/MateriaRadar](https://github.com/applehitmyhead-svg/MateriaRadar)，下載頁為 [v0.3.20](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.20)。

## 市場總覽與前期報價

市場總覽改成四張等寬表格，兩欄兩列排列：上漲、下跌、持平與右側的前期報價。持平表不再獨佔整列。每張表可捲動，產品清單不設十項上限；前期表列出本期榜單商品的比較基準價格、原始單位與日期，按商品名稱排序。

單擊上漲、下跌或持平榜單的商品，前期報價表同步選取並捲動到同一條報價序列；單擊前期表則反向定位到所屬榜單。以序列識別，不以名稱配對，避免同名而規格、地區或來源不同的報價誤連動。更換商品清除其他表的舊反白；同一商品再次點擊也會重新捲回對應行。雙擊四張表任一商品或按 Enter，維持開啟商品查詢該商品；單擊留在市場總覽。刷新時保留仍存在的選取，切換產業或頻率後不存在的選取清除。

漲跌沿用原幣、相同單位及相同報價口徑，以 `(本期價格 / 前期價格 - 1) × 100%` 計算。日報價與前一個實際報價日比較，假日不補造價格；週、月報價比較相鄰已完成期間的平均價。前期表直接使用同一筆比較基準，缺少前期時顯示破折號，不以更早期間代替。

以 2026-10-08 驗證：週報價本期 2026-09-28～2026-10-02，前期 2026-09-21～2026-09-25；月報價本期 2026-09-01～2026-09-30，前期 2026-08-01～2026-08-31。四張表下方的比較說明及空表敘述全部移除；期間欄位保留橫向捲動，繁中與英文標題、平均價欄名完整顯示。

主程式、設定及背景排程設定視窗開啟時在螢幕中心顯示，先完成位置計算再顯示內容。設定視窗仍依一至五行排程調整高度，不固定其內容尺寸；日期選擇的日曆維持欄位旁開啟。

本次 GitHub 驗證另修正較窄螢幕的商品查詢預設分隔位置，為同列起訖日期及日曆按鈕保留空間；價格表可橫向捲動，寬螢幕仍預設顯示至漲跌百分比。使用者拖曳的分隔位置不因刷新而重設。跨平台排程測試隔離 Windows 編碼 API，macOS 置中驗收核對原生框架／內容座標，容納六像素內的原生邊框取整差異；沒有移除驗收項目。

## 更新前重建與 Excel 占用提示

「立即更新」偵測到所選範圍內的 Excel 待重建時，先執行設定頁同一項重建服務，使用既有資料產出報表，再開始價格更新及最後的報表重建。全套範圍包括七本明細與價格總表；選單本時不因其他產業的待重建狀態而增加工作。整段使用同一任務、百分比、暫停／繼續及取消控制，進度不歸零或重複計數。

桌面作業遇到 Excel 檔案無法替換時，由主介面執行緒彈出「請先關閉 Excel 活頁簿」，顯示完整檔案位置並提示儲存、手動關閉。背景工作保留已驗證的暫存報表，等待使用者按「重試」或「取消」。重試只重新寫入該檔案；仍被占用則再次提示。取消停止後續工作、清理暫存檔，保留舊活頁簿及已完成資料，未完成檔案記錄為待重建。等待期間停止任務計時。

上述提示適用於立即更新、來源檢查及設定頁重建。程式不關閉或終止使用者 Excel；無介面的 CLI／背景排程維持保留原檔、記錄待重建及處理其餘報表的行為，避免無人值守任務等待對話框。

## 完整安裝檔與資料

- 桌面單檔：`C:\Users\user\Desktop\MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe`
- 大小：94,882,783 bytes；SHA-256：`5f410faec5b0c2e93c171622ce739aff26d45b6e9fc2e08aca1bd18919919d99`
- 完整交付：`dist/release-0.3.20/`，六份檔案含安裝檔、可攜完整包、獨立壓縮資料庫、manifest、驗證報告及最終校驗碼。
- 可攜完整包 109,422,593 bytes，SHA-256：`910b4f74b7f1faca7ed078a74accc0be273879cfc462d276554d2bfe9950bfd0`
- 一致快照建立於台灣 2026-10-08 10:56（UTC `2026-10-08T02:56:01.543884+00:00`），種子 `f52f2fabcb8841da982f82238940a98d`，502,214 筆價格歷史與修訂、708 條資料庫序列、schema 9。各商品報價日仍依來源而不同，快照時間不代表每項商品都有當日報價。
- 沿用本版完整資料庫，快照來源提交為 `3aabd9c1a0a66ed3389654e75b6488b0bf47c286`；其後新增桌面占用提示、表格連動、視窗位置及小螢幕日期配置，封裝程式來源為上列 `afd2433`。兩項來源分別保留，不更改資料 manifest 的原始來源紀錄。
- 獨立資料庫 49,764,552 bytes，SHA-256 `49bb0846dd746413ef8ca84ed3c1d8c0c9837013a6db378d5df1afcb90b12f6e`；別名 manifest 指向實際檔案，封裝 CLI 隔離匯入並核對六表筆數通過。
- 不附 raw、API 金鑰或個人設定；既有安裝資料庫不被初始種子覆蓋。覆蓋同名 0.3.20 桌面安裝檔及交付前，本地連動版與驗證記錄保存在 `build/v20-github-20261008/before-ci-fix/`，SHA-256 `22817466349712543b9521d734c5f7400273d788782e8cbbca959c9ae3231e90`；最後驗收修正前的候選包保存在 `before-final-source/`，SHA-256 `9b04cf19f46ceeb8bb2e084d801ac62c5d77823dae05ef18f52db808c2c8f6eb`。更早同版原始交付備份仍在 `build/v20-linked-20261008/before/`。

## 驗證

- 825 tests，零失敗／錯誤／略過；Ruff、doctor 通過。覆蓋更新測試記錄 `build/v20-linked-20261008/pytest.xml`。
- 正式 DB 唯讀核對 325 項日報價、509 項週比較、586 項月比較：百分比、幣別、單位及相鄰期間一致。休市日不補價，缺前期不退回更早期間。
- 實際 Tk 介面以繁中／英文、三種頻率、七大產業驗證 42 組切換，四表寬度差不超過一像素；前期價格與百分比同一基準。截圖與算術證據在 `build/v20-20261008/ui/`，週報價繁中、月報價英文畫面已視覺核對。
- 本次實際資料介面另驗證 42 組切換、240 次雙向單擊及列可見性；單擊留在總覽、同名不同序列不誤配、重複選取重新定位、舊反白清除及雙擊開啟商品均通過。繁中週報價連動及英文設定置中截圖已視覺核對；證據在 `build/v20-linked-20261008/ui/`。
- Windows 原生檔案分享鎖實測「重試」及「取消」：等待期間原檔不變、工作維持忙碌，手動解除鎖後接續成功；取消保留原檔且清理暫存。證據 `build/v20-20261008/excel-lock-verification.json`。主執行緒提示、取消解除等待及預先重建次序另有測試。
- 封裝 CLI 版本、完整種子隔離匯入、init、doctor、八份 Excel、三輪 GUI（en／zh-TW／en）、TkAgg 與排程 preview 通過。GUI 檢查含四表等寬、前期價格、比較期間、手動關閉後重試，以及本次的雙向反白、單／雙擊區分、無表格頁腳與兩處視窗置中。
- GUI／CLI 各 31 個內嵌模組與來源相同；ZIP 2,167 項 CRC、私密檔排除、699 條歷史首尾、週月平均與歷史匯率核對通過。桌面副本與六份交付檔依最終成品核對校驗碼。
- 發行前再次完成 825 tests、Ruff、39 項排程測試、270 項可攜測試集、兩語系四種寬度共 16 組同列日期檢查，以及最終來源的完整封裝／獨立 DB 匯入；記錄在 `build/v20-github-20261008/`。
- GitHub 原生 Windows x64、Mac ARM、Mac Intel 的測試、建置、GUI／CLI 與隔離排程驗證全部通過：[成功執行 37755823483](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/37755823483)，對應程式來源 `afd2433`。自動推送驗證使用無種子測試包，pinned seed job 依條件略過；Windows 完整資料包另經本機隔離匯入與完整報表驗證。

最終證據：`build/delivery-0.3.20-20261008.json`、`build/rebuild-0.3.20-20261008-verification.json`、`build/standalone-database-0.3.20-verification.json`、`build/v20-20261008/ui/overview-verification.json`。

本次 GitHub 發行的建置紀錄、驗證日誌與原交付備份在 `build/v20-github-20261008/`；較早連動版證據保留在 `build/v20-linked-20261008/`。資料快照維持本版原有時間。

使用者本輪授權推送 GitHub，版本維持 0.3.20，發行提供六份 Windows 完整資料交付；儲存庫維持私人，授權協作者可下載。本輪 Mac 通過原生無種子驗證，未提供新版完整資料 DMG。沒有執行正式安裝、改正式排程／資料庫／Excel 或重跑來源；七本原有本機價格改動、八項保護的文件搬移及 output／tmp 保留。


## 2026-10-12 本機同版重新封裝：最新資料庫與八份 Excel

使用者授權本次 Windows Python 3.14／uv 與 Inno Setup 封裝所需操作，版本維持 0.3.20。包含目前工作目錄的最新程式：HS6／台灣 CCC11／CAS／UN 識別碼、價格幣別切換與小視窗可捲動圖表。未提交原始碼或推送 GitHub；本節成品為本機新版，前文的 GitHub 交付雜湊屬 10 月 8 日歷史紀錄。

桌面完整安裝檔為 C:\Users\user\Desktop\MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe，107,276,153 bytes，SHA-256：09ded55c823b8fe4d31114e8bcdc257192f6830584217844056e66dd0711fb6f。六份完整交付同步置於 dist/release-0.3.20/。舊桌面安裝檔、交付與種子保存在 build/repack-0.3.20-20261012/before/native/；舊安裝檔 SHA-256 5f410faec5b0c2e93c171622ce739aff26d45b6e9fc2e08aca1bd18919919d99 已核對。

以正式 %LOCALAPPDATA%\Feedstock\feedstock.db 的 SQLite 唯讀備份建立一致快照，未使用 repo 舊 DB。種子 84c88f9208bf47768952dd2e0eda58f5，建立時間 UTC 2026-10-12 12:55（台灣 20:55），schema 9，504,846 筆價格歷史與修訂、708 條資料庫序列、快照 470788。最近成功取得資料為台灣 2026-10-12 15:36；各產品報價日期仍依來源不同。交付時正式資料庫的快照、歷史筆數及最近成功取得時間與封裝來源相同。

八份 Excel 全部以同一份種子資料庫產出，直接收錄在安裝後程式的 Excel 子資料夾；程式依使用者設定建立或更新的工作報表仍位於其 Excel 輸出資料夾。七本產業明細為無巨集 .xlsx，保留目前 FAMILY／EN_OVERRIDE 與中文商品名稱；價格總表包含「產品識別碼」，695 筆均與現行登錄表一致（HS／CCC 693、CAS 552、UN 249）。報表快照 470788 與內附資料庫相符；安裝複本不覆寫使用者已有工作報表。完整歷史保存在資料庫，Excel 日常分析範圍沿用 400 日。

驗證：853 項來源測試已於封裝前通過，相關來源雜湊保持相同；Ruff、封裝 CLI 版本／init／doctor、八份凍結版 Excel 匯出、三輪 GUI（en／zh-TW／en）、排程 preview 均通過。GUI／CLI 各 93 個內嵌模組與目前原始碼一致，識別碼 JSON 雜湊一致；ZIP CRC、八份 Excel 與資料庫校驗碼、六表匯入筆數、完整性檢查通過。隔離既有資料庫 marker、價格修訂與設定於 init 後保留。沒有執行真正安裝、變更正式排程、寫正式 DB 或重跑價格來源；不包含 raw、API 金鑰或個人設定。沒有重新建置 Mac 安裝檔。

封裝入口新增 --workbooks，可把八份已校驗且與種子相同快照的 .xlsx 收進成品；只接受規定名稱與 manifest，不收錄匯出鎖檔。核對來源時使用 dont_inherit=True，避免驗證腳本的 future flags 干擾原始碼 bytecode 比對；未降低比對範圍。證據：build/repack-0.3.20-20261012/full-verification.json、workbook-verification.json、delivery.json，以及 build/delivery-0.3.20-20261012.json。此次工具例外僅限本次封裝，不是永久授權。


## 2026-10-12 HS CODE 八碼與分行呈現：同版再封裝

本機 0.3.20 已再次覆蓋：桌面 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe，107,281,880 bytes，SHA-256 3ed21d2e3360c95c2426fb0e2bc70b82b88e99ac17fe8db3e6d89f0c0aa9ea9f。原 107,276,153 bytes／09ded55c 版本與六份交付保存在 build/ui-hs8-20261012/before/native/；新交付在 dist/release-0.3.20/。

商品查詢現在依商品、價格、HS CODE、CAS、UN 分行。HS CODE 從完整 CCC 取前八碼，保留點號（例如 2914.12.00）及前導零，相同八碼合併，數值加粗；CCC 在商品查詢和報價與來源的識別區隱藏。沒有 CCC 就保留空缺，不以 HS6 補造末碼。原 HS6／完整 CCC 登錄與 Excel 識別碼資料不改。箭頭與價格單位同在不伸展群組，四像素間距，加入比較位於價格列右端。

完整 856 tests、Ruff、八組繁中／英文實際 Tk、64 價格情境、逐行／粗體／箭頭間距與圖表可見性通過；截圖使用測試資料。兩個封裝程式各 93 個內嵌模組與目前來源相同；凍結匯出八份 Excel、三輪 GUI、完整種子與獨立 DB 匯入、六表筆數／完整性、既有資料及設定保留、ZIP CRC 和交付校驗碼通過。沿用本日完整資料快照 470788（504,846 筆歷史與修訂）及八份 Excel，正式資料未變。

使用者本次已授權原生版面檢查與重新封裝。沒有真正安裝、變更正式資料／排程／Excel、重跑來源或推送 GitHub；Mac 未重新建置。證據位於 build/ui-hs8-20261012/ 與 build/delivery-0.3.20-20261012.json。本節為最新本機成品，GitHub 仍屬前文歷史交付。


## 2026-10-13 圖表幣別同步（程式修改完成，安裝檔待重封裝）

版本仍 0.3.20。商品查詢的原幣／美金切換同步更新走勢資料、Y 軸與滑鼠價格提示；走勢比較在原價走勢右側加入相同上下箭頭，表格欄名改為「單位」，同步切換表格、主圖與新開的放大圖。每筆歷史報價使用當時可取得的歷史匯率，原始觀測與修訂不變；不同數量單位保留起點＝100，缺匯率不補零或套用未來匯率。小視窗高縮放的導覽間距與比較說明換行一併修正。

Windows Python 3.14.2／uv：完整 870 項測試、最終 24 項幣別回歸、Ruff、隔離 doctor、八組雙語視窗／縮放與 120 個切換情境通過。完整種子副本四商品一年共 1,127 筆報價，原幣／USD 首次查詢合計 0.130 秒、暖查詢 0.008 秒。證據在 exports/currency-charts-20261013/verification.json。

本節只記錄本機原始碼成果。桌面及 dist/release-0.3.20 安裝檔尚未重封裝，前節 10 月 12 日 SHA-256／種子交付紀錄保持原意；本次沒有 GitHub 推送或正式資料／Excel／排程寫入。


## 2026-10-13 完整安裝檔：圖表原幣／美金同步已封裝

完成前節待封裝項目。Windows x64 0.3.20 桌面同名完整版已備份後覆蓋，107,590,414 bytes，SHA-256 dc6f11e8f957a8616247a30b59d83225f1a3433af9812a07c6fdc4b084a274ea。含兩頁原幣／USD 圖表同步、單位欄名與高縮放修正，以及 505,164 筆完整觀測／修訂與同快照八份 Excel。種子 ba0dd0c40d2945c1885b952b672178d1，快照 473006，最近成功資料取得台灣 2026-10-13 07:34:47；個別產品報價日期仍依來源。

封裝 CLI／doctor／八份匯出、三輪雙語 GUI、兩個 EXE 各 93 模組 bytecode、識別資料／ZIP CRC、獨立種子匯入／完整性與資料／設定保留通過。全部 observation 欄位與來源快照逐列雜湊相同；封裝內圖表 bytecode 的 30 個雙語幣別情境通過。詳見 build/repack-0.3.20-20261013/full-verification.json 與 delivery.json，六份交付同步於 dist/release-0.3.20/。

本次只交付本機完整版，未推送 GitHub、正式安裝或修改正式資料與排程。舊版保存在 build/repack-0.3.20-20261013/before/native/。前節歷史交付雜湊保留作回復依據。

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


## 2026-10-14：乙烯日價與設定自動儲存完整版已公開發行

版本維持0.3.20，最新[公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261014.1)以v0.3.20-build.20261014.1識別這次封裝；原程式來源 `0fdfbfbdec16032135e3d906a0f1e6d273fe28ad` 已推送 MateriaRadar main。新增乙烯 CFR 東北亞公開日價、472個有效報價日（2024-10-14～2026-10-12，最新1,130 USD/MT），並包含設定關閉自動儲存、確認後重置及簡化排程提示。

桌面 `MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe` 已於台灣2026-10-14 02:51備份後覆蓋，108,218,270 bytes，SHA-256 `cd5e1505ee2975d27362ce42c05a82ab08b934f5552f018d9b4dc987e8c69666`。公開七份資產、桌面與dist/release-0.3.20皆相同；舊桌面安裝檔及資料保留於本次before/native。

正式資料庫唯讀快照476851，完整506,055筆價格歷史與修訂、709條序列；最近成功取得資料為台灣2026-10-14 00:08:49，各商品的報價日依來源保留。內附七本明細及價格總表共八份同快照Excel，識別碼分頁696列。種子983e1407c7cf40b9af0ccede47ffb585，建置ID b469317fa0b64c68b1b6016242472f69。既有安裝升級保留使用者DB、設定與Excel，不以種子覆蓋。

1,078項來源測試及Ruff、GUI/CLI各98個實際內嵌模組比對、完整種子獨立匯入、全部價格／修訂欄位雜湊、ZIP CRC、八份報表與既有資料保留通過。封裝內程式碼三組中英／日夜／96與144 DPI設定版面、43項乙烯與設定功能測試、兩語240點一年乙烯圖表通過；故意加入舊0.3.13 metadata後，真正GUI及CLI仍顯示0.3.20。原生[GitHub檢查](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38448683730)的Windows、Mac ARM、Mac Intel全數成功，本次正式安裝檔只發布Windows x64。

上線後用實際更新器匿名驗證，舊0.3.13辨識為新版本、上一0.3.20辨識為同版新封裝、本次封裝為已是最新版本；完整匿名下載108,218,270 bytes並核對SHA-256與桌面相同，無Authorization或GitHub API，也無殘留partial。未執行真正安裝或改動正式資料庫、使用者設定及排程。

本機證據與備份：build/repack-0.3.20-ethylene-settings-20261014/，包含snapshot、workbook-verification、full-verification、compiled-ui-summary、frozen-overlay-verification、delivery、publication、anonymous-verification與github-ci。原八項保護文件搬移保留。


## 2026-10-14：產業報表與隱藏追溯欄位完整版發布完成

本節取代前述「待封裝／待寫回」及先前最新交付狀態。版本維持 0.3.20，公開最新建置為 [v0.3.20-build.20261014.2](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.20-build.20261014.2)，程式來源 ea051016aadcd175156b7ac11a692c03ed212a96 已推送 MateriaRadar main。「Excel 報表」改名為「產業報表」，英文 Industry reports；七本明細與價格總表隱藏原始序列、換算依據、來源連結，保留資料與日後取消隱藏能力。

桌面 MateriaRadar-0.3.20-Windows-x64-Full-Data-Setup.exe 已於台灣 12:38 備份後覆蓋，108404657 bytes，SHA-256 f6f65c2797e3da09562b0277b8505fb4a04cc30b6964ee0676c31907288833cc。建置 ID ed4806b0cf9f46d2ac302a02107962dd，種子 7078d2fa158d40a0a46ca256e6886027；同快照 480771 含 506461 筆完整價格歷史／修訂、709 條 DB 序列及八份 Excel，最後成功取得台灣 2026-10-14 11:55:06，各商品報價日期依來源保留。正式 DB 未寫入，交付時再次核對仍為同快照。

1078 項來源測試、Ruff、GUI／CLI 各 98 模組內嵌程式碼比對、種子獨立匯入、所有 observation 欄位完整雜湊、六表筆數、資料庫完整性、ZIP CRC、八份報表的 36 個隱藏欄位與同快照雜湊通過。三組中英／日夜／96與144 DPI 設定介面、43項封裝功能測試、兩語實際導航「產業報表／Industry reports」與價格圖表通過；舊 0.3.13 metadata 存在時真正 GUI／CLI 仍顯示 0.3.20。隔離測試確認既有資料與設定保留。

[GitHub 38511567097](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38511567097) Windows x64、Mac ARM 與 Mac Intel 全數成功；本次正式成品僅 Windows x64。公開七份資產逐檔大小與 SHA-256 核對相同，匿名完整下載 108404657 bytes 通過；0.3.13 辨識為新版本、前一 0.3.20 為同版新建置、本次封裝為已是最新版本，無 Authorization 或 GitHub API。使用者可從設定「檢查最新版本」取得；既有 Excel 如需套用欄位隱藏可執行設定中的重建 Excel。

備份、成品及驗證紀錄在 build/repack-0.3.20-industry-reports-20261014/；dist/release-0.3.20 與桌面已同步。此次未執行真正安裝，也未改動使用者設定與排程；八項保護搬移維持。
