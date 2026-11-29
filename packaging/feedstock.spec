# -*- mode: python ; coding: utf-8 -*-
"""Two onedir executables share one COLLECT. BUNDLE places both in Contents/MacOS."""

import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

root = Path(SPECPATH).parent
sys.path.insert(0, str(root / "packaging"))
from build_support import build_assets, check_manifest, check_workbooks, distributable_data, project_version, windows_version_file

# Production is the default. The only bypass produces a clearly marked TEST ZIP.
require_seed = os.environ.get("FEEDSTOCK_REQUIRE_SEED", "1") != "0"
datas = build_assets(require_seed=require_seed)
if sys.platform == "darwin" and (folder := os.environ.get("FEEDSTOCK_MAC_WORKBOOKS")):
    books = Path(folder)
    check_workbooks(books, check_manifest(root / "build/seed/manifest.json"))
    datas.extend((str(book), "Excel") for book in sorted(books.iterdir()))
datas += collect_data_files("tzdata")
datas += collect_data_files("certifi")
hiddenimports = collect_submodules("feedstock") + [
    "tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox",
    "openpyxl", "opencc", "certifi", "tzdata", "zoneinfo", "lzma", "compression.zstd",
    "matplotlib.backends.backend_tkagg",
]
target_arch = os.environ.get("FEEDSTOCK_TARGET_ARCH") or None

def analyse(script):
    return Analysis(
        [str(root / "packaging" / script)],
        pathex=[str(root / "src")],
        binaries=[], datas=datas, hiddenimports=hiddenimports,
        hookspath=[str(root / "packaging/hooks")],
        hooksconfig={"matplotlib": {"backends": ["TkAgg", "Agg"]}},
        excludes=["pytest", "ruff", "pip", "setuptools"],
        noarchive=False,
    )

gui_analysis = analyse("entry_gui.py")
cli_analysis = analyse("entry_cli.py")
# Runtime metadata hooks can add copy_metadata() after the explicit allowlist was
# constructed. Scrub both completed analyses before EXE/COLLECT consume their TOCs.
for analysis in (gui_analysis, cli_analysis):
    analysis.datas = [entry for entry in analysis.datas if distributable_data(entry[0])]
gui = EXE(
    PYZ(gui_analysis.pure), gui_analysis.scripts, [],
    exclude_binaries=True, name="Feedstock", console=False,
    debug=False, strip=False, upx=False, target_arch=target_arch,
    codesign_identity=None, contents_directory="_internal",
    icon=str(root / "src/feedstock/assets/branding/materia-compass.ico") if sys.platform == "win32" else None,
    version=windows_version_file() if sys.platform == "win32" else None,
)
cli = EXE(
    PYZ(cli_analysis.pure), cli_analysis.scripts, [],
    exclude_binaries=True, name="feedstock-cli", console=True,
    debug=False, strip=False, upx=False, target_arch=target_arch,
    codesign_identity=None, contents_directory="_internal",
)
collection = COLLECT(
    gui, cli, gui_analysis.binaries, gui_analysis.datas,
    cli_analysis.binaries, cli_analysis.datas,
    strip=False, upx=False, name="Feedstock",
)
if sys.platform == "darwin":
    # EXE records, not DATA/BINARY records, make BUNDLE place both bootloaders
    # in Contents/MacOS. No post-build moves or rpath patches are necessary.
    app = BUNDLE(
        collection, name="MateriaRadar.app", bundle_identifier="com.feedstock.desktop",
        version=project_version(),
        icon=str(root / "src/feedstock/assets/branding/materia-compass.icns"),
        info_plist={
            "CFBundleExecutable": "Feedstock",
            "CFBundleName": "MateriaRadar",
            "CFBundleDisplayName": "MateriaRadar",
            "LSMinimumSystemVersion": "15.0",
            "NSHighResolutionCapable": True,
        },
    )
