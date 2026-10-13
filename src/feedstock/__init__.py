"""Feedstock — a local-first commodity price ingestion pipeline."""

from __future__ import annotations

import json
import re
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


def _package_version() -> str:
    # An overlay upgrade can retain older dist-info directories. The build shipped
    # with this executable is authoritative; metadata is only a development fallback.
    if getattr(sys, "frozen", False) and getattr(sys, "_MEIPASS", None):
        try:
            info = json.loads((Path(sys._MEIPASS) / "build-info.json").read_text(encoding="utf-8"))
            value = info.get("version") if isinstance(info, dict) else None
            if (info.get("product_name") == "MateriaRadar" and isinstance(value, str)
                    and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value)):
                return value
        except (OSError, ValueError, AttributeError):
            pass
    try:
        return version("feedstock")
    except PackageNotFoundError:
        return "0.0.0+dev"


__version__ = _package_version()


def main() -> int:
    from .cli import main as cli_main
    return cli_main()
