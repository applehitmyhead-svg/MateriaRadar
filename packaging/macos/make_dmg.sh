#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "Usage: bash packaging/macos/make_dmg.sh APP VERSION ARCH OUTPUT_DIR" >&2
  exit 2
fi
app="$1"
version="$2"
arch="$3"
output="$4"
[[ "$(uname -s)" == "Darwin" ]] || { echo "Build DMGs on macOS." >&2; exit 2; }
[[ "$app" == /* && "$app" == *.app ]] || { echo "APP must be an absolute .app path." >&2; exit 2; }
[[ "$arch" == "arm64" || "$arch" == "x86_64" ]] || { echo "Unknown architecture." >&2; exit 2; }
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Invalid version." >&2; exit 2; }
[[ -x "$app/Contents/MacOS/Feedstock" && -x "$app/Contents/MacOS/feedstock-cli" ]] || {
  echo "Both executables must already be correctly placed by the PyInstaller spec." >&2; exit 2;
}
[[ -f "$app/Contents/Resources/seed/manifest.json" ]] || {
  echo "A complete seed is required. No-seed builds are test ZIPs only." >&2; exit 2;
}
[[ ! -e "$app/Contents/Resources/TEST-BUILD.txt" ]] || { echo "Test bundle rejected." >&2; exit 2; }

# PyInstaller performs ad-hoc signing while building the final BUNDLE. Verify that
# exact layout and signature; never relocate an EXE or paper over a broken signature.
codesign --verify --deep --strict --verbose=2 "$app"
mkdir -p "$output"
staging="$(mktemp -d "${TMPDIR:-/tmp}/feedstock-dmg.XXXXXXXX")"
cleanup() {
  # Only remove the unique staging directory allocated above.
  [[ -n "$staging" && "$staging" == "${TMPDIR:-/tmp}"/feedstock-dmg.* ]] && rm -rf -- "$staging"
}
trap cleanup EXIT
ditto "$app" "$staging/MateriaRadar.app"
codesign --verify --deep --strict "$staging/MateriaRadar.app"
ln -s /Applications "$staging/Applications"
cat > "$staging/安裝前請讀我.txt" <<'NOTICE'
將 MateriaRadar.app（原料海巡雷達）拖入 Applications 後再開啟。
此內部版本使用 ad-hoc 簽章，尚未經 Apple 公證。
若 macOS 阻擋，先嘗試開啟，再到「系統設定 → 隱私權與安全性 → 強制打開」。
請勿停用系統保護；公司管理的 Mac 請依公司允許的安裝方式操作。
首次啟動會匯入完整價格歷史；Excel 只用於開啟輸出的 .xlsx，無須巨集。
解除安裝前可在程式關閉背景排程；移除 App 不會刪除價格資料或 Excel。
NOTICE
hdiutil create -volname "MateriaRadar $version" -srcfolder "$staging" -format UDZO -ov \
  "$output/MateriaRadar-$version-macos-$arch.dmg"
