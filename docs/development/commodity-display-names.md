# 商品完整名稱與品項縮寫

2026-10-07，本地版本 0.3.18。

商品查詢的同一列顯示兩行：第一行是依介面語言切換的完整中文／英文商品名稱，第二行是英文縮寫。沒有通用縮寫的產品採化學式或常用英文短名。品項篩選使用相同縮寫；搜尋保留原名稱、別名及牌號，並加入完整名稱和縮寫。

| 品項 | 中文商品 | 英文商品 |
|---|---|---|
| HDPE | 高密度聚乙烯（5000S） | High-Density Polyethylene (5000S) |
| MEG | 乙二醇 | Monoethylene Glycol |
| LAB | 直鏈烷基苯 | Linear Alkylbenzene |
| MDI | 聚合二苯基甲烷二異氰酸酯（PM200） | Polymeric Diphenylmethane Diisocyanate (PM200) |
| MDI | 純二苯基甲烷二異氰酸酯 | Pure Diphenylmethane Diisocyanate |
| PETG | 乙二醇改質聚對苯二甲酸乙二醇酯 | Polyethylene Terephthalate, Glycol-Modified |

`src/feedstock/commodity_names.py` 是顯示用對照，不是價格合併或修訂依據。Series key、資料庫名稱、原有 FAMILY／EN_OVERRIDE、規格、原始單位、報價條件及修訂鏈保留。相同縮寫的兩條序列仍各自顯示價格，例如聚合 MDI 與純 MDI。

Excel 匯出使用同一對照；總覽保留中文產品、英文名稱、品項的既有欄位，品項改為英文縮寫。分類頁標題補完整名稱，長標題與名稱增加列高。原有來源備註清理沿用 `product_names.py`。

0.3.17 將中英文名稱內的牌號、濃度、產地與報價條件放進括號；EXW／FOB／CFR／CIF 等貿易條件使用獨立括號。例：`High-Density Polyethylene (5000S) (Tianjin) (FOB)`。化學名稱的定位數字、分子式內部括號保留，純 MDI／聚合 MDI 仍各自獨立。商品查詢預設產品欄寬 180 像素，表格只顯示至報價日期，允許手動拖曳欄寬與分隔線；更新不重設使用者調整。

0.3.18 補上順丁膠 BR9000、氯丁橡膠 CR244、煤炭 RB6000／NEWC6000、船用燃油 MF-180／MF-380 與橡膠 TSR20／RSS3／SKI-3 等遺漏括號。依使用者指定，金投溴的名稱顯示為 `溴（工業級 · 罐裝）`，英文為 `Bromine (Industrial Grade · Cans)`；不修改來源原始描述或其他溴品級的價格身份。商品查詢表格預設延伸至漲跌百分比；報價超過六個月的商品暫時隱藏，資料及 Excel 歷史仍保留。

七本正式模板同步本輪括號格式，518 個文字儲存格更新，246,653 個其他儲存格的值、公式與樣式相同；巨集及其他非工作表 ZIP 部件逐位元相同。修改前副本、逐格比對與前後渲染在 `build/ui-schedule-20261007/names/`。695 項實際商品的繁中／英文介面、欄寬保留及名稱反覆重建一致性通過，記錄在 `build/ui-schedule-20261007/real-data-ui.json`。

前一版 0.3.16 已同步七本正式 `docs/*-price.xlsm` 的完整名稱。該版修改前副本在 `build/names-20261007/templates-before/`；透過試算表技能的 Artifact Tool 寫出指定文字，再移入原 XLSM 的對應儲存格，避免一般 XLSX 匯出遺失巨集。驗證記錄在 `build/names-20261007/template-apply-verification.json`：930 個文字儲存格及必要列高更新，246,234 個其他儲存格逐格一致；VBA、樣式、定義名稱及其他非工作表 ZIP 部件逐位元一致。既有本機價格修改沒有另外提交。

0.3.16 驗證：722 項測試、Ruff、doctor 通過。繁中與英文實際載入 695 項商品，檢查兩行顯示、完整名稱欄寬、完整名稱搜尋與縮寫篩選；純 MDI、聚合 MDI 仍維持獨立序列。實測暖搜尋低於 0.01 秒。介面記錄在 `build/names-20261007/real-data-ui.json`，模板修改前後預覽在同一資料夾。0.3.17 的 760 項測試及完整交付驗證見 [本地交付記錄](release-0.3.17.md)。

主要名稱參考：

- [南亞：Monoethylene Glycol](https://www.npc.com.tw/j2npc/zhcn/prod/Chemicals/Alcohols/Monoethylene%20Glycol)
- [BASF：MDI 官方手冊](https://chemicals.basf.com/dam/jcr%3Abdeb4c1d-515b-4548-b1cb-85973c887330/2019-MDI-Handbook_EL.pdf)
- [Eastman：PETG](https://www.eastman.com/HiResImages/Eastman_Eastar6763_APET_Whitepaper_v1.pdf)
- [Sasol：Linear Alkylbenzene](https://products.sasol.com/pic/products/home/grades/US/5sasolab-c13l/index.html)
- [PETRONAS：NP-10](https://www.petronas.com/pcg/sites/default/files/2024-10/PDS%20NP-10.pdf)
- [MPOB：棕櫚油產品](https://bepi.mpob.gov.my/images/overview/Overview2022.pdf)
