"""Regressions for the November source failures; no live network required."""
from __future__ import annotations

import ssl
import sys
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from conftest import cfg, make_response
from feedstock.errors import ParseError
from feedstock.model import Request, Window
from feedstock.sources.methanex import Methanex
from feedstock.sources.mysteel_hot import MysteelHot
from feedstock.transport import Transport, _add_public_roots

TOKEN = b"a" * 32
CHALLENGE = (b'<script>var token="' + TOKEN
             + b'";document.cookie="HW_CHECK="+token;</script><p>Business Society</p>')


@pytest.mark.parametrize("host", ["top.100ppi.com", "wax.100ppi.com", "100ppi.com"])
def test_ppi_static_cookie_does_not_depend_on_old_visible_text(monkeypatch, host):
    transport = Transport()
    calls = []

    def raw(request, *, etag, last_modified):
        calls.append((etag, last_modified, dict(transport._cookies.get(host, {}))))
        return (CHALLENGE if len(calls) == 1 else b"<table>prices</table>", {}, 200)

    monkeypatch.setattr(transport, "_raw", raw)
    result = transport._once(Request("board", f"https://{host}/price"),
                             etag="old", last_modified="yesterday")
    assert result.body == b"<table>prices</table>"
    assert calls == [("old", "yesterday", {}), (None, None, {"HW_CHECK": TOKEN.decode()})]


@pytest.mark.parametrize("host,body", [
    ("example.com", CHALLENGE), ("100ppi.com.example.com", CHALLENGE),
    ("top.100ppi.com", CHALLENGE + b"x" * 4096),
    ("top.100ppi.com", CHALLENGE + b'"' + b"b" * 32 + b'"'),
    ("top.100ppi.com", TOKEN + b" HW_CHECK"),
])
def test_cookie_replay_is_host_scoped_bounded_and_unambiguous(monkeypatch, host, body):
    transport = Transport()
    calls = []

    def raw(*_args, **_kwargs):
        calls.append(1)
        return body, {}, 200

    monkeypatch.setattr(transport, "_raw", raw)
    transport._once(Request("probe", f"https://{host}/"), etag=None, last_modified=None)
    assert calls == [1]
    assert not transport._cookies


def test_cookie_interstitial_retry_is_bounded(monkeypatch):
    transport = Transport()
    calls = []

    def raw(*_args, **_kwargs):
        calls.append(1)
        return CHALLENGE, {}, 200

    monkeypatch.setattr(transport, "_raw", raw)
    transport._once(Request("probe", "https://top.100ppi.com/"), etag=None, last_modified=None)
    assert len(calls) == 2


def test_public_roots_are_added_for_nonfrozen_runs_without_replacing_os_store(monkeypatch):
    seen = []
    context = SimpleNamespace(load_verify_locations=lambda **kw: seen.append(kw),
                              verify_mode=ssl.CERT_REQUIRED, check_hostname=True)
    monkeypatch.setitem(sys.modules, "certifi", SimpleNamespace(where=lambda: "public-roots.pem"))
    _add_public_roots(context)
    assert seen == [{"cafile": "public-roots.pem"}]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_core_without_optional_certifi_keeps_os_verification(monkeypatch):
    from feedstock import paths

    context = ssl.create_default_context()
    monkeypatch.setitem(sys.modules, "certifi", None)
    monkeypatch.setattr(paths, "is_frozen", lambda: False)
    _add_public_roots(context)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname


def test_methanex_posted_date_accepts_provider_space_before_comma():
    body = b"""<table><tr><td>China (Valid December 1, 2026 - December 31, 2026)
    China Posted Contract Price Posted November 27 , 2026</td><td>USD 580/MT</td></tr></table>"""
    conf = cfg(region="cn")
    batch = Methanex("cn", conf).parse(make_response(body, request_key="methanex:current"),
                                       Window(date(2026, 11, 1), date(2026, 12, 1)), conf)
    assert [(o.obs_date, o.value, o.unit, o.point_key) for o in batch.observations] == [
        (date(2026, 12, 1), Decimal("580"), "USD/MT", "2026-12")]


def _luan_config(**extra):
    return cfg(title_regex=r"隆众资讯(?P<y>\d{4})年(?P<m>\d{1,2})月(?P<d>\d{1,2})日报道：潞安化工液蜡价格快讯",
               value_regex=r"液体石蜡2#（轻蜡）[^0-9]{0,4}(\d{4,5})", **extra)


