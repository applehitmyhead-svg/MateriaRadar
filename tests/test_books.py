"""S0 registry invariants over `catalogs.BOOKS` / `books.<name>` (acceptance item 7).

Parametrised so a fourth book's registration automatically gets the same checks — the
whole point of the S0 refactor is that a new book costs one books/<name>.py module + one
toml + one line in catalogs.BOOKS, with no separate test to write."""

from __future__ import annotations

from collections import defaultdict

import pytest

from feedstock import catalogs

pytest.importorskip("openpyxl")

from feedstock import books, config, export

_NO_PUBLISHER_WORDS = ("卓創", "金投", "生意社", "隆众", "國統局", "百川")


@pytest.mark.parametrize("mod", books.BOOKS, ids=lambda m: m.SCOPE.name)
def test_tree_and_fill_are_disjoint_and_fills_point_at_tree_spines(mod):
    """Every fill key is NOT itself a tree column, and every fill spine (dict key) IS one —
    a fill exists only to be merged into its spine's continuous column, never to appear as
    its own column too."""
    view = mod.VIEW
    tree_keys = {k for _, ks in (view.tree + view.sheet_only) for k in ks}
    fill_keys = {f for fills in view.history_fill.values() for f in fills}
    assert tree_keys.isdisjoint(fill_keys), f"{mod.SCOPE.name}: fill(s) also a tree column: " \
        f"{tree_keys & fill_keys}"
    for spine in view.history_fill:
        assert spine in tree_keys, f"{mod.SCOPE.name}: fill spine {spine!r} is not a tree column"


@pytest.mark.parametrize("mod", books.BOOKS, ids=lambda m: m.SCOPE.name)
def test_fut_is_a_subset_of_the_tree(mod):
    """SCOPE.fut (multi-contract futures collapsed via _near_month) never orphans a key not
    actually drawn on this book's sheets."""
    view = mod.VIEW
    tree_keys = {k for _, ks in (view.tree + view.sheet_only) for k in ks}
    for k in mod.SCOPE.fut:
        assert k in tree_keys, f"{mod.SCOPE.name}: fut key {k!r} not on the tree"


@pytest.mark.parametrize("mod", books.BOOKS, ids=lambda m: m.SCOPE.name)
def test_shared_keys_are_actually_used(mod):
    """A key listed in SCOPE.shared earns its place: either it is one of this book's own
    tree columns, or it backs one as a fill."""
    view = mod.VIEW
    tree_keys = {k for _, ks in (view.tree + view.sheet_only) for k in ks}
    fill_keys = {f for fills in view.history_fill.values() for f in fills}
    for k in mod.SCOPE.shared:
        assert k in tree_keys or k in fill_keys, \
            f"{mod.SCOPE.name}: shared key {k!r} unused in TREE or HISTORY_FILL"


@pytest.mark.parametrize("mod", [m for m in books.BOOKS if m.SCOPE.name != "petrochem"],
                        ids=lambda m: m.SCOPE.name)
def test_every_tree_key_has_a_short_label(mod):
    """Every non-residual book's tree key resolves to a SHORT label (or export._short's
    display-name fallback would apply — but every current key is listed explicitly)."""
    view = mod.VIEW
    for _, keys in view.tree + view.sheet_only:
        for k in keys:
            assert k in view.short, f"{mod.SCOPE.name}: {k!r} missing a SHORT label"


def test_residual_book_excludes_every_other_prefix():
    """catalogs.scope_keys(petrochem-scope, ...) never admits a key claimed by another
    book's prefix — the residual-book rule the plan calls for, exercised generically over
    BOOKS rather than hand-listing "grease."/"coal." (a fourth book's prefix is covered for
    free)."""
    other_prefixes = [p for b in catalogs.BOOKS if b.prefixes for p in b.prefixes]
    assert other_prefixes, "expected at least one non-residual book"
    keys = ["cn.spot.naphtha", *(p + "x" for p in other_prefixes), "intl.fx.usdcny"]
    petrochem = catalogs.scope_keys(catalogs.book("petrochem"), keys)
    for p in other_prefixes:
        assert not any(k.startswith(p) for k in petrochem), \
            f"petrochem scope leaked a {p!r}-prefixed key"
    assert "cn.spot.naphtha" in petrochem and "intl.fx.usdcny" in petrochem


