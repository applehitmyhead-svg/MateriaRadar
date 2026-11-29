"""Workbook presentation of the shared market snapshot, with native-price lineage."""
from __future__ import annotations

from datetime import date, timedelta
from math import ceil
from unicodedata import east_asian_width

from openpyxl import Workbook
from openpyxl.chart import Reference, ScatterChart, Series
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import catalogs, market, market_settings, product_identifiers
from .commodity_names import NAME_REFERENCE_URLS, display_names

SUMMARY_NAME = "原物料價格總表.xlsx"
NAVY, TEAL = "142B3B", "087F75"
PERCENT = '[Red]+0.00%;[Green]-0.00%;0.00%'


def _put(ws, row, column, value):
    cell = ws.cell(row, column, value)
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def _header(ws, title, columns, *, note=""):
    ws["A1"] = title
    ws["A1"].font = Font(name="Arial", size=17, bold=True, color=NAVY)
    ws["A2"] = note
    ws["A2"].font = Font(name="Arial", size=10, color="617583")
    for c, text in enumerate(columns, 1):
        _put(ws, 3, c, text)


def _style(ws, *, freeze="C4", percent_columns=()):
    max_row, max_column = ws.max_row, ws.max_column
    ws.freeze_panes = freeze
    ws.sheet_view.showGridLines = False
    ws.auto_filter.ref = f"A3:{get_column_letter(ws.max_column)}{max(ws.max_row, 3)}"
    ws.row_dimensions[1].height = 30
    ws.row_dimensions[2].height = 30
    ws.row_dimensions[3].height = 38
    for column in range(1, max_column + 1):
        h = ws.cell(3, column)
        h.fill = PatternFill("solid", fgColor=NAVY)
        h.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        h.alignment = Alignment(vertical="center", wrap_text=True)
        width = ws.column_dimensions[get_column_letter(column)].width
        ws.column_dimensions[get_column_letter(column)].width = max(width or 0, 17)
        if h.value in {"產品", "英文名稱", "商品", "產品／視角", "來源", "來源連結", "地區／條件"}:
            ws.column_dimensions[get_column_letter(column)].width = 30
        if h.value in {"產品", "英文名稱", "商品", "產品／視角"}:
            ws.column_dimensions[get_column_letter(column)].width = 40
        if h.value in {"原始序列", "換算依據", "來源連結"}:
            ws.column_dimensions[get_column_letter(column)].hidden = True
        if column in percent_columns:
            ws.column_dimensions[get_column_letter(column)].width = 24
        if h.value in {"序列代碼", "原始序列", "換算依據", "來源定位", "資料雜湊"}:
            ws.column_dimensions[get_column_letter(column)].width = 40
    for r in range(4, max_row + 1):
        ws.row_dimensions[r].height = 33
        for c in range(1, max_column + 1):
            cell = ws.cell(r, c)
            cell.fill = PatternFill("solid", fgColor="FFFFFF" if r % 2 == 0 else "F1F6F7")
            cell.font = Font(name="Arial", size=10, color=TEAL if cell.hyperlink else "223B49")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            heading = ws.cell(3, c).value
            if heading in {"產品", "英文名稱", "商品", "產品／視角"} and isinstance(cell.value, str):
                length = sum(2 if east_asian_width(ch) in {"W", "F"} else 1 for ch in cell.value)
                ws.row_dimensions[r].height = max(ws.row_dimensions[r].height, 8 + ceil(length / 36) * 14)
            if c in percent_columns:
                cell.number_format = PERCENT
            elif isinstance(cell.value, (float, int)) and cell.number_format == "General":
                cell.number_format = "#,##0.0000" if abs(cell.value) < 10 else "#,##0.00"
    for c in percent_columns:
        if ws.max_row >= 4:
            letter = get_column_letter(c)
            ws.conditional_formatting.add(f"{letter}4:{letter}{ws.max_row}", ColorScaleRule(
                start_type="min", start_color="E0EFE7", mid_type="num", mid_value=0,
                mid_color="FFFFFF", end_type="max", end_color="F9DDE0"))
    ws.print_options.horizontalCentered = True
    ws.print_title_rows = "1:3"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A3
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0


def _link(cell, url):
    if isinstance(url, str) and url.startswith(("https://", "http://")):
        cell.hyperlink = url


def _number(value):
    return float(value) if value is not None else None


