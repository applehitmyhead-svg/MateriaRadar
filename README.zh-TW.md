[English](README.md) | 繁體中文

# 原料海巡雷達（MateriaRadar）

目前公開版本：**0.3.24**。[下載已公開的 Windows 完整資料版](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest)。

一套 local-first 的價格抓取管線，涵蓋石化、油脂化工，以及周邊的大宗商品與海關統計數字。各來源
adapter 定時抓取免費公開資料，全部落地到一個雙時態（bitemporal）的 SQLite 資料庫；`feedstock why`
能精確回答某個數字從哪裡來——以及在它被修正之前，我們原本相信的是什麼。

所有東西都在本機跑，沒有雲端資料庫、沒有帳號、不綁廠商。原則上也不爬付費 PRA 的評估價
（Platts、ICIS、MOPS）——需要對標這些基準的地方，一律改走免費的政府或交易所管道。

## 桌面版

0.3.20 市場總覽提供四張等寬表格：上漲、下跌、持平及前期報價。單擊商品會在另一張表同步反白並捲動到對應報價；雙擊開啟商品查詢。日報價與前一個實際報價日比較，週／月報價比較相鄰完整期間的平均價。主程式與設定視窗開啟時置中。

[0.3.24 公開下載頁](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest)提供 Windows x64 完整安裝檔、可攜包、完整資料庫與八份同快照 Excel。下載及程式內更新不需 GitHub 登入或權杖；設定按「檢查最新版本」即可檢查、下載、驗證並開啟安裝。升級保留既有資料庫、偏好與 Excel 輸出；核心套件、CLI、資料位置及排程識別沿用 feedstock。另提供 macOS 本機製作套件（含同快照資料）；需要在 Mac 製作及驗證，並非已完成驗收的 DMG。

商品查詢提供完整中英文商品名稱、英文品項、收藏、小日曆及圖表自動套用，表格顯示至漲跌百分比並保留手動拖曳調整。超過半年未更新的商品從查詢隱藏，Excel 與歷史仍保留。每日排程可設定一至五行，提供手動輸入、下拉時間及各行開關；關閉設定視窗時自動儲存並套用。時間不得重複，包含跨午夜的間隔均至少一小時。

市場總覽只留日／週／月三個按鈕。日報價限定近三個日曆日；週均價使用上週一至週五，月均價使用上一個曆月，漲跌比較再前一期，不補缺價日或混合單位。

繁中／英文／日文／韓文介面最多比較四項商品，同幣別與單位預設原價走勢，口徑不同自動使用起點＝100。更新支援暫停／繼續、百分比進度與執行計時；立即更新會先處理待重建報表，Excel 被占用時提示手動儲存、關閉後重試。每次全套重建產生七本產業明細與一份價格總表，一般使用者不需安裝 Python 或啟用 Excel 巨集。

操作見[儀表板指南](docs/development/market-dashboard-guide.md)及[桌面使用說明](docs/development/desktop-user-guide.md)，建置方式見[桌面建置文件](docs/development/build-desktop.md)，完整驗證見[0.3.21 交付紀錄](docs/development/release-0.3.21.md)。來源管理提供開關與「檢查來源」；0.3.21 已移除美國 Census，其他市場來源保留。資料覆蓋與計算方式見[來源審核](docs/development/source-audit-2026-10-07.md)及[海關管道審核](docs/development/customs-pipeline-audit.md)。

## 0.3.24 來源修復與開源授權

修正生意社公開頁面與憑證信任、卓創欄目、甲醇公告日期、苯的原始單位與日期，以及海關分段查詢和續跑。仍受網站存取限制的來源會保留失敗狀態與既有資料，詳見[查核與未恢復來源紀錄](docs/development/source-repair-20261201.md)。

新增供應商目錄、國家篩選及可縮放世界工廠地圖，共 893 家生產商、1,665 筆廠區關聯。地址、聯絡資料、產品與產能依來源逐筆保留；未核實資料不補猜測值。供應商沒有排名。

