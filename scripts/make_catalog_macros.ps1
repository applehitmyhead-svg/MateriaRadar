# Regenerate src\feedstock\assets\catalog-macros.xlsm — the macro TEMPLATE that
# `feedstock export` embeds into every docs\*-price.xlsm it writes.
#
# openpyxl cannot author VBA, but it carries an existing vbaProject.bin verbatim when a
# workbook's `vba_archive` points at a macro-enabled zip (export._attach_macros). So the
# macro is authored ONCE here via Excel COM, committed as a small binary, and every
# generated catalog inherits it. Keep the template minimal:
#   - exactly one worksheet, codename forced to shRefresh — export gives its 更新價格 sheet
#     that codename so the document module in vbaProject.bin lines up with a real sheet.
#     (A zh-TW Excel defaults new sheets to 工作表1, and the event below compares codenames,
#     so the name must be ASCII and fixed here, not left to the locale.)
#   - no buttons / shapes / comments (openpyxl drops them) — the trigger is an in-workbook
#     hyperlink on the 更新價格 sheet, caught by Workbook_SheetFollowHyperlink below.
#
# Needs local Excel with Trust Center > Macro Settings > "Trust access to the VBA project
# object model" enabled (AccessVBOM=1). Without it the injection fails loudly — there is no
# paste-by-hand fallback for a template that must be byte-exact.
#
# Run:  pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\make_catalog_macros.ps1
$ErrorActionPreference = "Stop"
$repo   = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$outDir = Join-Path $repo "src\feedstock\assets"
if (-not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir | Out-Null }
$out = Join-Path $outDir "catalog-macros.xlsm"
if (Test-Path $out) { Remove-Item $out -Force }

