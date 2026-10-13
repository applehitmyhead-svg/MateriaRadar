"""Public daily ethylene ingestion keeps exact dates, units, markets and provenance."""
from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from feedstock import config, export, market, registry
from feedstock.errors import ParseError
from feedstock.model import Request, Response, SourceConfig, Window
from feedstock.product_identifiers import lookup
from feedstock.sources.oilchem_public_daily import OilchemPublicDaily

FIXTURES = Path(__file__).parent / "fixtures"
KEY = "intl.spot.ethylene_nea_oilchem"
CFG = SourceConfig({"unit": "USD/MT", "currency": "USD"})
WINDOW = Window(date(2025, 9, 1), date(2026, 10, 13))

def response(body, key="oilchem-daily:article:2026-10-13:36879970"):
    return Response(Request(key, "https://www.oilchem.net/26-1013-08-659f8f48a7f0fffd.html"),
                    200, {}, body.encode() if isinstance(body, str) else body, "fixture",
                    datetime(2026, 10, 13, 8, tzinfo=UTC))

def body(published="20261013", previous="10月10日", current="10月12日",
         low="1130", latest="1130", product="乙烯", market="CFR东北亚"):
    return (f"<h1>苯乙烯市场早间提示（{published}）</h1><table><tr>"
            f"<th>产品</th><th>区域</th><th>{previous}</th><th>{current}</th><th>涨跌</th></tr>"
            f"<tr><td>苯乙烯</td><td>江苏市场</td><td>11000</td><td>12000</td><td>1000</td></tr>"
            f"<tr><td>{product}</td><td>{market}</td><td>{low}</td><td>{latest}</td><td>0</td></tr>"
            "</table><p>CFR东北亚乙烯：美元/吨</p>")

def test_live_public_fixture_uses_quote_date_and_skips_weekend_repetition():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response((FIXTURES / "oilchem_ethylene_daily.html").read_bytes()), WINDOW, CFG)
    assert [(p.obs_date, p.value, p.unit, p.currency) for p in batch.observations] == [
        (date(2026, 10, 12), Decimal("1130"), "USD/MT", "USD")]
    assert batch.coverage[0].start == batch.coverage[0].end == date(2026, 10, 12)
    assert batch.coverage[0].basis == "payload"
    assert "table=" in batch.observations[0].locator

def test_year_boundary_and_real_header_dates_are_retained():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body("20260105", "12月31日", "1月2日", "800", "810"),
                                   "oilchem-daily:article:2026-01-05:1"), WINDOW, CFG)
    assert [(p.obs_date, p.value) for p in batch.observations] == [
        (date(2025, 12, 31), Decimal("800")), (date(2026, 1, 2), Decimal("810"))]

def test_holiday_gap_does_not_move_quote_to_previous_business_day_or_fill_missing_days():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body("20261009", "9月29日", "10月8日", "1160", "1150"),
                                   "oilchem-daily:article:2026-10-09:1"), WINDOW, CFG)
    assert [p.obs_date for p in batch.observations] == [date(2026, 9, 29), date(2026, 10, 8)]

def test_window_filters_real_dates_and_preserves_reported_ranges():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body("20261013", "10月9日", "10月12日", "1140", "1,120-1,140")),
                          Window(date(2026,10,12), date(2026,10,12)), CFG)
    p, = batch.observations
    assert (p.value, p.low, p.high) == (Decimal("1130"), Decimal("1120"), Decimal("1140"))

@pytest.mark.parametrize("raw", ["****", "请登录", "", "0", "-1", "1140-1120", "1,130USD/MT"])
def test_masked_or_invalid_prices_fail_loudly(raw):
    adapter = OilchemPublicDaily(KEY, CFG)
    with pytest.raises(ParseError):
        adapter.parse(response(body(latest=raw)), WINDOW, CFG)

@pytest.mark.parametrize("changes", [
    {"product": "苯乙烯"}, {"market": "CFR东南亚"},
    {"published": "20261012"},
])
def test_wrong_product_basis_or_publication_is_never_accepted(changes):
    adapter = OilchemPublicDaily(KEY, CFG)
    with pytest.raises(ParseError):
        adapter.parse(response(body(**changes)), WINDOW, CFG)

def test_missing_unit_and_login_only_article_are_parse_errors():
    adapter = OilchemPublicDaily(KEY, CFG)
    for text in [body().replace("美元/吨", "元/吨"), "<h1>苯乙烯市场早间提示（20261013）</h1>会员登录"]:
        with pytest.raises(ParseError):
            adapter.parse(response(text), WINDOW, CFG)

def test_duplicate_dated_product_row_is_a_structural_error():
    adapter = OilchemPublicDaily(KEY, CFG)
    text = body().replace("</table>", "<tr><td>乙烯</td><td>CFR东北亚</td><td>1130</td>"
                                     "<td>1140</td><td>10</td></tr></table>")
    with pytest.raises(ParseError, match="duplicate"):
        adapter.parse(response(text), WINDOW, CFG)

def test_listing_follow_is_public_host_only_and_chronological():
    adapter = OilchemPublicDaily(KEY, CFG)
    raw = (FIXTURES / "oilchem_ethylene_list.json").read_bytes()
    follow = adapter.follow(response(raw, "oilchem-daily:list:2026-10-01:2026-10-14"), WINDOW, CFG)
    assert len(follow) == 3
    assert [r.request_key.split(":")[2] for r in follow] == ["2026-10-09","2026-10-10","2026-10-13"]
    assert all(urlsplit(r.url).netloc == "www.oilchem.net" for r in follow)
    assert adapter.follow(response(body()), WINDOW, CFG) == []
    assert adapter.parse(response(raw, "oilchem-daily:list:2026-10-01:2026-10-14"), WINDOW, CFG).observations == ()

