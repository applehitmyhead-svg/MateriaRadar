"""Feedstock — a local-first commodity price ingestion pipeline."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("feedstock")
except PackageNotFoundError:
    __version__ = "0.0.0+dev"


def main() -> int:
    from .cli import main as cli_main
    return cli_main()