def enrich_book(wb, data: market.MarketData, catalog: str, *, origins, key_of):
    """Keep existing category grids and identifiers; enrich exact overview quote dates."""
    scope = catalogs.book(catalog)
    code_to_local = {key_of(k): k for k in origins}
    relevant = [q for q in data.quotes() if q.series.industry == catalog]
    international = {"methanex", "comext"}
    extra = [q for q in relevant if q.series.series_id and
             (q.series.source in international or q.series.key.endswith("_eia") or q.series.config.get("market_reference"))]
    for q in extra:
        sheet_name = "總覽(當月)" if q.series.frequency == "M" else "總覽(季度)" if q.series.frequency == "Q" else "總覽(當日)"
        if sheet_name not in wb.sheetnames:
            template = wb["總覽(當日)"]
            ws = wb.create_sheet(sheet_name)
            _header(ws, f"Feedstock {scope.label} · {sheet_name}", [c.value for c in template[3]])
        ws = wb[sheet_name]
        headers = {c.value: c.column for c in ws[3]}
        key_col = headers["序列代碼"]
        if any(ws.cell(r, key_col).value == q.series.key for r in range(4, ws.max_row + 1)):
            continue
        p = q.latest
        usd, _ = data.fx(p) if p else (None, "")
        values = {"分類": "國際市場參考", "產品": q.series.names.chinese, "產品／視角": q.series.names.chinese,
                  "英文名稱": q.series.names.english, "品項": q.series.names.abbreviation,
                  "產地／條件": f"{market.label(market.REGIONS, q.series.region)} {q.series.basis}",
                  "序列代碼": q.series.key, "人民幣計價": _number(p.value) if p and p.currency == "CNY" else None,
                  "美金計價": _number(usd), "資料日期": p.display_day if p else None,
                  "最新日期": p.display_day if p else None, "來源": q.series.source}
        row = max(4, ws.max_row + 1)
        for c in range(1, ws.max_column + 1):
            header = ws.cell(3, c).value
            _put(ws, row, c, values.get(header))
            if header == "單位" and p:
                price_header = ws.cell(3, c - 1).value
                if price_header == "美金計價" and usd is not None:
                    ws.cell(row, c, "USD/" + p.unit.split("/", 1)[-1])
                elif price_header == "人民幣計價" and p.currency == "CNY":
                    ws.cell(row, c, p.unit)
    included = set()
    for ws in list(wb.worksheets):
        if not ws.title.startswith("總覽("):
            continue
        headers = {c.value: c.column for c in ws[3]}
        if "序列代碼" not in headers:
            continue
        # Retain the audited USD change column in place, with an explicit label.
        if "漲跌%" in headers:
            col = headers["漲跌%"]
            ws.cell(3, col, "較上次報價％（美元）")
            ws.column_dimensions[get_column_letter(col)].hidden = True
        first = ws.max_column + 1
        additions = ("價格類型", "更新狀態", "較上次報價％（原幣）", "比較日期（原幣）",
                     "原幣價格", "原始單位", "原始序列", "有效期間至", "換算依據", "資料取得時間")
        for c, heading in enumerate(additions, first):
            _put(ws, 3, c, heading)
        for row in range(4, ws.max_row + 1):
            code = ws.cell(row, headers["序列代碼"]).value
            if code not in data.series:
                continue
            included.add(code)
            day = ws.cell(row, headers.get("資料日期", headers.get("最新日期"))).value
            local = code_to_local.get(code)
            origin = origins.get(local, {}).get(day) if local else None
            actual = (origin if "." in origin else key_of(origin)) if origin else code
            if actual == "tw.event.lpg_industrial_cpc":
                actual = code
            q = data.quote(code)
            # Use the row's editable captions first, including EN_OVERRIDE, then
            # expand only incomplete names. FAMILY remains an editable metadata
            # mapping; its legacy group label is not a product abbreviation.
            product_column = headers.get("產品", headers.get("產品／視角"))
            names = display_names(code, str(ws.cell(row, product_column).value or q.series.name),
                                  str(ws.cell(row, headers["英文名稱"]).value or q.series.english),
                                  q.series.grade)
            _put(ws, row, product_column, names.chinese)
            _put(ws, row, headers["英文名稱"], names.english)
            _put(ws, row, headers["品項"], names.abbreviation)
            pp = data.history(actual, str(day), str(day), merged=False) if day and actual in data.series else []
            p = pp[-1] if pp else q.latest
            # Previous is taken from the same approved merged history as the chart.
            prev = q.previous
            exact = market.Quote(q.series, p, prev, q.state)
            _, fx = data.fx(p) if p else (None, "")
            values = (market.label(market.QUOTE_TYPES, q.series.quote_type),
                      market.label(market.STATES, q.state),
                      _number(exact.change_pct / 100) if exact.change_pct is not None else None,
                      prev.display_day if prev else None, _number(p.value) if p else None,
                      p.unit if p else None, p.key if p else None, p.valid_through if p else None,
                      fx, p.known_from if p else None)
            for c, value in enumerate(values, first):
                _put(ws, row, c, value)
            if p and "來源" in headers:
                _link(ws.cell(row, headers["來源"]), p.confirmation_url or p.source_url)
        ws["A1"] = f"Feedstock {scope.label} · {ws.title} · 原始報價單位"
        ws["A2"] = f"資料快照 {data.snapshot_id} · 漲跌預設比較原幣上次報價；月度／季度資料不補成日價。"
        _style(ws, freeze="D4", percent_columns=(first + 2,))
    book_quotes = [data.quote(k) for k in sorted(included)]
    source_sheet(wb.create_sheet("來源與更新"), data, book_quotes)
    comparison_sheet(wb.create_sheet("走勢比較"), data, allowed=included)
    if catalog == "petrochem":
        material_history_sheet(wb.create_sheet("材料完整歷史"), data)
    if "說明" in wb:
        notes = wb["說明"]
        row = notes.max_row + 2
        lines = ["商品欄使用完整中文／英文名稱；品項欄使用英文縮寫、化學式或常用短名，保留牌號與報價條件。"]
        lines.extend("名稱參考：" + url for url in NAME_REFERENCE_URLS.get(catalog, ()))
        for i, line in enumerate(lines, row):
            cell = _put(notes, i, 1, line)
            cell.font = Font(name="Arial", size=10, color=NAVY)
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            notes.row_dimensions[i].height = 32



