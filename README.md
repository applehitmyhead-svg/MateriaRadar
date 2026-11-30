English | [繁體中文](README.zh-TW.md)

# MateriaRadar · 原料海巡雷達

Current release: **0.3.24**. [Download the latest published full-data Windows release](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest).

A local-first price pipeline for petrochemicals, oleochemicals, and the commodity and
customs data around them. Adapters fetch free public sources on a schedule, everything
lands in a bitemporal SQLite store, and `feedstock why` can tell you exactly where any
number came from — and what you believed before it was revised.

Everything runs on this machine. No cloud database, no account, no vendor lock-in, and no
scraping of paid PRA assessments (Platts, ICIS, MOPS) — benchmarks are sourced through
free government and exchange channels instead.

## Desktop edition

The 0.3.20 overview shows gainers, decliners, unchanged quotes and previous-period prices in four equally sized tables. Single-clicking a product highlights and scrolls to its matching quote in the other table; double-clicking opens commodity search. Daily changes compare the preceding actual quote, while weekly and monthly changes compare adjacent complete periods. The main window and settings open at the center of the screen.

The public [full-data release](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest) includes a Windows x64 installer, portable package, complete database and eight Excel workbooks from the same snapshot. Downloads and in-app updates require no GitHub login or token. In Settings, Check for updates opens a progress window and automatically verifies and installs available updates. Existing databases, preferences and Excel output remain intact. Python package and scheduler identifiers remain feedstock for upgrade compatibility. A macOS local build kit contains the same data; it must be built and verified on a Mac and is not a tested native DMG.

Commodity search provides full localized names, English item labels, favorites, bounded calendar inputs and automatic chart updates. Its table includes the change percentage and preserves manual resizing. Quotes older than six months are hidden in search and retained in Excel and history. Settings provide 1–5 daily time rows with editable dropdowns and individual switches; Closing Settings saves and applies enabled times, with unique times at least one hour apart, including across midnight.

The overview retains three daily/weekly/monthly buttons. Daily quotes must be no older than three calendar days. Weekly averages cover the previous Monday–Friday week; monthly averages cover the previous calendar month. Changes compare the matching preceding period, without filling missing dates or mixing units.

The English / Traditional Chinese / Japanese / Korean dashboard compares up to four series, using native prices when currencies and units match and automatically switching to an index otherwise. Updates support pause/resume, percentage progress and elapsed time. Pending Excel reports are rebuilt before an immediate update; locked workbooks prompt the user to save, close and retry. A full rebuild produces seven industry workbooks and a cross-industry summary. End users do not need Python or Excel macros.

See the [dashboard guide](docs/development/market-dashboard-guide.md), [desktop user guide](docs/development/desktop-user-guide.md), [0.3.20 delivery record](docs/development/release-0.3.21.md) and [build instructions](docs/development/build-desktop.md). Source management provides switches and Check sources; Census was removed in 0.3.21; other market sources remain available. [Source auditing](docs/development/source-audit-2026-10-07.md) and the [customs pipeline audit](docs/development/customs-pipeline-audit.md) document data coverage and price calculations.

## 0.3.24 source recovery and open-source licensing

Version 0.3.24 repairs public-source cookies and certificate trust, SCI column mappings, posted methanol dates, native-unit benzene bulletins, and resumable customs checks. Source-side access restrictions remain visible; see the [verification and outstanding-source report](docs/development/source-repair-20261201.md).

The supplier directory adds country filters and a zoomable world factory map: 893 producers and 1,665 plant relationships, with sourced contacts, products and capacity. Unverified fields remain explicit and suppliers are not ranked.

The application code is [MIT licensed](LICENSE). Third-party prices, database content, maps, libraries and supplier information retain their own terms; see [third-party notices](THIRD_PARTY_NOTICES.md). Downloaded data is a dated historical snapshot, not a claim that every product has a quote for today. Databases and settings stay local; fetching prices, map tiles and software updates contacts the corresponding providers.

