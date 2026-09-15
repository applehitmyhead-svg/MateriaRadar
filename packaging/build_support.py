"""Build-only helpers. This module is never imported by the application."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG_NAMES = (
    "feedstock.toml", "feedstock.generated.toml", "feedstock.trade.toml", "feedstock.international.toml",
    "feedstock.grease.toml", "feedstock.coalchem.toml", "feedstock.chloralkali.toml",
    "feedstock.fertilizer.toml", "feedstock.battery.toml", "feedstock.inorganic.toml",
)
DISTRIBUTIONS = (
    "feedstock", "openpyxl", "et-xmlfile", "opencc-python-reimplemented", "tzdata", "certifi",
    "matplotlib", "numpy", "pillow", "contourpy", "cycler", "fonttools", "kiwisolver",
    "packaging", "pyparsing", "python-dateutil", "six",
)
PRIVATE_METADATA_NAMES = frozenset({
    "direct_url.json", "record", "installer", "requested", "uv_cache.json", "uv_build.json",
})
DISTRIBUTION_REDACTION_KEYS = frozenset({
    "run.host", "run.argv", "run.error", "run_series.error_msg",
    "fetch.error_detail", "parse_result.error_detail",
})


def distributable_data(name: str) -> bool:
    """Filter both our explicit metadata and metadata re-added by analysis hooks."""
    parts = name.replace("\\", "/").lower().split("/")
    if any(part.endswith(".dist-info") for part in parts):
        return parts[-1] not in PRIVATE_METADATA_NAMES
    return not (parts[-1].endswith(".pth") and "editable" in parts[-1])


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def project_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return tomllib.load(stream)["project"]["version"]


def windows_version_file() -> str:
    """Brand the executable's Windows properties; keep its upgrade-compatible filename."""
    version = project_version()
    numbers = (*(int(part) for part in version.split(".")), 0)
    generated = ROOT / "build/packaging/windows-version-info.txt"
    generated.parent.mkdir(parents=True, exist_ok=True)
    entries = {
        "CompanyName": "MateriaRadar",
        "FileDescription": "原料海巡雷達 / MateriaRadar",
        "FileVersion": version,
        "InternalName": "Feedstock",
        "OriginalFilename": "Feedstock.exe",
        "ProductName": "原料海巡雷達 / MateriaRadar",
        "ProductVersion": version,
    }
    strings = ",\n".join(f"StringStruct({key!r}, {value!r})" for key, value in entries.items())
    generated.write_text(
        "VSVersionInfo(\n"
        f"ffi=FixedFileInfo(filevers={numbers!r}, prodvers={numbers!r}, "
        "mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),\n"
        "kids=[StringFileInfo([StringTable('040904B0', [\n"
        + strings + "]) ]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n",
        encoding="utf-8",
    )
    return str(generated)


def check_manifest(path: Path, *, require_observations: bool = True) -> dict:
    """Validate the published shape and the local archive before including it."""
    manifest = json.loads(path.read_text(encoding="utf-8"))
    filename = manifest.get("filename", "")
    if not re.fullmatch(r"feedstock-[a-f0-9]{32}\.db\.xz", filename):
        raise ValueError("Seed filename must be a local feedstock-<seed-id>.db.xz basename")
    if manifest.get("manifest_version") != 1 or manifest.get("compression") != "xz":
        raise ValueError("Unsupported seed manifest/compression")
    if manifest.get("raw_included") is not False:
        raise ValueError("The installer seed must explicitly exclude raw payloads")
    redactions = manifest.get("distribution_redactions")
    if (
        manifest.get("for_distribution") is not True
        or not isinstance(redactions, dict)
        or set(redactions) != DISTRIBUTION_REDACTION_KEYS
        or any(not isinstance(value, int) or isinstance(value, bool) or value < 0
               for value in redactions.values())
    ):
        raise ValueError(
            "Installer seeds require verified diagnostic cleanup; rebuild with seed pack --for-distribution"
        )
    for key in ("compressed_sha256", "raw_sha256"):
        if not re.fullmatch(r"[a-f0-9]{64}", str(manifest.get(key, ""))):
            raise ValueError(f"Missing or invalid seed {key}")
    for key in ("compressed_size", "raw_size", "schema_version"):
        value = manifest.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"Missing or invalid seed {key}")
    if require_observations and manifest.get("counts", {}).get("observation", 0) <= 0:
        raise ValueError("An installer requires a populated seed, not an empty test database")
    archive = path.parent / filename
    if not archive.is_file() or archive.is_symlink():
        raise ValueError("Seed archive is missing or is a symbolic link")
    if archive.stat().st_size != manifest["compressed_size"]:
        raise ValueError("Seed archive size does not match its manifest")
    if sha256(archive) != manifest["compressed_sha256"]:
        raise ValueError("Seed archive SHA-256 does not match its manifest")
    return manifest


