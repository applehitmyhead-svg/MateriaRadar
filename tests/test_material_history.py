import json
from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from conftest import load_fixture, make_response
from feedstock.config import load
from feedstock.errors import ParseError
from feedstock.model import SourceConfig, Window
from feedstock.sources.chemicalbook_quotes import ChemicalbookQuotes
from feedstock.sources.oilchem_supplier import OilchemSupplier
from feedstock.sources.ppi_benchmark_history import follow_listing, parse_listing

WINDOW = Window(date(2010, 1, 1), date(2026, 10, 16))
CBKEY = 'cn.spot.dcpd_98_chuanheyuan_cb'


def test_carbon_exact_historical_formats_and_explicit_no_quote():
    raw = load_fixture('oilchem_carbon_history.json')
    adapter = OilchemSupplier('carbon', SourceConfig({}))
    batch = adapter.parse(make_response(raw), WINDOW, SourceConfig({}))
    assert len(batch.observations) == 5
    assert any(o.obs_date == date(2023, 11, 24) and o.value == 125 for o in batch.observations)
    assert any(o.obs_date == date(2024, 9, 23) and o.value == 135 for o in batch.observations)
    assert sum(o.status == 'no_quote' and o.value is None for o in batch.observations) == 1
    assert all(p.start == p.end for p in batch.coverage)


def test_carbon_quote_date_must_agree_with_publication_even_if_url_was_created_yesterday():
    data = json.loads(load_fixture('oilchem_carbon_history.json'))
    row = next(r for r in data['response']['list'] if r['articleId'] == 26830566)
    row['contentWithOutHtmlTag'] = row['contentWithOutHtmlTag'].replace('9月23日', '9月22日')
    with pytest.raises(ParseError, match='dates disagree'):
        OilchemSupplier('carbon', SourceConfig({})).parse(make_response(json.dumps(data).encode()), WINDOW, SourceConfig({}))


def test_carbon_deep_archive_uses_complete_bounded_pages():
    adapter = OilchemSupplier('carbon', SourceConfig({}))
    req = adapter.plan(WINDOW, SourceConfig({}))[0]
    assert len(adapter.plan(WINDOW, SourceConfig({}))) == 1
    data = json.loads(load_fixture('oilchem_carbon_supplier.json'))
    data['response'].update(list=data['response']['list']*5, total=21, pageNum=1, pages=2)
    res = replace(make_response(json.dumps(data).encode()), request=req)
    following = adapter.follow(res, WINDOW, SourceConfig({}))
    assert len(following) == 1 and 'pageNum=2' in following[0].url
    data['response']['list'].pop()
    with pytest.raises(ParseError, match='truncated'):
        adapter.follow(replace(res, body=json.dumps(data).encode()), WINDOW, SourceConfig({}))


def cbparse(body, *, key=CBKEY, window=WINDOW, url='https://www.chemicalbook.com/PriceInfo_1087886.htm'):
    spec = load().by_key(key)
    return ChemicalbookQuotes(key, spec.source_config()).parse(make_response(body, url=url), window, spec.source_config())


def test_dcpd_historical_report_keeps_supplier_grade_and_actual_dates():
    batch = cbparse(load_fixture('chemicalbook_dcpd_report.html'))
    assert [(o.obs_date, o.value) for o in batch.observations] == [(date(2026, 9, 28), Decimal('7000')), (date(2026, 9, 29), Decimal('7000'))]
    assert all(o.unit == 'CNY/MT' for o in batch.observations)
    assert len(cbparse(load_fixture('chemicalbook_dcpd_report.html'), window=Window(date(2026, 9, 29), date(2026, 9, 29))).observations) == 1
    assert not cbparse(load_fixture('chemicalbook_dcpd_report.html'), window=Window(date(2026, 10, 1), date(2026, 10, 16))).observations


@pytest.mark.parametrize('old,new', [('双环戊二烯最新价格','其他产品最新价格'),('元/吨','元/公斤'),('2026年9月29日','2026年9月27日')])
def test_dcpd_report_rejects_wrong_product_units_and_period(old, new):
    with pytest.raises(ParseError):
        cbparse(load_fixture('chemicalbook_dcpd_report.html').decode().replace(old,new).encode())


def test_dcpd_historical_suppliers_stay_independent():
    body = load_fixture('chemicalbook_dcpd_report.html')
    a = cbparse(body)
    b = cbparse(body, key='cn.spot.dcpd_98_hengjiu_cb')
    assert {o.value for o in a.observations} == {Decimal('7000')}
    assert {o.value for o in b.observations} == {Decimal('7400')}
    assert all('武汉市恒久' in o.locator and '|98|' in o.locator for o in b.observations)


