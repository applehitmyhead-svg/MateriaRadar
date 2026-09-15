"""Parser tests for the two coalchem-book adapters, driven by real archived payloads.

Fixtures: nbs_zxfb_index.html (a real stats.gov.cn index.html page, three 旬報 releases +
CPI/PMI/profit-growth decoys), nbs_202608_late.html (the 2026年8月下旬 article, trimmed to
its two tables), nbs_202608_early.html (2026年8月上旬, same current-markup style, obs_date
inside the shared adapter-contract window), nbs_202501_mid.html (2025年1月中旬, the OLDER
markup variant where the embedded number sits as bare text BETWEEN <span>s rather than
inside one), cctd_hbhckj.json (first 5 + last 10 rows of CCTD's whole-history feed).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.registry import SOURCES
from feedstock.sources.cctd_echarts import CctdEcharts
from feedstock.sources.nbs_bulk_price import NbsBulkPrice

WINDOW = Window(date(2015, 1, 1), date(2026, 12, 31))


# --------------------------------------------------------------------- NBS index/follow
def test_nbs_follow_finds_and_dedupes_the_three_旬報_releases():
    resp = make_response(load_fixture("nbs_zxfb_index.html"), request_key="nbs:idx:0")
    conf = cfg(product="焦炭（准一级冶金焦）")
    requests = NbsBulkPrice("coal.cn.idx.nbs_coke", conf).follow(resp, WINDOW, conf)

    # Three releases (上/中/下旬, August 2026), each named by THREE near-identical anchors
    # in the raw HTML (desktop/tablet/mobile) that must collapse to one request per href.
    assert len(requests) == 3
    assert len(requests) == len({r.request_key for r in requests})
    assert all(r.url.startswith("https://www.stats.gov.cn/sj/zxfb/") for r in requests)
    assert any("t20260903_1965182" in r.url for r in requests)   # 下旬
    assert any("t20260821_1965093" in r.url for r in requests)   # 中旬
    assert any("t20260813_1965025" in r.url for r in requests)   # 上旬


def test_nbs_follow_ignores_non_旬報_releases_and_releases_too_old_for_the_window():
    """follow() only enforces a LOWER bound on the href's publish date (window.start
    minus the margin) — a release older than that is genuinely irrelevant. There is
    deliberately no upper bound: a late-published release can sit far in the past
    relative to its own publish date (see test_nbs_follow_keeps_a_late_published_release
    below), so an upper bound on the window's END would silently drop it."""
    resp = make_response(load_fixture("nbs_zxfb_index.html"), request_key="nbs:idx:0")
    conf = cfg(product="焦炭（准一级冶金焦）")
    far_future = Window(date(2030, 1, 1), date(2030, 1, 2))
    assert NbsBulkPrice("x", conf).follow(resp, far_future, conf) == []


def test_nbs_follow_keeps_a_late_published_release_with_no_upper_bound():
    """The 2022年3月上旬 release was published 2023-02-03 — 11 months after its own
    period. A window ending shortly after the period (well before the publish date)
    must still see it requested; parse() is what ultimately decides relevance from the
    period's own end date once the article is read."""
    html = ('<a href="./202302/t20230203_1901401.html" '
            "title='2022年3月上旬流通领域重要生产资料市场价格变动情况'>x</a>")
    resp = make_response(html.encode("utf-8"), request_key="nbs:idx:0")
    conf = cfg(product="焦炭（准一级冶金焦）")
    window = Window(date(2022, 3, 1), date(2022, 3, 15))     # ends long before publish
    requests = NbsBulkPrice("x", conf).follow(resp, window, conf)
    assert len(requests) == 1
    assert "t20230203_1901401" in requests[0].url


def test_nbs_follow_is_a_noop_off_the_index_request_key():
    resp = make_response(load_fixture("nbs_zxfb_index.html"), request_key="nbs:art:whatever")
    conf = cfg(product="焦炭（准一级冶金焦）")
    assert NbsBulkPrice("x", conf).follow(resp, WINDOW, conf) == []


# --------------------------------------------------------------------- NBS article parse
@pytest.mark.parametrize(
    ("product", "expected"),
    [
        ("无烟煤（洗中块）", "1477.1"),
        ("山西优混（5500大卡）", "870.1"),
        ("焦煤（主焦煤）", "2371.4"),
        ("焦炭（准一级冶金焦）", "1760.7"),
        ("甲醇（优等品）", "2873.2"),
    ],
)
def test_nbs_article_reads_the_period_end_average_for_each_product(product, expected):
    conf = cfg(product=product)
    body = load_fixture("nbs_202608_late.html")
    batch = NbsBulkPrice("coal.cn.idx.x", conf).parse(
        make_response(body, request_key="nbs:art:20260903_1965182"), WINDOW, conf)

    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 8, 31)              # 下旬 -> month end
    assert obs.value == Decimal(expected)
    assert obs.unit == "CNY/MT" and obs.currency == "CNY"
    assert obs.status == "ok"
    assert batch.coverage and batch.coverage[0].basis == "payload"


