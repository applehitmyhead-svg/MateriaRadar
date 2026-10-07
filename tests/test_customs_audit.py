"""Correct national scopes, original units and weighted trade values."""
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.census_trade import CensusTrade
from feedstock.sources.comext import Comext
from feedstock.sources.comtrade import Comtrade
from feedstock.sources.estat_customs import EstatCustoms
from feedstock.sources.estat_hinbetsu import EstatHinbetsu
from feedstock.sources.krcustoms import KrCustoms

WINDOW = Window(date(2026, 1, 1), date(2026, 10, 7))


def test_census_litres_remain_litres_and_totals_are_checked():
    conf = cfg(hs="2905110000", flow="export", statistical_unit="L")
    body = [["E_COMMODITY", "ALL_VAL_MO", "QTY_1_MO", "UNIT_QY1", "time", "CTY_CODE", "DISTRICT", "DF"],
            ["2905110000", "1500000", "2000000", "L", "2026-08", "-", "-", "-"]]
    adapter = CensusTrade("test", conf)
    row = adapter.parse(make_response(json.dumps(body).encode()), WINDOW, conf).observations[0]
    assert (row.value, row.unit) == (Decimal("0.75"), "USD/L")
    body[1][-1] = "1"
    with pytest.raises(ParseError, match="subtotal"):
        adapter.parse(make_response(json.dumps(body).encode()), WINDOW, conf)
    with pytest.raises(ParseError, match="HS10"):
        adapter.parse(make_response(b"[]"), WINDOW, cfg(hs="290511", flow="export"))


@pytest.mark.parametrize("index", ["-1", "100000", "bad"])
def test_comext_rejects_invalid_flat_indexes(index):
    payload = json.loads(load_fixture("comext_methanol_import.json"))
    payload["value"][index] = 1
    conf = cfg(hs="290511", flow="import")
    with pytest.raises(ParseError, match="index"):
        Comext("test", conf).parse(make_response(json.dumps(payload).encode()), WINDOW, conf)


def test_comtrade_does_not_average_partner_prices_or_duplicate_totals():
    rows = [dict(period=202608, reporterCode=410, partnerCode=156, netWgt=20000, primaryValue=10000),
            dict(period=202608, reporterCode=410, partnerCode=392, netWgt=60000, primaryValue=60000)]
    conf = cfg(reporter=410, hs="381700", flow="export")
    adapter = Comtrade("test", conf)
    row = adapter.parse(make_response(json.dumps({"data": rows}).encode()), WINDOW, conf).observations[0]
    assert row.value == Decimal("875.00")  # 70,000 USD / 80 MT, not (500+1000)/2
    rows.append(rows[0])
    with pytest.raises(ParseError, match="duplicate"):
        adapter.parse(make_response(json.dumps({"data": rows}).encode()), WINDOW, conf)
    with pytest.raises(ParseError, match="truncated"):
        adapter.parse(make_response(json.dumps({"data": [rows[0]] * 500}).encode()), WINDOW, conf)


@pytest.mark.parametrize("field,value", [("cmdCode", "290511"), ("flowCode", "M"), ("reporterCode", 392)])
def test_comtrade_rejects_wrong_trade_scope(field, value):
    row = dict(period=202608, reporterCode=410, partnerCode=156, cmdCode="381700", flowCode="X",
               netWgt=20000, primaryValue=10000)
    row[field] = value
    conf = cfg(reporter=410, hs="381700", flow="export")
    with pytest.raises(ParseError):
        Comtrade("test", conf).parse(make_response(json.dumps({"data": [row]}).encode()), WINDOW, conf)


def test_japan_discovers_latest_exact_port_import_file():
    cards = []
    for month, port, sid in [(7, "神戸", "107"), (8, "神戸", "108"), (9, "神戸（他地区）", "999"), (8, "東京", "100")]:
        cards.append(f'<article><a href="file-download?statInfId={sid}&amp;fileKind=1">CSV</a>'
                     f'<div>2026年{month}月分 税関別品別国別表 (輸入 速報) {port}</div></article>')
    conf = cfg(port="kobe", ids={}, discover_current=True)
    adapter = EstatCustoms("test", conf)
    request = adapter.plan(WINDOW, conf)[0]
    response = replace(make_response("".join(cards).encode()), request=request)
    follow = adapter.follow(response, WINDOW, conf)
    assert len(follow) == 1 and "statInfId=108" in follow[0].url
    assert not adapter.parse(response, WINDOW, conf).observations
    with pytest.raises(ParseError, match="matching"):
        adapter.follow(replace(response, body=b"<article>No matching release</article>"), WINDOW, conf)


def test_korea_duplicates_are_rejected_and_actual_direction_is_recorded():
    conf = cfg(hsk="2909491000", flow="auto")
    adapter = KrCustoms("test", conf)
    body = json.loads(load_fixture("krcustoms_teg_2024.json"))
    window = Window(date(2024, 1, 1), date(2024, 12, 31))
    rows = adapter.parse(make_response(json.dumps(body).encode()), window, conf).observations
    assert all("basis=" in row.locator and "net_mt=" in row.locator for row in rows)
    body["items"].append(next(item for item in body["items"] if item["priodTitle"].startswith("2024.")))
    with pytest.raises(ParseError, match="duplicate"):
        adapter.parse(make_response(json.dumps(body).encode()), window, conf)


def test_japan_national_discovery_does_not_mix_export_or_other_chapters():
    body = ('<article><a href="file-download?statInfId=501&amp;fileKind=1">CSV</a>'
            '<div>2026年8月分 品別国別表 (輸入 速報) ５部 25-27類</div></article>'
            '<article><a href="file-download?statInfId=601&amp;fileKind=1">CSV</a>'
            '<div>2026年9月分 品別国別表 (輸入 速報) ６部 28-38類</div></article>'
            '<article><a href="file-download?statInfId=502&amp;fileKind=1">CSV</a>'
            '<div>2026年9月分 品別国別表 (輸出 確報) ５部 25-27類</div></article>')
    conf = cfg(hs="271019142", flow="import", ids={}, discover_current=True)
    adapter = EstatHinbetsu("test", conf)
    request = adapter.plan(WINDOW, conf)[0]
    response = replace(make_response(body.encode()), request=request)
    assert "statInfId=501" in adapter.follow(response, WINDOW, conf)[0].url


def test_japan_national_rejects_unexpected_quantity_unit():
    conf = cfg(hs="271019142", flow="import")
    content = load_fixture("estat_hinbetsu_np.csv").replace(b',KG,', b', L,')
    with pytest.raises(ParseError, match="kilograms"):
        EstatHinbetsu("test", conf).parse(make_response(content), WINDOW, conf)
