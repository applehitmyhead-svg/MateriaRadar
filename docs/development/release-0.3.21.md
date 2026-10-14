# MateriaRadar 0.3.21

已發布至 GitHub 與公開更新通道；完整下載及免權杖更新驗證通過。

- 移除美國 Census 爬蟲及十條進出口月價序列；來源管理不再提供 Census 或申請金鑰入口。
- 舊來源偏好不能重新啟用 Census；舊資料庫若曾包含相關報價，保留原始歷史但不再加入查詢與總表。
- 甲醇、純苯、甲苯、乙二醇、精製甘油的其他市場來源維持。
- 七本 Excel 模板移除 Census 更新說明，保留巨集及既有格式。八份安裝報表由最新一致快照重建。

本次資料快照 482450，506667 筆價格與修訂，709 條資料庫序列；最近成功取得 UTC 2026-10-14T07:44:55.195Z（台灣 15:44:55）。日期是成功取得時間，不代表每個商品均為當日報價。

封裝及驗證紀錄位於 build/repack-0.3.21-remove-census-20261014/。完成結果另附。


## 2026-10-14：0.3.21 移除美國 Census（本機完成）

依使用者要求移除 Census adapter、registry 與十條美國進出口月度序列，並阻止舊來源偏好重新啟用；舊 DB 若有相關資料則保留歷史、從 MarketData 展示排除。本機正式 DB 未有 Census 序列，未刪除任何歷史觀測。甲醇、純苯、甲苯、乙二醇與精製甘油其餘管道保留。

主程式／uv 鎖定版本 0.3.21。七本 xlsm 模板移除 Census 說明，其他 ZIP 內容及巨集逐項一致。docs 價格總表、Documents/原物料價格 八份正式 Excel 已完成更新，pending=[]；八本同快照482450，產品識別碼686列。原始序列、換算依據、來源連結仍隱藏（36欄）。

完整版已存桌面 `C:\Users\user\Desktop\MateriaRadar-0.3.21-Windows-x64-Full-Data-Setup.exe`，108559110 bytes，SHA-256 `9f806d27a1638b882814e99a2d0fb9d84c5e9a18f9d81bc2fb988f96f6a9efbc`；六份本機發行成品位於 dist/release-0.3.21。種子 e454a9ab9ce048f686e7987df7539568，506667筆完整觀測／修訂、709條DB序列；最新成功取得台灣2026-10-14 15:44:55。

1076 pytest、Ruff、GUI/CLI各97模組與來源bytecode、種子獨立匯入／完整性／全觀測欄位雜湊、既有資料及設定保留、八份Excel、36隱藏欄、無Census內容、中英文編譯UI及Excel原生預覽通過。舊0.3.13 metadata模擬下實際GUI/CLI顯示0.3.21。

此次已授權本機Windows同步正式Excel與完整封裝，未推送GitHub、未發布公開更新通道、未實際安裝。原0.3.20桌面安裝檔保留。完整證據／備份位於 build/repack-0.3.21-remove-census-20261014/。原八項保護搬移保留，未提交其他本機修改。

## 2026-10-14：0.3.21 正式發布完成

程式提交 `cd4c7f19ab5917dc3d6d0f9a47c8159e475b1484` 已推送 MateriaRadar/main。私有儲存庫與公開更新通道均發布 v0.3.21，七個附件的大小與 SHA-256 均核對一致。

- [公開下載](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/tag/v0.3.21)
- [專案 Release](https://github.com/applehitmyhead-svg/MateriaRadar/releases/tag/v0.3.21)
- [GitHub CI](https://github.com/applehitmyhead-svg/MateriaRadar/actions/runs/38535907144)：Windows x64、Mac ARM、Mac Intel 全部成功；branch validation 的 seed job 按設計略過，本機完整種子驗證已通過。
- 實際匿名下載 108559110 bytes，SHA-256 `9f806d27a1638b882814e99a2d0fb9d84c5e9a18f9d81bc2fb988f96f6a9efbc`；Authorization headers=0、GitHub API calls=0。
- 更新器確認 0.3.13／0.3.20 顯示新版，當前 0.3.21 build 顯示已是最新版。
- 發行包含 Windows 完整安裝檔、完整資料庫與八份同快照 Excel；未發布 Mac 安裝檔，未在本機實際執行安裝。

證據：build/repack-0.3.21-remove-census-20261014/{publication,private-publication,anonymous-verification}.json。