MATERIAL_HISTORY_KEYS = (
    "cn.spot.phenolic_resin_2123_chengfeng_sci",
    "cn.spot.phenolic_resin_2123_chengfeng_oilchem",
    "cn.spot.carbon_fiber_t700_12k_guotai",
    "cn.spot.dcpd_98_chuanheyuan_cb",
    "cn.spot.dcpd_98_hengjiu_cb",
    "cn.spot.ma", "cn.spot.pa",
)


def material_history_sheet(ws, data):
    """Actual full-history quotes for the five requested materials, without carry.

    Keep supplier series and monthly point keys separate, even on a shared day.
    The main catalogue keeps its regular 400-day grid; this sheet is not capped.
    """
    headings = ("產品", "英文名稱", "品項", "報價日期", "報價期間", "價格", "單位",
                "價格類型", "來源", "地區／條件", "原始序列", "來源連結")
    _header(ws, "五項材料 · 完整歷史報價", headings,
            note=f"資料快照 {data.snapshot_id} · 僅列實際報價；不同廠商與日／月資料分列，不補造缺價。")
    for key in MATERIAL_HISTORY_KEYS:
        series = data.series.get(key)
        if series is None:
            continue
        rows = data.conn.execute("""
            SELECT o.obs_date,o.point_key,o.value_num,v.unit,f.url_redacted
            FROM observation o JOIN series_version v USING(sv_id)
            JOIN fetch f ON f.fetch_id=o.known_from_fetch
            WHERE o.series_id=? AND o.status='ok' AND o.known_to_utc IS NULL
            ORDER BY o.obs_date DESC,o.point_key
        """, (series.series_id,))
        for day, period, price, unit, url in rows:
            values = (series.names.chinese, series.names.english, series.names.abbreviation,
                      day, period or "日報價", price, unit.replace("TWD", "NTD"),
                      market.label(market.QUOTE_TYPES, series.quote_type),
                      market.label(market.SOURCE_NAMES, series.source), series.basis, key, url)
            row = ws.max_row + 1
            for column, value in enumerate(values, 1):
                _put(ws, row, column, value)
            _link(ws.cell(row, 9), url)
            _link(ws.cell(row, 12), url)
    _style(ws, freeze="D4")
    ws.column_dimensions["D"].width = 15
    ws.column_dimensions["E"].width = 16
    ws.column_dimensions["H"].width = 20
    ws.column_dimensions["J"].width = 36


