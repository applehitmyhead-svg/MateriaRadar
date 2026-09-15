"""Program resources are read-only; user data and exports live outside the bundle."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    if override := os.environ.get("FEEDSTOCK_DATA_DIR"):
        return Path(override).expanduser().resolve()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Feedstock"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "Feedstock"


def secrets_path() -> Path:
    return (data_dir() if is_frozen() else resource_root()) / "secrets.toml"


def documents_dir() -> Path:
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                value, _ = winreg.QueryValueEx(key, "Personal")
                return Path(os.path.expandvars(value))
        except OSError:
            pass
    return Path.home() / "Documents"


def default_output_dir() -> Path:
    return documents_dir() / "原物料價格"


def book_output(name: str, *, monthly: bool = False) -> Path:
    from .catalogs import book

    scope = book(name)
    if is_frozen():
        from .settings import load

        folder = Path(load().output_dir or default_output_dir())
        return folder / f"{scope.label}{'-history' if monthly else ''}.xlsx"
    suffix = "-history.xlsx" if monthly else ".xlsm"
    return resource_root() / "docs" / f"{scope.file_stem}{suffix}"


def open_path(path: Path) -> None:
    target = str(path.resolve())
    if sys.platform == "win32":
        os.startfile(target)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", target])