See [SECURITY.md](SECURITY.md) for private reporting. Windows installers are unsigned and may trigger SmartScreen. Release binaries are stored once in the [public update channel](https://github.com/applehitmyhead-svg/MateriaRadar-Updates/releases/latest); source releases link there. Heavy cross-platform builds run manually and temporary build artifacts expire after one day.

## Developer quick start

```bash
uv run feedstock init                    # create the data dir and apply migrations
uv run feedstock doctor                  # environment + config pre-flight
uv run feedstock ingest                  # fetch every active series
uv run feedstock get cn.spot.mek
uv run --extra export feedstock export   # rebuild the Excel catalogs
```

The database lives outside the repo, under `%LOCALAPPDATA%\Feedstock\feedstock.db` (see
`src/feedstock/db.py`), so a `git clean` can never destroy price history.

## What you get

`feedstock export` renders seven macro-enabled Excel catalogs (`src/feedstock/catalogs.py`'s
`BOOKS` registry — a new one costs one companion toml + one `books/<name>.py` module + one
line there):

- `docs/petrochem-price.xlsm` — the 石油化學 (petrochemical) line
- `docs/oleochem-price.xlsm` — the 油脂化工 (oleochemical) line
- `docs/coalchem-price.xlsm` — the 煤化工 (coal-chemical) line
- `docs/chloralkali-price.xlsm` — the 氯鹼氟矽 (chlor-alkali / fluorosilicon) line
- `docs/fertilizer-price.xlsm` — the 化肥農化 (fertilizer / agrochemical) line
- `docs/battery-price.xlsm` — the 鋰電光伏 (lithium-battery / photovoltaic) line
- `docs/inorganic-price.xlsm` — the 無機鹽氣體 (inorganic salts / industrial gas) line

The same snapshot also produces `docs/原物料價格總表.xlsx` with native prices, source details and saved comparisons.

七本巨集活頁簿左側「更新價格」的既有按鈕名稱保留。兩種入口都透過 `bin/refresh.cmd` 執行 `feedstock refresh [--daily] --catalog …`，檢查到期來源：日價成功檢查後一小時內略過，其他頻率為 24 小時，失敗與新來源仍可重試。
需要重查全部已啟用來源時，使用 `feedstock refresh --full`；桌面版請按「完整檢查所有來源」。
An eighth workbook, `docs/原物料價格一鍵更新.xlsm`, is the control book: two buttons refresh all
seven catalogs at once (更新全套當日價格 / 更新全套當月價格), with a per-catalog 當日/當月 shortcut
row for each below — a 當月 shortcut appears only for catalogs that carry monthly-cadence sources
(frequency `M`, such as customs / World Bank), the same catalogs that keep a 總覽(當月) sheet.
The NBS ten-day series use frequency `I` and stay in 總覽(當日). Windows Task
Scheduler also runs a background ingest automatically (no Excel involved) — see
`src/feedstock/schedule_win.py` and `feedstock schedule status`.

The full walkthrough — screenshots, trust-center setup, what each button scopes to — is in
[`docs/一鍵更新-使用說明.md`](docs/一鍵更新-使用說明.md).

## Architecture

```
sources/*.py  →  adapter (plan → fetch → follow? → parse)  →  engine  →  SQLite (bitemporal)  →  export.py  →  Excel
```

- **`src/feedstock/model.py`** — the whole vocabulary shared between engine and adapters:
  `Request`, `Response`, `Obs`, `Coverage`, `ParsedBatch`, `Window`, `SourceConfig`, and the
  `Source` protocol. Everything is frozen.
- **`src/feedstock/registry.py`** — an explicit `{name: class}` dict of every adapter (30 as
  of 2026-09-03, counted from the registry). No `pkgutil` auto-import, so a half-finished
  adapter can't take `feedstock doctor` down.
- **`src/feedstock/config.py`** — loads `feedstock.toml` and its companion files into
  `SeriesSpec` objects; computes each series' `config_hash` (used to invalidate replay when
  a series' meaning changes).
- **`src/feedstock/engine.py`** — the ingest loop: one transaction per series (a dead
  provider never costs another series its data), a cursor that only ever advances to the
  newest obs_date actually received, request caching, and `--delay-ms` politeness.
- **`src/feedstock/fold.py`** — bitemporal fold: turns a parsed batch into
  inserted/revised/unchanged observation rows without ever inventing a revision out of
  byte-identical data.
- **`src/feedstock/db.py`** — connection handling and migrations (`migrations/001_init.sql`
  … `009_jet_official_est_view.sql`); schema is currently v9.
- **`src/feedstock/export.py`** — renders the Excel catalogs; the only module that imports
  `openpyxl`/`opencc`, so the core runtime stays dependency-light.
- **`src/feedstock/schedule_win.py`** — Windows Task Scheduler install/status/remove, and
  the `bin/refresh.cmd` / `bin/ingest.cmd` launchers the buttons and the schedule Shell out to.

## Sources

30 adapters registered in `src/feedstock/registry.py` as of 2026-09-03, grouped by kind.
"Key" marks a source that needs a value in `secrets.toml` (gitignored — copy
`secrets.example.toml` and fill it in) before it will return data.

**Chinese PRAs & portals**

| Adapter | Source |
|---|---|
| `ppi_board` | 生意社 (100ppi) daily sector boards — composite spot benchmarks across four page surfaces (day/sf/graph/month) |
| `ppi_quotes` | 生意社 industry-channel enterprise quote streams — median of a day's supplier quotes |
| `mysteel_hot` | 上海鋼聯 (Mysteel) mobile "hot" pages — text-extracted market-average commentary |
| `mysteel_quote` | 上海鋼聯 hot-page single-quote snapshot (e.g. ethylene 主流报价) |
| `mysteel_summary` | 上海鋼聯 hot-page 今日价格 multi-product table |
| `mysteel_tip` | 上海鋼聯 nenghua 早间提示 — daily two-hop listing→article harvest (e.g. benzene FOB Korea) |
| `mysteel_nenghua` | 上海鋼聯 nenghua official monthly jet-fuel ex-factory price notices (two-hop) |
| `oilchem_channel` | 隆众资讯 (oilchem.net) free channel-page price widgets (e.g. glycerol) |
| `sci99_infolist` | 卓创资讯 (sci99.com) product-page daily comment column — price sentence in each article summary |
| `cngold_price` | 金投价格网 (jiage.cngold.org) daily national commodity reference, two-hop |
| `baiinfo_lead` | 百川盈孚 product-page dated market comment — one price sentence per fetch |
| `mofcom_intl_price` | 商务部 (MOFCOM) 国际商品报价 — official Singapore/Japan FOB energy board |
| `sina_futures` | 新浪财经 futures k-line — the free route to DCE settlement history (瑞数-gated at the exchange) |
| `qianzhan_xdata` | 前瞻数据库 chart-page JS series (free window only; paywalled rows read as 0.00 and are dropped) |

**Exchanges**

| Adapter | Source |
|---|---|
| `czce_daily` | CZCE 郑商所 daily settlement `.txt` files |
| `shfe_daily` | SHFE 上期所 + INE 能源中心 daily settlement JSON (one adapter, `exchange` selects the host) |
| `sgx_settle` | SGX derivatives daily settlement API (front-month stitched) |

**Customs & trade statistics**

| Adapter | Source |
|---|---|
| `krcustoms` | Korea Customs Service (tradedata.go.kr), HSK-10, monthly since 2000 |
| `comtrade` | UN Comtrade unit values (declared value ÷ declared weight, small shipments filtered) |
| `estat_customs` | Japan e-Stat 税関別品別国別表 — per customs-district monthly CSVs |
| `estat_hinbetsu` | Japan e-Stat 品別国別表 — national HS-9 commodity × country table |

**Official & government**

| Adapter | Source | Key |
|---|---|---|
| `moea_oil` | MOEA Taiwan 經濟部能源署 — crude benchmarks incl. Dubai, and Taiwan's CIF crude cost | |
| `cpc_price` | 台灣中油 (CPC Taiwan) official jet-fuel price history | |
| `opinet` | Korea Opinet 오피넷 — Korean pump prices and crude assessments | ✓ `opinet_key` |
| `mpob_daily` | Malaysian Palm Oil Board (bepi.mpob.gov.my) daily physical palm price matrix | |
| `gimni_json` | GIMNI (Indonesia) CC-BY JSON — official Kemendag CPO reference price | |
| `icc_weekly` | International Coconut Community weekly lauric-chain prices | |

**International benchmarks**

| Adapter | Source |
|---|---|
| `yahoo_chart` | Yahoo Finance chart API — WTI, Brent, RBOB, ULSD, Henry Hub, ethanol |
| `fred_csv` | FRED (St. Louis Fed) CSV — EIA U.S. Gulf Coast jet-fuel spot |
| `worldbank_pinksheet` | World Bank Pink Sheet monthly XLSX — palm, palm kernel, coconut, soybean oil |

`opinet` is the only adapter that ships with series `active = false` by default — it needs
a free key you register for yourself.

## Series configuration

Series live in TOML, not code. Nine files, merged by `feedstock.config.load()` (hand-written
`feedstock.toml` wins any key collision):

| File | Scope | Series (2026-09-07) |
|---|---|---|
| `feedstock.toml` | 石油化學 petrochemical line | 253 |
| `feedstock.grease.toml` | 油脂化工 oleochemicals | 96 |
| `feedstock.trade.toml` | customs / trade-statistics module | 27 |
| `feedstock.generated.toml` | taxonomy-matched spot series, generated by `scripts/gen_series_config.py` | 79 |
| `feedstock.coalchem.toml` | 煤化工 coal chemicals | 62 |
| `feedstock.chloralkali.toml` | 氯鹼氟矽 chlor-alkali / fluorosilicon | 49 |
| `feedstock.fertilizer.toml` | 化肥農化 fertilizer / agrochemical | 55 |
| `feedstock.battery.toml` | 鋰電光伏 lithium-battery / photovoltaic | 23 |
| `feedstock.inorganic.toml` | 無機鹽氣體 inorganic salts / industrial gas | 33 |

677 series total, 670 active, as of 2026-09-07 (`uv run feedstock doctor` prints the live
count and a breakdown by adapter).

A `[[series]]` block:

```toml
[[series]]
key = "cn.spot.mek"
source = "ppi_board"
display_name = "MEK 丁酮"
unit = "CNY/MT"
currency = "CNY"
tz = "Asia/Shanghai"
frequency = "B"           # D daily · B business-daily · W weekly · M monthly · Q quarterly · I irregular
decimals = 2
active = true
lookback_days = 7         # daily-run window; ingest --since/--until overrides it
# everything else in the block is adapter-specific config (board=15, commodity="MEK", ...)
```

Adding a series to an existing adapter is pure config: append a `[[series]]` block with a
new `key`, the adapter's own fields (see that adapter's docstring), and no code change.