@pytest.mark.parametrize("mod", [m for m in books.BOOKS if m.SCOPE.name != "petrochem"],
                        ids=lambda m: m.SCOPE.name)
def test_basis_never_names_the_publisher(mod):
    """_basis()'s 產地／條件 output is place + Incoterm/venue, never the reporting agency —
    the catalog-label convention (memory: catalog-label-convention.md), checked over every
    tree key of every non-residual book."""
    view = mod.VIEW
    for _, keys in view.tree + view.sheet_only:
        for k in keys:
            basis = export._basis(k, view.short.get(k, k), view.short)
            for word in _NO_PUBLISHER_WORDS:
                assert word not in basis, f"{mod.SCOPE.name}: _basis({k!r}) = {basis!r} names a publisher"


def test_launcher_has_a_branch_per_book():
    """bin\\refresh.cmd's argument-matching loop and per-book reopen branch are generated
    by iterating catalogs.BOOKS — every registered book gets a branch, in order."""
    from pathlib import Path

    from feedstock import schedule_win

    text = schedule_win.render_refresh_cmd(r"C:\uv.exe", Path(r"C:\repo"))
    for b in catalogs.BOOKS:
        assert f'if /i "%%a"=="{b.name}" set "CAT={b.name}"' in text
        assert f'if "%CAT%"=="{b.name}" set "TARGET={b.label} {b.file_stem}"' in text
        assert f'if "%CAT%"=="{b.name}" start "" "' in text


