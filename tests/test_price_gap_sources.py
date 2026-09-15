"""Price-gap fixes use shipped configs and captured old/new source wording."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from conftest import load_fixture, make_response
from feedstock.archive import sha256_of
from feedstock.config import Config, load
from feedstock.engine import Engine
from feedstock.errors import ParseError
from feedstock.model import Response, SourceConfig, Window
from feedstock.sources.cngold_price import CngoldPrice
from feedstock.sources.sci99_infolist import Sci99Infolist
from feedstock.transport import Attempt

MAP = "fert.cn.spot.map_cngold"
MDI = "cn.spot.pure_mdi_sci"
KCL = "fert.cn.spot.potassium_chloride_sci"
WINDOW = Window(date(2025, 8, 1), date(2026, 9, 8))


def _sci_parse(key, body):
    conf = load().by_key(key).source_config()
    return Sci99Infolist(key, conf).parse(make_response(body), WINDOW, conf)


def test_mdi_real_stable_titles_recover_latest_days_without_date_shift():
    batch = _sci_parse(MDI, load_fixture("sci99_pure_mdi_infolist.json"))
    assert {obs.obs_date: obs.value for obs in batch.observations} == {
        date(2026, 9, 4): Decimal("20750"),
        date(2026, 9, 7): Decimal("20750"),
        date(2026, 9, 8): Decimal("20750"),
    }
    assert all(obs.currency == "CNY" and obs.unit == "CNY/MT" for obs in batch.observations)
    assert batch.observations[-1].locator == "sci99:45516362:20260908"
    assert not batch.warnings


@pytest.mark.parametrize("title", [
    "华东地区纯MDI市场价格稳定（20260908）",
    "华东纯MDI市场价格小幅上行(20260908)",
])
def test_mdi_both_region_and_parenthesis_forms(title):
    body = json.loads(load_fixture("sci99_pure_mdi_infolist.json"))
    body["data"]["list"] = [{**body["data"]["list"][0], "title": title}]
    batch = _sci_parse(MDI, json.dumps(body, ensure_ascii=False).encode())
    assert [(obs.obs_date, obs.value) for obs in batch.observations] == [
        (date(2026, 9, 8), Decimal("20750"))]


@pytest.mark.parametrize("title", [
    "华南纯MDI市场稳定（20260908）", "华东聚合MDI市场稳定（20260908）",
    "本周华东纯MDI市场展望（20260908）",
])
def test_mdi_does_not_accept_other_region_product_or_forecast(title):
    body = json.loads(load_fixture("sci99_pure_mdi_infolist.json"))
    body["data"]["list"] = [{**body["data"]["list"][0], "title": title}]
    with pytest.raises(ParseError, match="none of 1 items match title_regex"):
        _sci_parse(MDI, json.dumps(body, ensure_ascii=False).encode())


def test_kcl_real_national_import_aliases_preserve_previous_session_and_skip_port():
    batch = _sci_parse(KCL, load_fixture("sci99_kcl_national_infolist.json"))
    assert {obs.obs_date: obs.value for obs in batch.observations} == {
        date(2026, 3, 26): Decimal("3239"),
        date(2026, 7, 28): Decimal("3161.25"),
        date(2026, 7, 29): Decimal("3157.50"),
        date(2026, 7, 30): Decimal("3143.75"),
        date(2026, 7, 31): Decimal("3143.75"),  # Aug 3 Monday tip reports Friday
        date(2026, 9, 4): Decimal("3060"),
    }
    assert len(batch.warnings) == 1  # genuine 2025-09-09 port-only article
    assert "20250909" in batch.warnings[0]


@pytest.mark.parametrize("subject", [
    "国内主要港口62%白钾", "中国主要港口62%白钾", "国内62%白钾",
    "中国进口60%白钾", "国内进口62%红钾", "国内进口62%白钾出库价格",
])
def test_kcl_never_turns_port_or_other_grade_into_national_import_average(subject):
    body = json.loads(load_fixture("sci99_kcl_national_infolist.json"))
    item = body["data"]["list"][0]
    body["data"]["list"] = [{
        **item, "summary": f"{subject}市场均价（参考价）3250元/吨。"}]
    batch = _sci_parse(KCL, json.dumps(body, ensure_ascii=False).encode())
    assert not batch.observations
    assert len(batch.warnings) == 1


@pytest.mark.parametrize(("day", "value"), [
    ("2025-08-01", "3473.33"), ("2025-12-22", "3850.00"),
    ("2025-12-23", "3850.00"),
])
def test_map_shipped_config_accepts_exact_old_and_new_powder_rows(day, value):
    conf = load().by_key(MAP).source_config()
    batch = CngoldPrice(MAP, conf).parse(
        make_response(load_fixture(f"cngold_map_{day}.html"), request_key=f"cng:post:{day}"),
        WINDOW, conf)
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert (obs.obs_date, obs.value, obs.value_raw, obs.point_key) == (
        date.fromisoformat(day), Decimal(value), value, "")
    assert (obs.currency, obs.unit) == ("CNY", "CNY/MT")


def _map_parse(body):
    conf = load().by_key(MAP).source_config()
    return CngoldPrice(MAP, conf).parse(
        make_response(body.encode(), request_key="cng:post:2025-08-01"), WINDOW, conf)


def test_map_never_borrows_a_price_from_another_product_row():
    body = """<table><tr><th>产品价格</th></tr>
        <tr><td>磷酸一铵</td><td>55%粉状</td><td>暂无报价</td><td>（元/吨）</td></tr>
        <tr><td>磷酸二铵</td><td>55%粉状</td><td>9999.00</td><td>（元/吨）</td></tr>
        </table>"""
    assert not _map_parse(body).observations


@pytest.mark.parametrize(("old", "new"), [
    ("磷酸一铵", "磷酸二铵"), ("外观:粉状", "外观:粒状"),
    ("≥55%", "≥58%"), ("品级:一等品", "品级:二等品"),
    ("元/吨", "美元/吨"),
])
def test_map_old_alias_rejects_changed_product_grade_or_currency(old, new):
    body = load_fixture("cngold_map_2025-08-01.html").decode()
    assert old in body
    assert not _map_parse(body.replace(old, new)).observations


def test_map_rejects_conflicting_same_grade_rows():
    body = """<table><tr><th>产品价格</th></tr>
        <tr><td>磷酸一铵</td><td>55%粉状</td><td>3400.00</td><td>元/吨</td></tr>
        <tr><td>磷酸一铵</td><td>55%粉状</td><td>3600.00</td><td>元/吨</td></tr></table>"""
    with pytest.raises(ParseError, match="conflicting prices"):
        _map_parse(body)


def test_cngold_aliases_cannot_enable_page_wide_grade_matching():
    conf = SourceConfig({"grade_match": "55%粉状", "grade_aliases": ["powder"]})
    with pytest.raises(ParseError, match="requires product_match"):
        CngoldPrice(MAP, conf).parse(
            make_response(load_fixture("cngold_map_2025-08-01.html"),
                          request_key="cng:post:2025-08-01"), WINDOW, conf)


@pytest.mark.parametrize(("key", "product", "grade", "price"), [
    ("cn.spot.dmf_cngold", "DMF", "99.90%min;优等品", "4120.00"),
    ("cn.spot.meg_cngold", "乙二醇", "优等品;99.8%min", "4435.00"),
])
def test_map_alias_fix_does_not_authorize_unreviewed_dmf_or_meg_grades(
        key, product, grade, price):
    conf = load().by_key(key).source_config()
    body = ("<table><tr><th>产品价格</th></tr>"
            f"<tr><td>{product}</td><td>{grade}</td><td>{price}</td><td>元/吨</td></tr></table>")
    batch = CngoldPrice(key, conf).parse(
        make_response(body.encode(), request_key="cng:post:2025-08-01"), WINDOW, conf)
    assert not batch.observations


class MapFixtureTransport:
    def __init__(self):
        self.calls = []

    def fetch(self, request, *, etag=None, last_modified=None):
        self.calls.append(request.request_key)
        if request.request_key.startswith("cng:post:"):
            day = request.request_key.split(":")[2]
            body = load_fixture(f"cngold_map_{day}.html")
        else:
            body = """<a href="https://jiage.cngold.org/c/2025-08-01/c10007317.html">磷酸一铵</a>
                <a href="https://jiage.cngold.org/c/2025-12-23/c10247848.html">磷酸一铵</a>""".encode()
        finished = datetime(2026, 9, 8, tzinfo=UTC)
        return (Response(request, 200, {}, body, sha256_of(body), finished),
                [Attempt(1, finished.isoformat(), finished.isoformat(), 1, 200, "ok")])


def test_map_engine_reparse_adds_old_price_with_archive_provenance_and_is_idempotent(
        conn, monkeypatch):
    """Exercise real archive/fetch/fold: an empty v2 parse becomes one v3 point,
    existing data retains its row and revision, and a second reparse changes none."""
    shipped = load().by_key(MAP)
    current = replace(shipped, adapter_config={**shipped.adapter_config, "max_pages": 1})
    old = replace(current, adapter_config={key: value for key, value in current.adapter_config.items()
                                           if key not in {"product_match", "grade_aliases"}})
    transport = MapFixtureTransport()
    with monkeypatch.context() as patch:
        patch.setattr(CngoldPrice, "parser_version", "2")
        outcome = Engine(conn, Config([old], {}), transport=transport).ingest(
            [old], since=date(2025, 8, 1), until=date(2025, 12, 23))
    assert outcome.status == "ok" and outcome.series[0].stats.new == 1
    preserved = dict(conn.execute("SELECT * FROM observation").fetchone())
    calls = len(transport.calls)
    engine = Engine(conn, Config([current], {}), transport=transport)
    outcome = engine.reparse([current])
    assert outcome.status == "ok"
    assert (outcome.series[0].stats.new, outcome.series[0].stats.revised,
            outcome.series[0].stats.unchanged) == (1, 0, 1)
    existing = dict(conn.execute("SELECT * FROM observation WHERE obs_date='2025-12-23'").fetchone())
    for field in preserved.keys() - {"last_confirmed_utc", "confirmations"}:
        assert existing[field] == preserved[field], field
    assert existing["confirmations"] == preserved["confirmations"] + 1
    recovered = conn.execute("""SELECT o.value_text, o.revision, o.parser_version,
        f.request_key, o.blob_sha256, f.sha256
        FROM observation o JOIN fetch f ON f.fetch_id=o.known_from_fetch
        WHERE o.obs_date='2025-08-01'""").fetchone()
    assert tuple(recovered[:4]) == ("3473.33", 0, "3", "cng:post:2025-08-01")
    assert recovered[4] == recovered[5]
    again = engine.reparse([current])
    assert again.status == "ok"
    assert (again.series[0].stats.new, again.series[0].stats.revised,
            again.series[0].stats.unchanged) == (0, 0, 2)
    assert conn.execute("SELECT COUNT(*) FROM observation").fetchone()[0] == 2
    assert len(transport.calls) == calls
