# 商品完整名稱與品項縮寫

2026-10-07，本地版本 0.3.16。

商品查詢的同一列顯示兩行：第一行是依介面語言切換的完整中文／英文商品名稱，第二行是英文縮寫。沒有通用縮寫的產品採化學式或常用英文短名。品項篩選使用相同縮寫；搜尋保留原名稱、別名及牌號，並加入完整名稱和縮寫。

| 品項 | 中文商品 | 英文商品 |
|---|---|---|
| HDPE | 高密度聚乙烯 5000S | High-Density Polyethylene 5000S |
| MEG | 乙二醇 | Monoethylene Glycol |
| LAB | 直鏈烷基苯 | Linear Alkylbenzene |
| MDI | 聚合二苯基甲烷二異氰酸酯 PM200 | Polymeric Diphenylmethane Diisocyanate PM200 |
| MDI | 純二苯基甲烷二異氰酸酯 | Pure Diphenylmethane Diisocyanate |
| PETG | 乙二醇改質聚對苯二甲酸乙二醇酯 | Polyethylene Terephthalate, Glycol-Modified |

`src/feedstock/commodity_names.py` 是顯示用對照，不是價格合併或修訂依據。Series key、資料庫名稱、原有 FAMILY／EN_OVERRIDE、規格、原始單位、報價條件及修訂鏈保留。相同縮寫的兩條序列仍各自顯示價格，例如聚合 MDI 與純 MDI。

Excel 匯出使用同一對照；總覽保留中文產品、英文名稱、品項的既有欄位，品項改為英文縮寫。分類頁標題補完整名稱，長標題與名稱增加列高。原有來源備註清理沿用 `product_names.py`。

七本正式 `docs/*-price.xlsm` 已同步名稱。修改前副本在 `build/names-20261007/templates-before/`；透過試算表技能的 Artifact Tool 寫出指定文字，再移入原 XLSM 的對應儲存格，避免一般 XLSX 匯出遺失巨集。驗證記錄在 `build/names-20261007/template-apply-verification.json`：930 個文字儲存格及必要列高更新，246,234 個其他儲存格逐格一致；VBA、樣式、定義名稱及其他非工作表 ZIP 部件逐位元一致。既有本機價格修改沒有另外提交。

驗證：722 項測試、Ruff、doctor 通過。繁中與英文實際載入 695 項商品，檢查兩行顯示、完整名稱欄寬、完整名稱搜尋與縮寫篩選；純 MDI、聚合 MDI 仍維持獨立序列。實測暖搜尋低於 0.01 秒。介面記錄在 `build/names-20261007/real-data-ui.json`，模板修改前後預覽在同一資料夾。

主要名稱參考：

- [南亞：Monoethylene Glycol](https://www.npc.com.tw/j2npc/zhcn/prod/Chemicals/Alcohols/Monoethylene%20Glycol)
- [BASF：MDI 官方手冊](https://chemicals.basf.com/dam/jcr%3Abdeb4c1d-515b-4548-b1cb-85973c887330/2019-MDI-Handbook_EL.pdf)
- [Eastman：PETG](https://www.eastman.com/HiResImages/Eastman_Eastar6763_APET_Whitepaper_v1.pdf)
- [Sasol：Linear Alkylbenzene](https://products.sasol.com/pic/products/home/grades/US/5sasolab-c13l/index.html)
- [PETRONAS：NP-10](https://www.petronas.com/pcg/sites/default/files/2024-10/PDS%20NP-10.pdf)
- [MPOB：棕櫚油產品](https://bepi.mpob.gov.my/images/overview/Overview2022.pdf)
