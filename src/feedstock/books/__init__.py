"""Catalog book modules, in launcher-branch order.

Each `books.<name>` module exposes `SCOPE` (a `catalogs.BookScope`) and `VIEW` (the plain
data export.build_book_catalog needs: tree/sheet_only/short/family/en/history_fill/
key_mode/sheet_unit/overview_style/title/legend_lines()). Nothing here imports openpyxl —
export.py is the only consumer that turns a VIEW into a workbook."""

from __future__ import annotations

from . import battery, chloralkali, coalchem, fertilizer, grease, inorganic, petrochem

BOOKS = (petrochem, grease, coalchem, chloralkali, fertilizer, battery, inorganic)