def test_refresh_cmd_render_matches_s3_s6_snapshot():
    """Acceptance (c): bin\\refresh.cmd's rendered text is byte-identical to this snapshot,
    re-taken after S3-S6 registered the four new books (chloralkali/fertilizer/battery/
    inorganic) — BOOKS-driven generation must reproduce it exactly, not merely 'equivalent'.
    The launcher now has seven book branches (was three pre-S3)."""
    from pathlib import Path

    from feedstock import schedule_win

    text = schedule_win.render_refresh_cmd(r"C:\uv.exe", Path(r"C:\repo"))
    assert text == (
        "@echo off\r\n"
        "rem Generated by `feedstock button install` - edit the generator, not this file.\r\n"
        "chcp 65001 >nul\r\n"
        "set PYTHONUTF8=1\r\n"
        'set "MODE="\r\n'
        'set "CAT="\r\n'
        "for %%a in (%*) do (\r\n"
        '  if /i "%%a"=="daily" set "MODE=daily"\r\n'
        '  if /i "%%a"=="petrochem" set "CAT=petrochem"\r\n'
        '  if /i "%%a"=="grease" set "CAT=grease"\r\n'
        '  if /i "%%a"=="coalchem" set "CAT=coalchem"\r\n'
        '  if /i "%%a"=="chloralkali" set "CAT=chloralkali"\r\n'
        '  if /i "%%a"=="fertilizer" set "CAT=fertilizer"\r\n'
        '  if /i "%%a"=="battery" set "CAT=battery"\r\n'
        '  if /i "%%a"=="inorganic" set "CAT=inorganic"\r\n'
        ")\r\n"
        'set "FLAGS="\r\n'
        'if "%MODE%"=="daily" set "FLAGS=--daily"\r\n'
        'if not "%CAT%"=="" set "FLAGS=%FLAGS% --catalog %CAT%"\r\n'
        'set "LABEL=日常更新價格（含到期月度來源；略過剛已成功檢查的來源）"\r\n'
        'if "%MODE%"=="daily" set "LABEL=日常更新價格（略過剛已成功檢查的來源）"\r\n'
        'set "TARGET=7份目錄"\r\n'
        'if "%CAT%"=="petrochem" set "TARGET=石油化學 petrochem-price"\r\n'
        'if "%CAT%"=="grease" set "TARGET=油脂化工 oleochem-price"\r\n'
        'if "%CAT%"=="coalchem" set "TARGET=煤化工 coalchem-price"\r\n'
        'if "%CAT%"=="chloralkali" set "TARGET=氯鹼氟矽 chloralkali-price"\r\n'
        'if "%CAT%"=="fertilizer" set "TARGET=化肥農化 fertilizer-price"\r\n'
        'if "%CAT%"=="battery" set "TARGET=鋰電光伏 battery-price"\r\n'
        'if "%CAT%"=="inorganic" set "TARGET=無機鹽氣體 inorganic-price"\r\n'
        "title Feedstock %LABEL% - %TARGET%\r\n"
        'cd /d "C:\\repo"\r\n'
        'set "LOGDIR=%LOCALAPPDATA%\\Feedstock\\logs"\r\n'
        'if not exist "%LOGDIR%" mkdir "%LOGDIR%"\r\n'
        'set "LOGFILE=%LOGDIR%\\refresh.log"\r\n'
        'set "DONE=%~dp0refresh.done"\r\n'
        'if exist "%DONE%" del "%DONE%"\r\n'
        'echo [%DATE% %TIME%] refresh starting [%MODE% %CAT%] >> "%LOGFILE%"\r\n'
        "echo === %LABEL%：%TARGET% ===\r\n"
        "echo === 每個序列完成印一行；請勿關閉本視窗，關掉就等於中止更新 ===\r\n"
        '"C:\\uv.exe" run --with openpyxl --with opencc-python-reimplemented feedstock refresh %FLAGS%\r\n'
        'set "RC=%ERRORLEVEL%"\r\n'
        'echo [%DATE% %TIME%] exit %RC% >> "%LOGFILE%"\r\n'
        'echo done > "%DONE%"\r\n'
        'if not "%RC%"=="0" (\r\n'
        '  echo === 失敗（exit %RC%）：請看上方訊息；日誌 %LOGFILE% ===\r\n'
        "  pause\r\n"
        ")\r\n"
        'if "%CAT%"=="" (\r\n'
        '  start "" "C:\\repo\\docs\\petrochem-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\oleochem-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\coalchem-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\chloralkali-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\fertilizer-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\battery-price.xlsm"\r\n'
        '  start "" "C:\\repo\\docs\\inorganic-price.xlsm"\r\n'
        ")\r\n"
        'if "%CAT%"=="petrochem" start "" "C:\\repo\\docs\\petrochem-price.xlsm"\r\n'
        'if "%CAT%"=="grease" start "" "C:\\repo\\docs\\oleochem-price.xlsm"\r\n'
        'if "%CAT%"=="coalchem" start "" "C:\\repo\\docs\\coalchem-price.xlsm"\r\n'
        'if "%CAT%"=="chloralkali" start "" "C:\\repo\\docs\\chloralkali-price.xlsm"\r\n'
        'if "%CAT%"=="fertilizer" start "" "C:\\repo\\docs\\fertilizer-price.xlsm"\r\n'
        'if "%CAT%"=="battery" start "" "C:\\repo\\docs\\battery-price.xlsm"\r\n'
        'if "%CAT%"=="inorganic" start "" "C:\\repo\\docs\\inorganic-price.xlsm"\r\n'
        "echo === 完成（exit %RC%）。已重新開啟 %TARGET%，本視窗 3 秒後關閉 ===\r\n"
        "timeout /t 3 >nul\r\n"
    )