## Adding an adapter

An adapter implements the `Source` protocol (`src/feedstock/model.py`):

```python
class Source(Protocol):
    name: str                 # registry key
    parser_version: str       # bump on ANY parse change -> reparse required

    def __init__(self, series_key: str, cfg: SourceConfig) -> None: ...
    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]: ...
    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch: ...
    # optional, two-hop sources only:
    # def follow(self, response: Response, window: Window, cfg: SourceConfig) -> list[Request]: ...
```

Rules enforced by the contract test (`tests/test_adapters.py`, parametrized over the whole
registry):

1. `plan()`/`parse()` do no I/O — no network, filesystem, sqlite, or wall clock. All time
   comes in through `window` and `response.finished_utc`.
2. `parse()` raises `ParseError` on any structural surprise; it never guesses or silently
   drops rows.
3. An empty batch means a genuinely empty payload — the engine decides whether that's an
   error for that series.
4. A duplicate `(obs_date, point_key)` within one payload is a `ParseError`, unless the
   series sets `on_duplicate = "last_wins"`.
5. `parse()` always returns `Coverage` (`basis="request"` unless the payload states its own
   range).
6. `follow()`, when defined, is pure like the others and is called once per round-0
   response, one level deep only.

To wire it in: add the class to `src/feedstock/sources/`, import it and add it to the
`SOURCES` dict in `src/feedstock/registry.py`, then add a fixture-driven test in
`tests/test_adapters.py` — archive a real payload under `tests/fixtures/`, load it with
`conftest.load_fixture`/`make_response`, and assert on the parsed observations. The
registry-wide contract test picks the new adapter up automatically.

