# 0.3.22 四語介面與 Mac 本機製作套件

日期：2026-11-04。本次沿用使用者「先提供本機製作套件，不推 GitHub」的範圍。

## 修改
- 新增日本語（ja）、한국어（ko），保留繁體中文、English。語言選單、系統語系偵測、設定保存及重新啟動選擇支援四語。
- 400 項日韓字串涵蓋五個主頁、設定、日期選擇、價格／來源類型、動態更新進度與錯誤訊息。日期、數字、單位與來源識別資料不改寫。
- 日韓介面使用既有英文商品全名及原始規格；資料庫與 Excel 不翻譯。產品識別碼的說明資料沿用已核對英文。
- 日韓 Tk 字體與圖表指數軸採對應系統字體；保留繁中英文既有字體選擇。
- 專案與 uv.lock 版本皆為 0.3.22。Mac 製作及 mounted-image 驗證腳本增加四語檢查。

## 實際驗證
- Windows Python 3.14.8／uv，隔離測試資料：全套 1,239 項通過，另補 Windows 完整語系名稱偵測測試（日韓語系測試共 8 項通過）；Ruff 通過。
- 繁中／英文／日文／韓文四次 GUI smoke 各 69 項互動檢查通過，皆回報 0.3.22。
- 實際日文白天模式、韓文夜間模式的總覽與設定畫面截圖已檢查；日韓互動過程未發現未翻譯而回退英文的介面配對字串。商品及資料說明保留英文是刻意設計。
- 測試紀錄與截圖：build/localization-0.3.22/。
- ZIP 全檔 SHA-256、CRC、Python／spec 語法、shell 語法、執行權限與八份報表雜湊通過。

## 資料與交付
- 使用先前已清理、核對的 2026-11-02 快照 582065，共 521,907 筆觀測／修訂，seed af2bd4dacf0d42cdbced38f5d98f502e。
- 八份 Excel 檔案逐位元沿用該快照。獨立套件的報表 manifest.version 為 0.3.22，另保留 generated_by_version=0.3.21、原 manifest SHA-256 與重用註記，不冒稱本次抓取新價或重新產生資料。
- 套件：exports/MateriaRadar-0.3.22-macOS-Full-Data-Build-Kit.zip。
- 大小：78,232,603 bytes；167 個 ZIP 項目。
- SHA-256：4a68db200fff4e70961bd6a5a1bd79b56717ec2222034e4a50e0b794daf72903。
- 來源指紋：888f1615a1805ac0ff83fd6eace25811e3ea7685592706397f9869f36f287da8。
- 保留上一版 ZIP；未更新本機已安裝的 Windows 程式，未改寫正式資料庫／報表／排程，未 commit、push、發布。
- 本機無 Mac。此檔是製作套件，**不是原生 DMG**。macOS 15+、相符的原生架構、Python 3.14.8+（3.14.x／Tk）及 uv 需於製作端準備。原生簽章、hdiutil 與實機執行仍須在 Mac 完成；未宣稱 Apple 公證或實體 Mac 驗收通過。

## 同日追加 Windows 安裝檔準備
使用者追加需要 Windows 安裝檔；本機套件與不推 GitHub範圍不變。已完成安裝精靈日文／韓文、安裝語言寫入，以及日後更新保留日韓語言的修改；69項更新／語系相關測試與 Ruff 通過。Mac 套件已同步此程式變更，雜湊以上表為準。使用者已授權本次 Windows 封裝與驗證；build/windows-0.3.22/package.py 已實際執行並完成。

## Windows 0.3.22 實際交付
- 桌面：MateriaRadar-0.3.22-Windows-x64-Full-Data-Setup.exe。
- 大小：117798767 bytes；SHA-256：01a6a2a03d9c85cdbe24c300c251ba72aca050fd19b00dbc8871a9de01251f41。
- 建置 ID：c7e319def48247f481494f07e06e721f。
- 完整種子匯入逐表筆數、doctor、八份報表重建、四語 frozen GUI（各 69 項）、排程 preview、兩個 EXE 的 12 個模組原始碼一致性與 portable ZIP／Excel 雜湊皆已通過。
- Inno Setup 已成功編譯四語安裝精靈；桌面 EXE 與產出檔 SHA-256 相同。Windows 與 Mac 套件同來源指紋、同快照 582065、同八份 Excel。
- 未執行安裝器，未更新本機既有安裝／正式資料／設定／排程，未 commit、push 或發布。驗證：build/windows-0.3.22/verification.json、build.log。