def test_catalog_specs_derived_from_books_matches_fixture_rules():
    """Acceptance (d): `cli._catalog_specs` (now `catalogs.scope_keys` over `catalogs.BOOKS`)
    reproduces the pre-S0 hand-written rule on a fixture spec list, for the three original
    books — this rule is a fixed historical fixture (no chlor./fert./batt./inorg. keys in
    it), not a generic check of every registered book; test_shared_keys_are_actually_used
    and test_residual_book_excludes_every_other_prefix already generalise over all of
    `catalogs.BOOKS` for the S3-S6 books."""
    from feedstock import cli
    from feedstock.config import SeriesSpec

    def spec(key: str) -> SeriesSpec:
        return SeriesSpec(key=key, source="x", display_name=key, unit="", currency="",
                          quantity_unit=None, tz="UTC", frequency="B", decimals=2,
                          price_type="assessment", active=True, lookback_days=1,
                          adapter_config={})

    keys = ["cn.spot.naphtha", "grease.cn.palm_oil", "coal.cn.spot.semi_coke_sci",
           "cn.spot.toluene_cngold", "cn.fut.czce.methanol", "intl.fx.usdcny"]
    specs = [spec(k) for k in keys]

    def old_rule(catalog: str) -> set[str]:
        if catalog == "grease":
            return {"grease.cn.palm_oil", "intl.fx.usdcny"}
        if catalog == "coalchem":
            return {"coal.cn.spot.semi_coke_sci", "cn.spot.toluene_cngold",
                    "cn.fut.czce.methanol", "intl.fx.usdcny"}
        # residual: everything not grease.*/coal.*/chlor.*/fert.*/batt.*/inorg. — cn.spot.
        # toluene_cngold and cn.fut.czce.methanol have neither prefix, so they stay in
        # petrochem's scope too (they are shared with coalchem, not exclusive to it).
        return {"cn.spot.naphtha", "cn.spot.toluene_cngold", "cn.fut.czce.methanol",
               "intl.fx.usdcny"}

    for name in ("petrochem", "grease", "coalchem"):
        got = {s.key for s in cli._catalog_specs(specs, name)}
        assert got == old_rule(name), f"{name}: {got} != {old_rule(name)}"


@pytest.mark.parametrize("mod", [m for m in books.BOOKS if m.SCOPE.name != "petrochem"],
                        ids=lambda m: m.SCOPE.name)
@pytest.mark.parametrize("frequency", ["B", "M"], ids=["daily", "monthly"])
def test_build_book_catalog_end_to_end(tmp_path, conn, mod, frequency):
    """An end-to-end `_seed` build per non-residual book (acceptance item 7): seed one tree
    key plus the FX rate through the engine's normal ingest path, build the workbook via
    export.build_book_catalog, and check the 總覽 + category-sheet shape comes out right.
    Only monthly-cadence data gets a 總覽(當月) sheet; each quote appears in its own overview."""
    from conftest import load_workbook_vba
    from test_ppi_history import _seed

    view = mod.VIEW
    _first_cat, first_keys = view.tree[0]
    key = first_keys[0]
    full_key = key if view.key_mode == "full" else mod.SCOPE.prefixes[0] + key

    _seed(conn, "intl.fx.usdcny",
         values=[("2026-08-01", "", "7.10"), ("2026-08-20", "", "7.15")], frequency="D")
    # _seed always writes currency="CNY" (its SeriesSpec is hardcoded to it) — both key
    # modes read that natively: grease's fx_by_ccy maps "CNY" -> intl.fx.usdcny, and
    # coalchem treats every value as CNY regardless.
    _seed(conn, full_key, values=[("2026-08-18", "", "100"), ("2026-08-19", "", "101")],
          frequency=frequency)

    out = tmp_path / f"{mod.SCOPE.file_stem}.xlsm"
    sheets = export.build_book_catalog(conn, mod, out, window_days=0, monthly=False)
    assert sheets == len(view.tree) + len(view.sheet_only)

    with load_workbook_vba(out) as wb:
        assert wb.sheetnames[0] == "更新價格"
        assert "總覽(當日)" in wb.sheetnames
        assert ("總覽(當月)" in wb.sheetnames) is (frequency == "M")
        assert "說明" in wb.sheetnames
        daily = wb["總覽(當日)"]
        daily_keys = {daily.cell(row, 6).value for row in range(4, daily.max_row + 1)}
        assert (full_key in daily_keys) is (frequency == "B")
        if frequency == "M":
            monthly = wb["總覽(當月)"]
            monthly_keys = {monthly.cell(row, 6).value for row in range(4, monthly.max_row + 1)}
            assert full_key in monthly_keys


