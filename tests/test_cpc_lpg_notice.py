"""Industrial LPG confirmation events: real publisher rows and strict boundaries."""

from __future__ import annotations

import json
import socket
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.config import Config, load
from feedstock.engine import Engine
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.cpc_lpg_notice import CpcLpgNotice
from feedstock.transport import Attempt

KEY = "tw.event.lpg_industrial_cpc"
WINDOW = Window(date(2025, 8, 1), date(2026, 9, 8))


def _row(*, title="115年9月份液化石油氣價格不調整", published="115-09-01",
         body="宣布自明（2）日凌晨零時起，工業用丙烷、丁烷、混合丙丁烷及車用液化石油氣價格皆不調整。",
         href="News_Content.aspx?n=28&s=112757"):
    return (f'<table><tr><th>主題</th><th>上版日期</th><th>內容</th></tr><tr>'
            f'<td><a href="{href}">{title}</a></td><td>{published}</td>'
            f'<td>{body}</td></tr></table>').encode()


def _parse(body, window=WINDOW):
    return CpcLpgNotice(KEY, cfg()).parse(make_response(body), window, cfg())


def test_real_fourteen_month_chain_retains_eleven_unchanged_events():
    batch = _parse(load_fixture("cpc_lpg_news.html"))
    assert {o.point_key for o in batch.observations} == {
        "2025-08", "2025-09", "2025-10", "2026-02", "2026-03", "2026-04",
        "2026-05", "2026-06", "2026-07", "2026-08", "2026-09",
    }
    assert len(batch.warnings) == 3  # Nov/Dec/Jan increases are not zero adjustments.
    for obs in batch.observations:
        assert obs.value == Decimal("0") and obs.unit == "TWD/kg" and obs.currency == "TWD"
        assert obs.obs_date.day == 2
        metadata = json.loads(obs.locator)
        assert metadata["event"] == "unchanged"
        assert metadata["source_url"].startswith("https://www.cpc.com.tw/News_Content.aspx?")
        assert metadata["valid_through"].startswith(obs.point_key)
    assert batch.coverage[0].basis == "request"


def test_real_history_blank_butane_column_is_not_a_repricing_or_zero():
    from feedstock.sources.cpc_price import CpcPrice

    body = load_fixture("cpc_lpg_history.html")
    conf = cfg(header="丁烷", unit="TWD/kg", currency="TWD", decimals=2)
    butane = {o.obs_date: o.value for o in CpcPrice("butane", conf).parse(
        make_response(body), WINDOW, conf).observations}
    assert max(day for day in butane if day < date(2025, 8, 1)) == date(2020, 12, 2)
    assert butane[date(2020, 12, 2)] == Decimal("19.75")
    assert date(2025, 7, 26) not in butane
    assert butane[date(2025, 11, 2)] == Decimal("20.20")
    propane_conf = cfg(header="深澳(丙烷)", unit="TWD/kg", currency="TWD", decimals=2)
    propane = {o.obs_date: o.value for o in CpcPrice("propane", propane_conf).parse(
        make_response(body), WINDOW, propane_conf).observations}
    assert propane[date(2025, 7, 26)] == Decimal("19.55")


def test_month_end_is_finite_and_publication_is_not_the_price_date():
    obs = _parse(_row()).observations[0]
    assert obs.obs_date == date(2026, 9, 2)
    assert json.loads(obs.locator)["valid_through"] == "2026-09-30"
    assert not _parse(_row(), Window(date(2026, 9, 1), date(2026, 9, 1))).observations
    assert not _parse(_row(), Window(date(2026, 10, 1), date(2026, 10, 5))).observations


def test_early_publication_explicit_effective_date_and_leap_month():
    body = _row(title="113年2月份液化石油氣價格不調整", published="113-01-30",
                body="宣布自113年2月2日凌晨零時起，工業用丙烷、丁烷及混合丙丁烷價格不調整。")
    obs = _parse(body, Window(date(2024, 1, 1), date(2024, 3, 1))).observations[0]
    assert obs.obs_date == date(2024, 2, 2)
    assert json.loads(obs.locator)["valid_through"] == "2024-02-29"


def test_legacy_combined_gas_announcements_use_lpg_second_day_not_natural_gas_first():
    batch = _parse(load_fixture("cpc_lpg_news_legacy.html"),
                   Window(date(2021, 1, 1), date(2026, 9, 8)))
    assert len(batch.observations) == 7
    by_month = {o.point_key: o for o in batch.observations}
    assert by_month["2021-04"].obs_date == date(2021, 4, 2)
    assert by_month["2021-05"].obs_date == date(2021, 5, 2)
    assert sum(json.loads(o.locator)["basis"] == "announced_increase_absorbed"
               for o in batch.observations) == 5


def test_not_raised_alone_cannot_confirm_unchanged_price():
    body = "宣布自明（2）日凌晨零時起，工業用丙烷、丁烷、混合丙丁烷價格皆不調漲。"
    with pytest.raises(ParseError, match="not understood"):
        _parse(_row(body=body))
    wrong_month = (body + "115年8月份液化石油氣每公斤應調漲1.0元，為配合政府穩定物價措施，"
                   "故價格不調漲，由台灣中油暫行吸收。")
    with pytest.raises(ParseError, match="not understood"):
        _parse(_row(body=wrong_month))


