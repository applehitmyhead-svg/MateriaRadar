# 原料海巡雷達 0.3.13，完整正式發行

首次發布：2026-09-16；Windows 安裝檔重建：2026-09-30。重建版包含市場總覽的日／週／月選項、日榜三天及月榜一個月限制。本版依 [PlayStation Design.md](https://getdesign.md/playstation/design-md) 的表面層次、強調色與互動狀態重新整理桌面介面，保留原料海巡雷達的深藍、藍色與青綠品牌配色。

## 介面調整

- 走勢比較的「↗ 放大圖表」移到價格走勢卡片右上角，只有圖表可用時才啟用。
- 一般按鍵、主要操作、產業／頻率選項、下拉選單及頁籤改為有底色的清楚狀態；滑鼠停留、按下及停用狀態各自可辨識。
- 左側導覽使用深色表面、藍色選取狀態與滑鼠停留回饋；內容區使用冷灰背景、白色資料卡片及淡藍控制區。
- 走勢比較的期間、日期、顯示模式與儲存組合集中在同一控制區；圖表標題與操作按鍵形成獨立層次。
- 移除按鍵改用淡紅底，不再使用白底；未選取的勾選框改用淡藍底。繁中與英文介面使用相同視覺規則。
- 市場總覽只提供「日報價、週報價、月報價」；移除旬／季與其他頻率選單。
- 日報價漲跌榜只列當天往前 3 個日曆日內的實際報價，含起始日；月報價漲跌榜只列近一個日曆月，含起始日。

## 成品

授權使用者可從私人 [GitHub Release v0.3.13](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.13)下載；相同的本機成品位於 `dist/release-0.3.13/`。

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaRadar-0.3.13-windows-x64-setup.exe | 86,394,613 bytes | `53b9f1b13bb6d17c0b8d5db35c13308a19cdff61b4b70c7c36ac6bcad6e6e97c` |
| MateriaRadar-0.3.13-windows-x64-full-seed.zip | 100,614,628 bytes | `3e44cc533dd09bc27345c68258749fb8483cc7d8d603b1484a2f570724fe5a11` |
| MateriaRadar-0.3.13-database.db.xz | 42,350,788 bytes | `5788f6493336d2c151b004d9e7b5d19f0315d2afe72d4518f0f7f0327615566c` |
| MateriaRadar-0.3.13-database-manifest.json | 977 bytes | `e5db6f5d4f682bec10f828a11260012a65b8acefe5737315d625150dab90928f` |
| MateriaRadar-0.3.13-windows-x64-full-seed-smoke.json | 8,289 bytes | `00151331c85c0423a93517064d8efc6f9f7603d60cac70fe03fb4a72d3567aac` |
| MateriaRadar-0.3.13-SHA256SUMS.txt | 549 bytes | `a251ba37a79cb8a31d1c4a297e1cab176a64b23cea40abafa7fc67d96f516646` |

安裝檔及可攜完整版沿用 0.3.12 已驗證的完整正式資料快照 seed `56e37a900f6e4ffab146c246ed2d7931`，包含 490,378 筆 observation。安裝及升級不覆蓋既有資料庫、收藏、比較組合、來源金鑰或 Excel 輸出設定。

桌面另存同一份單檔完整安裝器 `MateriaRadar-0.3.13-Windows-x64-Full-Data-Setup.exe`，可直接上傳 Google Drive。新電腦首次啟動會自動匯入內附資料；完整資料快照建立於 2026-09-15，後續報價由程式更新。

## 驗證

本次重建程式來源：[commit 46caee5](https://github.com/applehitmyhead-svg/MateriaRadar/commit/46caee583d8347630f38c12ee3f39cb626b6a451)。重建前的 678 tests、Ruff、doctor 及雙語來源 GUI 均通過；程式版本維持 0.3.13。

完整資料版重建通過種子匯入、schema／資料筆數、八份 Excel、三輪 frozen GUI、TkAgg、雙語介面及排程 preview。三輪 GUI 均實際核對日／週／月按鈕、日榜三天與月榜一個月限制，以及 `chart-corner-expand` 與 `high-contrast-buttons`。GUI 與 CLI 內嵌的市場查詢、總覽視圖與儀表板模組逐一和重建來源核對相同。可攜 ZIP 共 2,166 項，CRC 全數通過，未包含 raw、個人設定、來源金鑰或執行中的資料庫；六份交付檔案與桌面副本的 SHA-256 已核對。

本輪沒有執行正式安裝／解除安裝，沒有修改正式排程、正式資料庫或正式 Excel，也沒有建置新版 Mac 安裝檔。原始碼與交付檔發布至私人 `applehitmyhead-svg/MateriaRadar`，供已授權的 GitHub 協作者使用。