def test_grease_dotted_history_fill_keeps_its_prefixed_quote_unit(tmp_path, conn):
    """A newer dotted fill suffix must resolve to its ``grease.`` database key.

    The overview uses the fill's original quote and unit, even when the spine has no
    quote on that newest day.
    """
    from conftest import load_workbook_vba
    from test_ppi_history import _seed

    _seed(conn, "intl.fx.usdcny", values=[("2026-09-01", "", "7.20")], frequency="D")
    _seed(conn, "grease.cn.stearic_acid", values=[("2026-09-11", "", "10200")])
    _seed(conn, "grease.cn.stearic_acid_sci", values=[("2026-09-14", "", "10175")])

    out = tmp_path / "grease-dotted-fill.xlsm"
    export.build_book_catalog(conn, books.grease, out, window_days=0, monthly=False)

    with load_workbook_vba(out) as wb:
        ws = wb["總覽(當日)"]
        headers = [cell.value for cell in ws[3]]
        row = next(row for row in ws.iter_rows(min_row=4)
                   if row[headers.index("序列代碼")].value == "grease.cn.stearic_acid")
        date_header = "資料日期" if "資料日期" in headers else "最新日期"
        assert row[headers.index(date_header)].value == "2026-09-14"
        assert row[headers.index("原幣價格")].value == 10175
        assert row[headers.index("原始單位")].value == "CNY/MT"


def test_usd_native_series_derives_cny_from_usd(tmp_path, conn):
    """books.fertilizer.VIEW.usd_native (acceptance item: World Bank USD-native path): a
    series listed there is read as USD/MT directly (no as-of-FX division), and CNY/MT is
    *derived* from it at the same as-of USDCNY rate used everywhere else — the mirror image
    of every other "full" key_mode series (CNY native, USD derived). Exercises the one
    attribute no other book declares (grease/coalchem/chloralkali all take the
    `getattr(view, "usd_native", ())` default and never enter this branch)."""
    from conftest import load_workbook_vba
    from feedstock import books
    from test_ppi_history import _seed

    view = books.fertilizer.VIEW
    key = "fert.intl.wb.urea"
    assert key in view.usd_native, "fixture key must actually be usd_native"

    _seed(conn, "intl.fx.usdcny",
         values=[("2026-08-01", "", "7.10"), ("2026-08-20", "", "7.20")], frequency="D")
    # _seed's SeriesSpec always writes currency="CNY" regardless of the `values` passed —
    # irrelevant here since build_book_catalog's usd_native branch keys off VIEW.usd_native
    # membership, never the stored `currency` column.
    _seed(conn, key, values=[("2026-08-25", "", "390.00")], frequency="M")

    out = tmp_path / "fertilizer-usd-native.xlsm"
    export.build_book_catalog(conn, books.fertilizer, out, window_days=0, monthly=False)

    with load_workbook_vba(out) as wb:
        ws = wb["總覽(當月)"]          # frequency "M" -> the monthly overview, not 當日
        header = [c.value for c in ws[3]]
        row = next(r for r in ws.iter_rows(min_row=4) if r[header.index("序列代碼")].value == key)
        assert row[header.index("美金計價")].value == 390.0
    assert row[header.index("人民幣計價")].value == round(390.0 * 7.20, 2)
    assert row[header.index("當日USDCNY")].value == 7.2


