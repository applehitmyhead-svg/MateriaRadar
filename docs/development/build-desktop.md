# 原料海巡雷達桌面版建置與驗證

0.3.10 起使用 MateriaRadar 安裝檔名稱、原料海巡雷達／MateriaRadar 雙語介面與 π 羅盤圖示。Windows GUI 執行檔 Feedstock.exe、CLI、AppId、資料位置與排程識別保留，以支援既有安裝升級；Mac 新建置的 App 名稱為 MateriaRadar.app。圖示主稿與各平台格式位於 src/feedstock/assets/branding，產生記錄在該目錄的 generation.json。

此流程只產生本機檔案或私有 CI artifacts，不建立 Release、不註冊排程、不執行安裝器。Windows x64、macOS 15 Apple Silicon 與 Intel 分別在對應系統建置。Mac 的實機安裝與 Gatekeeper 體驗仍需同事驗收。

## 相依環境

使用 Python 3.14.8 或較新安全修補版本（可用 tkinter）、uv 與已提交的 `uv.lock`（需下載新 Python 時使用 uv 0.13.1 或更新版本）。執行一次：

```powershell
uv sync --frozen --extra app --group build
uv run --frozen --no-sync python -c "import tkinter, lzma, certifi, opencc; print(tkinter.TkVersion)"
```

PyInstaller 在 lock 中固定，允許版本範圍為 `>=6.22,<7`。Mac CI 的 `setup-python` 路徑明確傳給 `uv sync --python`，避免 uv 另外挑選不同的 Python/Tk。建置前會實際載入 Tk；不以 Python 版本號推定已含 Tk。

## 不含種子的 Windows 打包小樣

在專案根目錄用 PowerShell：

```powershell
uv run --frozen --no-sync python packaging/build.py --no-seed
```

產物在 `dist/artifacts/`，檔名含 `TEST-no-seed`。這個 ZIP 沒有完整歷史，僅供程式載入、GUI、七本 Excel 與資料路徑驗證，不能交付為正式安裝包。即使 `build/seed/` 已存在，`--no-seed` 也不會將它帶入。

建置器呼叫 PyInstaller，再執行 `packaging/smoke.py`：版本、九個 TOML、migration、授權文字、初始化、doctor、七本 `.xlsx`、無 VBA、GUI `--smoke`、排程 preview。全部使用 `build/smoke/` 下唯一的中文／空白暫存目錄，設定隔離的 `FEEDSTOCK_DATA_DIR`；不開 Excel、不讀寫正式 DB、不安裝／刪除排程。GUI smoke 只短暫建立測試視窗，不啟動抓價。

需要把 PyInstaller 與 smoke 分開跑時：

```powershell
$env:FEEDSTOCK_REQUIRE_SEED='0'
uv run --frozen --no-sync pyinstaller packaging/feedstock.spec --noconfirm --distpath dist --workpath build/pyinstaller
uv run --frozen --no-sync python packaging/smoke.py --bundle dist/Feedstock
Remove-Item Env:FEEDSTOCK_REQUIRE_SEED
```

獨立 PyInstaller 預設需要種子；只有明確 `FEEDSTOCK_REQUIRE_SEED=0` 才能繞過。`--https` 可加到 build 或 smoke，會以 frozen Transport 對 `intl.fx.usdcny` 作真實唯讀乾跑；來源離線或限流會使這項 live 檢查失敗，離線檢查不取代它。

## 完整種子與 Windows 安裝器

正式種子必須來自確認過的完整正式 DB 一致快照。先檢查來源資料的請求／日誌是否含憑證或不應給同事的內容，保留全部價格、修訂與必要來源記錄。種子 `raw_included=false`；歷史 raw HTTP payload 不附。

以下 `--source` 請填已確認的完整資料庫路徑；打包使用一致快照，不覆寫來源：

```powershell
uv run --frozen --no-sync feedstock seed pack --source 'C:\path\to\verified\feedstock.db' --out-dir build/seed --for-distribution
Get-FileHash -Algorithm SHA256 -LiteralPath build/seed/manifest.json
uv run --frozen --no-sync python packaging/build.py --require-seed --installer
```

`--for-distribution` 在一致快照中清理診斷 metadata 的開發者本機路徑、主機名等資訊，保留價格、設定與來源雜湊；不修改正式資料庫。`build/seed/manifest.json` 指定唯一的 `.db.xz` 檔、種子 ID、原始／壓縮大小與 SHA-256、schema、來源 commit、資料筆數及 `distribution_redactions` 紀錄。正式打包要求這份發送前清理紀錄，未清理的本機備份不可直接包給同事。

打包前驗證壓縮檔雜湊，將 manifest 雜湊固定在 `build-info.json`；smoke 匯入後逐表比對完整筆數。空 DB 不能成為安裝種子；仍須由維護者確認所選 DB 具完整歷史，程式無法判定某個來源是否缺了未曾抓取的資料。smoke JSON 將測試命令中的本機位置替換為 `<SMOKE_ROOT>`，不把開發者絕對路徑寫入交付檔案。

