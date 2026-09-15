# 原料海巡雷達 0.3.11，本機交付

日期：2026-09-15。本版放大走勢比較頁面的單項移除控制，讓選取清單更容易操作。

## 介面調整

- 「移除」欄改為獨立可點擊按鈕，使用 16 點粗體「×」，不再只是表格中的小字元。
- 按鈕採深紅色，游標停留時顯示淡紅底色；整個移除儲存格都是可點擊範圍。
- 視窗寬度改變或切換頁面時，按鈕會跟隨表格欄位重新定位。
- 點擊只移除所在列的商品；既有 Delete 鍵、清空選取及左側商品切換功能保留。

## 成品

主專案 `dist/release-0.3.11/`：

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaRadar-0.3.11-windows-x64-setup.exe | 86,379,044 bytes | 4e6458c91404fb0289c50561d26d21a868c6742e517ae5c95b3c1917911e33be |
| MateriaRadar-0.3.11-windows-x64-full-seed.zip | 100,598,836 bytes | 066b438c228dd5da42a43b6c1d68e20913ebabc81f274223ad2a511b731b1655 |

沿用完整正式資料快照 seed `56e37a900f6e4ffab146c246ed2d7931`，包含 490,378 observation、708 series、1,320 series_version、324,330 fetch、63,509 blob、322,096 parse_result，schema v9。發送副本不附 raw、個人設定或金鑰；已有資料庫不覆蓋。

## 驗證

程式 commit `9fc5a2255c7ad3167d6ed69c4d175ef8f30a88d0`。677 tests 與 Ruff 通過；繁中及英文來源 GUI 實際檢查按鈕可見、16 點粗體、所在列移除成功。

Windows 完整種子建置、種子匯入、doctor、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run 與排程 preview 通過。可攜 ZIP 共 2,166 項，CRC 全數通過，未包含 raw、個人設定或來源金鑰。

沒有在使用者正式安裝位置執行安裝／解除安裝，沒有修改正式排程、寫入正式資料庫或覆寫正式活頁簿。只存本機，沒有 GitHub 推送／發布，沒有製作 Mac 0.3.11。