def test_coalchem_world_bank_coal_is_usd_native(tmp_path, conn):
    """S1d: the two World Bank Pink Sheet coal series moved from feedstock.toml into
    feedstock.coalchem.toml (coal.intl.wb.coal_australia / coal_south_africa) are USD/MT
    native, exercising books.coalchem.VIEW.usd_native the same way
    test_usd_native_series_derives_cny_from_usd exercises fertilizer's — CNY is derived,
    not read, and the row carries the FOB basis + English name from books.coalchem."""
    from conftest import load_workbook_vba
    from feedstock import books
    from test_ppi_history import _seed

    view = books.coalchem.VIEW
    key = "coal.intl.wb.coal_australia"
    assert key in view.usd_native, "fixture key must actually be usd_native"
    assert key in books.coalchem.EN and key in books.coalchem.SHORT

    _seed(conn, "intl.fx.usdcny",
         values=[("2026-08-01", "", "7.10"), ("2026-08-20", "", "7.20")], frequency="D")
    _seed(conn, key, values=[("2026-08-25", "", "148.50")], frequency="M")

    out = tmp_path / "coalchem-usd-native.xlsm"
    export.build_book_catalog(conn, books.coalchem, out, window_days=0, monthly=False)

    with load_workbook_vba(out) as wb:
        ws = wb["總覽(當月)"]          # frequency "M" -> the monthly overview, not 當日
        header = [c.value for c in ws[3]]
        row = next(r for r in ws.iter_rows(min_row=4) if r[header.index("序列代碼")].value == key)
        usd_value = row[header.index("美金計價")].value
        cny_value = row[header.index("人民幣計價")].value
        usdcny_value = row[header.index("當日USDCNY")].value
        basis_value = row[header.index("產地／條件")].value
    assert usd_value == 148.5
    assert cny_value == round(148.5 * 7.20, 2)
    assert usdcny_value == 7.2
    assert basis_value == "澳洲FOB"


def test_no_cross_book_source_fetched_twice():
    """Cross-book "same source not fetched twice" check (acceptance item 7): within each
    source type, the (source, locator) pair identifying what gets fetched must be unique
    across every toml — otherwise two series independently poll the exact same URL/POST.

    sci99_infolist's locator widens to (product_id, tag, search_key, title_regex,
    value_regex): a product page can legitimately carry more than one series (several
    grades/regions on one `searchInfoList` summary), distinguished only by which row each
    series' search_key/title_regex/value_regex picks out — (product_id, tag) alone collapses
    those into a false collision. With the full locator this must PASS outright (no xfail):
    S3-S6 must not introduce a real duplicate poll, and the four legitimate multi-series
    sci99 pages from before S3 are already distinguished by their regex/search_key."""
    locator_fields = {
        "ppi_board": ("board", "commodity"),
        "cngold_price": ("section",),
        "sci99_infolist": ("product_id", "tag", "search_key", "title_regex", "value_regex"),
        "sina_futures": ("symbol",),
        "baiinfo_lead": ("path", "value_regex"),
        "oilchem_channel": ("channel_id", "item"),
    }
    cfg = config.load()
    seen: dict[tuple, list[str]] = defaultdict(list)
    for s in cfg.series:
        fields = locator_fields.get(s.source)
        if not fields:
            continue
        locator = tuple(s.adapter_config.get(f) for f in fields)
        seen[(s.source, locator)].append(s.key)
    dups = {k: v for k, v in seen.items() if len(v) > 1}
    assert not dups, f"{len(dups)} (source, locator) pair(s) shared by more than one series: {dups}"


