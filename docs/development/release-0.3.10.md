# 原料海巡雷達 0.3.10，本機交付

日期：2026-09-15。本版依使用者指定，將繁中品牌由「原料海巡引擎」改為「原料海巡雷達」，英文品牌由 MateriaCompass（含使用者訊息中的 MateriaCampass 拼法）改為 MateriaRadar。市場價格資訊中心副標與核定的中央 π 藍金羅盤圖示維持不變。

## 更名範圍

- 主視窗、設定頁、頁尾、執行中提示及錯誤對話框均顯示「原料海巡雷達」；英文介面顯示 MateriaRadar。
- Windows 安裝精靈、程式檔案屬性、開始功能表、桌面捷徑與安裝檔名稱同步更名。
- 既有 Feedstock、原料羅盤、原料海巡引擎、MateriaCompass 及 MateriaCampass 捷徑若仍指向本程式，升級時會改成安裝語言對應的新名稱；同名但指向其他程式的捷徑不會更動。
- Mac 封裝設定已改為 `MateriaRadar.app` 與 `MateriaRadar-<版本>-macos-<架構>.dmg`；本輪未在 Mac 建置或驗收。
- Windows AppId、安裝位置、`Feedstock.exe`、CLI、資料位置及排程識別維持相容，升級不另建資料庫，也不覆蓋既有資料。

## 成品

主專案 `dist/release-0.3.10/`：

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaRadar-0.3.10-windows-x64-setup.exe | 86,374,749 bytes | 45f45fbb8fdd628effe1e6c42fd7717d98206011852f9f99af5695a132a4dbba |
| MateriaRadar-0.3.10-windows-x64-full-seed.zip | 100,598,265 bytes | 1e0017e5bf09884c72808c9a7ce6bb6a7ec0b98e1c2c3d3538b1862a9fce10dd |

沿用 0.3.9 的完整正式資料快照 seed `56e37a900f6e4ffab146c246ed2d7931`，包含 490,378 observation、708 series、1,320 series_version、324,330 fetch、63,509 blob、322,096 parse_result，schema v9。發送副本不附 raw、個人設定或金鑰；已有資料庫不覆蓋。

## 驗證

程式 commit `b4e15938d242bd3304cb5d5803b819f75ae2acd1`。677 tests 與 Ruff 通過；繁中及英文來源 GUI 分別核對新品牌、完整視窗標題、設定與排程對話框。

Windows 完整種子建置、種子匯入、doctor、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run 與排程 preview 通過。安裝檔產品名稱為「原料海巡雷達 / MateriaRadar」，產品版本為 0.3.10。可攜 ZIP 共 2,166 項，CRC 全數通過，未包含 raw、個人設定或來源金鑰。

沒有在使用者正式安裝位置執行安裝／解除安裝，沒有修改正式排程、寫入正式資料庫或覆寫正式活頁簿。只存本機，沒有 GitHub 推送／發布，沒有製作 Mac 0.3.10。
