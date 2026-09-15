"""S0 registry entry for the residual (mainline) book.

The mainline builder is deliberately NOT generalised (see the S0 plan, §四): build_catalog,
_overview, _series_key_of, PROXY/CNY_PROXY/PROXY_JPY, the Dubai/航煤 stitching and the
v_spot_usd snapshot all stay in export.py untouched. This module only registers SCOPE
(feeding cli.py/config.py/schedule_win.py) and a VIEW whose table fields read export.py's
own TREE/SHORT/FAMILY/EN_OVERRIDE/HISTORY_FILL lazily — the import is deferred to call time
so importing `books` (or this module alone) never requires openpyxl, and there is no import
cycle with export.py (which imports `books` to reach the grease/coalchem VIEWs)."""

from __future__ import annotations

from dataclasses import dataclass

from .. import catalogs

SCOPE = catalogs.book("petrochem")


@dataclass(frozen=True)
class _PetrochemView:
    key_mode: str = "full"
    sheet_unit: str = "USD/MT"
    overview_style: str = "dual"
    title: str = "Feedstock 石油化學"

    @property
    def tree(self):
        from .. import export
        return export.TREE

    @property
    def sheet_only(self):
        return []

    @property
    def short(self):
        from .. import export
        return export.SHORT

    @property
    def family(self):
        from .. import export
        return export.FAMILY

    @property
    def en(self):
        from .. import export
        return export.EN_OVERRIDE

    @property
    def history_fill(self):
        from .. import export
        return export.HISTORY_FILL

    def legend_lines(self, window_days: int, monthly: bool = False) -> list[str]:
        """The mainline legend text stays inline in export._legend (its own bespoke wording,
        the plan's "keep its text" carve-out) — not read through VIEW in production code."""
        raise NotImplementedError("mainline legend text stays inline in export._legend")


VIEW = _PetrochemView()