def test_s7_overlap_gate_reevaluation_history_fill_pins():
    """S7 (2026-09-07): the overlap gate was re-run for every (spine, companion) pair across
    all seven books now that overlap data exists. This pins the resulting HISTORY_FILL merges
    (n>=20 and |median diff|<=1.5%) for chloralkali/fertilizer/battery/inorganic — each of
    these books started this slice with an empty HISTORY_FILL (every companion too fresh, per
    the S3-S6 module docstrings) and now carries the merges the re-run gate produced."""
    from feedstock import books

    assert books.chloralkali.HISTORY_FILL == {
        "chlor.cn.spot.caustic_soda": ["chlor.cn.spot.caustic_soda_cngold"],
        "coal.cn.spot.calcium_carbide": ["coal.cn.spot.calcium_carbide_cngold"],
        "chlor.cn.spot.hydrochloric_acid": ["chlor.cn.spot.hydrochloric_acid_cngold"],
        "chlor.cn.spot.soda_ash_light": ["chlor.cn.spot.soda_ash_light_cngold"],
        "chlor.cn.spot.bromine": ["chlor.cn.spot.bromine_cngold", "chlor.cn.spot.bromine_sci"],
        "chlor.cn.spot.hydrofluoric_acid": ["chlor.cn.spot.hydrofluoric_acid_cngold"],
        "chlor.cn.spot.fluorite": ["chlor.cn.spot.fluorite_cngold"],
    }
    assert books.fertilizer.HISTORY_FILL == {
        "fert.cn.spot.ammonia": ["fert.cn.spot.ammonia_cngold"],
        "fert.cn.spot.urea": ["fert.cn.spot.urea_cngold", "fert.cn.spot.urea_sci"],
        "fert.cn.spot.nitric_acid": ["fert.cn.spot.nitric_acid_cngold"],
        "fert.cn.spot.sulfuric_acid": ["fert.cn.spot.sulfuric_acid_cngold"],
        "fert.cn.spot.yellow_phosphorus": ["fert.cn.spot.yellow_phosphorus_cngold"],
        "fert.cn.spot.phosphoric_acid": ["fert.cn.spot.phosphoric_acid_cngold",
                                         "fert.cn.spot.phosphoric_acid_sci"],
        "fert.cn.spot.map": ["fert.cn.spot.map_cngold"],
        "fert.cn.spot.dap_cngold": ["fert.cn.spot.dap_sci"],
        "fert.cn.spot.potassium_chloride": ["fert.cn.spot.potassium_chloride_cngold"],
        "fert.cn.spot.potassium_sulfate": ["fert.cn.spot.potassium_sulfate_cngold"],
    }
    assert books.battery.HISTORY_FILL == {
        "batt.cn.spot.lithium_carbonate": ["batt.cn.spot.lithium_carbonate_sci"],
        "batt.cn.spot.lithium_hydroxide": ["batt.cn.spot.lithium_hydroxide_cngold"],
    }
    assert books.inorganic.HISTORY_FILL == {
        "inorg.cn.spot.hydrogen_peroxide": ["inorg.cn.spot.hydrogen_peroxide_cngold"],
        "inorg.cn.spot.titanium_dioxide": ["inorg.cn.spot.titanium_dioxide_cngold"],
    }
    # candidates that did NOT clear the gate stay on TREE as their own columns, never in fill
    still_own_column = [
        (books.fertilizer, "fert.cn.spot.ammonia_sci"),
        (books.fertilizer, "fert.cn.spot.phosphate_rock_sci"),
        (books.fertilizer, "fert.cn.spot.yellow_phosphorus_sci"),
        (books.fertilizer, "fert.cn.spot.map_sci"),
        (books.fertilizer, "fert.cn.spot.potassium_chloride_sci"),
        (books.fertilizer, "fert.cn.spot.potassium_sulfate_sci"),
        (books.fertilizer, "fert.cn.spot.melamine_sci"),
        (books.fertilizer, "fert.cn.spot.compound_fertilizer_sci"),
        (books.inorganic, "inorg.cn.spot.hydrogen_peroxide_sci"),
    ]
    for mod, key in still_own_column:
        tree_keys = {k for _, ks in mod.TREE for k in ks}
        fill_keys = {f for fills in mod.HISTORY_FILL.values() for f in fills}
        assert key in tree_keys, f"{key} should still be its own TREE column"
        assert key not in fill_keys, f"{key} should not have been merged"
