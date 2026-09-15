"""Catalog identifiers shared by cli.py, config.py, schedule_win.py and export.py.

Kept deliberately tiny and stdlib-only (no openpyxl import): `feedstock refresh --catalog
coalchem` must compute its ingest scope (which series to fetch) without paying for the
optional export dependency, exactly like the existing `grease` scope.

S0 registry refactor (2026-09-06): a fourth book now costs one `books/<name>.py` module +
one companion toml + one line in BOOKS below, instead of an if/elif in each of cli.py,
config.py and schedule_win.py. `BookScope` carries only what those three modules need
(ingest-scope prefixes, the companion toml, the 更新價格 label, the workbook file stem) —
never openpyxl-shaped data (TREE/SHORT/VIEW live in books/<name>.py, which export.py reads).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class BookScope:
    """One catalog's ingest/registration scope.

    `prefixes`: series_key prefixes owned by this book — `()` for the *residual* book
    (petrochem: feedstock.toml + feedstock.generated.toml are the base; every series not
    claimed by another book's prefix falls to it, see `scope_keys`).
    `shared`: full series keys this book reuses unchanged from another book (no duplicate
    ingestion) — e.g. coalchem's mainline 生意社 spines.
    `fut`: series keys on this book that are multi-contract futures settlements collapsing
    to one value per day via `export._near_month` (a subset of `shared` or the book's own
    coal.* keys).
    `toml`: the companion config file this book's own series live in, or None when the book
    is the residual one (its series live in feedstock.toml / feedstock.generated.toml)."""
    name: str
    label: str
    file_stem: str
    prefixes: tuple[str, ...] = ()
    shared: tuple[str, ...] = ()
    fut: frozenset[str] = field(default_factory=frozenset)
    toml: str | None = None


# Series that exist only for the coalchem book carry this prefix: coal.cn.spot.<slug>,
# coal.cn.fut.dce.<slug>, coal.cn.idx.<slug>.
_COAL_PREFIX = "coal."

# Mainline series reused unchanged by the coalchem book (no duplicate ingestion) — full
# series keys, resolved against feedstock.toml AND its companion feedstock.generated.toml
# (config.py merges the two; a grep of feedstock.toml alone misses the latter) on
# 2026-09-05. The real 生意社 spines DO exist for 甲苯/混二甲苯/苯酐/順酐/甲醇 in
# feedstock.generated.toml (cn.spot.toluene ~L759, cn.spot.mixed_xylene ~L1099,
# cn.spot.pa ~L714, cn.spot.ma ~L901, cn.spot.methanol ~L1113) — these are the spines the
# coal book's COAL_TREE columns bind to; the *_cngold columns are their 金投 fills, listed
# in COAL_HISTORY_FILL, not stand-alone tree columns. cn.spot.benzene (純苯) also exists but
# has no row in the coal book (no 純苯 product on this desk's coal-chemical list).
_COAL_SHARED: tuple[str, ...] = (
    "cn.fut.czce.methanol",         # 甲醇期貨（鄭商所，近月）
    "cn.spot.methanol",             # 甲醇現貨脊柱（生意社板14）
    "cn.spot.toluene",              # 甲苯脊柱（生意社）— 加氫甲苯的代理欄
    "cn.spot.toluene_cngold",       # 甲苯·金投（回補欄）
    "cn.spot.mixed_xylene",         # 混二甲苯脊柱（生意社）— 加氫二甲苯的代理欄
    "cn.spot.mixed_xylene_cngold",  # 混二甲苯·金投（回補欄）
    "cn.spot.pa",                   # 苯酐脊柱（生意社）
    "cn.spot.pa_cngold",            # 苯酐·金投（回補欄）
    "cn.spot.ma",                   # 順酐脊柱（生意社）
    "cn.spot.ma_cngold",            # 順酐·金投（回補欄）
)

# Futures-settlement series on the coal book: multi-contract series (CZCE MA lists every
# delivery month) collapse to one value per day via export._near_month; single-point Sina
# 主力連續 series (DCE coke/coking-coal) pass through it unchanged.
_COAL_FUT: frozenset[str] = frozenset({
    "cn.fut.czce.methanol",
    "coal.cn.fut.dce.coke",
    "coal.cn.fut.dce.coking_coal",
})

# The registry, in launcher-branch order. Adding a fourth book: append one BookScope here
# (its own toml + books/<name>.py module) — cli.py/config.py/schedule_win.py all iterate
# this tuple, no other edit required.
# S3–S6 (2026-09-06): four chemical-chain books, chained off coalchem's shared spines
# (電石／炭黑) plus each other's own (PVC／燒鹼／硫酸／多晶矽…) — see the shared-key
# ownership table in the approved plan (§三 共用鍵歸屬).
_CHLORALKALI_SHARED: tuple[str, ...] = (
    "coal.cn.spot.calcium_carbide", "coal.cn.spot.calcium_carbide_cngold",   # 電石（煤化工擁有）
    "cn.spot.pvc", "cn.fut.dce.pvc",                                        # PVC（主線擁有）
    "cn.spot.ech", "cn.spot.po",                                             # 環氧氯丙烷／環氧丙烷（主線）
    "cn.spot.chlorinated_paraffin_cngold",                                  # 氯化石蠟（主線）
    "cn.spot.silicone_dmc",                                                 # 有機矽DMC（主線）
    "batt.cn.spot.metal_silicon", "batt.cn.fut.gfex.silicon",               # 金屬矽／工業矽期貨（鋰電新書擁有）
)
_FERTILIZER_SHARED: tuple[str, ...] = (
    "cn.spot.sulfur", "cn.spot.sulfur_cngold",                              # 硫磺（主線擁有）
    "coal.cn.spot.ammonium_sulfate_cngold", "coal.cn.spot.ammonium_sulfate_sci",  # 硫酸銨（煤化工擁有）
    "chlor.cn.spot.potassium_hydroxide",                                    # 氫氧化鉀（氯鹼書擁有）
)
_BATTERY_SHARED: tuple[str, ...] = (
    "cn.idx.nbs_polysilicon",                                               # 多晶矽旬報（主線擁有）
    "cn.spot.nmp_east_china_sci",                                           # NMP 卓創companion（主線擁有）
)
_INORGANIC_SHARED: tuple[str, ...] = (
    "fert.cn.spot.sulfuric_acid", "fert.cn.spot.nitric_acid", "fert.cn.spot.ammonia",  # 化肥書擁有
    "chlor.cn.spot.caustic_soda", "chlor.cn.spot.hydrochloric_acid",
    "chlor.cn.spot.soda_ash_light", "chlor.cn.spot.silica_white",           # 氯鹼書擁有
    "coal.cn.spot.calcium_carbide",                                         # 電石（煤化工擁有）
    "coal.cn.spot.carbon_black_cngold", "coal.cn.spot.carbon_black_sci",    # 炭黑（煤化工擁有）
)

BOOKS: tuple[BookScope, ...] = (
    BookScope(name="petrochem", label="石油化學", file_stem="petrochem-price"),
    BookScope(name="grease", label="油脂化工", file_stem="oleochem-price",
              prefixes=("grease.",), toml="feedstock.grease.toml"),
    BookScope(name="coalchem", label="煤化工", file_stem="coalchem-price",
              prefixes=(_COAL_PREFIX,), shared=_COAL_SHARED, fut=_COAL_FUT,
              toml="feedstock.coalchem.toml"),
    BookScope(name="chloralkali", label="氯鹼氟矽", file_stem="chloralkali-price",
              prefixes=("chlor.",), shared=_CHLORALKALI_SHARED,
              fut=frozenset({"chlor.cn.fut.czce.caustic_soda", "chlor.cn.fut.czce.soda_ash"}),
              toml="feedstock.chloralkali.toml"),
    BookScope(name="fertilizer", label="化肥農化", file_stem="fertilizer-price",
              prefixes=("fert.",), shared=_FERTILIZER_SHARED,
              fut=frozenset({"fert.cn.fut.czce.urea"}),
              toml="feedstock.fertilizer.toml"),
    BookScope(name="battery", label="鋰電光伏", file_stem="battery-price",
              prefixes=("batt.",), shared=_BATTERY_SHARED,
              fut=frozenset({"batt.cn.fut.gfex.lithium_carbonate", "batt.cn.fut.gfex.polysilicon",
                             "batt.cn.fut.gfex.silicon", "batt.cn.fut.shfe.nickel",
                             "batt.cn.fut.czce.glass"}),
              toml="feedstock.battery.toml"),
    BookScope(name="inorganic", label="無機鹽氣體", file_stem="inorganic-price",
              prefixes=("inorg.",), shared=_INORGANIC_SHARED,
              toml="feedstock.inorganic.toml"),
)


def book(name: str) -> BookScope:
    for b in BOOKS:
        if b.name == name:
            return b
    raise KeyError(f"no such book: {name!r}; known: {[b.name for b in BOOKS]}")


def scope_keys(scope: BookScope, items):
    """Filter `items` (objects with a `.key` str attribute, or plain strings) to one book's
    own ingest scope.

    A non-residual book (has `prefixes`) claims a key that starts with one of its prefixes
    or an FX rate (`intl.fx.*`, shared by every book — three cheap Yahoo series, fetched
    more than once costs nothing), plus any key explicitly listed in `shared`. The residual
    book (`prefixes == ()`, petrochem) claims everything NOT starting with another book's
    prefix — a series belongs to exactly one book, or (FX) to all three."""
    def key_of(item: object) -> str:
        return item if isinstance(item, str) else item.key  # type: ignore[attr-defined]

    if scope.prefixes:
        return [it for it in items
                if key_of(it).startswith((*scope.prefixes, "intl.fx.")) or key_of(it) in scope.shared]
    other_prefixes = tuple(p for b in BOOKS if b is not scope for p in b.prefixes)
    return [it for it in items if not key_of(it).startswith(other_prefixes)]


# ---- Back-compat aliases (existing tests and call sites import these directly) ----
COAL_PREFIX = _COAL_PREFIX
COAL_SHARED = _COAL_SHARED
COAL_FUT = _COAL_FUT
CATALOG_LABELS: dict[str, str] = {b.name: b.label for b in BOOKS}