def source_sheet(ws, data, quotes):
    headings = ("產品", "序列代碼", "來源", "價格類型", "報價日期", "原幣價格", "原始單位",
                "頻率", "有效期間至", "更新狀態", "最近成功抓取", "最近嘗試", "來源連結", "狀態說明")
    _header(ws, "來源與更新", headings, note=f"資料快照 {data.snapshot_id} · 成功抓取不代表來源今天發布新價。")
    for q in quotes:
        s, p = q.series, q.latest
        values = (s.names.english, s.key, market.label(market.SOURCE_NAMES, q.source), market.label(market.QUOTE_TYPES, s.quote_type),
                  p.display_day if p else None, _number(p.value) if p else None, p.unit if p else None,
                  s.frequency, p.valid_through if p else None, market.label(market.STATES, q.state),
                  s.last_success, s.last_attempt, (p.confirmation_url or p.source_url) if p else s.config.get("source_homepage", ""), s.error)
        row = max(4, ws.max_row + 1)
        for c, value in enumerate(values, 1):
            _put(ws, row, c, value)
        _link(ws.cell(row, 13), values[12])
    _style(ws)
    ws.column_dimensions["B"].hidden = True
    ws.column_dimensions["N"].width = 60


def comparison_sheet(ws, data, *, allowed=None):
    prefs = market_settings.load_for_display()
    presets = [p for p in prefs.comparisons if allowed is None or set(p.keys).issubset(allowed)]
    _header(ws, "走勢比較", ("比較組合", "顯示方式", "期間", "各序列起點日期", "狀態"),
            note="於桌面程式儲存比較組合後重建報表；每項首筆實際報價＝100，起點日期可能不同；不補成每日報價。")
    if not presets:
        ws["A4"] = "尚未儲存比較組合"
        _style(ws)
        return
    for i, preset in enumerate(presets):
        start = preset.start or (data.today - timedelta(days=preset.days)).isoformat()
        end = preset.end or data.today.isoformat()
        row = 4 + i * 19
        try:
            result = market.compare(data, list(preset.keys), start, end, preset.mode)
            bases = "\n".join(f"{i + 1}. {market.label(market.REGIONS, data.series[k].region, 'en')}: {day}"
                              for i, (k, day) in enumerate(result.base_dates.items()))
            status = f"完成 {len(result.series)}/{len(preset.keys)}"
            if result.unavailable:
                status += " · 部分序列無可繪製報價"
            if result.native_fallback:
                status += " · 單位／幣別不同，自動使用起點＝100"
            cells = (preset.name, "起點＝100" if result.mode == "indexed" else "原價走勢", f"{start} ~ {end}", bases, status)
            for c, value in enumerate(cells, 1):
                _put(ws, row, c, value)
            if not result.series:
                continue
            chart = ScatterChart()
            chart.title = preset.name
            chart.style = 13
            chart.x_axis.title = "Date"
            chart.x_axis.axPos = "b"
            chart.x_axis.numFmt = "yyyy-mm"
            chart.y_axis.axPos = "l"
            chart.y_axis.numFmt = "0.0"
            chart.visible_cells_only = False
            chart.y_axis.title = "Start = 100" if result.mode == "indexed" else next(iter(result.series.values()))[0][0].unit
            chart.width, chart.height = 24, 10
            chart.scatterStyle = "lineMarker"
            # Separate x/y ranges preserve real dates and do not interpolate missing data.
            data_sheet = ws.parent.create_sheet(f"比較資料{len(ws.parent.worksheets)}")
            data_sheet.sheet_state = "hidden"
            for j, (key, points) in enumerate(result.series.items()):
                xcol = j * 2 + 1
                _put(data_sheet, 1, xcol, "Date")
                s = data.series[key]
                _put(data_sheet, 1, xcol + 1, f"{j + 1}. {s.names.english} · {market.label(market.REGIONS, s.region, 'en')} · {market.label(market.SOURCE_NAMES, s.source, 'en')}")
                for n, (p, value) in enumerate(points, 2):
                    data_sheet.cell(n, xcol, date.fromisoformat(p.day)).number_format = "yyyy-mm-dd"
                    data_sheet.cell(n, xcol + 1, float(value))
                x = Reference(data_sheet, min_col=xcol, min_row=2, max_row=len(points) + 1)
                y = Reference(data_sheet, min_col=xcol + 1, min_row=1, max_row=len(points) + 1)
                series = Series(y, x, title_from_data=True)
                series.marker.symbol = "circle"
                series.marker.size = 4
                series.graphicalProperties.line.solidFill = ("087F75", "2563A6", "CE8330", "8953A6")[j]
                chart.series.append(series)
            ws.add_chart(chart, f"A{row + 1}")
        except (ValueError, KeyError) as exc:
            _put(ws, row, 1, preset.name)
            _put(ws, row, 5, str(exc))
    _style(ws)
    for i, preset in enumerate(presets):
        ws.row_dimensions[4 + i * 19].height = max(42, len(preset.keys) * 17)
    for column, width in (("A", 30), ("B", 18), ("C", 30), ("D", 40), ("E", 45)):
        ws.column_dimensions[column].width = width
    ws.auto_filter.ref = None