程式碼採 [MIT](LICENSE) 授權。第三方價格、資料庫內容、圖資、套件及廠商資料仍受各自條款約束，詳見 [第三方聲明](THIRD_PARTY_NOTICES.md)。下載資料是有日期的歷史快照，不代表所有商品都有當日報價。

安全回報方式見 [SECURITY.md](SECURITY.md)。Windows 安裝檔尚無程式碼簽章，可能顯示 SmartScreen 提示。最新安裝檔只在[公開更新通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest)保留一份，原始碼 Repo 的 Release 提供連結。大型跨平台封裝改為手動執行，暫存產物只留一天。

## 開發者快速上手

```bash
uv run feedstock init                    # 建資料夾、跑 migration
uv run feedstock doctor                  # 環境與設定檔健檢
uv run feedstock ingest                  # 抓所有 active 序列
uv run feedstock get cn.spot.mek
uv run --extra export feedstock export   # 重生 Excel 目錄
```

資料庫放在 repo 之外，`%LOCALAPPDATA%\Feedstock\feedstock.db`（見 `src/feedstock/db.py`），
這樣 `git clean` 永遠不會動到價格歷史。

## 你會拿到什麼

`feedstock export` 產生七份巨集啟用的 Excel 目錄：

- `docs/petrochem-price.xlsm` — 石油化學
- `docs/oleochem-price.xlsm` — 油脂化工
- `docs/coalchem-price.xlsm` — 煤化工
- `docs/chloralkali-price.xlsm` — 氯鹼氟矽
- `docs/fertilizer-price.xlsm` — 化肥農化
- `docs/battery-price.xlsm` — 鋰電光伏
- `docs/inorganic-price.xlsm` — 無機鹽氣體

同一資料快照另產出 `docs/原物料價格總表.xlsx`，提供跨產業原價、來源明細與已儲存的比較圖。

七份目錄最左邊都有「更新價格」分頁、兩個一鍵按鈕——**更新當日價格**（每日／不定期價格，另每天檢查一次指定國際月價／季價）
與**更新當月價格**（全部序列，含跑得慢的月度海關來源）——兩個按鈕都是 Shell 出
`bin/refresh.cmd`，實際跑的是 `feedstock refresh [--daily] --catalog …`。另外還有一份控制
活頁簿 `docs/原物料價格一鍵更新.xlsm`：上方兩顆「更新全套當日價格／更新全套當月價格」一次刷新
全部七份，下方每份各一列「當日／當月」捷徑——只有含月度來源（frequency=M，例如海關／World Bank）、
亦即保留「總覽(當月)」分頁的目錄才有「當月」捷徑。Windows 工作排程器也裝了背景
自動抓取並重建七本明細與總表（不開 Excel）——見 `src/feedstock/schedule_win.py` 與
`feedstock schedule status`。

完整流程（含畫面、信任中心設定、每個按鈕各抓哪些序列）寫在
[`docs/一鍵更新-使用說明.md`](docs/一鍵更新-使用說明.md)，這裡不重複。

## 架構

```
sources/*.py（各 adapter：plan → fetch → follow?→ parse）→ engine → SQLite（雙時態）→ export.py → Excel
```

- **`src/feedstock/model.py`** — engine 與 adapter 共用的全部詞彙：`Request`、`Response`、
  `Obs`、`Coverage`、`ParsedBatch`、`Window`、`SourceConfig`，以及 `Source` 這個 protocol。
  全部是 frozen dataclass。
- **`src/feedstock/registry.py`** — 一個明確寫死的 `{name: class}` dict，列出所有 adapter
  （截至 2026-09-03 共 30 個，直接數 registry 得出）。不用 `pkgutil` 自動掃描，這樣一個寫到
  一半、語法有誤的 adapter 不會拖垮 `feedstock doctor`。
- **`src/feedstock/config.py`** — 讀 `feedstock.toml` 及其附屬檔，轉成 `SeriesSpec`；同時算出
  每個序列的 `config_hash`（序列定義一變，重播就必須重新摺算，不能悄悄改讀法）。
- **`src/feedstock/engine.py`** — 抓取主迴圈：每個序列各自一個 transaction（一個來源掛掉不會
  拖累另外九個序列的資料），cursor 只會前進到「實際收到」的最新日期，內建 request 快取與
  `--delay-ms` 節流。
