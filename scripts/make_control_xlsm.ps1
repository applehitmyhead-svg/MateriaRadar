# Regenerate docs\原物料價格一鍵更新.xlsm — the control workbook.
#
# Layout (2026-09-08 redesign, user request):
#   Row of two big buttons — 更新全套當日價格 | 更新全套當月價格 — each refreshes ALL books
#   (daily = --daily fast path skipping monthly customs sources; monthly = full incl. them).
#   Below, one row per book (BOOKS registry order): a 當日 shortcut (left column, under 全套當日)
#   and a 當月 shortcut (right column, under 全套當月), captioned with the book's label.
#
# Every button's macro shells bin\refresh.cmd with the matching args (`daily`, a book name,
# both, or neither) — the same launcher the per-book 更新價格 tabs use. One shared RunRefresh
# helper does close→shell→poll refresh.done→status; each button calls a thin no-arg wrapper.
#
# The button shapes + embedded macro are authored via Excel COM (Office required). The macro
# is INJECTED only when "Trust access to the VBA object model" is on; otherwise the workbook
# still ships every button and carries the macro source on a 巨集碼 sheet for a one-time paste.
#
# Run:  pwsh -NoProfile -ExecutionPolicy Bypass -File scripts\make_control_xlsm.ps1
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
$env:PYTHONIOENCODING = "utf-8"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$out  = Join-Path $repo "docs\原物料價格一鍵更新.xlsm"
$env:FEEDSTOCK_DOCS = Join-Path $repo "docs"

# Read the BOOKS registry: name|label|filename|has_monthly, in registry order (book-count-agnostic).
# has_monthly = the regenerated book workbook actually carries a 總覽(當月) sheet (i.e. it has
# monthly-cadence series); a book without one gets no 當月 shortcut below. REGENERATE the books
# first (feedstock export --book <name>) so the sheet check is current. Temp .py avoids -c quoting.
$pyTmp = Join-Path ([IO.Path]::GetTempPath()) "feedstock_books_hm.py"
@'
import os
from feedstock import catalogs
from openpyxl import load_workbook
docs = os.environ["FEEDSTOCK_DOCS"]
for b in catalogs.BOOKS:
    try:
        hm = 1 if "總覽(當月)" in load_workbook(os.path.join(docs, b.file_stem + ".xlsm"), read_only=True).sheetnames else 0
    except Exception:
        hm = 0
    print(f"{b.name}|{b.label}|{b.file_stem}.xlsm|{hm}")
'@ | Out-File $pyTmp -Encoding utf8
$rows = (& uv run --extra export python $pyTmp) 2>$null
Remove-Item $pyTmp -Force -ErrorAction SilentlyContinue
$books = @()
foreach ($ln in ($rows -split "`r?`n")) {
  $t = $ln.Trim(); if ($t -eq "" -or $t -notmatch "\|") { continue }
  $p = $t -split "\|"
  $books += [pscustomobject]@{ Name = $p[0]; Label = $p[1]; File = $p[2]
                               HasMonthly = ($p[3] -eq "1")
                               Pascal = $p[0].Substring(0,1).ToUpper() + $p[0].Substring(1) }
}
if (($books | Where-Object { -not $_.HasMonthly }).Count -eq $books.Count) {
  Write-Output "WARN: no book reports 總覽(當月); did you regenerate the books first?"
}
if ($books.Count -lt 1) { throw "failed to read BOOKS registry via uv run python" }
$bookCount = $books.Count
$bookCountCn = switch ($bookCount) { 1{"一"} 2{"兩"} 3{"三"} 4{"四"} 5{"五"} 6{"六"} 7{"七"} 8{"八"} 9{"九"} 10{"十"} default{"$bookCount"} }
$allBooks = ($books | ForEach-Object { $_.File }) -join ";"

# ---- VBA: shared helper + no-arg wrappers (2 全套 + 2 per book) ----
$wrappers = ""
foreach ($b in $books) {
  $wrappers += @"

Sub Refresh$($b.Pascal)Daily()
    RunRefresh "daily $($b.Name)", "$($b.File)"
End Sub
"@
  if ($b.HasMonthly) {
    $wrappers += @"

Sub Refresh$($b.Pascal)Monthly()
    RunRefresh "$($b.Name)", "$($b.File)"
End Sub
"@
  }
}