def metadata_files() -> list[tuple[str, str]]:
    """Retain versions/licenses, excluding editable-install machine information."""
    result = []
    for name in (*DISTRIBUTIONS, "pyinstaller", "pyinstaller-hooks-contrib"):
        distribution = importlib.metadata.distribution(name)
        for item in distribution.files or ():
            # RECORD and direct_url.json can contain editable-install paths. They are
            # not needed by importlib.metadata.version() or runtime libraries.
            if not any(part.endswith(".dist-info") for part in item.parts):
                continue
            if not distributable_data(str(item)):
                continue
            source = Path(distribution.locate_file(item))
            if source.is_file():
                result.append((str(source), str(item.parent)))
    return result


def build_assets(*, require_seed: bool) -> list[tuple[str, str]]:
    """Use an allowlist; never collect the project root or user data recursively."""
    version = project_version()
    if importlib.metadata.version("feedstock") != version:
        raise ValueError("Installed feedstock metadata is stale; run uv sync before building")
    result = []
    for name in CONFIG_NAMES:
        source = ROOT / name
        if not source.is_file():
            raise ValueError(f"Required configuration is missing: {name}")
        result.append((str(source), "."))
    result.extend([
        (str(ROOT / "migrations"), "migrations"),
        (str(ROOT / "src/feedstock/assets"), "feedstock/assets"),
    ])
    result.extend(metadata_files())

    info = {
        "version": version,
        "product_name": "MateriaRadar",
        "product_name_zh": "原料海巡雷達",
        "icon_sha256": sha256(ROOT / "src/feedstock/assets/branding/materia-compass.png"),
        "bundle_kind": "full-seed" if require_seed else "test-no-seed",
        "python_version": platform.python_version(),
        "pyinstaller_version": importlib.metadata.version("pyinstaller"),
        "seed_id": None,
        "seed_manifest_sha256": None,
    }
    if require_seed:
        manifest_path = ROOT / "build/seed/manifest.json"
        manifest = check_manifest(manifest_path)
        info["seed_id"] = manifest["seed_id"]
        info["seed_manifest_sha256"] = sha256(manifest_path)
        result.extend([
            (str(manifest_path), "seed"),
            (str(manifest_path.parent / manifest["filename"]), "seed"),
        ])

    generated = ROOT / "build/packaging"
    generated.mkdir(parents=True, exist_ok=True)
    info_path = generated / "build-info.json"
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result.append((str(info_path), "."))
    if not require_seed:
        notice = generated / "TEST-BUILD.txt"
        notice.write_text(
            "原料海巡雷達 / MateriaRadar 測試版：未附完整價格歷史；此 ZIP 僅供打包驗證，不是同事安裝版。\n",
            encoding="utf-8",
        )
        result.append((str(notice), "."))

    notices = [
        "MateriaRadar bundled software notices", "",
        "Distribution license texts are included in the corresponding *.dist-info directories.",
        "Python, Tcl/Tk and PyInstaller runtime notices are included below or in runtime resources.",
        "PyInstaller's bootloader exception permits distributing the bundled application.",
        "https://pyinstaller.org/en/stable/license.html", "",
    ]
    for name in (*DISTRIBUTIONS, "pyinstaller", "pyinstaller-hooks-contrib"):
        distribution = importlib.metadata.distribution(name)
        license_name = distribution.metadata.get("License-Expression")
        license_name = license_name or distribution.metadata.get("License", "See license text")
        notices.append(f"{name} {distribution.version}: {license_name}")
    for name in ("LICENSE.txt", "LICENSE"):
        python_license = Path(sys.base_prefix) / name
        if python_license.is_file():
            result.append((str(python_license), "licenses/python"))
    # Tcl/Tk's hook collects runtime scripts; retain their license files explicitly
    # as well when the native Python distribution exposes them at its library path.
    import tkinter
    tcl_library = Path(tkinter.Tcl().eval("info library"))
    for library in (tcl_library, *tcl_library.parent.glob("tk*")):
        for name in ("license.terms", "LICENSE", "COPYING"):
            license_path = library / name
            if license_path.is_file():
                result.append((str(license_path), f"licenses/{library.name}"))
    notices_path = generated / "THIRD_PARTY_NOTICES.txt"
    notices_path.write_text("\n".join(notices) + "\n", encoding="utf-8")
    result.append((str(notices_path), "licenses"))
    return result
