# 原料羅盤 0.3.5，本機交付

日期：2026-09-14。使用者核定 N3／P3／D3：程式名稱「原料羅盤」、英文名稱 MateriaCompass，程式縮圖與桌面捷徑使用中央 π 的藍金羅盤。中央六角形與 π 已放大；介面副標保留「原物料價格資訊站」。本輪只存本機，沒有推送或發布 GitHub。

## 安裝檔與使用

主專案的 dist/release-0.3.5/ 包含：

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaCompass-0.3.5-windows-x64-setup.exe | 86,049,048 bytes | 0559815099599011036f7c796411b370154d56e3d1d3de0ef995e507f65598b5 |
| MateriaCompass-0.3.5-windows-x64-full-seed.zip | 100,272,858 bytes | db956a54dadd8dabf2c09b09a4c39a95bec9199a3549e27ae4eb8475bcc904c7 |

安裝程式提供繁中／英文；介面、開始功能表與桌面捷徑依所選語言顯示「原料羅盤」或 MateriaCompass。可勾選建立桌面捷徑。既有指向同一安裝位置的舊捷徑會改名，並套用新圖示；舊捷徑若指向其他程式則保留。

Windows AppId、安裝位置、Feedstock.exe、CLI、資料庫與排程識別沿用既有值，支援直接升級。安裝程式不接管排程；既有資料庫、設定、收藏、金鑰及 Excel 保留。此開發機目前沒有正式安裝的應用程式或既有品牌桌面捷徑，本輪沒有執行正式安裝；新版安裝程式已完成隔離安裝驗證。

## 完整價格快照

seed 635dbe8aa3fa4a01a3f9dc8c4f1b20ba 來自正式資料庫的一致唯讀快照，建立於 2026-09-14 16:13 台灣時間。包含 489,781 observation、708 series、1,320 series_version、319,852 fetch、62,730 blob、317,622 parse_result，schema v9。保留所有價格、修訂與來源追溯；只清理發送副本的六項主機／診斷欄位，不附 raw、個人設定或金鑰。已有資料庫不被快照覆蓋。

manifest SHA-256：a68fa5841d840d65188532e43802271315a15aba1b3b160ae7a5a1fcecedbf1f。GUI 原始碼建置 commit：44c88c820a47f4b54e8e063ea1397fb1312b4559。安裝程式另補齊 Windows 檔案屬性的品牌名稱。

## 圖示與驗證

[核定圖稿](../../src/feedstock/assets/branding/materia-compass.png)、[製作提示詞](../../src/feedstock/assets/branding/generation.json)與[圖示說明](../../src/feedstock/assets/branding/README.md)均保留在專案。圖稿使用內建 imagegen 製作；PNG 各尺寸、ICO 與 ICNS 使用標準格式轉換，供介面、標題列、工作列、安裝程式、捷徑與 Mac 新建置使用。

- 665 tests（40.28 秒）、Ruff、隔離 init／doctor 通過。核心 headless 匯入不載入 Tk／Matplotlib。
- 繁中／英文 Tk 與 frozen GUI 通過，名稱、設定與排程對話框、六種視窗圖示尺寸正確。
- Windows 完整種子建置的 14 項檢查通過，涵蓋完整歷史匯入、八份 Excel、四商品圖表、背景排程 preview 與 HTTPS dry-run。
- PE 內嵌七種圖示尺寸；GUI 與安裝程式的 Windows 檔案屬性顯示新品牌。ICO／ICNS 成功解析。
- ZIP 2,166 檔 CRC 通過，沒有 secrets.toml、settings.json、正式 feedstock.db 或本機 direct_url.json。複製到主專案後逐檔 SHA-256 相同。
- 隔離安裝使用獨立 AppId，所有捷徑位置轉到測試資料夾。繁中安裝、舊 Feedstock 捷徑改名、未勾桌面選項時保留既有捷徑、轉英文升級、其他程式的舊同名捷徑保留均通過。三次安裝及解除安裝前後，完整測試資料庫與設定 SHA-256 不變；解除安裝移除仍指向本程式的品牌捷徑。

驗證記錄在 dist/release-0.3.5/ 的 smoke JSON、installer-verification.json 與 SHA256SUMS.txt；詳細本機日誌在 Feedstock-materia-compass/build/brand-acceptance/。Mac 打包設定與 ICNS 已更新，本輪未在 Mac 建置或宣稱完成 Mac 實機驗收。

七本正式 XLSM 的既有更新、八個文件的搬移狀態與其他 output／tmp 內容保留，不納入品牌修改。