$vba = @"
Option Explicit

' Feedstock 一鍵更新控制檔（scripts\make_control_xlsm.ps1 依 BOOKS 註冊表產生；新增書只需在 BOOKS
' 加一筆並重跑該腳本，這裡不必手改）。每顆按鈕呼叫一個無參包裝子程序，包裝再呼叫共享的 RunRefresh：
'   全套當日 = RunRefresh("daily", 全部檔) → bin\refresh.cmd daily（--daily，略過月度海關來源）
'   全套當月 = RunRefresh("",     全部檔) → bin\refresh.cmd（含月度來源，可達半小時）
'   分書當日 = RunRefresh("daily <name>", 該書檔)；分書當月 = RunRefresh("<name>", 該書檔)
' RunRefresh 先關掉要重生的目錄（免檔案鎖），啟動 refresh.cmd，輪詢 bin\refresh.done 計時，完成提示。
Private Sub RunRefresh(ByVal cmdArgs As String, ByVal closeBooks As String)
    Dim repo As String, doneFlag As String, t As Double, i As Long, j As Long
    Dim books() As String
    repo = ThisWorkbook.Path & "\.."
    doneFlag = repo & "\bin\refresh.done"
    books = Split(closeBooks, ";")
    For i = Workbooks.Count To 1 Step -1
        For j = LBound(books) To UBound(books)
            If Workbooks(i).Name = books(j) Then
                Workbooks(i).Close SaveChanges:=False
                Exit For
            End If
        Next j
    Next i
    On Error Resume Next
    Kill doneFlag
    On Error GoTo 0
    Range("StatusCell").Value = "更新中… 啟動爬蟲（請看彈出的 cmd 視窗進度）"
    Shell "cmd /c """ & repo & "\bin\refresh.cmd"" " & cmdArgs, vbNormalFocus
    t = Timer
    Do While Len(Dir(doneFlag)) = 0
        Range("StatusCell").Value = "更新中… 已 " & Int(Timer - t) & " 秒"
        DoEvents
        Application.Wait Now + TimeSerial(0, 0, 1)
        If Timer - t > 1800 Then
            Range("StatusCell").Value = "逾時（30 分鐘），請看 cmd 視窗"
            MsgBox "更新逾時。請看 cmd 視窗是否卡住或關閉了。", vbExclamation, "Feedstock"
            Exit Sub
        End If
    Loop
    Range("StatusCell").Value = "OK 完成 " & Format(Now, "yyyy-mm-dd hh:nn")
End Sub

Sub RefreshAllDaily()
    RunRefresh "daily", "$allBooks"
End Sub

Sub RefreshAllMonthly()
    RunRefresh "", "$allBooks"
End Sub
$wrappers
"@