- **`src/feedstock/fold.py`** — 雙時態摺算：把一批 parse 完的觀測值折進「新增／修正／不變」
  三種列，絕不會憑空對「位元組完全相同」的資料製造出一個修正版本。
- **`src/feedstock/db.py`** — 連線與 migration（`migrations/001_init.sql` …
  `009_jet_official_est_view.sql`），目前 schema 版本 v9。
- **`src/feedstock/export.py`** — 產生 Excel 目錄；整個專案唯一會 import `openpyxl`/`opencc`
  的模組，核心抓取路徑因此保持輕量。
- **`src/feedstock/schedule_win.py`** — Windows 工作排程器的安裝／查狀態／移除，以及按鈕與
  排程實際 Shell 出去的 `bin/refresh.cmd`／`bin/ingest.cmd`。

## 來源

截至 2026-09-03，`src/feedstock/registry.py` 裡登記了 30 個 adapter，依類型分組如下。標
「金鑰」的來源要在 `secrets.toml`（已 gitignore，複製 `secrets.example.toml` 填入）裡放一個
值才抓得到資料。

**中國 PRA 與入口網站**

| Adapter | 來源 |
|---|---|
| `ppi_board` | 生意社（100ppi）每日板塊看板——四個頁面（day/sf/graph/month）合成一個基準價序列 |
| `ppi_quotes` | 生意社行業頻道報價——當日供應商報價的中位數 |
| `mysteel_hot` | 上海鋼聯（Mysteel）手機版「熱點」頁——從文字評論裡抽取市場均價 |
| `mysteel_quote` | 上海鋼聯熱點頁單一報價快照（例如乙烯主流報價） |
| `mysteel_summary` | 上海鋼聯熱點頁「今日價格」多產品表 |
| `mysteel_tip` | 上海鋼聯能化「早間提示」——每日兩跳（列表→文章）抓取（例如純苯 FOB 韓國） |
| `mysteel_nenghua` | 上海鋼聯能化頻道的官方航煤出廠價月度通知（兩跳） |
| `oilchem_channel` | 隆众資訊（oilchem.net）免費頻道頁報價元件（例如甘油） |
| `sci99_infolist` | 卓創資訊（sci99.com）產品頁每日評論欄——價格句子藏在文章摘要裡 |
| `cngold_price` | 金投價格網（jiage.cngold.org）每日全國商品參考價，兩跳 |
| `baiinfo_lead` | 百川盈孚產品頁的當日市況評論——每次抓取取一句話裡的價格 |
| `mofcom_intl_price` | 商務部國際商品報價——官方新加坡／日本 FOB 能源看板 |
| `sina_futures` | 新浪財經期貨 K 線——繞過交易所本身瑞數封鎖，抓大商所結算價的免費路徑 |
| `qianzhan_xdata` | 前瞻數據庫圖表頁內嵌 JS 序列（只有免費窗口，付費牆內的列讀到 0.00 就丟棄） |

**交易所**

| Adapter | 來源 |
|---|---|
| `czce_daily` | 鄭商所每日結算 `.txt` 檔 |
| `shfe_daily` | 上期所＋上海國際能源中心每日結算 JSON（一個 adapter，`exchange` 參數選主機） |
| `sgx_settle` | 新加坡交易所衍生品每日結算 API（前月合約接續） |

**海關與貿易統計**

| Adapter | 來源 |
|---|---|
| `krcustoms` | 韓國關稅廳（tradedata.go.kr），HSK-10 碼，2000 年至今按月 |
| `comtrade` | 聯合國 Comtrade 單位價（申報金額 ÷ 申報重量，過濾掉小額出貨） |
| `estat_customs` | 日本 e-Stat 稅關別品別國別表——按稅關（海關轄區）逐月 CSV |
| `estat_hinbetsu` | 日本 e-Stat 品別國別表——全國層級 HS-9 位碼商品×國別表 |

**官方／政府機構**