def test_nbs_article_product_name_split_across_spans_still_matches():
    """山西优混（5500大卡） is rendered as THREE <span>s in the real page — the bold
    embedded number breaks the cell's text run. A cell's product name is the
    concatenation of every span, not the first one."""
    conf = cfg(product="山西优混（5500大卡）")
    batch = NbsBulkPrice("x", conf).parse(
        make_response(load_fixture("nbs_202608_late.html"), request_key="nbs:art:x"),
        WINDOW, conf)
    assert batch.observations[0].value == Decimal("870.1")


def test_nbs_article_alias_falls_through_to_an_older_cell_text():
    conf = cfg(product="不存在的舊名稱", aliases=["也不存在", "无烟煤（洗中块）"])
    batch = NbsBulkPrice("x", conf).parse(
        make_response(load_fixture("nbs_202608_late.html"), request_key="nbs:art:x"),
        WINDOW, conf)
    assert batch.observations[0].value == Decimal("1477.1")


def test_nbs_article_missing_product_is_empty_not_an_error():
    """The table parsed fine (dozens of other products in it); this one product simply
    was not in THIS release — a genuine no-observation, not a structural failure."""
    conf = cfg(product="這個品項從來不存在於任何一期")
    batch = NbsBulkPrice("x", conf).parse(
        make_response(load_fixture("nbs_202608_late.html"), request_key="nbs:art:x"),
        WINDOW, conf)
    assert batch.observations == ()


def test_nbs_article_outside_window_is_empty():
    """The article was only fetched because of follow()'s publish-date margin; a window
    that genuinely does not include this period yields nothing."""
    conf = cfg(product="焦炭（准一级冶金焦）")
    narrow = Window(date(2020, 1, 1), date(2020, 1, 2))
    batch = NbsBulkPrice("x", conf).parse(
        make_response(load_fixture("nbs_202608_late.html"), request_key="nbs:art:x"),
        narrow, conf)
    assert batch.observations == ()


def test_nbs_article_cell_text_across_bare_text_between_spans():
    """The 2025-and-earlier markup leaves the embedded number as bare text BETWEEN
    <span>s rather than wrapping the whole cell — <span>山西优混（</span>5500<span>大
    卡）</span> — so a parser that only concatenates <span> contents drops the number
    and never matches. 2025年1月中旬: 山西优混（5500大卡） 771.8, 硫酸（98%） 457.5."""
    body = load_fixture("nbs_202501_mid.html")

    conf = cfg(product="山西优混（5500大卡）")
    batch = NbsBulkPrice("x", conf).parse(
        make_response(body, request_key="nbs:art:20250123_1958423"), WINDOW, conf)
    assert len(batch.observations) == 1
    assert batch.observations[0].value == Decimal("771.8")
    assert batch.observations[0].obs_date == date(2025, 1, 20)   # 中旬 -> day 20

    conf2 = cfg(product="硫酸（98%）")
    batch2 = NbsBulkPrice("x", conf2).parse(
        make_response(body, request_key="nbs:art:20250123_1958423"), WINDOW, conf2)
    assert len(batch2.observations) == 1
    assert batch2.observations[0].value == Decimal("457.5")


def test_nbs_article_locator_carries_the_matched_product_cell():
    """The request_key alone repeats across every product in the same release; the
    matched cell text disambiguates which observation came from which product."""
    conf = cfg(product="焦炭（准一级冶金焦）")
    batch = NbsBulkPrice("x", conf).parse(
        make_response(load_fixture("nbs_202608_late.html"), request_key="nbs:art:x"),
        WINDOW, conf)
    assert batch.observations[0].locator == "nbs:art:x#焦炭（准一级冶金焦）"


def test_nbs_plan_uses_initial_pages_for_an_old_window_and_max_pages_otherwise():
    """A window old enough to need the deep walk gets `initial_pages` (default 70,
    reaching ≈2022-03); a routine recent window gets just `max_pages` (default 2, since
    the newest release always lives on index.html)."""
    conf = cfg(product="焦炭（准一级冶金焦）")
    old_window = Window(date(2022, 1, 1), date(2022, 1, 31))
    recent_window = Window(date.today() - timedelta(days=5), date.today())

    old_requests = NbsBulkPrice("x", conf).plan(old_window, conf)
    recent_requests = NbsBulkPrice("x", conf).plan(recent_window, conf)

    assert len(old_requests) == 70
    assert len(recent_requests) == 2

    conf_custom = cfg(product="焦炭（准一级冶金焦）", initial_pages=10, max_pages=3)
    assert len(NbsBulkPrice("x", conf_custom).plan(old_window, conf_custom)) == 10
    assert len(NbsBulkPrice("x", conf_custom).plan(recent_window, conf_custom)) == 3


def test_nbs_article_rejects_a_page_without_the_bulletin_title():
    conf = cfg(product="焦炭（准一级冶金焦）")
    with pytest.raises(ParseError, match="旬報"):
        NbsBulkPrice("x", conf).parse(
            make_response(b"<html><body>not a bulletin</body></html>", request_key="nbs:art:x"),
            WINDOW, conf)


