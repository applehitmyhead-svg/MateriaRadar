# 國際來源測試資料

2026-09-12 從下列官方公開入口核對。測試只使用價格、有效期、欄名及必要的資料結構；不隨安裝檔散布網站或歷史原始回應。

- `methanex_pricing.html`：從 [Methanex](https://www.methanex.com/our-products/about-methanol/pricing/)裁切價格表與歷史連結。歷史檔 `methanex_history.xlsx` 對應當日官方連結 `https://www.methanex.com/wp-content/uploads/MxAvgPrice-Aug-28-2026.xlsx`，以價格數值核對四個市場，保留原單位。
- `comext_methanol_import.json`：[Eurostat Comext DS-045409](https://ec.europa.eu/eurostat/api/comext/dissemination/statistics/1.0/data/DS-045409?lang=EN&freq=M&time=2026-06&reporter=EU27_2020&partner=EXT_EU27_2020&product=290511&flow=1&indicators=VALUE_IN_EUROS&indicators=QUANTITY_IN_100KG)，2026-06，EU27 對非歐盟甲醇進口，VALUE_IN_EUROS 與 QUANTITY_IN_100KG。
- `fred_wti.csv`：[FRED DCOILWTICO](https://fred.stlouisfed.org/series/DCOILWTICO/)，包含來源以「.」明示的缺價日。
- Census 測試使用依[官方變數定義](https://api.census.gov/data/timeseries/intltrade/imports/hs/variables.html)建立的合成表格，並非已取得的線上回應；尚無金鑰。

以上價格事實各歸其官方發布者；引用及來源追溯保留。更動 fixture 前需確認日期、地區、流向與單位，不能只改數值讓測試通過。