| Adapter | 來源 | 金鑰 |
|---|---|---|
| `moea_oil` | 台灣經濟部能源署——含杜拜原油等基準價、台灣進口原油 CIF 成本 | |
| `cpc_price` | 台灣中油官方航空燃油牌價歷史 | |
| `opinet` | 韓國 Opinet 오피넷——韓國國內油價與原油評估 | ✓ `opinet_key` |
| `mpob_daily` | 馬來西亞棕櫚油局（bepi.mpob.gov.my）每日現貨棕櫚油價矩陣 | |
| `gimni_json` | 印尼 GIMNI 的 CC-BY JSON——官方 Kemendag CPO 參考價 | |
| `icc_weekly` | 國際椰子共同體週報——月桂酸鏈報價 | |

**國際基準**

| Adapter | 來源 |
|---|---|
| `yahoo_chart` | Yahoo Finance 圖表 API——WTI、Brent、RBOB、ULSD、Henry Hub、乙醇 |
| `fred_csv` | FRED（聖路易聯準銀行）CSV——EIA 美國灣區航煤現貨 |
| `worldbank_pinksheet` | 世界銀行 Pink Sheet 月度 XLSX——棕櫚油、棕櫚仁油、椰子油、豆油 |

目前只有 `opinet` 預設 `active = false`——它需要一把要自己去申請的免費金鑰。

## 序列設定

序列定義寫在 TOML，不寫死在程式碼裡。九個檔案由 `feedstock.config.load()` 合併（手寫的
`feedstock.toml` 若和其他檔案撞 key，以它為準）：

| 檔案 | 涵蓋範圍 | 序列數（2026-09-07） |
|---|---|---|
| `feedstock.toml` | 石油化學 | 253 |
| `feedstock.grease.toml` | 油脂化工 | 96 |
| `feedstock.trade.toml` | 海關／貿易統計模組 | 27 |
| `feedstock.generated.toml` | 對齊產品分類表、由 `scripts/gen_series_config.py` 產生 | 79 |
| `feedstock.coalchem.toml` | 煤化工 | 62 |
| `feedstock.chloralkali.toml` | 氯鹼氟矽 | 49 |
| `feedstock.fertilizer.toml` | 化肥農化 | 55 |
| `feedstock.battery.toml` | 鋰電光伏 | 23 |
| `feedstock.inorganic.toml` | 無機鹽氣體 | 33 |

截至 2026-09-07，共 677 個序列、670 個 active（`uv run feedstock doctor` 會印出即時總數與
各 adapter 的分佈）。

一個 `[[series]]` 區塊長這樣：

```toml
[[series]]
key = "cn.spot.mek"
source = "ppi_board"
display_name = "MEK 丁酮"
unit = "CNY/MT"
currency = "CNY"
tz = "Asia/Shanghai"
frequency = "B"           # D 每日 · B 工作日 · W 週 · M 月 · Q 季 · I 不定期
decimals = 2
active = true
lookback_days = 7         # 每日抓取的回看天數；ingest --since/--until 會覆蓋
# 區塊裡其餘欄位都是該 adapter 專屬的設定（board=15、commodity="MEK" 等）
```

對一個既有 adapter 加一個新序列，純粹是加設定：新增一個 `key` 不同的 `[[series]]` 區塊，
填上那個 adapter 自己的欄位（看該 adapter 檔案開頭的說明），不用動程式碼。

## 新增一個 Adapter

一個 adapter 要實作 `Source` 這個 protocol（`src/feedstock/model.py`）：

```python
class Source(Protocol):
    name: str                 # registry 用的 key
    parser_version: str       # parse 邏輯一改就要升版，逼出 reparse

    def __init__(self, series_key: str, cfg: SourceConfig) -> None: ...
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]: ...
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch: ...
    # 選用，只有兩跳來源才需要：
    # def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]: ...
```

契約由 `tests/test_adapters.py` 底部那個對整個 registry 參數化的測試強制檢查：

1. `plan()`／`parse()` 不做任何 I/O——不連網路、不碰檔案系統、不碰 sqlite、不看系統時鐘。
   時間一律從 `window` 和 `response.finished_utc` 進來。