IDENTIFIER_SHEET = "產品識別碼"


def identifier_sheet(ws, entries):
    """Reference codes for every quote, without modifying observations or currencies."""
    _header(ws, "產品識別碼 · HS／CCC／CAS／UN", (
        "產業", "商品中文名稱", "商品英文名稱", "品項",
        "HS CODE（國際 6 碼）", "CCC（台灣 11 碼）", "CAS", "UN 號碼",
        "適用條件／核對狀態", "HS 分類來源", "CCC 分類來源", "CAS／UN 來源",
        "查核日期", "序列代碼", "查核連結（完整）"),
        note="依產品成分、濃度與形態對應；「無」為已核實無 UN 號；「依規格確認」與「待確認」請見適用條件及查核來源。")
    for entry in entries:
        if ".fx." in entry["key"]:
            continue
        codes = product_identifiers.lookup(
            entry["key"], entry["chinese"], entry["english"])
        hs_url = codes.hs_sources[0] if codes.hs_sources else ""
        ccc_url = codes.ccc_sources[0] if codes.ccc_sources else ""
        identity_urls = (*codes.transport_sources, *codes.identity_sources)
        identity_url = next(iter(identity_urls), "")
        references = "\n".join(dict.fromkeys(
            (*codes.hs_sources, *codes.ccc_sources, *identity_urls)))
        status = codes.description()
        if not codes.transport_reviewed_on and not codes.un:
            reason = ("參考 SDS 列為非危險品運輸。" if codes.transport_status == "non_dangerous"
                      else "運輸 UN 待相應規格 SDS 確認。")
            if reason not in status and (codes.transport_status == "non_dangerous" or "UN" not in status):
                status = (status + " " + reason).strip()
        values = (
            entry["industry"], entry["chinese"], entry["english"], entry["item"],
            codes.text("hs"), codes.text("ccc"), codes.text("cas"), codes.transport_display(),
            status, "分類查核" if hs_url else "", "官方 CCC" if ccc_url else "",
            "識別查核" if identity_url else "", max(codes.reviewed_on, codes.transport_reviewed_on),
            entry["key"], references)
        row = ws.max_row + 1
        for column, value in enumerate(values, 1):
            _put(ws, row, column, value)
        for column, url in ((10, hs_url), (11, ccc_url), (12, identity_url)):
            _link(ws.cell(row, column), url)
    _style(ws, freeze="E4")
    widths = {1: 15, 2: 32, 3: 44, 4: 15, 5: 19, 6: 24,
              7: 27, 8: 15, 9: 62, 10: 16, 11: 16, 12: 16, 13: 16}
    for column, width in widths.items():
        ws.column_dimensions[get_column_letter(column)].width = width
    ws.column_dimensions["N"].hidden = True
    ws.column_dimensions["O"].hidden = True
    ws.print_area = f"A1:M{max(ws.max_row, 3)}"
    for row in ws.iter_rows(min_row=4):
        for cell in row[4:8]:
            cell.number_format = "@"
        # Long classifications and conditions stay visible; never shrink the font.
        height = 36
        for cell in row[:13]:
            if not isinstance(cell.value, str):
                continue
            width = widths[cell.column]
            length = sum(2 if east_asian_width(c) in {"W", "F"} else 1 for c in cell.value)
            height = max(height, 10 + ceil(length / max(width - 2, 1)) * 14)
        ws.row_dimensions[row[0].row].height = height