## Commands

```bash
feedstock init                              # create data dir, apply migrations
feedstock doctor                            # env + config pre-flight, adapter/series counts

feedstock ingest                            # fetch every active series
feedstock ingest --source ppi_board         # one adapter
feedstock ingest --series cn.spot.mek       # one series (repeatable)
feedstock ingest --since 2026-08-01 --until 2026-08-26
feedstock ingest --dry-run                  # fetch and parse, write nothing
feedstock ingest --delay-ms 1500            # raise the politeness gap for a rate-limited backfill

feedstock reparse --series cn.spot.mek      # re-parse archived payloads, no network

feedstock get cn.spot.mek --since 2026-08-01 --limit 30
feedstock get cn.spot.mek --no-usd          # hide the as-of USD/MT column

feedstock export                            # rebuild docs/petrochem-price.xlsm
feedstock export --grease                   # rebuild docs/oleochem-price.xlsm
feedstock export --coalchem                 # rebuild docs/coalchem-price.xlsm
feedstock export --book chloralkali         # rebuild docs/chloralkali-price.xlsm
feedstock export --book fertilizer          # rebuild docs/fertilizer-price.xlsm
feedstock export --book battery             # rebuild docs/battery-price.xlsm
feedstock export --book inorganic           # rebuild docs/inorganic-price.xlsm
feedstock export --monthly                  # deep-history view (*-history.xlsx)
feedstock export --window 92 --out out.xlsx

feedstock refresh                           # ingest + rebuild all seven catalogs (what the buttons run)
feedstock refresh --daily --catalog petrochem

feedstock status                            # per-series health (latest obs, last fetch, open issues)
feedstock why cn.spot.mek 2026-08-26        # provenance for one number
feedstock sql "select * from v_health limit 5"   # read-only ad-hoc query

feedstock schedule install --at 07:00 --at 11:00 --at 15:00
feedstock schedule status
feedstock schedule remove
feedstock button install                    # (re)write bin/refresh.cmd for the Excel buttons
```

