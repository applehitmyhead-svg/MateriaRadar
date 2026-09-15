# Feedstock 0.2.2 正式版

使用者已於 2026-09-08 確認實機驗收完成。本版將桌面程式、七本正式價格表與採價回填修正合併至 main，並以最新正式資料庫的完整發布快照重建 Windows x64、Mac arm64 與 Mac x86_64 安裝檔。

首次使用會匯入完整歷史資料庫，可直接重建七本繁體中文 XLSX。更新價格會採價後重建 Excel；來源未提供的歷史價格仍保留空白。已有資料庫與設定會保留，不會被安裝覆寫。

Windows 請下載 setup.exe；Apple Silicon Mac 請下載 arm64.dmg；Intel Mac 請下載 x86_64.dmg。Mac 需要 macOS 15 或更新版本。Windows 未使用產品程式碼簽章；Mac 為 ad-hoc 簽章，尚未公證。

完整快照保留價格、修訂及來源追溯資料，清理主機／診斷欄位；不包含 raw 原始下載檔與私人憑證。

內含 480,501 筆觀測、685 個序列、1,067 個序列版本與完整來源追溯紀錄。快照於 2026-09-08 由本機正式資料庫製作。

合併記錄：[PR #1](https://github.com/madeofroc-arch/feedstock/pull/1)。建置 commit：`4fd7a900c96c7ed302d82072cde5f4a53bbb645e`；完整資料建置：[34225872994](https://github.com/madeofroc-arch/feedstock/actions/runs/34225872994)。安裝檔可用隨附 `SHA256SUMS.txt` 校驗。

完整建置四項工作全數成功。三平台均通過完整資料庫匯入、doctor、七本 XLSX 匯出、GUI 啟動驗證；Mac 原生排程驗證通過，Windows 完整測試通過。