def test_exact_luan_no_quote_keeps_other_grade_prices_out():
    conf = _luan_config(no_quote_regex=r"液体石蜡2#（轻蜡）[-—]+(?=[；;。])")
    body = "隆众资讯2026年11月30日报道：潞安化工液蜡价格快讯，全馏分液体石蜡2#（重蜡）起拍价8440；液体石蜡2#（轻蜡）-；费托软蜡起拍价7560。".encode()
    batch = MysteelHot("luan", conf).parse(make_response(body), Window(date(2026, 11, 1), date(2026, 12, 1)), conf)
    assert len(batch.observations) == 1
    observation = batch.observations[0]
    assert (observation.obs_date, observation.value, observation.status) == (date(2026, 11, 30), None, "no_quote")


def test_missing_luan_price_remains_an_error_without_explicit_no_quote():
    conf = _luan_config(no_quote_regex=r"液体石蜡2#（轻蜡）[-—]+(?=[；;。])")
    body = "隆众资讯2026年11月30日报道：潞安化工液蜡价格快讯，重蜡8440，价格请登录查看。".encode()
    with pytest.raises(ParseError, match="hit nothing"):
        MysteelHot("luan", conf).parse(make_response(body), Window(date(2026, 11, 1), date(2026, 12, 1)), conf)


def benzene_body(unit="美元/吨", market="FOB韩国", title="纯苯一周前瞻（20261130）"):
    return (f"<h1>{title}</h1><p>一、关注点 FOB韩国涨10至943元/吨 二、价格表单 三、行情展望</p>"
            "<table><tr><td>区域</td><td>11月27日</td><td>11月26日</td><td>涨跌率</td></tr>"
            f"<tr><td>{market}</td><td>943</td><td>933</td><td>1.07%</td></tr>"
            f"<tr><td>FOB韩国、CFR中国纯苯：{unit}；国内纯苯：元/吨。</td></tr></table>")


def test_benzene_uses_explicit_table_dates_and_unit_not_mistyped_summary():
    from datetime import date

    from feedstock.model import SourceConfig, Window
    from feedstock.sources.oilchem_public_daily import OilchemPublicDaily
    from test_oilchem_public_daily import response
    cfg = SourceConfig({"market": "benzene_fob_korea"})
    adapter = OilchemPublicDaily("benzene", cfg)
    batch = adapter.parse(response(benzene_body(), "oilchem-daily:article:2026-11-30:1"),
                          Window(date(2026,11,1),date(2026,11,30)), cfg)
    assert [(p.obs_date.isoformat(), str(p.value), p.unit) for p in batch.observations] == [
        ("2026-11-26", "933", "USD/MT"), ("2026-11-27", "943", "USD/MT")]


@pytest.mark.parametrize("changes", [{"unit":"元/吨"}, {"market":"CFR中国"},
                                     {"title":"纯苯早间提示（20261127）"}])
def test_benzene_wrong_unit_region_or_date_is_not_used(changes):
    from datetime import date

    from feedstock.model import SourceConfig, Window
    from feedstock.sources.oilchem_public_daily import OilchemPublicDaily
    from test_oilchem_public_daily import response
    cfg = SourceConfig({"market": "benzene_fob_korea"})
    adapter = OilchemPublicDaily("benzene", cfg)
    try:
        batch = adapter.parse(response(benzene_body(**changes), "oilchem-daily:article:2026-11-30:1"),
                              Window(date(2026,11,1),date(2026,11,30)), cfg)
    except ParseError:
        return
    assert not batch.observations and batch.warnings


def test_optional_dcpd_index_never_borrows_another_suppliers_or_grades_offer():
    from conftest import load_fixture
    from test_chemicalbook_quotes import parse
    raw = load_fixture("chemicalbook_dcpd.html").decode()
    for old, new in [("山东川禾源化学科技有限公司", "其他公司"), ("规格：98%", "规格：80%")]:
        text = "<h1>双环戊二烯价格</h1>" + raw.replace(old, new)
        batch = parse(text.encode())
        assert not batch.observations and not batch.coverage
    with pytest.raises(ParseError):
        parse(("<h1>其他产品价格</h1>" + raw.replace("规格：98%", "规格：80%")).encode())


def test_comtrade_requests_across_series_are_paced_and_still_cancellable(monkeypatch):
    from itertools import pairwise

    import feedstock.transport as module
    from conftest import make_response
    from feedstock.errors import FetchCancelled

    now = [10.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(module.time, "sleep", lambda delay: now.__setitem__(0, now[0] + delay))
    starts = []
    transport = Transport()
    def once(*args, **kwargs):
        starts.append(now[0])
        return make_response(b'{"data": []}')
    monkeypatch.setattr(transport, "_bounded_once", once)
    for period in ("201701", "201702", "201703"):
        transport.fetch(Request(period, "https://comtradeapi.un.org/public/v1/preview/C/M/HS"))
    assert all(b - a >= 1.099 for a, b in pairwise(starts))
    with pytest.raises(FetchCancelled):
        transport.fetch(Request("cancel", "https://comtradeapi.un.org/"), cancel=lambda: True)
    assert len(starts) == 3
