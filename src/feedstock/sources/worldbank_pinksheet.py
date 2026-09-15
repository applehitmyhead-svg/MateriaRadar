"""World Bank "Pink Sheet" (Commodity Markets, monthly) — one column of the official XLSX.

The Pink Sheet is the authoritative FREE deep-history monthly price for the fats and
vegetable oils that anchor the oleochemicals category: palm oil (back to 1960M01), palm
KERNEL oil (1996M01 — and this is the ONLY free deep monthly PKO series anywhere),
coconut oil, soybean oil. One 578KB XLSX, anonymous, nominal USD/MT, ~1-month lag.

Parsed with the standard library only (zipfile + xml.etree) — an .xlsx is a zip of XML,
and the core ingest path must not depend on openpyxl (which is an optional export-only
extra). One adapter instance = one column; four series pointing at the same URL share a
single download through the engine's in-run response memo.

The empty-history cells (palm kernel oil before 1996) are the shared string "…"; they are
DROPPED, not stored — "…" means the series did not exist yet, not "no quote this month".

Config:
    column   exact header text, e.g. "Palm oil", "Palm kernel oil", "Coconut oil"
    url      the CMO-Historical-Data-Monthly.xlsx link. Its doc-hash rotates ~yearly
             (the suffix encodes the year); refresh from
             https://www.worldbank.org/en/research/commodity-markets when it 404s.
    sheet    worksheet name (default "Monthly Prices")
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from ..errors import ParseError
from ..model import Coverage, Obs, ParsedBatch, Request, Response, SourceConfig, Window

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_UA = "curl/8.4.0"                       # World Bank's CDN is friendlier to a plain UA
_PERIOD = re.compile(r"^(\d{4})M(\d{2})$")
_COL = re.compile(r"^([A-Z]+)")
_NULL = {"", "…", "..", "...", "n.a.", "n/a"}


class WorldbankPinksheet:
    """One commodity column of the World Bank Pink Sheet monthly XLSX."""

    name = "worldbank_pinksheet"
    parser_version = "1"

    def __init__(self, series_key: str, cfg: SourceConfig) -> None:
        self.series_key = series_key
        self.cfg = cfg

    def plan(self, window: Window, cfg: SourceConfig) -> list[Request]:
        url = str(cfg["url"])
        # request_key omits the column so the four oil series share one download+memo.
        return [Request(
            request_key="wb:pinksheet:monthly",
            url=url, headers={"User-Agent": _UA, "Accept": "*/*"},
            label="pinksheet", cacheable=True,
        )]

    def parse(self, response: Response, window: Window, cfg: SourceConfig) -> ParsedBatch:
        column = str(cfg["column"])
        sheet_name = str(cfg.get("sheet", "Monthly Prices"))
        try:
            zf = zipfile.ZipFile(io.BytesIO(response.body))
        except zipfile.BadZipFile:
            raise ParseError(f"{self.series_key}: payload is not a valid xlsx "
                             f"({len(response.body)} bytes) — URL may have moved") from None

        shared = self._shared_strings(zf)
        sheet_xml = self._sheet_for(zf, sheet_name)
        col_letter, header_row = self._locate_column(sheet_xml, shared, column)

        observations: list[Obs] = []
        for row in sheet_xml.iter(f"{_NS}row"):
            if int(row.get("r", 0)) <= header_row:
                continue
            cells = {self._col(c.get("r")): c for c in row.findall(f"{_NS}c")}
            date_cell = cells.get("A")
            value_cell = cells.get(col_letter)
            if date_cell is None or value_cell is None:
                continue
            period = self._value(date_cell, shared)
            match = _PERIOD.match(period or "")
            if match is None:
                continue                        # trailing notes / blank rows below data
            raw = (self._value(value_cell, shared) or "").strip()
            if raw in _NULL:
                continue                        # "…" = the series did not exist yet
            try:
                value = Decimal(raw)
            except InvalidOperation:
                raise ParseError(f"{self.series_key}: {col_letter}{row.get('r')}: "
                                 f"unparseable value {raw!r}") from None
            obs_date = date(int(match.group(1)), int(match.group(2)), 1)
            observations.append(Obs(
                obs_date, value, raw, point_key=f"{match.group(1)}-{match.group(2)}",
                unit=str(cfg.get("unit", "USD/MT")),
                currency=str(cfg.get("currency", "USD")),
                locator=f"{sheet_name}!{col_letter}{row.get('r')}"))

        if not observations:
            raise ParseError(f"{self.series_key}: column {column!r} yielded no rows "
                             f"— header moved or sheet layout changed")
        dates = [o.obs_date for o in observations]
        return ParsedBatch(tuple(observations),
                           (Coverage(min(dates), max(dates), basis="payload"),))

    # ---------------------------------------------------------------- helpers
    @staticmethod
    def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
        try:
            root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        except KeyError:
            return []
        return ["".join(t.text or "" for t in si.iter(f"{_NS}t"))
                for si in root.iter(f"{_NS}si")]

    def _sheet_for(self, zf: zipfile.ZipFile, name: str) -> ET.Element:
        workbook = ET.fromstring(zf.read("xl/workbook.xml"))
        rid = None
        for sheet in workbook.iter(f"{_NS}sheet"):
            if sheet.get("name") == name:
                rid = sheet.get(f"{_R}id")
                break
        if rid is None:
            raise ParseError(f"{self.series_key}: no worksheet named {name!r}")
        rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        target = None
        for rel in rels:
            if rel.get("Id") == rid:
                target = rel.get("Target")
                break
        if target is None:
            raise ParseError(f"{self.series_key}: sheet {name!r} has no rel target")
        path = "xl/" + target.lstrip("/") if not target.startswith("xl/") else target
        return ET.fromstring(zf.read(path))

    def _locate_column(self, sheet: ET.Element, shared: list[str],
                       column: str) -> tuple[str, int]:
        """Find the column letter whose header cell exactly equals `column`."""
        for row in sheet.iter(f"{_NS}row"):
            for cell in row.findall(f"{_NS}c"):
                if self._value(cell, shared) == column:
                    return self._col(cell.get("r")), int(row.get("r", 0))
        raise ParseError(f"{self.series_key}: header {column!r} not found in sheet")

    @staticmethod
    def _value(cell: ET.Element, shared: list[str]) -> str | None:
        v = cell.find(f"{_NS}v")
        if v is None or v.text is None:
            # inline strings (t="inlineStr") carry text under <is><t>
            is_node = cell.find(f"{_NS}is")
            if is_node is not None:
                return "".join(t.text or "" for t in is_node.iter(f"{_NS}t"))
            return None
        if cell.get("t") == "s":
            index = int(v.text)
            return shared[index] if 0 <= index < len(shared) else None
        return v.text

    @staticmethod
    def _col(ref: str | None) -> str:
        match = _COL.match(ref or "")
        return match.group(1) if match else ""
