# 價格回填管道

日常更新沿用 `feedstock refresh`：抓取、封存原文、按版本解析、追加價格／修訂，再重建七本正式價格表。Windows 的 `Feedstock\daily-ingest` 啟動檔現在呼叫這條完整流程，維持既有 07:00／11:00／15:00 時間；來源失敗仍匯出已成功資料，回傳失敗狀態並保留日誌。Excel 佔用時保留原檔，關閉該檔後重新匯出即可，不會關閉使用者的 Excel。

歷史修復使用另一路明確列出的回填清單，避免每天重抓整段歷史。以本次已核定來源為例：

```powershell
uv run --frozen --no-sync feedstock backfill --plan backfill/price-recovery-2026-09.toml --check
uv run --frozen --no-sync feedstock backfill --plan backfill/price-recovery-2026-09.toml --export
```

`--check` 只驗證設定、系列與日期，不寫資料庫。第二條會依清單重解析既有原文或補抓指定日期，再輸出七本。未帶 `--export` 時只處理資料庫。正式 DB 使用 `feedstock.db.db_path()`；預設為 `%LOCALAPPDATA%\Feedstock\feedstock.db`，不是 repo 根的舊 DB。首次執行前可先備份資料庫與七本檔案；運作中的 SQLite 使用 backup API 建立一致快照。

## 續跑與追溯

- 每個工作都有 series、日期、模式與原因；`chunk="month"` 包含起訖月份，處理跨年與閏年。
- 已完成工作以設定／解析器版本指紋、實際 DB 路徑及 run 記錄核對後略過。若設定、解析器或重解析所需歸檔改變，重新執行該工作。
- 逾時、解析失敗和空回應不標為完成；重跑同一指令可續作。`completed` 只表示來源處理成功且取得觀察值，並不表示每個日期都有價格。
- `--job sulfuric-acid-october` 可只重試指定工作；`--max-jobs 1` 可限制每次嘗試數。`--retry-completed` 會連已完成工作一起重跑。
- 進度在 data dir 的 `backfill/price-recovery-2026-09.json`，每次嘗試保留 run ID、數量與錯誤；資料庫保留 fetch、原文 SHA、parser_version、原始定位及 append-only 修訂鏈。重解析使用本次知識時間，原 fetch 仍可追溯。
- 明示歷史日期或 backfill 模式停用條件式 HTTP，避免清單的 304 回應跳過不同月份的文章；日常增量抓取保留 HTTP 快取。

## 已核定的來源與價格規則

本次清單包含 MDI、全國進口62%白鉀、MAP 原文恢復、8個金投漏月份，以及中油工業 LPG 的價格與公告鏈。MDI／KCl／MAP 的精確規格與證據見 [來源說明](../docs/development/price-source-recovery.md)。

中油新序列 `tw.event.lpg_industrial_cpc` 保存公告中的零調整事件，並非零商品價。首次抓取固定從 2021-01-01 起，日常回看62天；官方列表可自動發現新公告。匯出價格以原始工業丙烷／丁烷／混合丙丁烷牌價作錨點，只有完整月份證據鏈才延續，公告確認最晚到當月底；真實調價優先、缺月停止。所有美元價格使用對應日期的歷史匯率。

匯出同時修正月末值標記、航煤官方備援優先與總覽一致性；工業級碳酸鋰獨立成欄，不再填入電池級。週末、無交易及來源未發布的日期保留其原有規則。

新來源須先確認商品、等級、產地、交貨條件、幣別、單位與報價日期。跨來源合併還須至少20個同日重疊、絕對中位差不超過1.5%，但數值門檻不能取代口徑一致。港口與全國價、不同等級不混填；DMF／MEG 舊規格與百川／隆眾受限歷史尚未核定，不在本次清單中放寬。