Windows 自動排程直接使用環境內的 `pythonw.exe`，不會跳出 PowerShell 或命令視窗；工作結束後自動退出。進度與退出狀態寫入所選資料位置的 `logs/headless.log`，排程固定使用安裝時選定的資料庫位置。`bin/ingest.cmd` 僅保留為手動相容入口；重新建立排程不會改回可見命令視窗。

## Data model & provenance

Every observation carries two timelines: `obs_date` (what date the number is *for*, in the
series' own timezone) and `known_from_utc`/`known_to_utc` plus a `revision` (when we
*learned* it, and whether it was later superseded). A restatement never overwrites a row —
it closes the old interval and appends a new revision, so `feedstock why <series> <date>`
can show exactly what was believed at any point in time, down to the source URL, HTTP
status, payload SHA-256, and parser version that produced it.

Views: `v_price` (the current-revision read model `get`/`export` query against) and
`v_health` (`status`'s per-series latest-obs / last-fetch / open-issues summary), built up
across `migrations/001_init.sql` through `009_jet_official_est_view.sql` (schema v9).

## Conversions & conventions

- **FX**: China CNY/MT and Japan JPY/MT series convert to USD/MT at that day's as-of
  `intl.fx.usdcny` / `intl.fx.usdjpy` rate (the latest rate on or before the observation
  date). `feedstock get` and the `v_spot_usd` view leave `cn.fut.*` futures in native CNY;
  the catalogs' 期貨 columns convert those settlements at the same as-of rate.
- **Density factors** (BP Statistical Review basis, applied where a source quotes by
  volume): jet/kerosene 7.88 bbl/MT, gasoline 8.35 bbl/MT, diesel/gas-oil 7.46 bbl/MT;
  naphtha 8.90 bbl/MT is the industry (Platts) convention, not a BP figure. USD/gal ×
  330.96 (7.88 bbl × 42 gal/MT); USD/L × 1,252.87 (330.96 × 3.78541 L/gal, i.e. 0.798
  kg/L) — all three share one density.
- **紅漲綠跌**: the catalogs' percent-change column follows Chinese/Taiwanese market
  convention — red for a rise, green for a fall (the reverse of US convention).
- **Simplified→Traditional**: source boards publish 简体; the catalogs display 繁體
  (`export.py`'s `_make_t`, an s2t char-level pass via `opencc`, with two hand-fixed
  exceptions: 皂 stays 皂 not 皁, and 台灣中油 keeps its registered 台 not 臺).

## Development

Project continuity and the proposed desktop edition are documented in
[`docs/development/codex-handoff.md`](docs/development/codex-handoff.md) and
[`docs/development/desktop-app-plan.md`](docs/development/desktop-app-plan.md).
0.3 新增雙語查價儀表板、最多四商品比較、能源／甲醇／歐洲海關／亞洲油脂參考及跨產業 Excel 總表。
使用方式見 [跨市場比較版指南](docs/development/market-dashboard-guide.md)，
實際驗證及發行狀態見 [0.3 交付紀錄](docs/development/market-dashboard-status.md)。

```bash
uv sync --extra app --group build   # desktop development and packaging environment
uv run --frozen --no-sync pytest    # offline (fixtures under tests/fixtures/)
uv run ruff check src tests         # lint
uv run feedstock-app               # launch GUI using the existing data location
```

The pipeline core has exactly one runtime dependency, `tzdata`; `openpyxl` and
`opencc-python-reimplemented` are the optional `export` extra (`uv sync --extra export`),
kept out of the core import graph so the ingest path stays free of pandas/wheel risk.

## Principles & limits

- Free and anonymous sources only. No scraping of paid PRA assessments (Platts, ICIS,
  MOPS) — benchmarks that would otherwise require one come via free government or exchange
  channels instead (see e.g. `moea_oil` for Dubai, `mofcom_intl_price` for Singapore FOB).
- Nothing leaves the machine. No cloud database, no telemetry.
- Secrets (currently just `opinet_key`) live only in gitignored `secrets.toml`; the repo
  ships `secrets.example.toml` to show the shape.
- Some adapters are text-extraction against a page's free-text commentary
  (`mysteel_hot`, `mysteel_quote`, `baiinfo_lead`, `sci99_infolist`) rather than a
  structured feed — they are deliberately strict (raise loudly on a phrasing change) so a
  break shows up as a failed series in `feedstock status`, never a silently wrong price.
- The seven `docs/*-price.xlsm` catalogs have been tracked in Git since 2026-09-08 at the
  user's request. Regenerate them with `feedstock export`; local backups and `.xlsx` exports
  remain ignored (see `.gitignore`).
