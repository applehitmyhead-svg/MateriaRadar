"""Adapter registry.

An explicit dict, not pkgutil auto-import: it is greppable, import order is
deterministic, and a half-finished adapter with a syntax error cannot take down
`feedstock doctor` — the exact command you reach for when things are broken.
"""

from __future__ import annotations

from .sources.baiinfo_lead import BaiinfoLead
from .sources.cctd_echarts import CctdEcharts
from .sources.chemicalbook_quotes import ChemicalbookQuotes
from .sources.cngold_price import CngoldPrice
from .sources.comext import Comext
from .sources.comtrade import Comtrade
from .sources.cpc_lpg_notice import CpcLpgNotice
from .sources.cpc_price import CpcPrice
from .sources.czce_daily import CzceDaily
from .sources.estat_customs import EstatCustoms
from .sources.estat_hinbetsu import EstatHinbetsu
from .sources.fred_csv import FredCsv
from .sources.gimni_json import GimniJson
from .sources.icc_weekly import IccWeekly
from .sources.krcustoms import KrCustoms
from .sources.methanex import Methanex
from .sources.moea_oil import MoeaOil
from .sources.mofcom_intl_price import MofcomIntlPrice
from .sources.mpob_daily import MpobDaily
from .sources.mysteel_hot import MysteelHot
from .sources.mysteel_nenghua import MysteelNenghua
from .sources.mysteel_quote import MysteelQuote
from .sources.mysteel_summary import MysteelSummary
from .sources.mysteel_tip import MysteelTip
from .sources.nbs_bulk_price import NbsBulkPrice
from .sources.oilchem_channel import OilchemChannel
from .sources.oilchem_phenolic import OilchemPhenolic
from .sources.oilchem_public_daily import OilchemPublicDaily
from .sources.oilchem_supplier import OilchemSupplier
from .sources.opinet import Opinet
from .sources.ppi_board import PpiBoard
from .sources.ppi_quotes import PpiQuotes
from .sources.qianzhan_xdata import QianzhanXdata
from .sources.sci99_infolist import Sci99Infolist
from .sources.sgx_settle import SgxSettle
from .sources.shfe_daily import ShfeDaily
from .sources.sina_futures import SinaFutures
from .sources.worldbank_pinksheet import WorldbankPinksheet
from .sources.yahoo_chart import YahooChart

SOURCES = {cls.name: cls for cls in
           (OilchemPhenolic, OilchemSupplier, ChemicalbookQuotes, PpiBoard, PpiQuotes, Comtrade, CzceDaily, ShfeDaily, YahooChart, MoeaOil,
            MysteelHot, Opinet, EstatCustoms, FredCsv, MysteelSummary, MysteelQuote,
            KrCustoms, QianzhanXdata, MysteelNenghua, WorldbankPinksheet, GimniJson,
            MpobDaily, EstatHinbetsu, CngoldPrice, SgxSettle, CpcPrice, MysteelTip,
            MofcomIntlPrice, SinaFutures, IccWeekly, BaiinfoLead, OilchemChannel, Sci99Infolist,
            NbsBulkPrice, CctdEcharts, CpcLpgNotice, Methanex, Comext, OilchemPublicDaily)}


def get(source_type: str):
    try:
        return SOURCES[source_type]
    except KeyError:
        raise KeyError(
            f"unknown source type {source_type!r}; known: {sorted(SOURCES)}"
        ) from None
