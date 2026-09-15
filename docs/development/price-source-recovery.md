# 三個來源的價格回填與追溯

2026-09-08。這份文件說明 MDI、氯化鉀與磷酸一銨的解析修復、可重現入口及資料口徑。修正段落保留回填前的唯讀預演；正式結果另列於下表，並可由 `run`／`run_series` 重查。

## 三來源正式結果

2026-09-08 18:32–18:33（台北）主工作完成正式回填，以下已再次唯讀核對 DB ledger。合計新增 113 點、修訂零；這是來源觀察值數量，不是新增工作表儲存格數。

| Run | 系列／作業 | 新增 | 修訂 | 原值確認 | 狀態 |
|---:|---|---:|---:|---:|---|
| 1105 | MAP 金投歸檔重解析 | 106 | 0 | 189 | ok |
| 1106 | 純 MDI 歸檔重解析 | 0 | 0 | 243 | ok |
| 1107 | KCl 卓創歸檔重解析 | 5 | 0 | 26 | ok |
| 1108 | 純 MDI 近期補抓 | 2 | 0 | 5 | ok |
| 1109 | KCl 卓創近期補查 | 0 | 0 | 26 | ok |

## 修正與證據

| 系列 ID | 修正 | parser_version |
|---|---|---|
| `cn.spot.pure_mdi_sci` | 修正華東純 MDI 標題的字元類別，保留華東、純 MDI 與文內日期限制 | `sci99_infolist` 1 → 2 |
| `fert.cn.spot.potassium_chloride_sci` | 全國進口 62% 白鉀均價增加 `国内进口` 的精確文字別名 | `sci99_infolist` 1 → 2 |
| `fert.cn.spot.map_cngold` | 同一表列辨認產品、完整新舊規格、數字與元／噸單位 | `cngold_price` 2 → 3 |

設定分別在根目錄 `feedstock.toml` 的純 MDI 區段，以及 `feedstock.fertilizer.toml` 的 MAP 金投與 KCl 卓創區段。來源類別版本升級會使後續解析留下新版本標記；其他序列沒有因此放寬規格。

### 華東純 MDI