@pytest.mark.parametrize("url", [
    "https://attacker.example/26-1013-08-659f8f48a7f0fffd.html",
    "http://www.oilchem.net/26-1013-08-659f8f48a7f0fffd.html",
    "https://www.oilchem.net/26-1013-08-659f8f48a7f0fffd.html?token=secret",
])
def test_listing_cannot_redirect_to_unapproved_or_authenticated_requests(url):
    raw = json.loads((FIXTURES / "oilchem_ethylene_list.json").read_bytes())
    raw["response"]["list"][0]["url"] = url
    adapter = OilchemPublicDaily(KEY, CFG)
    with pytest.raises(ParseError):
        adapter.follow(response(json.dumps(raw), "oilchem-daily:list:2026-10-01:2026-10-14"), WINDOW, CFG)

def test_overflowing_listing_is_not_silently_truncated():
    raw = json.loads((FIXTURES / "oilchem_ethylene_list.json").read_bytes())
    raw["response"]["total"] = 21
    adapter = OilchemPublicDaily(KEY, CFG)
    with pytest.raises(ParseError, match="truncated"):
        adapter.parse(response(json.dumps(raw), "oilchem-daily:list:2026-10-01:2026-10-14"), WINDOW, CFG)

def test_listing_requests_are_small_contiguous_deterministic_date_chunks():
    adapter = OilchemPublicDaily(KEY, CFG)
    interval = Window(date(2026,9,1),date(2026,10,13))
    planned = adapter.plan(interval, CFG)
    assert planned == adapter.plan(interval, CFG) and len(planned) == 4
    ends = []
    for request in planned:
        q = parse_qs(urlsplit(request.url).query)
        assert q["pageNum"] == ["1"] and q["pageSize"] == ["20"]
        start, end = int(q["startPublishTime"][0]), int(q["endPublishTime"][0])
        assert end - start < 13 * 86400_000
        if ends:
            assert start == ends[-1] + 1
        ends.append(end)

def test_new_daily_series_keeps_korean_monthly_customs_separate_in_catalog():
    loaded = config.load()
    daily = next(s for s in loaded.series if s.key == KEY)
    monthly = next(s for s in loaded.series if s.key == "kr.customs.ethylene_export")
    assert daily.frequency == "B" and daily.unit == "USD/MT" and daily.active
    assert monthly.frequency == "M" and monthly.source == "krcustoms"
    assert registry.get(daily.source) is OilchemPublicDaily
    assert export._series_key_of("ethylene_nea_oilchem") == KEY
    assert export._series_key_of("ethylene_kr") == monthly.key
    assert "ethylene_nea_oilchem" in next(keys for name,keys in export.TREE if name == "三、烯烴")
    assert "ethylene_nea_oilchem" not in export.HISTORY_FILL


def test_new_ethylene_market_retains_existing_reviewed_identifiers():
    codes = lookup(KEY, "乙烯 (東北亞 · CFR)", "Ethylene (Northeast Asia · CFR)")
    assert codes.hs8 == ("2901.21.00",)
    assert codes.cas == ("74-85-1",) and codes.un == ("1962",)


def test_mistyped_old_header_keeps_valid_current_price_without_guessing_a_month():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body(previous="1月22日")), WINDOW, CFG)
    assert [p.obs_date for p in batch.observations] == [date(2026, 10, 12)]
    assert batch.warnings and "implausible" in batch.warnings[0]


@pytest.mark.parametrize("missing", ["休市", "--", "—", "未报价"])
def test_missing_weekday_assessment_is_a_gap_with_a_visible_warning(missing):
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body(previous="10月9日", latest=missing)), WINDOW, CFG)
    assert [p.obs_date for p in batch.observations] == [date(2026,10,9)]
    assert batch.warnings and all(p.value is not None and p.value > 0 for p in batch.observations)


def test_known_public_bulletin_with_omitted_product_or_unit_stays_unpriced():
    adapter = OilchemPublicDaily(KEY, CFG)
    markers = "<p>一、关注点 二、价格表单 三、行情展望</p>"
    for text in [body(product="纯苯"), body().replace("CFR东北亚乙烯：美元/吨", "")]:
        batch = adapter.parse(response(text + markers), WINDOW, CFG)
        assert not batch.observations and batch.warnings and not batch.coverage


def test_footnote_variant_requires_the_same_exact_market_row():
    adapter = OilchemPublicDaily(KEY, CFG)
    batch = adapter.parse(response(body().replace("CFR东北亚乙烯：", "CFR东北乙烯：")), WINDOW, CFG)
    assert batch.observations[0].value == Decimal("1130")


def test_genuine_bulletin_blank_cell_does_not_create_a_price_or_hide_another_real_price():
    adapter = OilchemPublicDaily(KEY, CFG)
    text = body(previous="10月9日", latest="") + "<p>一、关注点 二、价格表单 三、行情展望</p>"
    batch = adapter.parse(response(text), WINDOW, CFG)
    assert [p.obs_date for p in batch.observations] == [date(2026, 10, 9)]
    assert batch.warnings


def test_public_daily_source_and_region_have_distinct_bilingual_labels():
    assert market.label(market.SOURCE_NAMES, "oilchem_public_daily") == "隆眾公開晨報"
    assert market.label(market.SOURCE_NAMES, "oilchem_public_daily", "en") == "OilChem public daily"
    assert market.label(market.REGIONS, "northeast_asia") == "東北亞"
    assert market.label(market.REGIONS, "northeast_asia", "en") == "Northeast Asia"