def test_dcpd_archive_pagination_does_not_use_mixed_index_prices():
    spec=load().by_key(CBKEY)
    cfg=spec.source_config()
    adapter=ChemicalbookQuotes(CBKEY,cfg)
    body=load_fixture('chemicalbook_dcpd_archive.html')
    res=make_response(body,url='https://www.chemicalbook.com/PriceInfoAll_CB3854309.htm')
    assert not adapter.parse(res,WINDOW,cfg).observations
    requests=adapter.follow(res,WINDOW,cfg)
    assert sum('PriceInfoAll_' in r.url for r in requests)==24
    assert sum('/PriceInfo_' in r.url for r in requests)==2
    assert not adapter.follow(make_response(body,url='https://www.chemicalbook.com/PriceInfo_1087886.htm'),WINDOW,cfg)
    with pytest.raises(ParseError):
        adapter.follow(replace(res,body=body.replace(b'number="25"',b'number="501"')),WINDOW,cfg)


@pytest.mark.parametrize('name,commodity,pid',[('ma','顺酐',656),('pa','苯酐',916)])
def test_published_benchmarks_validate_dates_and_never_replace_later_period(name,commodity,pid):
    cfg=SourceConfig({'commodity':commodity})
    body=load_fixture('ppi_'+name+'_benchmark_news.html')
    res=make_response(body,url=f'https://www.100ppi.com/news/list-14-1217-{pid}-1.html')
    full=parse_listing(res,WINDOW,cfg)
    assert len(full.observations)==3
    assert all(o.unit=='CNY/MT' and o.currency=='CNY' for o in full.observations)
    historical=SourceConfig({'commodity':commodity,'history_before':'2026-10-14'})
    assert [o.obs_date for o in parse_listing(res,WINDOW,historical).observations]==[date(2026,10,13)]
    missing=replace(res,body=body.replace('元/吨'.encode(),b''))
    assert not parse_listing(missing,WINDOW,cfg).observations
    assert len(follow_listing(missing,WINDOW,cfg))==3
    with pytest.raises(ParseError):
        parse_listing(replace(res,body=body.replace('10月15日'.encode(),'10月14日'.encode())),WINDOW,cfg)
    with pytest.raises(ParseError):
        parse_listing(replace(res,body=body.replace('元/吨'.encode(),b'USD/bbl')),WINDOW,cfg)


@pytest.mark.parametrize('name,word,number,value',[('ma','顺酐',2245107,'7280.00'),('pa','苯酐',2245135,'8062.50')])
def test_early_unitless_articles_use_the_original_benchmark_identity(name,word,number,value):
    from feedstock.sources.ppi_benchmark_history import parse_article
    cfg=SourceConfig({'commodity':word})
    body=load_fixture(f'ppi_{name}_benchmark_unitless.html')
    response=make_response(body,url=f'https://www.100ppi.com/news/detail-20220816-{number}.html')
    point=parse_article(response,WINDOW,cfg).observations[0]
    assert point.obs_date==date(2022,8,16) and point.value==Decimal(value) and point.unit=='CNY/MT'
    bad=body.replace((b'/660---' if name=='ma' else b'/541---'),b'/999---')+b'<aside>CNY/MT</aside>'
    with pytest.raises(ParseError,match='unit/product'):
        parse_article(replace(response,body=bad),WINDOW,cfg)


def test_phenolic_solid_history_does_not_take_the_liquid_price():
    from feedstock.sources.oilchem_phenolic import OilchemPhenolic
    spec=load().by_key('cn.spot.phenolic_resin_2123_chengfeng_oilchem')
    cfg=spec.source_config()
    body=load_fixture('oilchem_phenolic_history.json')
    batch=OilchemPhenolic(spec.key,cfg).parse(make_response(body),WINDOW,cfg)
    assert {o.obs_date for o in batch.observations}=={date(2021,9,7),date(2026,2,14),date(2026,10,15)}
    assert {o.value for o in batch.observations}=={Decimal('12200'),Decimal('9000'),Decimal('12100')}
    assert all(o.unit=='CNY/MT' and '2123-solid' in o.locator for o in batch.observations)
    for old,new in [('2123固体','2127固体'),('含税','未税'),('元/吨','元/公斤')]:
        changed=body.decode().replace(old,new).encode()
        with pytest.raises(ParseError):
            OilchemPhenolic(spec.key,cfg).parse(make_response(changed),WINDOW,cfg)


def test_conflicting_historical_offers_are_retained_as_evidence_without_a_guessed_price():
    batch=cbparse(load_fixture('chemicalbook_dcpd_conflict.html'),key='cn.spot.dcpd_98_hengjiu_cb',url='https://www.chemicalbook.com/PriceInfo_699361.htm')
    assert batch.warnings and any('2025-06-20' in w for w in batch.warnings)
    assert date(2025,6,20) not in {o.obs_date for o in batch.observations}
    assert len(batch.observations)==2 and all(o.value==9000 for o in batch.observations)
