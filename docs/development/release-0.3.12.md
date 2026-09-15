# 原料海巡雷達 0.3.12，完整正式發行

日期：2026-09-15。本版放大程式內的勾選框，並以清楚的打勾符號取代系統主題可能顯示的叉號。

## 介面調整

- 勾選框本體為 24 × 24 像素；未勾選時顯示白底灰框，勾選後顯示青綠底白色「✓」。
- 提供滑鼠停留及停用狀態，並增加內距與手形游標，讓可點擊範圍更清楚。
- 套用於商品查詢及走勢比較的兩個「顯示收藏」，以及設定中的「背景排程略過剛已成功檢查的來源」。
- 收藏篩選、背景排程設定、鍵盤操作及原有資料處理邏輯不變。

## 成品

授權使用者可從私人 [GitHub Release v0.3.12](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.12)下載下列檔案；使用者必須先登入具 Repo 權限的 GitHub 帳號。

| 檔案 | 大小 | SHA-256 |
|---|---:|---|
| MateriaRadar-0.3.12-windows-x64-setup.exe | 86,381,505 bytes | 409386d8b75427a266a8bc1c91f024281a75bbb4fab91db1c7fec00a87a46a75 |
| MateriaRadar-0.3.12-windows-x64-full-seed.zip | 100,607,210 bytes | 270dff09836eedff8e214609682a93742e3b211b046e0536df2fab1f560dcb4b |
| MateriaRadar-0.3.12-database.db.xz | 42,350,788 bytes | 5788f6493336d2c151b004d9e7b5d19f0315d2afe72d4518f0f7f0327615566c |
| MateriaRadar-0.3.12-database-manifest.json | 977 bytes | e5db6f5d4f682bec10f828a11260012a65b8acefe5737315d625150dab90928f |
| MateriaRadar-0.3.12-windows-x64-full-seed-smoke.json | 7,418 bytes | 8d79ec982e46ae83fb074dbde78933f3e732fd00a1df5751bfe76fc56e89af3c |
| MateriaRadar-0.3.12-SHA256SUMS.txt | 549 bytes | da51048b4330b76db1728693fe2ae5625859ef99cbd852cb0ba0e6895a62b76d |

安裝檔及可攜完整版均內附完整正式資料快照 seed `56e37a900f6e4ffab146c246ed2d7931`。獨立 `.db.xz` 是同一份發行種子，須搭配 manifest 核對後匯入；不是使用者執行中的資料庫。快照包含 490,378 observation、708 series、1,320 series_version、324,330 fetch、63,509 blob、322,096 parse_result，schema v9。發送副本不附 raw、個人設定或金鑰；安裝及升級不覆蓋既有資料庫。

## 驗證

程式 commit `f30e3f96513375022a66a70b6cecf6c0e75989f0`。677 tests 與 Ruff 通過；繁中及英文來源 GUI 均核對勾選框尺寸、灰色未選狀態、青綠色已選狀態、白色「✓」像素及實際切換。

Windows 完整種子建置、種子匯入、doctor、八份 Excel、三輪 frozen GUI、TkAgg、HTTPS dry-run 與排程 preview 通過。三輪 frozen GUI 都包含 `large-tick-checkboxes`；可攜 ZIP 共 2,166 項，CRC 全數通過，未包含 raw、個人設定或來源金鑰。獨立資料庫解壓後通過 SQLite `quick_check`，schema 及六個資料表筆數均與 manifest 相符。安裝檔產品名稱為「原料海巡雷達 / MateriaRadar」，版本 0.3.12。

[GitHub Actions 34961650029](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/34961650029) 的 Windows x64、Mac ARM64 及 Mac x86_64 分支驗證均成功；該次是無資料種子的跨平台驗證建置。正式完整種子成品為本頁列出的 Windows 下載檔，尚未製作 Mac 0.3.12 完整種子安裝檔。

## 授權使用與未來開源

Repo 與本次 Release 目前維持 private，適合透過 GitHub collaborator 權限提供給已授權使用者。Repo 目前未放入開源授權條款，因此尚不是開源專案。未來可在選定程式碼授權後公開程式碼；價格資料庫則須依各資料來源的再散布條件另行審核。若部分來源不能公開再散布，可維持「公開程式碼、私人資料庫 Release」的分離方式。

沒有在使用者正式安裝位置執行安裝／解除安裝，沒有修改正式排程、寫入正式資料庫或覆寫正式活頁簿。原始碼以沒有舊 Git 歷史的單一 0.3.12 快照推送至私人 [MateriaRadar Repo](https://github.com/applehitmyhead-svg/MateriaRadar)，並標記 `v0.3.12`。
