# 乙烯公開日價來源與回填

查核與完成日期：2026-10-14。程式版本維持 0.3.20，本節記錄本機修改與正式資料寫回；尚未重新封裝或發布。

採用隆眾公開「苯乙烯市場早間提示」中的乙烯 CFR 東北亞價格表，新增獨立序列 intl.spot.ethylene_nea_oilchem。原始單位 USD/MT、報價類型現貨、更新頻率 B，品項 C2H4。來源管理與篩選顯示「隆眾公開晨報／OilChem public daily」，地區「東北亞／Northeast Asia」。

## 查核來源

- [隆眾 2026-10-13 公開晨報](https://www.oilchem.net/26-1013-08-659f8f48a7f0fffd.html)：明列 10 月 12 日乙烯 CFR 東北亞 1,130 美元／噸及單位。
- [隆眾乙烯專用日報](https://www.oilchem.net/26-1013-07-70c2c2ce7a990e99.html)：匿名實際連線需要會員，不採用。
- [中聯鋼 10 月 12 日亞洲乙烯收盤價](https://www.custeel.com/reform/view.mv?articleID=8453918&group=1044%2C1048002)：匿名公開表列東北亞 CFR 1,130、東南亞 CFR 1,090 美元／噸。僅交叉核對最新行情，未併入隆眾序列。
- [生意社 2026-10-12 乙烯報價動態](https://www.100ppi.com/news/detail-20261012-6328403.html)：有日期與產品描述，但匿名頁未提供可穩定讀取的數值。
- 隆眾 cmsindex 3917／26227 匿名元件可取得中國乙烯 2026-10-13 9,400 CNY/MT；其條件不同且沒有可確認的歷史元件，本次沒有混入 CFR 東北亞。

## 管道與價格口徑

OilchemPublicDaily 的 plan／follow／parse 為純函式，parser_version=3，無網路、檔案、SQLite 或系統時鐘存取。網路由既有 Transport 處理。

公開頻道列表使用網站實際 GET /column-list/articles，channelId=135、columnId=9、title=苯乙烯市场早间提示，按上海時區建立最多十三個日曆日的日期窗，每頁二十篇。超出頁容量、非法回應或非預期文章網址均明確失敗；只跟隨 HTTPS www.oilchem.net 的已知文章路徑。

報價取價格表明列的日期，不以發布日減一工作日推測。每筆保留原 URL、原始回應 SHA-256、取得 UTC、日期、單位、上下界與修訂。跨年按明列月日核對；國際市場週末的重複值不建新日價，休市或未報價留空。月份疑似錯植不自行修正，缺少明確單位亦不猜測。

本次檢查 389 篇文章、57 個日期窗，得到 472 個有效日價，2024-10-14～2026-10-12。保留原始回應後先在隔離資料庫使用正式 Engine 驗證，再由相同原始回應和實際取得時間寫入正式 DB，沒有把重新解析時間當成新的原始取得時間，也沒有重送整批網路請求。九個初期解析例外經逐頁核對，包含休市、未報價、單位文字變體、漏單位及錯植月份；最終四項提示保存在 revalidation.json，缺口保留。

韓國海關 FOB 月均價 kr.customs.ethylene_export、舊中國域內價格均保持獨立。本次沒有 HISTORY_FILL 或跨口徑合併。

## 寫回與驗證

正式 DB 保留既有 505,568 筆觀測／修訂，新增 487 筆日價與修訂，合計 506,055 筆、709 序列、快照 476851。既有觀測全部欄位 SHA-256 前後相同：90ccc3769738528d8d21001790dd387336593d6745d748d341012f6789fa3abd。SQLite 一致備份已保留，未修改排程、收藏、來源金鑰或使用者設定。

正式 docs/petrochem-price.xlsm、docs/原物料價格總表.xlsx，以及程式 Excel 輸出資料夾的石油化學.xlsx、原物料價格總表.xlsx 均由同一快照更新。歷史完整保存在 DB；原有 Excel 的近 400 日視窗保留。新日價進入「總覽(當日)／烯烴」與跨產業總表，未發布日留空。原有比較分頁、圖表及 VBA 保留。

證據：exports/ethylene-settings-20261013/ 內 capture-manifest.json、revalidation.json、stage-verification.json、production-verification.json、comparison-preservation.json、workbook-verification.json、full-tests.xml、layout-*.json、price-ui-*.json。完整 1,078 pytest、Ruff、doctor、中英文日夜設定與字級、兩語實際查價／一年趨勢、原生 Excel 呈現、四份 ZIP／數值／來源／識別碼檢查通過。
