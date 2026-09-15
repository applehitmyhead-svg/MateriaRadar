"""Load the approved brand's display assets without affecting headless imports."""
from __future__ import annotations

from pathlib import Path

from ..paths import is_frozen, resource_root


def asset(name: str) -> Path:
    base = (resource_root() / "feedstock/assets" if is_frozen()
            else Path(__file__).resolve().parents[1] / "assets")
    return base / "branding" / name


def window_images(root):
    import tkinter as tk

    return [tk.PhotoImage(master=root, file=str(asset(f"materia-compass-{size}.png")))
            for size in (16, 32, 48, 64, 128, 256)]