2. `parse()` 遇到任何結構性的意外要丟 `ParseError`，不能用猜的，也不能悄悄跳過某些列。
3. 回傳空 batch 的前提是這個 payload 本身真的是空的——是否算錯誤由 engine 去判斷。
4. 同一個 payload 裡出現重複的 `(obs_date, point_key)` 要丟 `ParseError`，除非該序列設定
   `on_duplicate = "last_wins"`。
5. `parse()` 一定要回傳 `Coverage`（沒有自己聲明範圍的 payload，`basis` 就用 `"request"`）。
6. `follow()`（若有實作）也必須是 pure function，engine 只在第一輪 response 上呼叫一次，
   只跳一層，不會無限追下去。

實際接上去的步驟：把新類別加進 `src/feedstock/sources/`，import 進來後加到
`src/feedstock/registry.py` 的 `SOURCES` dict，再到 `tests/test_adapters.py` 補一個
fixture 驅動的測試——把真實 payload 存進 `tests/fixtures/`，用 `conftest.load_fixture`／
`make_response` 讀進來，斷言解析出來的觀測值。整個 registry 共用的契約測試會自動涵蓋這個
新 adapter，不用另外寫。

## 指令

```bash
feedstock init                              # 建資料夾、跑 migration
feedstock doctor                            # 環境／設定檔健檢，印 adapter／序列數

feedstock ingest                            # 抓所有 active 序列
feedstock ingest --source ppi_board         # 只抓一個 adapter
feedstock ingest --series cn.spot.mek       # 只抓一個序列（可重複）
feedstock ingest --since 2026-08-01 --until 2026-08-26
feedstock ingest --dry-run                  # 抓＋解析，不寫入
feedstock ingest --delay-ms 1500            # 補歷史資料時拉高節流間隔（避免被限流）

feedstock reparse --series cn.spot.mek      # 用現在的 adapter 重新解析已存的 payload，不連網

feedstock get cn.spot.mek --since 2026-08-01 --limit 30
feedstock get cn.spot.mek --no-usd          # 不顯示 as-of 換算的 USD/MT 欄

feedstock export                            # 重生 docs/petrochem-price.xlsm
feedstock export --grease                   # 重生 docs/oleochem-price.xlsm
feedstock export --coalchem                 # 重生 docs/coalchem-price.xlsm
feedstock export --book chloralkali         # 重生 docs/chloralkali-price.xlsm
feedstock export --book fertilizer          # 重生 docs/fertilizer-price.xlsm
feedstock export --book battery             # 重生 docs/battery-price.xlsm
feedstock export --book inorganic           # 重生 docs/inorganic-price.xlsm
feedstock export --monthly                  # 深歷史版（輸出 *-history.xlsx）
feedstock export --window 92 --out out.xlsx

feedstock refresh                           # ingest + 重生七份目錄（按鈕實際跑的就是這個）
feedstock refresh --daily --catalog petrochem

feedstock status                            # 各序列健康度（最新觀測、上次抓取、未結問題）
feedstock why cn.spot.mek 2026-08-26        # 某個數字的完整來源鏈
feedstock sql "select * from v_health limit 5"   # 唯讀 ad-hoc 查詢

feedstock schedule install --at 07:00 --at 11:00 --at 15:00
feedstock schedule status
feedstock schedule remove
feedstock button install                    # （重新）產生 bin/refresh.cmd，給 Excel 按鈕用
```

## 資料模型與來源追溯

每一筆觀測值都帶兩條時間軸：`obs_date`（這個數字對應「哪一天」，用序列自己的時區）和
`known_from_utc`／`known_to_utc` 加上 `revision`（我們「何時得知」它，以及後來有沒有被
取代）。修正資料絕不會覆寫舊列——而是把舊區間關閉、附加一筆新版本，所以
`feedstock why <series> <date>` 能精確重建任一時間點相信的數字，一路追到來源網址、HTTP
狀態碼、payload 的 SHA-256、以及當時的解析器版本。

View：`v_price`（`get`／`export` 讀的「目前版本」view）與 `v_health`（`status` 用的各序列
最新觀測／上次抓取／未結問題彙總），由 `migrations/001_init.sql` 一路疊到
`009_jet_official_est_view.sql` 建起來（目前 schema v9）。