来源是 [卓創純 MDI 產品欄](https://pu.sci99.com/product/pure_mdi) 的 `searchInfoList`，product_id `12668`、tag `Ta8ebc6a228d441a1a45093f3b5113393`、search_key `华东`。只讀公開摘要。

舊標題 regex 的 `[^[（(]]` 並不是預期的「括號之前文字」。新式為：

```text
^华东(?:地区)?纯MDI市场[^（(]{0,20}[（(](?P<ymd>\d{8})[）)]$
```

`华东纯MDI市场稳定（20260907）`、`…（20260908）` 都能識別。這兩份公開摘要中的現貨參考區間均為 20,500–21,000 CNY/MT，中點 20,750；摘要另明示含稅、現款現匯、自提、桶裝。保留 `prev_session=false`，以文章當日報價入庫，不往前挪一天。

歸檔預演涵蓋 21 個最新請求，原有 243 個價格全部重現、沒有數值修訂；舊歸檔沒有新增點。2026-09-07／08 的新內容須由近期 ingest 取得。回歸測試另排除華南、聚合 MDI 與非當日市場標題。

### 全國進口 62% 白鉀

来源是 [卓創氯化鉀產品欄](https://agrimat.sci99.com/product/potassium_chloride) 的 `searchInfoList`，product_id `12246`、tag `T588a39c536d141b187e89c1104fbcc51`。只接受這個完整價格句的兩種前綴：

```text
(?:中国|国内)进口62%白钾市场均价（参考价）(\d{3,6}(?:\.\d{1,2})?)元/吨
```

保留早間提示 `prev_session=true` 的上一工作日規則。歸檔預演涵蓋 38 個最新請求，原有 26 個價格全部重現；候選新增如下：

| 報價日 | 原價 CNY/MT | 早間提示發文日 | 原文章 ID |
|---|---:|---|---|
| 2026-03-26 | 3239.00 | 2026-03-27 | 44262120 |
| 2026-07-28 | 3161.25 | 2026-07-29 | 45179421 |
| 2026-07-29 | 3157.50 | 2026-07-30 | 45190558 |
| 2026-07-30 | 3143.75 | 2026-07-31 | 45201918 |
| 2026-07-31 | 3143.75 | 2026-08-03 | 45214671 |

第五點来自 8 月 3 日星期一的舊歸檔，文中明示「上一工作日」與「国内进口62%白钾」。先前只查到 7 月 31 日發文的有限網路試探少算了這一點；全歸檔重解析已能找到，不需要全年重抓。

`国内主要港口62%白钾` 是另一地區／交易口徑，仍排除；60% 白鉀、62% 紅鉀、出庫價格也不符合本列規格。222 篇舊摘要不等於 222 個可補的全國進口均價。這條卓創系列維持獨立欄，不加入生意社進口鉀肥的 HISTORY_FILL；先前同日差分也未通過合併門檻。

### MAP 55% 粉狀

來源是 [金投磷酸一銨價格欄](https://jiage.cngold.org/linsuanyian/)，section `linsuanyian`、list_id `4347`。設定只核定這兩個完整規格：

```toml
grade_match = "55%粉状"
product_match = "磷酸一铵"
grade_aliases = ["类别:料浆法;外观:粉状;品级:一等品;质量分数%:≥55%"]
```

指定 `product_match` 後，產品名、規格、數值和元／噸必須在同一 `<tr>` 的對應欄位。沒有價格的目標列不能借用下一列的數字；同規格列如果出現互相衝突的價格，解析明確失敗。粒狀、其他品級或含量、磷酸二銨及美元報價都不接受。

離線調查檢查了 600 次成功 fetch 所對應的 295 份唯一原始回應／日期，2025-08-01 至 2026-09-07；gzip 及 SHA-256 全部核對成功，缺檔零。舊格式 106 日，2025-08-01 至 12-22；新格式 189 日，全部與庫內原價一致。25 篇舊文按日期抽樣保留原文表列、價格、URL 與 SHA。按照 Engine 的實際歸檔選取規則預演 301 個請求後，候選為新增 106、修訂零、既有 189 確認不變。

生意社 `fert.cn.spot.map` 明示同為 55% 粉狀，ppid `785`。近期同日直接日價以原幣 CNY/MT 比較，n=65，2026-06-08 至 09-07，中位差 0%，全部在 ±1.5% 內。**舊 106 日期間沒有生意社同日直接日價，該段 n=0**；沒有把月價、前填值或近期交集冒充舊期逐日驗證。舊格式的接納依據包含明確產品與規格原文。

DMF 的 `含量99%` 與 `99.90%min;优等品`、MEG 的 `聚酯级` 與 `优等品;99.8%min` 仍待口徑驗證，沒有加入別名或擴大自動回填。

## 正式執行入口

先確認 `feedstock.db.db_path()`。預設正式資料在 `%LOCALAPPDATA%\Feedstock\feedstock.db`；repo 根另有舊 DB。以下指令透過現有 Engine、共同寫入鎖與修訂鏈落庫，不直接寫 observation 表。

建議使用已列明理由与日期的 [回填計畫](../../backfill/price-recovery-2026-09.toml)。先作唯讀驗證，再選擇工作執行：

```powershell
uv run --frozen --no-sync feedstock backfill --plan backfill/price-recovery-2026-09.toml --check
uv run --frozen --no-sync feedstock backfill --plan backfill/price-recovery-2026-09.toml --job map-archive --job mdi-archive --job kcl-archive
uv run --frozen --no-sync feedstock backfill --plan backfill/price-recovery-2026-09.toml --job mdi-current --job kcl-current
```

計畫也包含其他已核定的缺月份工作；不帶 `--job` 會執行整份計畫。`--max-jobs 1` 可限制一次嘗試數，之後重跑相同指令續做。已完成工作會比對設定／parser 指紋及 DB 的 run 紀錄後略過；失敗或無任何觀察值的工作保持可重試。`--retry-completed` 才強制再跑已完成工作。

狀態存於正式 data dir 的 `backfill/price-recovery-2026-09.json`。`completed` 表示來源處理成功且返回觀察值，不代表每天都有價格或工作表已無空格。月份切分使用純 date，包含首月、末月的部分區段、跨年與閏年二月。

若只需要單次修復，也可直接使用現有 CLI；這些指令不更新 backfill 續作狀態：

```powershell
uv run --frozen --no-sync feedstock reparse --series fert.cn.spot.map_cngold --series cn.spot.pure_mdi_sci --series fert.cn.spot.potassium_chloride_sci
uv run --frozen --no-sync feedstock ingest --series cn.spot.pure_mdi_sci --since 2026-08-31 --until 2026-09-08 --delay-ms 3000
uv run --frozen --no-sync feedstock ingest --series fert.cn.spot.potassium_chloride_sci --since 2026-08-01 --until 2026-09-08 --delay-ms 3000
```

`reparse` 不連網，但需要本機 raw。桌面發行種子未附 raw，因此只有發行種子的電腦不能用這批歷史做重解析。重解析保留原 fetch／blob 追溯，以本次重新解讀的時間記錄新知識；相同價格只增加確認，不建立多餘修訂。若最新歸檔不能解析，該系列整批回滾。

## 歷史窗口與 HTTP 快取

金投清單的 request_key 不含月份。同一張未變動清單可能同時列出 8、9 月文章；清單曾抓過，不代表兩個月都已跟進文章。

Engine 現在對 `mode=backfill` 或明示 `since`／`until` 的 ingest 禁用 ETag／Last-Modified 條件式請求，確保取得清單正文並依當前日期窗口執行 follow；這些工作也不改寫共用的 conditional `source_cursor`。回應內的 ETag／Last-Modified 仍完整寫入 fetch 追溯表。一般未指定日期的 incremental ingest 仍使用條件式請求、保留 HTTP 304 的行為。同一 run 內的共用請求仍有記憶體去重。

這同時修復「首月成功、後月清單回 304 沒有跟進文章」，以及「舊月工作寫下新清單 ETag，下一次正常增量誤認新文章已處理」兩個方向的問題；不能把 304 直接當成某個歷史月已取得完整內容。

正式歷史補抓後另外唯讀盤點了七條金投系列的 215 筆 source_cursor（42 個清單鍵、173 個文章鍵）：ETag／Last-Modified 全部為 NULL，本次沒有會使後續增量回 304 的遺留驗證標記，因此不需刪除快取或另抓一次全來源。逐鍵、run ID 與時間證據在本機 `build/price-gap-audit/history-cursor-audit.json`。

## 驗證與尚未覆蓋的界線

版本控管內的證據與測試：

- `tests/fixtures/sci99_pure_mdi_infolist.json`：近期實際 MDI 摘要，原始回應 SHA 隨 fixture 註記。
- `tests/fixtures/sci99_kcl_national_infolist.json`：五個國內進口別名、原中國進口樣本及排除的港口樣本；包含 8 月 3 日發文。
- `tests/fixtures/cngold_map_2025-08-01.html`、`...2025-12-22.html`、`...2025-12-23.html`：保留原表格內容，附文章 URL／原 SHA。
- `tests/test_price_gap_sources.py`：實際 shipped config、日期／價格、不同規格負例、禁止跨列借價；隔離 DB 的 Engine ingest → reparse → 再 reparse 驗證新點追溯與冪等。
- `tests/test_engine.py`：假 304 清單跨月跟進、一般與明示日期快取差異。
- `tests/test_backfill.py`：失敗續作、成功略過、設定變更、DB run 標記、空資料與月份邊界。

本機調查明細保留於 gitignored `build/price-gap-audit/`：`legacy-findings.md`、`map-archive-{summary,samples,observations}.json`、`source-fixes-reparse-preview.json`，以及 MDI／KCl 的公開 API 試探原件。這些調查文件與預演不是正式入庫證明。

其他八個金投缺月份正式補抓完成後，另外逐份讀原始 HTML 核對 173 個新價格：溴素、螢石、氫氟酸、電石、雙氧水、鈦白粉的 2025-08 各 21 點，硫酸 2025-08 為 21 點、2025-10 為 26 點。成功 run 為 1110–1113、1122–1125；先前失敗 run 1114–1117 各零點，未當成成功。商品、完整規格、元／噸、原數字、文章標題／URL／觀測日與 SHA 全數一致，沒有跨列取價，全部 revision=0。硫酸舊列明示 `质量分数/%≥:98;产品等级:工业级;种类:浓硫酸`，已獨立核對其工業級 98% 濃硫酸條件。機器可讀逐點證據在 `build/price-gap-audit/postfill-cngold-row-audit.json`；稽核未呼叫舊 `_price_after` 作判定。

本輪沒有改寫卓創交易日行事曆；上一工作日仍依既有工作日算法處理。新增 KCl 五點均可依發文日期核對普通平日或週一對前週五，不能據此保證所有中國長假日期都已校正。公開摘要未列出目標數字、來源未公布報價、raw 遺失、規格不一致或更早歷史不存在時，仍保留空白；沒有插值或複製鄰日價格。
