"""Exercise a frozen bundle without touching real data, Excel, or schedulers."""

from __future__ import annotations

import argparse
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from build_support import (
    CONFIG_NAMES,
    ROOT,
    check_manifest,
    check_workbooks,
    distributable_data,
    project_version,
    sha256,
)

BOOK_NAMES = ("石油化學", "油脂化工", "煤化工", "氯鹼氟矽", "化肥農化", "鋰電光伏", "無機鹽氣體")


def shareable(value, work: Path):
    """Artifact reports describe commands without the builder's local paths."""
    if isinstance(value, str):
        for path, replacement in ((work, "<SMOKE_ROOT>"), (ROOT, "<SOURCE_ROOT>")):
            value = value.replace(str(path), replacement).replace(path.as_posix(), replacement)
        return value
    if isinstance(value, list):
        return [shareable(item, work) for item in value]
    if isinstance(value, dict):
        return {key: shareable(item, work) for key, item in value.items()}
    return value


def bundle_paths(bundle: Path) -> tuple[Path, Path, Path]:
    if bundle.suffix == ".app":
        return (
            bundle / "Contents/MacOS/feedstock-cli",
            bundle / "Contents/MacOS/Feedstock",
            bundle / "Contents/Resources",
        )
    suffix = ".exe" if sys.platform == "win32" else ""
    return bundle / f"feedstock-cli{suffix}", bundle / f"Feedstock{suffix}", bundle / "_internal"


def check_resources(bundle: Path, *, require_seed: bool) -> dict:
    cli, gui, resources = bundle_paths(bundle)
    for path in (cli, gui, *(resources / name for name in CONFIG_NAMES)):
        if not path.is_file():
            raise ValueError(f"Missing bundle file: {path.relative_to(bundle)}")
    if not list((resources / "migrations").glob("*.sql")):
        raise ValueError("Bundle contains no migrations")
    if not (resources / "feedstock/assets/catalog-macros.xlsm").is_file():
        raise ValueError("Bundle is missing the legacy export asset")
    if not (resources / "licenses/THIRD_PARTY_NOTICES.txt").is_file():
        raise ValueError("Bundle is missing third-party notices")
    info = json.loads((resources / "build-info.json").read_text(encoding="utf-8"))
    if info["version"] != project_version():
        raise ValueError("Bundle version differs from pyproject.toml")
    if (info.get("product_name") != "MateriaRadar"
            or info.get("product_name_zh") != "原料海巡雷達"):
        raise ValueError("Bundle has the wrong product name")
    brand = resources / "feedstock/assets/branding"
    for name in ("materia-compass.png", "materia-compass.ico", "materia-compass.icns",
                 *(f"materia-compass-{size}.png" for size in (16, 32, 48, 64, 128, 256))):
        if not (brand / name).is_file():
            raise ValueError(f"Bundle is missing the brand asset: {name}")
    if sha256(brand / "materia-compass.png") != info.get("icon_sha256"):
        raise ValueError("Bundled icon differs from the approved build asset")
    if require_seed:
        if info["bundle_kind"] != "full-seed":
            raise ValueError("A no-seed test bundle cannot become an installer")
        manifest_path = resources / "seed/manifest.json"
        manifest = check_manifest(manifest_path)
        books = (resources if bundle.suffix == ".app" else bundle) / "Excel"
        if books.exists():
            check_workbooks(books, manifest)
        if sha256(manifest_path) != info["seed_manifest_sha256"]:
            raise ValueError("Bundled seed differs from the seed pinned at build time")
    elif info["bundle_kind"] == "test-no-seed":
        if not (resources / "TEST-BUILD.txt").is_file():
            raise ValueError("No-seed bundle has no test-only label")
        if (resources / "seed").exists():
            raise ValueError("No-seed bundle unexpectedly contains a seed")
    for forbidden in ("secrets.toml", "settings.json", ".env", "feedstock.db"):
        if (resources / forbidden).exists():
            raise ValueError(f"Unexpected private file in bundle: {forbidden}")
    for metadata in resources.glob("*.dist-info/*"):
        if not distributable_data(str(metadata)):
            raise ValueError(f"Build-machine metadata leaked into bundle: {metadata.name}")
    if bundle.suffix == ".app":
        with (bundle / "Contents/Info.plist").open("rb") as stream:
            plist = plistlib.load(stream)
        if plist.get("CFBundleExecutable") != "Feedstock":
            raise ValueError("macOS bundle's primary executable must be Feedstock")
        if plist.get("CFBundleDisplayName") != "MateriaRadar" or not plist.get("CFBundleIconFile"):
            raise ValueError("macOS bundle is missing its product name or icon")
        subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
    return info