## 換算與慣例

- **匯率**：中國 CNY/MT、日本 JPY/MT 的序列，一律用當天 as-of 的 `intl.fx.usdcny`／
  `intl.fx.usdjpy`（該觀測日或之前最新的一筆匯率）換成 USD/MT。`feedstock get` 與
  `v_spot_usd` view 對 `cn.fut.*` 期貨維持原生 CNY 不換算；目錄裡的「·期貨」欄則用同一個
  as-of 匯率把結算價換成 USD/MT。
- **密度係數**（以 BP 統計年鑑為基準，用在按體積報價的來源）：航煤／煤油 7.88 桶/噸、
  汽油 8.35 桶/噸、柴油／瓦斯油 7.46 桶/噸；石腦油 8.90 桶/噸是業界（Platts）慣例，不是 BP
  的數字。USD/加侖 × 330.96（7.88 桶 × 42 加侖/噸）；USD/公升 × 1,252.87（330.96 ×
  3.78541 公升/加侖，等於密度 0.798 kg/L）——這三個係數同出一個密度假設。
- **紅漲綠跌**：目錄裡的漲跌百分比欄按台／中市場慣例——紅色表示上漲、綠色表示下跌
  （跟美式慣例相反）。
- **簡轉繁**：來源看板本身是簡體，目錄顯示一律轉繁體（`export.py` 的 `_make_t`，用
  `opencc` 做 s2t 字元級轉換，但手動修正兩個例外：「皂」不轉成「皁」，「台灣中油」保留
  它自己註冊的「台」不轉「臺」）。

## 開發

專案接續資訊與桌面版方案分別記錄在
[`docs/development/codex-handoff.md`](docs/development/codex-handoff.md) 與
[`docs/development/desktop-app-plan.md`](docs/development/desktop-app-plan.md)。
目前開發分支為 `codex/desktop-app`。國統局旬報使用 frequency=I，列於當日總覽，不屬於月度來源。

```bash
uv sync --extra app --group build   # 桌面開發與打包環境
uv run --frozen --no-sync pytest    # 離線測試（fixture 在 tests/fixtures/）
uv run ruff check src tests         # lint
uv run feedstock-app               # 啟動桌面介面；使用既有資料位置
```

管線核心只有一個 runtime 依賴 `tzdata`；`openpyxl` 與 `opencc-python-reimplemented` 是選用
的 `export` extra（`uv sync --extra export`），刻意排除在核心 import 之外，讓抓取路徑不用
背 pandas 的 wheel 相容性風險。

## 原則與限制

- 只用免費、匿名可存取的來源。不爬付費 PRA 評估價（Platts、ICIS、MOPS）——原本要靠這些的
  基準，一律改走免費的政府或交易所管道（例如 `moea_oil` 抓杜拜原油、`mofcom_intl_price`
  抓新加坡 FOB）。
- 資料庫與設定保存在本機；更新來源、下載地圖及軟體更新會連線至對應服務。沒有雲端資料庫或使用行為遙測。
- 金鑰（目前只有 `opinet_key`）只放在已 gitignore 的 `secrets.toml`；repo 附
  `secrets.example.toml` 示範格式。
- 部分 adapter 是從網頁的自由文字評論裡抽價（`mysteel_hot`、`mysteel_quote`、
  `baiinfo_lead`、`sci99_infolist`），不是結構化 feed，因此刻意寫得很嚴格——文字措辭一變
  就直接丟例外，讓 `feedstock status` 顯示這個序列失敗，而不是悄悄記到錯的價格。
- 七本 `docs/*-price.xlsm` 自 2026-09-08 起依使用者要求納入 Git；更新用 `feedstock export`。
  本機備份與 `.xlsx` 匯出仍排除於版控（見 `.gitignore`）。


## 公開下載與免權杖更新

[MateriaRadar-Updates 公開通道](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest)提供完整 Windows 安裝版、可攜版、資料庫及八份同快照 Excel。請先安裝本次新版；之後設定的「檢查最新版本」可直接檢查、下載並驗證更新，不需 GitHub 登入或權杖。通道工具與 schema 以 MIT 開放。