$xl = New-Object -ComObject Excel.Application
$xl.Visible = $false
$xl.DisplayAlerts = $false
$wb = $null
$vbaOk = $false
try {
  if (Test-Path $out) { Remove-Item $out -Force }
  $wb = $xl.Workbooks.Add()
  while ($wb.Worksheets.Count -gt 1) { $wb.Worksheets.Item($wb.Worksheets.Count).Delete() }
  $ws = $wb.Worksheets.Item(1)
  $ws.Name = "總覽"
  $ws.Range("A1").Value2 = "Feedstock 原物料價格 · 一鍵更新"
  $ws.Range("A1").Font.Size = 16; $ws.Range("A1").Font.Bold = $true
  $ws.Range("A3").Value2 = "狀態："
  $ws.Range("B3").Value2 = "尚未更新"
  $wb.Names.Add("StatusCell", '=總覽!$B$3') | Out-Null
  $ws.Columns.Item(1).ColumnWidth = 16
  $ws.Columns.Item(2).ColumnWidth = 46

  # --- two big "全套" buttons (columns headers for the per-book rows below) ---
  $col1 = 10; $col2 = 270; $w = 250
  $bDaily = $ws.Buttons().Add($col1, 66, $w, 42)
  $bDaily.Caption = "更新全套當日價格"; $bDaily.Name = "btnAllDaily"; $bDaily.OnAction = "RefreshAllDaily"
  $bDaily.Font.Size = 13; $bDaily.Font.Bold = $true
  $bMonthly = $ws.Buttons().Add($col2, 66, $w, 42)
  $bMonthly.Caption = "更新全套當月價格"; $bMonthly.Name = "btnAllMonthly"; $bMonthly.OnAction = "RefreshAllMonthly"
  $bMonthly.Font.Size = 13; $bMonthly.Font.Bold = $true

  # --- per-book shortcut rows: 當日 (left) | 當月 (right), captioned with the book label ---
  $top0 = 118; $h = 26; $step = 30
  for ($i = 0; $i -lt $books.Count; $i++) {
    $b = $books[$i]; $top = $top0 + $i * $step
    $d = $ws.Buttons().Add($col1, $top, $w, $h)
    $d.Caption = $b.Label; $d.Name = "btn$($b.Pascal)Daily"; $d.OnAction = "Refresh$($b.Pascal)Daily"
    $d.Font.Size = 10
    if ($b.HasMonthly) {                          # no 當月 shortcut for a book with no 總覽(當月)
      $m = $ws.Buttons().Add($col2, $top, $w, $h)
      $m.Caption = $b.Label; $m.Name = "btn$($b.Pascal)Monthly"; $m.OnAction = "Refresh$($b.Pascal)Monthly"
      $m.Font.Size = 10
    }
  }

  # --- instruction text below the buttons ---
  $noteRow = [int](($top0 + $books.Count * $step + 40) / 15) + 1
  $ws.Range("A$noteRow").Value2 = "上排兩顆＝一次刷新全部${bookCountCn}本（左當日／右當月）；下方每列一本：左＝當日捷徑；右＝當月捷徑（僅列於有月度來源的書：海關／World Bank／國統局旬報等；無月度來源的書不列當月，其總覽亦無當月分頁）。當日＝略過月度慢來源的快速更新；當月＝含月度來源的完整更新（可達半小時）。更新時會彈出 cmd 視窗顯示進度，跑完啟動器自動重開對應目錄。也可直接在各目錄最左『更新價格』分頁按藍色格。"
  $ws.Range("A$noteRow").WrapText = $true

  try {
    $vbp = $wb.VBProject
    if ($null -eq $vbp) { throw "VBProject is null (Trust access to VBA object model is OFF)" }
    $mod = $vbp.VBComponents.Add(1)   # 1 = vbext_ct_StdModule
    $mod.Name = "Refresh"
    $mod.CodeModule.AddFromString($vba)
    $vbaOk = $true
  } catch {
    Write-Output "VBA_INJECT_FAILED: $($_.Exception.Message)"
  }

  if (-not $vbaOk) {
    $cs = $wb.Worksheets.Add()
    $cs.Name = "巨集碼"
    $cs.Range("A1").Value2 = "一次性設定：把巨集貼進來，按鈕就會動"
    $cs.Range("A1").Font.Bold = $true; $cs.Range("A1").Font.Size = 13
    $cs.Range("A2").Value2 = "步驟：Alt+F11 → 插入(Insert) → 模組(Module) → 複製 B5 以下整段貼上 → Ctrl+S → 回總覽按按鈕。"
    $cs.Range("A3").Value2 = "（或在信任中心啟用『信任存取 VBA 專案物件模型』後重跑本腳本自動注入。）"
    $cs.Range("A4").Value2 = "↓ 複製 B 欄(B5 起)整段："
    $lines = [regex]::Split($vba, "\r?\n")
    $r = 5
    foreach ($ln in $lines) { $cs.Range("B$r").Value2 = $ln; $r++ }
    $cs.Columns.Item(1).ColumnWidth = 4
    $cs.Columns.Item(2).ColumnWidth = 90
    $ws.Range("A$($noteRow+2)").Value2 = "首次使用：見『巨集碼』分頁，把巨集貼進 VBA 一次即可（之後永久有效）。"
  }

  $wb.SaveAs($out, 52)   # 52 = xlOpenXMLWorkbookMacroEnabled (.xlsm)
  $btnCount = 2 + $books.Count + (@($books | Where-Object { $_.HasMonthly }).Count)
  Write-Output ("SAVED: $out  (vba_injected=" + $vbaOk + ", buttons=" + $btnCount + ")")
} catch {
  Write-Output "ERROR: $($_.Exception.Message)"
} finally {
  if ($wb) { $wb.Close($false) }
  $xl.Quit()
  [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($xl)
}
