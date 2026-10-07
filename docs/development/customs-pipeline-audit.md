# 海關均價管道核對

2026-10-07，本地版本 0.3.18。海關均價是特定商品分類與貿易方向的單位價值，不能代替同規格現貨報價。保留商品碼、進出口方向、港區、原幣單位、報價月份及原始回應；未公布月份保留缺口。

## 計算與資料範圍

| 管道 | 範圍與檢查 | 均價公式與口徑 |
|---|---|---|
| UN Comtrade | 固定 reporter、HS、月份、進出口方向；總運輸方式、總海關程序及第二夥伴總計，避免總計與明細重複累加。亞洲鏡像價格保留既有國家白名單與至少 20 噸的門檻，排除 World 列；回應截斷、重複對手國及不一致分類明確報錯。 | `Σ primaryValue USD / Σ netWgt kg × 1000`，USD/MT。出口 FOB、進口 CIF；亞洲進口鏡像仍是目的國進口均價，不能聲稱為出口國現貨。 |
| 韓國海關 | 固定 HSK 10 碼、年月；金額為千美元、淨重量為公噸。重複月度總計、非有限或負數拒收。保留既有 auto 選擇方向，每筆記錄實際方向及總金額、總重量。 | `千美元 / 淨公噸 × 1000`，USD/MT。出口 FOB、進口 CIF。auto 切換方向時不計算跨口徑漲跌，也不混入同一週月平均或價差比較；舊資料由原始值的 exp/imp 判斷。 |
| 日本海關地區 | 從官方年度資料列表找最新月度「品別國別表」CSV；嚴格核對進口、HS 9 碼及港區代碼：東京 100、橫濱 200、大阪 400、神戶 300。Shift-JIS CSV 使用正式 CSV 解析，確認 KG，排除 World、重複國家與不足 20 噸的對手國。 | `Σ 千日圓 / Σ 淨公斤 × 1,000,000`，JPY/MT、CIF。年度 CSV 中的實際月報各自保存，不將資料發布日當成新的日報價。 |
| 日本海關全國 | 使用全國貿易統計入口，不混用地區入口；依年度、最新月份、進出口方向及 HS 所在章節選擇 CSV。石蠟核對第 5 部第 25–27 類、HS 9 碼及 KG；排除 World 與重複國家，總有效數量至少 20 噸。 | `Σ 千日圓 / Σ 淨公斤 × 1,000,000`，JPY/MT。進口 CIF、出口 FOB；只累加金額與重量均有效的資料對。 |
| Eurostat Comext | DS-045409 固定七個維度、現行商品分類、月份及進出口方向；指標分別為歐元與淨重量 100 公斤。拒絕重複指標、無效索引、非有限及負值；缺失／機密重量不產生均價。 | `歐元 / 淨重量(100 kg) × 10`，EUR/MT。進口 CIF、出口 FOB。 |
| 美國 Census | 數量欄使用 HS 10 碼。國別與 DISTRICT 的總計值為 `-`；出口 DF 使用 `-`，包含國產與再出口；不能只取國產。進口使用 GEN_CIF_MO 與 GEN_QY1_MO，出口使用 ALL_VAL_MO 與 QTY_1_MO。統計單位逐品項設定。 | KG：`美元 / 淨公斤 × 1000`，USD/MT；L：`美元 / 公升`，USD/L。進口 CIF、出口 FAS。甲醇、苯、甲苯按官方公升單位；MEG、精製甘油按公斤。不得把公升或毛重假當淨公斤。 |

各管道使用金額與數量總和計算加權均價，不平均不同國家的單價，不填零，不用今天匯率換算歷史報價。USD/L 保持原始單位；沒有密度依據，不換算成公噸。美國甲醇進口採化工製程用途的 2905112010，與出口 2905110000 的範圍各自標示。

上述六個解析器均提高 parser_version：日本地區 3，其餘 2。既有 observation 與修訂鏈保留；新增解析與管道設定不覆寫歷史。

## 本次正式更新與預設來源狀態

共設定 76 項海關序列，其中 66 項公開管道於 2026-10-07 完成一次正式檢查：UN Comtrade 27、韓國 23、日本地區 4、日本全國 2、Comext 10。正式 run 1225、1226 全部成功，新增 9 筆日本月度資料、0 筆價格修訂；部分來源未公布指定期間資料，成功檢查不等於有新報價。日本最新本次資料月份為 2026-08。

美國 Census 的 10 項需要 API 金鑰，本機尚無金鑰，沒有發出資料請求。來源管理及背景／完整更新共用設定檢查：缺金鑰或標記待設定的序列不能啟用抓取。Census 即使後來填入金鑰也維持預設停用，使用者確認後可在來源管理手動啟用。個人金鑰不隨安裝檔分發。

正式資料庫更新前一致備份：`build/v18-20261007/feedstock-before-customs.db`；更新結果：`build/v18-20261007/customs-update.json`；公開來源探測與實際下載證據：`build/v18-20261007/live-probes/`。正式資料庫新增後共 501,819 筆 observation；未重跑其餘現貨、期貨等管道。

## 官方依據

- [UN Comtrade API](https://uncomtrade.org/docs/un-comtrade-api/)、[資料預覽與限制](https://uncomtrade.org/docs/what-is-data-preview/)、[交易金額口徑](https://uncomtrade.org/docs/trade-valuation/)、[數量資料說明](https://uncomtrade.org/docs/how-should-i-interpret-and-use-quantity-data-in-un-comtrade/)。
- [韓國海關貿易統計口徑](https://www.customs.go.kr/kcs/na/ntt/selectNttInfo.do?mi=2889&nttSn=21024&nttSnUrl=search)。
- [日本地區貿易統計](https://www.e-stat.go.jp/stat-search/files?cycle=1&data=1&layout=dataset&metadata=1&page=1&toukei=00350300&tstat=000001013143)、[日本全國貿易統計](https://www.e-stat.go.jp/stat-search/files?cycle=1&data=1&layout=dataset&metadata=1&page=1&toukei=00350300&tstat=000001013141)。
- [Eurostat 國際貨品貿易統計](https://ec.europa.eu/eurostat/cache/metadata/en/ext_go_agg_esms.htm)、[詳細資料品質與口徑](https://ec.europa.eu/eurostat/cache/metadata/EN/ext_go_detail_sims.htm)。
- [Census 國際貿易 API 指引](https://www.census.gov/foreign-trade/reference/guides/Guide%20to%20International%20Trade%20Datasets.pdf)、[HS 10 碼數量說明](https://www.census.gov/foreign-trade/statistics/dataproducts/uto-help/uto-help.html)、[進口欄位](https://api.census.gov/data/timeseries/intltrade/imports/hs/variables.html)、[出口欄位](https://api.census.gov/data/timeseries/intltrade/exports/hs/variables.html)。
- [2026 Schedule B 第 29 章](https://www.census.gov/foreign-trade/schedules/b/2026/c29.pdf)、[USITC 現行 HTS](https://hts.usitc.gov/)。
