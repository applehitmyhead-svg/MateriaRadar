import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from feedstock import config, export, registry
from feedstock.errors import ParseError
from feedstock.model import Response, SourceConfig, Window
from feedstock.sources.oilchem_supplier import OilchemSupplier

KEY = 'cn.spot.carbon_fiber_t700_12k_guotai'
CFG = SourceConfig({})
WINDOW = Window(date(2026, 9, 1), date(2026, 10, 15))
RAW = json.loads((Path(__file__).parent / 'fixtures/oilchem_carbon_supplier.json').read_bytes())

def response(data=None):
    return Response(OilchemSupplier(KEY, CFG).plan(WINDOW, CFG)[0], 200, {}, json.dumps(RAW if data is None else data).encode(), 'fixture', datetime(2026, 10, 20, tzinfo=UTC))

def test_public_listing_keeps_dates_units_basis_and_real_weekend_offers():
    batch = OilchemSupplier(KEY, CFG).parse(response(), WINDOW, CFG)
    assert len(batch.observations) == 4
    assert batch.observations[-1].obs_date == date(2026, 10, 15)
    assert all(p.value == Decimal('135') and p.unit == 'CNY/kg' and (p.currency == 'CNY') for p in batch.observations)
    weekend = json.loads((Path(__file__).parent / 'fixtures/oilchem_carbon_supplier_weekend.json').read_bytes())
    actual = OilchemSupplier(KEY, CFG).parse(response(weekend), WINDOW, CFG)
    assert date(2026, 9, 20) in [p.obs_date for p in actual.observations]
    assert all(c.start == c.end for c in batch.coverage)
    assert all('VAT-included;EXW;url=https://www.oilchem.net/' in p.locator for p in batch.observations)

@pytest.mark.parametrize('old,new', [('T70012K', 'T30012K'), ('T70012K', 'T70024K'), ('国泰大成', '吉林化纤'), ('元/公斤', '元/吨'), ('含税出厂', '未税送到'), ('135', '****'), ('135', '0'), ('10月15日', '10月14日')])
def test_incomplete_or_changed_quote_is_never_guessed(old, new):
    data = json.loads(json.dumps(RAW))
    data['response']['list'][0]['contentWithOutHtmlTag'] = data['response']['list'][0]['contentWithOutHtmlTag'].replace(old, new)
    with pytest.raises(ParseError):
        OilchemSupplier(KEY, CFG).parse(response(data), WINDOW, CFG)

@pytest.mark.parametrize('field,value', [('url', 'https://attacker.example/26-1015-11-c8d040f815440b09.html'), ('publishTime', 0), ('title', '[碳纤维]：吉林化纤碳纤维价格快讯')])
def test_identity_and_date_consistency(field, value):
    data = json.loads(json.dumps(RAW))
    data['response']['list'][0][field] = value
    with pytest.raises(ParseError):
        OilchemSupplier(KEY, CFG).parse(response(data), WINDOW, CFG)

def test_truncated_pagination_and_duplicate_dates_are_errors():
    for duplicate in [False, True]:
        data = json.loads(json.dumps(RAW))
        data['response']['total'] += 1
        if duplicate:
            data['response']['list'].append(data['response']['list'][0])
        with pytest.raises(ParseError):
            OilchemSupplier(KEY, CFG).parse(response(data), WINDOW, CFG)

def test_empty_window_does_not_create_daily_prices():
    data = json.loads(json.dumps(RAW))
    data['response']['list'] = []
    data['response']['total'] = 0
    assert not OilchemSupplier(KEY, CFG).parse(response(data), WINDOW, CFG).observations
    assert not OilchemSupplier(KEY, CFG).parse(response(), Window(date(2026, 10, 16), date(2026, 10, 20)), CFG).observations

def test_contiguous_small_requests_and_catalog():
    requests = OilchemSupplier(KEY, CFG).plan(WINDOW, CFG)
    assert len(requests) == 4
    previous = None
    for request in requests:
        q = parse_qs(urlsplit(request.url).query)
        a, b = (int(q['startPublishTime'][0]), int(q['endPublishTime'][0]))
        assert b - a < 13 * 86400000
        if previous is not None:
            assert a == previous + 1
        previous = b
    spec = next(s for s in config.load().series if s.key == KEY)
    assert registry.get(spec.source) is OilchemSupplier
    assert spec.unit == 'CNY/kg' and spec.price_type == 'producer'
    assert export._series_key_of('carbon_fiber_t700_12k_guotai') == KEY
    assert 'carbon_fiber_t700_12k_guotai' not in export.HISTORY_FILL


def test_chinese_grade_caption_survives_legacy_catalog_short_name():
    from feedstock.commodity_names import display_names
    spec = next(s for s in config.load().series if s.key == KEY)
    names = display_names(KEY, spec.adapter_config['chinese_name'], spec.adapter_config['english_name'])
    assert 'T700' in names.chinese and '12K' in names.chinese
    assert 'T700' in names.english and names.abbreviation == 'CF'