@pytest.mark.parametrize("body", [
    "宣布自明（2）日凌晨零時起，家庭用液化石油氣價格不調整，每公斤20.01元。",
    "宣布自明（2）日凌晨零時起，工業用丙烷、丁烷價格不調整。",
    "工業用丙烷、丁烷、混合丙丁烷價格皆不調整。",  # no effective date
    "宣布自明（3）日凌晨零時起，工業用丙烷、丁烷、混合丙丁烷價格不調整。",
    "宣布自10月2日凌晨零時起，工業用丙烷、丁烷、混合丙丁烷價格不調整。",
    "自9月2日凌晨零時起，家庭用價格不調整。工業用丙烷、丁烷、混合丙丁烷價格不調整。",
])
def test_ambiguous_products_or_dates_fail_instead_of_confirming_a_price(body):
    with pytest.raises(ParseError):
        _parse(_row(body=body))


def test_actual_adjustment_is_not_falsely_read_from_later_no_change_policy_text():
    body = "宣布自明（2）日凌晨零時起，工業用丙烷、丁烷及混合丙丁烷價格每公斤各調漲1.0元。家庭用價格不調整。"
    batch = _parse(_row(body=body))
    assert not batch.observations and len(batch.warnings) == 1


def test_new_month_is_discovered_without_hardcoded_article_or_date():
    body = _row(title="維持穩定116年2月份液化石油氣價格不調整", published="116-02-01",
                href="News_Content.aspx?n=28&s=999999")
    batch = _parse(body, Window(date(2027, 2, 1), date(2027, 2, 5)))
    obs = batch.observations[0]
    assert obs.obs_date == date(2027, 2, 2)
    assert "s=999999" in obs.locator


def test_shape_change_and_external_article_link_are_rejected():
    for body in (b"<html>maintenance</html>", _row(href="https://example.com/article")):
        with pytest.raises(ParseError):
            _parse(body)


def test_pagination_is_only_for_needed_history_and_is_bounded():
    adapter = CpcLpgNotice(KEY, cfg())
    body = _row() + b'<a href="/News.aspx?n=28&sms=8920&page=3&PageSize=200">3</a>'
    response = make_response(body, request_key="cpc-lpg:news:1")
    assert not adapter.follow(response, Window(date(2026, 9, 2), date(2026, 9, 8)), cfg())
    requests = adapter.follow(response, WINDOW, cfg())
    assert [r.request_key for r in requests] == ["cpc-lpg:news:2", "cpc-lpg:news:3"]
    assert not adapter.follow(make_response(body, request_key="cpc-lpg:news:2"), WINDOW, cfg())
    with pytest.raises(ParseError, match="bounded"):
        adapter.follow(response, WINDOW, cfg(archive_pages=2))


def test_contract_is_offline_and_knowledge_time_does_not_change_results(monkeypatch):
    body = load_fixture("cpc_lpg_news.html")

    def forbidden(*args, **kwargs):
        raise AssertionError("adapter attempted I/O")

    monkeypatch.setattr(socket, "socket", forbidden)
    adapter = CpcLpgNotice(KEY, cfg())
    first = make_response(body, request_key="cpc-lpg:news:1")
    second = make_response(body, finished=datetime(2030, 1, 1, tzinfo=UTC))
    assert adapter.plan(WINDOW, cfg())[0].cacheable is False
    assert adapter.parse(first, WINDOW, cfg()) == adapter.parse(second, WINDOW, cfg())
    assert adapter.follow(first, WINDOW, cfg()) == []


def test_shipped_config_is_daily_scope_adjustment_not_a_spot_price():
    from feedstock.cli import _daily_specs
    from feedstock.registry import SOURCES

    spec = load().by_key(KEY)
    assert spec.source == "cpc_lpg_notice" and SOURCES[spec.source] is CpcLpgNotice
    assert spec.price_type == "adjustment" and spec.frequency == "I"
    assert spec.adapter_config["initial_since"] == "2021-01-01"
    assert spec.lookback_days == 62
    assert _daily_specs([spec]) == [spec]
    assert ".spot." not in spec.key


def test_engine_archives_events_at_fetch_time_and_repeat_does_not_create_daily_prices(conn):
    from dataclasses import replace

    body = load_fixture("cpc_lpg_news.html")
    finished = datetime(2026, 9, 8, 8, 30, tzinfo=UTC)

    class Transport:
        def fetch(self, request, **kwargs):
            response = replace(make_response(body, finished=finished), request=request)
            attempt = Attempt(1, "2026-09-08T08:30:00.000Z", "2026-09-08T08:30:00.000Z",
                              1, 200, "ok")
            return response, [attempt]

    spec = load().by_key(KEY)
    engine = Engine(conn, Config([spec], {}), transport=Transport())
    first = engine.ingest([spec], since=WINDOW.start, until=WINDOW.end)
    assert first.status == "ok" and first.series[0].stats.new == 11
    second = engine.ingest([spec], since=WINDOW.start, until=WINDOW.end)
    assert second.status == "ok" and second.series[0].stats.unchanged == 11
    rows = conn.execute("SELECT obs_date, value_num, row_locator, known_from_utc, "
                        "known_from_fetch, blob_sha256 FROM observation").fetchall()
    assert len(rows) == 11
    assert all(row["value_num"] == 0 and row["blob_sha256"] and row["known_from_fetch"]
               and row["known_from_utc"].startswith("2026-09-08T08:30:00") for row in rows)