def build_summary(data: market.MarketData, path, *, window_days=400):
    wb = Workbook()
    ws = wb.active
    ws.title = "跨產業總覽"
    columns = ("產業", "產品", "品項", "地區／條件", "價格類型", "原幣價格", "原始單位",
               "美金計價", "單位", "報價日期", "頻率", "較上次報價％（原幣）", "比較日期",
               "更新狀態", "來源", "來源連結", "序列代碼", "換算依據", "有效期間至")
    _header(ws, "原物料價格總表 · 跨產業總覽", columns,
            note=f"資料快照 {data.snapshot_id} · {data.today} · 七大產業 · 原幣與原始單位 · 完整歷史保存在本機資料庫")
    quotes = data.quotes()
    for q in sorted(quotes, key=lambda q: (market.INDUSTRY_ORDER.index(q.series.industry), q.series.names.english, q.series.key)):
        s, p = q.series, q.latest
        usd, fx = data.fx(p) if p else (None, "")
        vals = (catalogs.book(s.industry).label, s.names.english, s.names.abbreviation,
                f"{market.label(market.REGIONS, s.region)} {s.basis}", market.label(market.QUOTE_TYPES, s.quote_type),
                _number(p.value) if p else None, p.unit if p else None, _number(usd),
                "USD/" + p.unit.split("/", 1)[-1] if p and usd is not None else None,
                p.display_day if p else None, s.frequency, _number(q.change_pct / 100) if q.change_pct is not None else None,
                q.previous.display_day if q.previous else None, market.label(market.STATES, q.state), market.label(market.SOURCE_NAMES, q.source),
                (p.confirmation_url or p.source_url) if p else s.config.get("source_homepage", ""), s.key, fx,
                p.valid_through if p else None)
        row = max(4, ws.max_row + 1)
        for c, value in enumerate(vals, 1):
            _put(ws, row, c, value)
        _link(ws.cell(row, 15), vals[15])
        _link(ws.cell(row, 16), vals[15])
    _style(ws, percent_columns=(12,))
    ws.column_dimensions["Q"].hidden = True
    movers = wb.create_sheet("關注與漲跌")
    _header(movers, "關注與漲跌", ("收藏", "頻率分組", "產品", "原幣價格", "單位", "報價日期", "較上次報價％（原幣）", "比較日期", "來源", "序列代碼"),
            note="先列收藏；其餘依同一頻率分組及漲跌排序，不混排月價與日價。")
    favorite_keys = set(market_settings.load_for_display().favorites)
    ranked = sorted(quotes, key=lambda q: (q.series.key not in favorite_keys, q.series.frequency,
                    q.change_pct is None, -(q.change_pct or 0)))
    for q in ranked:
        p = q.latest
        if q.change_pct is None and q.series.key not in favorite_keys:
            continue
        vals = ("★" if q.series.key in favorite_keys else "", q.series.frequency, q.series.names.english,
                _number(p.value) if p else None, p.unit if p else None, p.display_day if p else None,
                _number(q.change_pct / 100) if q.change_pct is not None else None,
                q.previous.display_day if q.previous else None, market.label(market.SOURCE_NAMES, q.source), q.series.key)
        row = max(4, movers.max_row + 1)
        for c, value in enumerate(vals, 1):
            _put(movers, row, c, value)
    _style(movers, percent_columns=(7,))
    comparison_sheet(wb.create_sheet("比較圖表"), data)
    detail = wb.create_sheet("資料明細與來源")
    _header(detail, "資料明細與來源", ("產業", "產品", "序列代碼", "報價日期", "原幣價格", "原始單位", "頻率", "價格類型", "原始序列", "報價點／合約", "修訂版", "資料取得時間", "來源連結", "來源定位", "資料雜湊", "換算依據"),
            note=f"資料快照 {data.snapshot_id} · 最近 {window_days} 日實際觀測；原始序列保留歷史回填的供應來源。")
    start = (data.today - timedelta(days=window_days)).isoformat()
    detail_row = 4
    for q in quotes:
        for p in data.history(q.series.key, start, data.today.isoformat()):
            _, fx = data.fx(p)
            vals = (catalogs.book(q.series.industry).label, q.series.names.english, q.series.key, p.day,
                    float(p.value), p.unit, p.frequency, market.label(market.QUOTE_TYPES, q.series.quote_type),
                    p.key, p.point_key, p.revision, p.known_from, p.source_url, p.locator, p.blob_sha256, fx)
            for c, value in enumerate(vals, 1):
                _put(detail, detail_row, c, value)
            # All original URLs remain in the cells. Links on the latest overview
            # avoid tens of thousands of duplicate Excel hyperlink relationships.
            detail_row += 1
    _style(detail, freeze="D4")
    identifier_sheet(wb.create_sheet(IDENTIFIER_SHEET), (
        {"key": q.series.key, "industry": catalogs.book(q.series.industry).label,
         "chinese": q.series.names.chinese, "english": q.series.names.english,
         "item": q.series.names.abbreviation}
        for q in quotes))
    wb.save(path)
    wb.close()