# Book-count-agnostic fallback map: file_stem substring -> book name, from the BOOKS
# registry at script run time — the primary path is CatalogScope (feedstock export writes
# scope.name into every workbook, see export.py _finish); this VBA-side map is only the
# last-resort fallback when that name is missing (older workbook, hand-copied macro, etc.).
# The residual book (petrochem, prefixes=()) is the default/Else branch — every other book
# gets one ElseIf testing its file_stem (minus "-price") as a substring of the workbook
# name. A new book then needs no edit here: append one BOOKS entry and rerun this script.
$fallbackRows = (uv run python -c @'
from feedstock import catalogs
for b in catalogs.BOOKS:
    if b.prefixes:
        print(b.file_stem[:-len("-price")] + "\t" + b.name)
'@) | Where-Object { $_ -match "\t" }
if (-not $fallbackRows) { throw "failed to read BOOKS registry via uv run python" }
$fallbackLines = @()
$first = $true
foreach ($row in $fallbackRows) {
    $stem, $name = $row -split "`t", 2
    $kw = if ($first) { "If" } else { "ElseIf" }
    $fallbackLines += "        $kw InStr(1, ThisWorkbook.Name, ""$stem"", vbTextCompare) > 0 Then scope = ""$name"""
    $first = $false
}
$fallbackLines += "        Else"
$fallbackLines += "            scope = ""petrochem"""
$fallbackLines += "        End If"
$fallbackVba = ($fallbackLines -join "`r`n")

# Standard module "Refresh" — the one-click refresh, callable from any sheet event.
$moduleVba = @"
Option Explicit

' Feedstock 一鍵更新（目錄內建版）。更新價格分頁的兩個色格「▶ 更新當日價格」「▶ 更新當月價格」
' 是站內超連結，ThisWorkbook 的 Workbook_SheetFollowHyperlink 接到點擊後帶 mode 呼叫這裡：
'   mode = "daily" → 啟動器加 --daily（略過月度海關來源）；mode = "" → 本目錄全部序列
'   1. 由名稱 LauncherPath 取得 bin\refresh.cmd 絕對路徑、由 CatalogScope 取得本目錄範圍
'      （BOOKS 註冊表任一 book.name；feedstock export 寫入，缺名稱則由本檔檔名推算——
'      推算表由 scripts\make_catalog_macros.ps1 依 BOOKS 註冊表產生，新增書不必手動改這裡）
'   2. Shell 啟動它（可見 cmd 視窗：只抓本目錄序列 → 只重生本目錄 → 由啟動器只重開本目錄）
'   3. 只關閉本目錄（不存檔），讓 export 能覆寫本檔；其他目錄不動
Public Sub RefreshPrices(ByVal mode As String)
    Dim launcher As String, scope As String
    On Error Resume Next
    launcher = ThisWorkbook.Names("LauncherPath").RefersToRange.Value
    scope = ThisWorkbook.Names("CatalogScope").RefersToRange.Value
    On Error GoTo 0
    If Len(launcher) = 0 Then launcher = ThisWorkbook.Path & "\..\bin\refresh.cmd"
    If Len(scope) = 0 Then
$fallbackVba
    End If
    If Len(Dir(launcher)) = 0 Then
        MsgBox "找不到啟動器：" & launcher & vbCrLf & vbCrLf & _
               "請先在命令列執行：uv run feedstock button install", vbExclamation, "Feedstock"
        Exit Sub
    End If
    Shell "cmd /c """ & launcher & """ " & mode & " " & scope, vbNormalFocus
    ThisWorkbook.Close SaveChanges:=False
End Sub
"@

# ThisWorkbook document module — workbook-level event, so it never depends on which
# worksheet module Excel pairs with which sheet.
$thisWorkbookVba = @'

' 更新價格分頁（codename shRefresh）上的超連結被點擊 → 依按鈕名稱決定範圍後跑一鍵更新。
' BtnDaily / BtnAll 是 feedstock export 定義的名稱（指向兩個色格的錨點儲存格）。
Private Sub Workbook_SheetFollowHyperlink(ByVal Sh As Object, ByVal Target As Hyperlink)
    If Sh.CodeName <> "shRefresh" Then Exit Sub
    If Not Application.Intersect(Target.Range, ThisWorkbook.Names("BtnDaily").RefersToRange) Is Nothing Then
        RefreshPrices "daily"
    ElseIf Not Application.Intersect(Target.Range, ThisWorkbook.Names("BtnAll").RefersToRange) Is Nothing Then
        RefreshPrices ""
    End If
End Sub
'@

$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false
$xl.DisplayAlerts = $false
$wb = $null
try {
  $wb = $xl.Workbooks.Add()
  while ($wb.Worksheets.Count -gt 1) { $wb.Worksheets.Item($wb.Worksheets.Count).Delete() }
  $ws = $wb.Worksheets.Item(1)
  $ws.Range("A1").Value2 = "Feedstock macro template - feedstock export replaces every sheet; only the VBA project is reused."

  $vbp = $wb.VBProject
  if ($null -eq $vbp) { throw "VBProject is null (Trust access to VBA object model is OFF)" }
  # Worksheet.CodeName is read-only; the VBE exposes the writable one as "_CodeName".
  $vbp.VBComponents.Item($ws.CodeName).Properties.Item("_CodeName").Value = "shRefresh"
  $mod = $vbp.VBComponents.Add(1)   # 1 = vbext_ct_StdModule
  $mod.Name = "Refresh"
  $mod.CodeModule.AddFromString($moduleVba)
  $vbp.VBComponents.Item("ThisWorkbook").CodeModule.AddFromString($thisWorkbookVba)

  $wb.SaveAs($out, 52)   # 52 = xlOpenXMLWorkbookMacroEnabled (.xlsm)
  $names = @(); foreach ($c in $vbp.VBComponents) { $names += $c.Name }
  Write-Output ("SAVED: $out  sheet codename=" + $ws.CodeName + "  modules=" + ($names -join ", "))
} catch {
  Write-Output "ERROR: $($_.Exception.Message)"
  exit 1
} finally {
  if ($wb) { $wb.Close($false) }
  $xl.Quit()
  [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl)
}