安裝器使用 Inno Setup 6.7.3（CI 固定版本）。`packaging/install_inno.ps1` 由[官方下載頁](https://jrsoftware.org/isdl.php)所連結的固定 GitHub Release 下載編譯器安裝檔，核對 SHA-256 `9c73c3bae7ed48d44112a0f48e66742c00090bdb5bef71d9d3c056c66e97b732` 與有效的 `Pyrsys B.V.` Authenticode 簽章，再以每位使用者模式安裝到 `build/tools/InnoSetup6`；任一驗證失敗即停止。CI 把這個明確的 `ISCC.exe` 路徑傳入建置器，不依賴 Chocolatey 是否已有該版本。

繁中語言檔由官方 repository 固定 commit 保存在 `packaging/windows/vendor/`，附來源、SHA-256 及授權；不依賴編譯器安裝目錄是否附帶該翻譯。已安裝而不在 PATH 時，可傳：

```powershell
uv run --frozen --no-sync python packaging/build.py --require-seed --installer --iscc 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
```

2026-09-08 核對：6.7.3 編譯器雖顯示 `Non-commercial use only`，但其隨附 `license.txt` 與[官方 6.7.3 版本授權](https://github.com/jrsoftware/issrc/blob/is-6_7_3/license.txt)均明文允許商業用途；本機許可檔與 vendor 許可檔 SHA-256 相同（`2e5346868c2a18434489824e11d65c3031620f792fefc415d05f19cd441abf5c`）。[官方商業授權 FAQ](https://jrsoftware.org/isorder.php)另明確說購買並非強制，並表示其購買請求也包括公司內部使用。據此保留 6.7.3、保留著作權與原文授權，無需為本次內部建置降版或購買。

輸出 `MateriaRadar-<版本>-windows-x64-setup.exe`、portable ZIP、smoke JSON、SHA256SUMS。安裝到每位使用者的 `%LOCALAPPDATA%\Programs\Feedstock`，不要求管理員權限、不自動接管舊排程。原有指向同一安裝位置的 Feedstock／原料羅盤／原料海巡引擎／MateriaCompass／MateriaCampass 捷徑會改為所選語言名稱與既有圖示；其他程式的同名捷徑保留。解除安裝僅呼叫 `desktop-schedule remove --owned-only`，移除仍指向本程式的品牌捷徑，保留使用者 DB、設定及 Excel。這些安裝／解除安裝行為需在隔離環境驗收，編譯成功不代表已驗收。

## Mac 建置

在 arm64／x86_64 對應 Mac 上使用同樣的 `uv sync`，再執行：

```bash
uv run --frozen --no-sync python packaging/build.py --no-seed
# 有完整 build/seed 後才能產 DMG：
uv run --frozen --no-sync python packaging/build.py --require-seed --installer
```

PyInstaller 的同一 COLLECT 收集 GUI＋CLI 的共用依賴，BUNDLE 將兩個 `EXECUTABLE` 都放入 `Contents/MacOS`；依賴及資料由 PyInstaller 放到 `Frameworks`／`Resources` 並建立所需連結。DMG 腳本只檢查既有位置與 ad-hoc 簽章、以 ditto 保留結構、再封裝，不搬 EXE、不改 rpath、不替壞掉的簽章補救。

Mac ZIP 由 ditto 建立後才交給 artifacts，以保留 symbolic links、執行權限及資源資訊。Mac 基線為 macOS 15；沒有通過較舊實機測試前，不承諾相容較舊系統。ad-hoc 簽章不等於 Apple 公證。下載後若被擋，依「嘗試開啟 → 系統設定 → 隱私權與安全性 → 強制打開」操作；不要求停用系統保護。

## 手動 GitHub Actions

`.github/workflows/desktop-build.yml` 支援 `workflow_dispatch`，並以 `codex/desktop-app` 這個指定開發分支的 push 啟動首次跨平台驗證。新 workflow 尚未進入預設分支時，GitHub 不能由預設分支找到手動入口，因此使用這個限定分支觸發；不因其他分支 push 或 tag 自動執行。push 沒有手動輸入，明確預設 `require_seed=false`、`live_https=false`，只產無種子測試 ZIP，不讀取或上傳價格資料。

三個建置工作使用 `contents: read`，分別為 Windows x64、`macos-15` arm64、`macos-15-intel` x86_64；失敗互不取消。完整種子建置先執行單一 `seed` 工作，以 ID 下載並核對種子後，透過本次 run 的短期 artifact 交給三平台。

GitHub 草稿需要 push 存取權，因此只有手動完整建置的 `seed` 工作授予 `contents: write`；其腳本僅執行 GET，沒有發布或寫入 Release 的命令。2026-09-08 實際 CI 的唯讀權杖連直接 GET Release ID 都回 `403 Resource not accessible by integration`，所以不能只修改下載 URL。這採用 GitHub 內建、限該工作的 token，不加入個人 token。分支驗證不 merge、不建 tag、不建 Release。[GitHub 草稿可見性](https://docs.github.com/en/rest/releases/releases#list-releases)

- 預設 `require_seed=false`：只產明確標記的測試 ZIP。
- 正式含種子建置：`require_seed=true`，填版本化種子 Release tag 與 `manifest.json` 的預期 SHA-256。拒絕 `latest`／`seed-latest`；以雜湊固定實際內容，不依賴可變別名。
- `seed_release_id` 可填數字 Release ID，改用 Release／asset 的直接 GET API；仍核對 tag 與預期 manifest SHA-256。草稿請提供此 ID；ID 只決定下載來源，所需權限由上述獨立 seed 工作配置，不自動發布草稿。
- 種子下載使用該步驟暫時提供的 GitHub token。token 不寫入 manifest、不隨 bundle 發送；安裝後使用者不需 GitHub token。
- 選用 `live_https=true` 作真實來源連線檢查。

目前工作流只讀取已存在、可存取的 seed Release，不建立或上傳 Release 資產，也不建立應用程式 Release。種子中繼 artifact 留存 1 天，平台 ZIP／安裝檔、驗證記錄與 SHA-256 留存 14 天。正式發布前仍需下載後的乾淨帳號／同事 Mac 驗收。

## 依據

- [PyInstaller 多執行檔與 BUNDLE](https://pyinstaller.org/en/stable/spec-files.html#multipackage-bundles)：onedir 共用 COLLECT。
- [PyInstaller BUNDLE 官方實作](https://github.com/pyinstaller/pyinstaller/blob/v6.22.2/PyInstaller/building/osx.py)：EXECUTABLE 放 `Contents/MacOS`，資料與 binary 按 Apple bundle 規則分置。
- [PyInstaller Mac code signing](https://pyinstaller.org/en/stable/feature-notes.html#macos-binary-code-signing)：未提供 identity 時使用 ad-hoc。
- [Inno Setup per-user 權限](https://jrsoftware.org/ishelp/topic_setup_privilegesrequired.htm)及[解除安裝 RunOnceId](https://jrsoftware.org/ishelp/topic_runsection.htm)。
- [GitHub runner 清單](https://github.com/actions/runner-images)、[artifact 權限與壓縮限制](https://github.com/actions/upload-artifact)。

## 同版重封裝與內建更新（0.3.20 本機修改）

build-info.json 新增每次封裝唯一的 build_id、built_utc、source_sha256（程式與 assets）及 configuration_sha256（配置／遷移）。既有 full-seed-smoke.json 的 build 區會包含這些欄位；發行時應同時上傳安裝檔及相符的驗證報告，維持現有完整發行的六份檔案。公開 latest.json 包含相符的建置資訊、版本化下載 URL、大小與 SHA-256；缺少必要校驗碼時不自動安裝。

更新器固定使用 applehitmyhead-svg/MateriaRadar-Updates 的公開 stable manifest；先比較數字版本，再核對同版建置身分與 UTC 建立時間，避免重複安裝同一封裝或降回較舊封裝。歷史 Release 沒有可驗證建置資訊時，不由上傳日期推測同版更新。請勿手工沿用舊報告或舊 build_id 配上不同安裝檔。

Windows 安裝更新參數為 /MateriaRadarUpdate=1、/UpdateProcessId、/SILENT、/NORESTART、/DIR 與 /LANG。安裝程式最多等待發出請求的 PID 結束 30 秒，不終止其他程式；只有成功的這類更新才自動重新開啟 GUI。原本安裝與使用者資料保留規則不變。更新請求均為匿名，已不讀取原有 github-access.json，也不將使用者授權或偏好包含於安裝包。

設定功能的原始碼驗證先使用另一 AppId 與不可執行假 EXE 檢查 Inno 腳本；該測試安裝檔未執行或交付。後續已依使用者要求於 2026-10-13 13:22 以正式完整種子、原 AppId 和真正 Windows EXE 重新編譯，完成本機 dist/release-0.3.20 六份成品與桌面同名安裝檔覆蓋。實際軟體安裝及私人 GitHub 下載未執行，本次未發布 GitHub。驗證見 build/repack-0.3.20-settings-20261013/full-verification.json。


## 獨立公開更新通道（0.3.20）

終端使用者透過 applehitmyhead-svg/MateriaRadar-Updates 的 releases/latest/download/latest.json 讀取版本資訊，再從該公開 Repo 的版本化 Release 下載安裝檔。所有請求均匿名，沒有 GitHub API／權杖／私人授權讀取。HTTPS allowlist、固定 Repo／版本與檔名、SHA-256、大小、建置 ID、歷史防降版與安裝前 IngestLock 檢核保持有效。

已驗證的六份成品完成後，使用 packaging/public_channel.py --release-dir dist/release-0.3.20 產生第七份 latest.json。先上傳成品至草稿 Release、核對完整校驗碼與 metadata，再發佈相符的 manifest。通道生成工具與 schema 在公開 Repo 以 MIT 開放；程式原始碼推送至 MateriaRadar。

同版新封裝可使用唯一 v0.3.20-build.YYYYMMDD.BUILD_ID 標籤；manifest.version、安裝檔及應用程式版本仍是0.3.20。這避免改寫既有 Git 標籤或把不同建置的資產混在同一發行中。發布後必須匿名取得 latest.json 並下載校驗安裝檔，不能以維護者登入成功取代免權杖驗證。