# ------------------------------------------------------------------------- CCTD Echarts
def test_cctd_reads_one_observation_per_trading_day_for_age():
    conf = cfg(field="age")
    batch = CctdEcharts("coal.cn.idx.cctd_bohai_5500", conf).parse(
        make_response(load_fixture("cctd_hbhckj.json"), request_key="cctd:age"), WINDOW, conf)

    dates = sorted(o.obs_date for o in batch.observations)
    assert dates[0] == date(2018, 8, 1)
    assert dates[-1] == date(2026, 9, 4)
    assert all(o.unit == "CNY/MT" and o.currency == "CNY" for o in batch.observations)
    # every fixture row's `age` is numeric, so every row yields an observation
    assert len(batch.observations) == 15


def test_cctd_skips_the_tilde_marker_for_product():
    conf = cfg(field="product")
    batch = CctdEcharts("x", conf).parse(
        make_response(load_fixture("cctd_hbhckj.json"), request_key="cctd:product"), WINDOW, conf)

    values = {o.obs_date: o.value for o in batch.observations}
    assert date(2026, 8, 27) in values and values[date(2026, 8, 27)] == Decimal("801")
    # every date whose fixture `product` is "~" must be absent, not stored as a gap value
    assert date(2026, 8, 24) not in values
    assert date(2026, 8, 25) not in values


def test_cctd_rejects_a_duplicate_obs_date_by_default():
    payload = (b'[{"name":"2026-08-24","age":"862"},'
               b'{"name":"2026-08-24","age":"999"}]')
    conf = cfg(field="age")
    with pytest.raises(ParseError, match="duplicate obs_date"):
        CctdEcharts("x", conf).parse(
            make_response(payload, request_key="cctd:age"), WINDOW, conf)


def test_cctd_last_wins_keeps_the_later_row_for_a_duplicate_obs_date():
    payload = (b'[{"name":"2026-08-24","age":"862"},'
               b'{"name":"2026-08-24","age":"999"}]')
    conf = cfg(field="age", on_duplicate="last_wins")
    batch = CctdEcharts("x", conf).parse(
        make_response(payload, request_key="cctd:age"), WINDOW, conf)
    assert len(batch.observations) == 1
    assert batch.observations[0].value == Decimal("999")


def test_cctd_rejects_unknown_field():
    conf = cfg(field="nonsense")
    with pytest.raises(ParseError, match="unknown field"):
        CctdEcharts("x", conf).parse(
            make_response(load_fixture("cctd_hbhckj.json")), WINDOW, conf)


def test_cctd_rejects_non_json():
    conf = cfg(field="age")
    with pytest.raises(ParseError, match="not JSON"):
        CctdEcharts("x", conf).parse(make_response(b"<html>nope</html>"), WINDOW, conf)


def test_cctd_plan_is_one_request_for_the_whole_history():
    conf = cfg(field="age")
    requests = CctdEcharts("x", conf).plan(WINDOW, conf)
    assert len(requests) == 1
    assert requests[0].url.endswith("/Echarts/data/HBHCKJ_DLMQH.php")
    assert requests[0].cacheable is True


# --------------------------------------------------------------------------- registry
def test_both_adapters_are_registered():
    assert SOURCES["nbs_bulk_price"] is NbsBulkPrice
    assert SOURCES["cctd_echarts"] is CctdEcharts
    assert NbsBulkPrice.parser_version and CctdEcharts.parser_version


# --------------------------------------------------------------------------- contract
def test_nbs_garbage_payload_raises_parse_error():
    conf = cfg(product="焦炭（准一级冶金焦）")
    with pytest.raises(ParseError):
        NbsBulkPrice("x", conf).parse(
            make_response(b"\x00\x01\x02 not a real payload"), WINDOW, conf)


def test_cctd_garbage_payload_raises_parse_error():
    conf = cfg(field="age")
    with pytest.raises(ParseError):
        CctdEcharts("x", conf).parse(
            make_response(b"\x00\x01\x02 not a real payload"), WINDOW, conf)


def test_nbs_parse_is_deterministic_across_knowledge_time():
    conf = cfg(product="焦炭（准一级冶金焦）")
    body = load_fixture("nbs_202608_late.html")
    adapter = NbsBulkPrice("x", conf)
    first = adapter.parse(make_response(body, request_key="nbs:art:x"), WINDOW, conf)
    second = adapter.parse(
        make_response(body, request_key="nbs:art:x", finished=datetime(2027, 1, 1, tzinfo=UTC)),
        WINDOW, conf)
    assert [(o.obs_date, o.value) for o in first.observations] == \
           [(o.obs_date, o.value) for o in second.observations]


def test_cctd_parse_is_deterministic_across_knowledge_time():
    conf = cfg(field="age")
    body = load_fixture("cctd_hbhckj.json")
    adapter = CctdEcharts("x", conf)
    first = adapter.parse(make_response(body, request_key="cctd:age"), WINDOW, conf)
    second = adapter.parse(
        make_response(body, request_key="cctd:age", finished=datetime(2027, 1, 1, tzinfo=UTC)),
        WINDOW, conf)
    assert [(o.obs_date, o.value) for o in first.observations] == \
           [(o.obs_date, o.value) for o in second.observations]