def smoke(bundle: Path, *, require_seed: bool, https: bool) -> dict:
    info = check_resources(bundle, require_seed=require_seed)
    cli, gui, resources = bundle_paths(bundle)
    reports = []
    smoke_root = ROOT / "build/smoke"
    smoke_root.mkdir(parents=True, exist_ok=True)
    # tempfile creates and cleans only this uniquely allocated child directory.
    with tempfile.TemporaryDirectory(prefix="feedstock 中文 ", dir=smoke_root) as name:
        work = Path(name).resolve()
        if not work.is_relative_to(smoke_root.resolve()):
            raise ValueError("Smoke directory escaped its workspace")
        data = work / "isolated data"
        books = work / "七本價格"
        env = dict(os.environ)
        for key in ("GH_TOKEN", "GITHUB_TOKEN", "FEEDSTOCK_DATA_DIR", "FEEDSTOCK_SMOKE_REPORT"):
            env.pop(key, None)
        env.update({"PYTHONUTF8": "1", "FEEDSTOCK_DATA_DIR": str(data)})

        def run(executable: Path, *arguments: str, timeout: int = 180) -> str:
            completed = subprocess.run(
                [str(executable), *arguments], cwd=work, env=env,
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=timeout,
            )
            output = completed.stdout + completed.stderr
            if completed.returncode:
                raise RuntimeError(f"{executable.name} {' '.join(arguments)} failed:\n{output}")
            reports.append(shareable({"command": [executable.name, *arguments], "returncode": 0}, work))
            print(f"PASS {executable.name} {' '.join(arguments)}", flush=True)
            return output

        if info["version"] not in run(cli, "--version"):
            raise ValueError("Frozen CLI printed the wrong version")
        if info["bundle_kind"] == "full-seed":
            run(cli, "seed", "import", timeout=900)
            manifest = check_manifest(resources / "seed/manifest.json")
            database = data / "feedstock.db"
            # sqlite3.Connection's own context manager commits/rolls back but does
            # not close the handle; Windows then cannot clean the smoke directory.
            with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
                for table, expected in manifest["counts"].items():
                    if table not in {"series", "series_version", "observation", "fetch", "blob", "parse_result"}:
                        raise ValueError("Unknown seed count table")
                    actual = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    if actual != expected:
                        raise ValueError(f"Imported seed count differs for {table}")
        run(cli, "init")
        run(cli, "doctor")
        run(cli, "export", "--out-dir", str(books), timeout=900)
        from openpyxl import load_workbook

        expected_names = {f"{label}.xlsx" for label in BOOK_NAMES} | {"原物料價格總表.xlsx"}
        if {path.name for path in books.glob("*.xlsx")} != expected_names:
            raise ValueError("Export did not produce seven books and the cross-industry summary")
        for name in sorted(expected_names):
            path = books / name
            with ZipFile(path) as archive:
                if "xl/vbaProject.bin" in archive.namelist():
                    raise ValueError(f"{name} unexpectedly contains VBA")
            book = load_workbook(path, read_only=True)
            try:
                if name == "原物料價格總表.xlsx":
                    required = {"跨產業總覽", "關注與漲跌", "比較圖表", "資料明細與來源", "產品識別碼"}
                    if not required.issubset(book.sheetnames):
                        raise ValueError("Cross-industry summary is missing required sheets")
                    continue
                if "總覽(當日)" not in book.sheetnames or "更新價格" in book.sheetnames:
                    raise ValueError(f"Unexpected sheets in {name}: {book.sheetnames}")
                if "說明" not in book.sheetnames:
                    raise ValueError(f"{name} is missing its usage notes")
                for sheet in book:
                    if not sheet.title.startswith("總覽("):
                        continue
                    headers = next(sheet.iter_rows(min_row=3, max_row=3, values_only=True))
                    if "美金計價" not in headers or "USD/MT" in headers or "CNY/MT" in headers:
                        raise ValueError(f"{name}/{sheet.title} has obsolete price headers")
                    for col, header in enumerate(headers):
                        if header not in {"人民幣計價", "美金計價"}:
                            continue
                        if headers[col + 1] != "單位":
                            raise ValueError(f"{name}/{sheet.title} lacks adjacent quote units")
                        for values in sheet.iter_rows(min_row=4, values_only=True):
                            if values[col] is not None and not values[col + 1]:
                                raise ValueError(f"{name}/{sheet.title} has a price without units")
                legend = "\n".join(
                    str(value) for row in book["說明"].iter_rows(values_only=True)
                    for value in row if value is not None
                )
                if "桌面程式" not in legend or "不含巨集" not in legend:
                    raise ValueError(f"{name} does not explain desktop updates and macro-free output")
                if "『更新價格』分頁" in legend or "最左『更新價格』" in legend:
                    raise ValueError(f"{name} still tells users to click a nonexistent macro sheet")
            finally:
                book.close()
        reports.append({"workbooks": sorted(expected_names), "vba": False,
                        "desktop_usage_notes": True})
        env["FEEDSTOCK_SMOKE_REPORT"] = str(work / "gui-smoke.json")
        run(gui, "--smoke", timeout=120)
        gui_report = work / "gui-smoke.json"
        if not gui_report.is_file():
            raise ValueError("GUI --smoke did not write its completion report")
        gui_result = json.loads(gui_report.read_text(encoding="utf-8"))
        if gui_result.get("ok") is not True or gui_result.get("catalogs") != list(BOOK_NAMES):
            raise ValueError("GUI smoke did not confirm a working window with all seven books")
        if (gui_result.get("version") != info["version"]
                or info["version"] not in gui_result.get("version_label", "")):
            raise ValueError("Frozen GUI displays a version different from its build")
        dashboard_required = {"four-series-chart", "completed-period-averages", "simplified-quote-frequencies",
                               "due-update-action", "full-update-action", "sidebar-settings",
                               "clean-page-headings", "stable-chart-hover", "concise-price-copy",
                               "unlimited-industry-rankings", "unchanged-quotes", "stable-detail-tabs", "bounded-calendars",
                               "compact-single-calendar", "same-row-detail-dates", "source-management",
                               "report-actions", "settings-excel-rebuild", "pause-resume-control",
                               "full-commodity-names", "two-line-commodity-items", "abbreviation-filter"}
        if not dashboard_required.issubset(gui_result.get("dashboard_checked", [])):
            raise ValueError("GUI smoke did not exercise the dashboard and TkAgg")
        reports.append({"gui": shareable(gui_result, work)})
        for language in ("zh-TW", "en", "ja", "ko"):
            env["FEEDSTOCK_LANGUAGE"] = language
            env["FEEDSTOCK_SMOKE_REPORT"] = str(work / f"gui-{language}.json")
            run(gui, "--smoke", timeout=120)
            localized = json.loads((work / f"gui-{language}.json").read_text(encoding="utf-8"))
            if (localized.get("language") != language or not localized.get("ok")
                    or localized.get("dialogs_checked") != ["settings", "schedule"]):
                raise ValueError(f"Localized GUI verification failed: {language}")
            reports.append({"localized_gui": shareable(localized, work)})
        env.pop("FEEDSTOCK_LANGUAGE", None)
        run(cli, "desktop-schedule", "preview")
        if https:
            run(cli, "ingest", "--series", "intl.fx.usdcny", "--dry-run", timeout=240)
        if not (data / "feedstock.db").is_file():
            raise ValueError("CLI did not use the isolated FEEDSTOCK_DATA_DIR")
    return {"build": info, "checks": reports, "https": "passed" if https else "not requested"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=ROOT / "dist" / (
        "MateriaRadar.app" if sys.platform == "darwin" else "Feedstock"))
    parser.add_argument("--require-seed", action="store_true")
    parser.add_argument("--https", action="store_true", help="also test the live FX source")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    report = smoke(args.bundle.resolve(), require_seed=args.require_seed, https=args.https)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Frozen smoke passed; real data, Excel and schedulers were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
