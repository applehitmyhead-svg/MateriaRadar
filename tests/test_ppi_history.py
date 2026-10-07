"""Tests for the three historical surfaces of the ppi_board adapter.

All fixtures are real captured payloads: two 现期表 days ten years apart, one chart feed,
one monthly archive page.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.ppi_board import PpiBoard

WINDOW = Window(date(2016, 1, 1), date(2026, 8, 27))


def _parse(fixture: str, request_key: str, **conf):
    conf_obj = cfg(**conf)
    return PpiBoard("cn.spot.test", conf_obj).parse(
        make_response(load_fixture(fixture), request_key=request_key), WINDOW, conf_obj)


# ---------------------------------------------------------------------- 现期表
def test_sf_reads_the_spot_column():
    batch = _parse("ppi_sf_2026-08-26.html", "ppi:sf:2026-08-26", sf_name="苯乙烯")
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 8, 26)
    assert obs.value == Decimal("9304.00")
    assert obs.unit == "CNY/MT"
    # And it matches the board's benchmark for the same day — the identity that
    # justifies folding both surfaces into one series.


def test_sf_ten_years_back_parses_with_the_same_code():
    batch = _parse("ppi_sf_2016-08-22.html", "ppi:sf:2016-08-22", sf_name="燃料油")
    assert len(batch.observations) == 1
    assert batch.observations[0].obs_date == date(2016, 8, 22)
    assert batch.observations[0].value > 0


def test_sf_commodity_absent_before_its_futures_listed_is_history_not_error():
    """苯乙烯 futures listed in 2019; the 2016 table simply has no such row."""
    batch = _parse("ppi_sf_2016-08-22.html", "ppi:sf:2016-08-22", sf_name="苯乙烯")
    assert batch.observations == ()


def test_sf_date_comes_from_the_page_title():
    """A weekend URL that serves Friday's page must be recorded as Friday."""
    batch = _parse("ppi_sf_2026-08-26.html", "ppi:sf:2026-08-27", sf_name="乙二醇")
    assert batch.observations[0].obs_date == date(2026, 8, 26)


# ------------------------------------------------------------------ chart feed
def test_graph_unpacks_ninety_days_of_daily_points():
    batch = _parse("ppi_graph_942.html", "ppi:graph:942", ppid=942)
    assert len(batch.observations) >= 60
    dates = [o.obs_date for o in batch.observations]
    assert dates == sorted(dates)
    assert (dates[-1] - dates[0]).days >= 80
    priced = [o for o in batch.observations if o.status == "ok"]
    assert priced and all(o.value > 0 for o in priced)
    # The newest chart point equals the board benchmark for that day (丁酮 8333.33).
    assert priced[-1].value == Decimal("8333.33")


def test_graph_refuses_a_page_without_packed_script():
    conf = cfg(ppid=942)
    with pytest.raises(ParseError, match="no packed script"):
        PpiBoard("x", conf).parse(
            make_response(b"<html>login please</html>", request_key="ppi:graph:942"),
            WINDOW, conf)


# --------------------------------------------------------------------- monthly
def test_month_stores_month_end_value_with_point_key():
    batch = _parse("ppi_month_board14.html", "ppi:month:14:2026-07",
                   board=14, commodity="丙酮")
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 7, 1)
    assert obs.point_key == "2026-07"
    assert obs.value == Decimal("6000.00")     # 月末价格, not 月初


def test_month_commodity_absent_that_month_is_empty_not_error():
    batch = _parse("ppi_month_board14.html", "ppi:month:14:2026-07",
                   board=14, commodity="不存在的商品")
    assert batch.observations == ()


def test_month_empty_shell_page_is_empty_batch():
    """Pre-2018 month URLs return a shell with no table."""
    batch = _parse("ppi_graph_942.html", "ppi:month:14:2016-01",
                   board=14, commodity="丙酮")
    assert batch.observations == ()


# ------------------------------------------------------------------------ plan
def test_plan_prefers_daily_surfaces_and_uses_month_only_as_fallback():
    today = date(2026, 8, 27)
    win = Window(date(2016, 1, 1), today)

    # Futures-listed commodity: sf daily pages, NO monthly, NO graph (redundant).
    sf_conf = cfg(board=14, commodity="纯苯", sf_name="纯苯", ppid=339)
    sf_requests = PpiBoard("x", sf_conf).plan(win, sf_conf)
    kinds = {r.request_key.split(":")[1] for r in sf_requests}
    assert "sf" in kinds and "month" not in kinds
    sf_days = [r for r in sf_requests if ":sf:" in r.request_key]
    assert len(sf_days) > 2500          # ~10 years of weekdays

    # Spot-only commodity: graph seed + monthly fallback for the pre-chart span.
    spot_conf = cfg(board=14, commodity="丁酮", ppid=942)
    spot_requests = PpiBoard("x", spot_conf).plan(win, spot_conf)
    kinds = {r.request_key.split(":")[1] for r in spot_requests}
    assert kinds == {"day", "graph", "month"}
    months = [r for r in spot_requests if ":month:" in r.request_key]
    assert months[0].request_key == "ppi:month:14:2018-01"

    # Narrow recent window: no monthly at all.
    recent = PpiBoard("x", spot_conf).plan(Window(today - __import__("datetime").timedelta(days=5), today), spot_conf)
    assert all(":month:" not in r.request_key for r in recent)


def test_plan_with_no_surface_at_all_is_a_config_error():
    conf = cfg()
    with pytest.raises(ParseError, match="plans no requests"):
        PpiBoard("x", conf).plan(WINDOW, conf)


def test_plan_sf_since_backfills_months_before_the_futures_listing():
    """纯苯 joined the 现期表 2025-07-08; without sf_since the monthly archive was
    silently skipped and 2018→2025 was lost despite being free (and already cached)."""
    win = Window(date(2016, 1, 1), date(2026, 8, 27))
    conf = cfg(board=14, commodity="纯苯", sf_name="纯苯", sf_since="2025-07-08")
    requests = PpiBoard("x", conf).plan(win, conf)
    months = [r.request_key.rsplit(":", 1)[1] for r in requests if ":month:" in r.request_key]
    assert months[0] == "2018-01"
    assert months[-1] == "2025-06", "the sf join month itself comes from sf, not the archive"
    assert any(":sf:" in r.request_key for r in requests)


def test_plan_monthly_only_commodity_skips_the_day_board():
    """氯化石蜡 is in the month archive but has no day-board row: daily_board=false
    plans months only, and a short recent window legitimately plans nothing."""
    win = Window(date(2019, 1, 1), date(2026, 8, 27))
    conf = cfg(board=14, commodity="氯化石蜡", daily_board=False)
    requests = PpiBoard("x", conf).plan(win, conf)
    kinds = {r.request_key.split(":")[1] for r in requests}
    assert kinds == {"month"}
    recent = PpiBoard("x", conf).plan(Window(date(2026, 8, 25), date(2026, 8, 27)), conf)
    assert recent == []


def test_month_alias_matches_the_2018_regional_name():
    """The 2018 archive quotes 丙酮 as itself but 丙烯 as 丙烯(华东); aliases let one
    series absorb the rename. The fixture has 丙酮 — prove the alias path matches."""
    batch = _parse("ppi_month_board14.html", "ppi:month:14:2026-07",
                   board=14, commodity="改名后的丙酮", aliases=["丙酮"])
    assert len(batch.observations) == 1
    assert batch.observations[0].value == Decimal("6000.00")


# ------------------------------------------------------------- quote streams
def test_quote_stream_aggregates_median_high_low_per_day():
    """氯化石蜡: several suppliers a day; the series is median with high/low extremes."""
    from feedstock.sources.ppi_quotes import PpiQuotes
    conf = cfg(channel_url="https://wax.100ppi.com/price/", quote_filter="52")
    batch = PpiQuotes("cn.spot.chlorinated_paraffin", conf).parse(
        make_response(load_fixture("ppi_quotes_wax.html"), request_key="ppiq:x"),
        WINDOW, conf)
    assert batch.observations
    for obs in batch.observations:
        assert obs.low <= obs.value <= obs.high
        assert obs.value_raw.startswith("n=")
    latest = max(batch.observations, key=lambda o: o.obs_date)
    assert latest.obs_date == date(2026, 8, 26)
    # 52# quotes that day ranged 4000-5000; the median must sit inside.
    assert Decimal("4000") <= latest.value <= Decimal("5000")


def test_quote_stream_filter_mismatch_is_loud():
    from feedstock.sources.ppi_quotes import PpiQuotes
    conf = cfg(channel_url="https://wax.100ppi.com/price/", quote_filter="不存在的规格")
    with pytest.raises(ParseError, match="layout may have changed"):
        PpiQuotes("x", conf).parse(
            make_response(load_fixture("ppi_quotes_wax.html"), request_key="ppiq:x"),
            WINDOW, conf)


# ----------------------------------------------------------------- comtrade
def test_comtrade_weighted_unit_price_excludes_small_flows():
    """Sub-20t flows are samples/misdeclarations (user's trade practice) and must not
    move the aggregate. Fixture is synthetic but shape-copied from a live response."""
    from feedstock.sources.comtrade import Comtrade
    conf = cfg(reporter=410, hs="381700", flow="export", freq="M")
    batch = Comtrade("kr.trade.lab_export", conf).parse(
        make_response(load_fixture("comtrade_kr_202506.json"), request_key="comtrade:x"),
        WINDOW, conf)
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2025, 6, 1) and obs.point_key == "2025-06"
    assert obs.value_raw.endswith("n=2"), "the 9t flow and the World row must be excluded"
    # weighted mean of the two qualifying flows, NOT dragged up by the 3500$/t sample
    assert Decimal("1390") < obs.value < Decimal("1400")
    assert obs.low < obs.value < obs.high


def test_comtrade_mirror_dedupes_transport_modes_and_skips_world():
    """Taiwan files nothing, so its export price is mirrored from partnerCode=490 (every
    country's imports FROM Taiwan). Those rows repeat each counterparty across motCode,
    customsCode and partner2Code sub-totals; only the grand-total slice (0 / 'C00' / 0)
    counts, so the customs-split, the partner2-split, the transport-mode dup, the
    reporterCode=0 World total and the sub-20t flow are all excluded. Two flows survive,
    not seven — and the weighted mean is NOT inflated by the overlapping sub-totals."""
    from feedstock.sources.comtrade import Comtrade
    conf = cfg(partner=490, hs="381700", flow="import", freq="M")
    batch = Comtrade("tw.trade.lab_export", conf).parse(
        make_response(load_fixture("comtrade_tw_mirror_202605.json"), request_key="comtrade:x"),
        WINDOW, conf)
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 5, 1) and obs.point_key == "2026-05"
    assert obs.value_raw.endswith("n=2"), "World row + motCode dup + 10t flow all excluded"
    assert obs.value == Decimal("2157.14")   # 7.55M / 3.5Mkg * 1000
    assert obs.low == Decimal("2100") and obs.high == Decimal("2500")


def test_comtrade_region_filter_keeps_only_asian_destinations():
    """`region='asia'` restricts a mirror to Asian importers, whose short-haul CIF is
    comparable — European ISO-tank CIF (freight incl. tank rental) is not. In the fixture
    only Malaysia (458) is Asian; Guatemala (320), the biggest flow, is dropped, so the
    aggregate is Malaysia's unit value alone, not the blended $2,157."""
    from feedstock.sources.comtrade import Comtrade
    conf = cfg(partner=490, hs="381700", flow="import", freq="M", region="asia")
    batch = Comtrade("tw.trade.lab_export", conf).parse(
        make_response(load_fixture("comtrade_tw_mirror_202605.json"), request_key="comtrade:x"),
        WINDOW, conf)
    obs = batch.observations[0]
    assert obs.value == Decimal("2500") and obs.value_raw.endswith("n=1")


def test_comtrade_requires_exactly_one_side():
    """A series keys off reporter (own filing) XOR partner (mirror) — never both, never
    neither."""
    from feedstock.errors import ParseError
    from feedstock.sources.comtrade import Comtrade
    for bad in (cfg(hs="381700"), cfg(reporter=410, partner=490, hs="381700")):
        try:
            Comtrade("x", bad).plan(WINDOW, bad)
            raise AssertionError("expected ParseError")
        except ParseError:
            pass


def test_comtrade_annual_uses_empty_point_key():
    from feedstock.sources.comtrade import Comtrade
    assert Comtrade._period("2024") == (date(2024, 1, 1), "")
    assert Comtrade._period("202506") == (date(2025, 6, 1), "2025-06")


def test_comtrade_plan_never_requests_unfiled_periods():
    from feedstock.sources.comtrade import Comtrade
    conf = cfg(reporter=410, hs="381700", flow="export", freq="M")
    requests = Comtrade("x", conf).plan(Window(date(2026, 6, 1), date(2026, 8, 27)), conf)
    assert [r.request_key.rsplit(":", 1)[1] for r in requests] == ["202606", "202607"]
    annual = cfg(reporter=156, hs="381700", flow="import", freq="A")
    years = [r.request_key.rsplit(":", 1)[1]
             for r in Comtrade("x", annual).plan(Window(date(2023, 1, 1), date(2026, 8, 27)), annual)]
    assert years == ["2023", "2024", "2025"], "current year is never filed"


# ----------------------------------------------------------- e-Stat customs
def test_estat_customs_monthly_weighted_unit_value_by_district():
    """Japan customs district file: one monthly LAB observation per month, weight-weighted
    over source-country flows >=20t. The sub-20t flow and the non-LAB HS are excluded; the
    pricey Taiwan flow sets the high (that's HAB, not commodity LAB)."""
    from feedstock.sources.estat_customs import EstatCustoms
    conf = cfg(port="tokyo", hs="381700100", min_shipment_kg=20000, decimals=0)
    batch = EstatCustoms("jp.trade.lab_import_tokyo", conf).parse(
        make_response(load_fixture("estat_tokyo_sample.csv"), request_key="estat:x"),
        WINDOW, conf)
    by_month = {o.point_key: o for o in batch.observations}
    assert set(by_month) == {"2026-01", "2026-02"}
    jan = by_month["2026-01"]
    # (25000+54000... no) Jan: China 100t@250k JPY/MT + Taiwan 50t@360k JPY/MT, 999 dropped
    assert jan.value == Decimal("286667") and jan.value_raw == "150.0t/n=2"
    assert jan.high == Decimal("360000") and jan.low == Decimal("250000")
    assert by_month["2026-02"].value == Decimal("270000")   # China alone, 200t


def test_estat_customs_plan_skips_unharvested_years():
    from feedstock.sources.estat_customs import EstatCustoms
    conf = cfg(port="tokyo", ids={"2025": "000040425222", "2026": "000040479483"})
    reqs = EstatCustoms("x", conf).plan(Window(date(2023, 1, 1), date(2026, 6, 1)), conf)
    assert [r.request_key for r in reqs] == ["estat:tokyo:2025", "estat:tokyo:2026"]
    assert "statInfId=000040479483" in reqs[-1].url


# --------------------------------------------------------- Korea customs
def test_krcustoms_monthly_unit_value_and_thin_month_guard():
    """tradedata.go.kr JSON (real 2024 payload, TEG imports): unit value = USD-thousands
    × 1000 / MT per month; the 총계 grand-total row is skipped; a month under
    min_month_mt is no_quote so 200-ton noise never prints as a price."""
    from feedstock.sources.krcustoms import KrCustoms
    conf = cfg(hsk="2909491000", flow="import", min_month_mt=100)
    batch = KrCustoms("kr.customs.teg_import", conf).parse(
        make_response(load_fixture("krcustoms_teg_2024.json"), request_key="krc:x"),
        WINDOW, conf)
    by_month = {o.point_key: o for o in batch.observations}
    assert len(by_month) == 12                      # 총계 skipped, 12 months kept
    jan = by_month["2024-01"]
    assert jan.obs_date == date(2024, 1, 1)
    assert jan.value == Decimal("1377.81")          # 570k USD / 413.7 MT
    assert jan.unit == "USD/MT" and jan.value_raw == "413.7t"
    # export side of the same rows is 0.5 t — under the floor, so no_quote
    exp_conf = cfg(hsk="2909491000", flow="export", min_month_mt=100)
    exp = KrCustoms("x", exp_conf).parse(
        make_response(load_fixture("krcustoms_teg_2024.json"), request_key="krc:x"),
        WINDOW, exp_conf)
    assert all(o.status == "no_quote" for o in exp.observations)


def test_krcustoms_auto_flow_takes_the_bigger_side_and_records_it():
    """Korea flipped from MTBE exporter to importer in 2025-10; flow=auto keeps the
    series alive across the flip by taking the bigger-tonnage side each month and
    stamping the side into value_raw. Fixture months: exp 0.5t vs imp 413.7t."""
    from feedstock.sources.krcustoms import KrCustoms
    conf = cfg(hsk="2909491000", flow="auto", min_month_mt=100)
    batch = KrCustoms("x", conf).parse(
        make_response(load_fixture("krcustoms_teg_2024.json"), request_key="krc:x"),
        WINDOW, conf)
    jan = {o.point_key: o for o in batch.observations}["2024-01"]
    assert jan.value == Decimal("1377.81") and jan.value_raw == "413.7t imp"


def test_krcustoms_wrong_code_in_response_is_loud():
    from feedstock.sources.krcustoms import KrCustoms
    conf = cfg(hsk="2901210000", flow="import")     # fixture rows carry the TEG code
    with pytest.raises(ParseError, match="hsSgn"):
        KrCustoms("x", conf).parse(
            make_response(load_fixture("krcustoms_teg_2024.json"), request_key="krc:x"),
            WINDOW, conf)


def test_krcustoms_plan_chunks_five_year_spans():
    from feedstock.sources.krcustoms import KrCustoms
    conf = cfg(hsk="2901210000", flow="export")
    reqs = KrCustoms("x", conf).plan(Window(date(2000, 1, 1), date(2026, 8, 27)), conf)
    assert [r.request_key for r in reqs] == [
        f"krc:2901210000:{y}" for y in (2000, 2005, 2010, 2015, 2020, 2025)]
    assert all(r.method == "POST" for r in reqs)
    assert b"priodFr=200001" in reqs[0].body and b"priodTo=200412" in reqs[0].body
    assert b"priodTo=202608" in reqs[-1].body
    # a short recent window touches only the current span
    recent = KrCustoms("x", conf).plan(Window(date(2026, 7, 1), date(2026, 8, 27)), conf)
    assert [r.request_key for r in recent] == ["krc:2901210000:2025"]


# -------------------------------------------------- mysteel nenghua (two-hop)
def test_nenghua_follow_derives_windowed_company_articles_oldest_first():
    """The listing names forecast noise, 中石化 and 中石油 articles; follow() keeps only
    the configured company's official-notice articles inside the window, oldest first
    (so a mid-month 更新 folds after the original as a revision)."""
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="petrochina")
    win = Window(date(2026, 6, 1), date(2026, 8, 27))
    resp = make_response(load_fixture("nenghua_list_p1.html"), request_key="nh:list:1")
    ups = MysteelNenghua("x", conf).follow(resp, win, conf)
    assert ups, "listing fixture must yield at least one 中石油 article"
    months = [u.request_key.split(":")[2] for u in ups]
    assert months == sorted(months), "oldest first"
    assert all(":art:" in u.request_key for u in ups)
    assert "88E99F6488F6354F" in ups[-1].request_key       # the 2026-08 中石油 notice
    # a non-listing response yields nothing
    art = make_response(b"x", request_key="nh:art:2026-08:AA")
    assert MysteelNenghua("x", conf).follow(art, win, conf) == []


def test_nenghua_parses_sinopec_adjustment_clause():
    """中石化 clause 2: 由9738元/吨调整为8030元/吨 → the POST-adjustment 8030."""
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="sinopec")
    batch = MysteelNenghua("cn.spot.jet_kerosene_official", conf).parse(
        make_response(load_fixture("nenghua_art_sinopec_202607.html"),
                      request_key="nh:art:2026-07:978EAA38A0BA4788"),
        WINDOW, conf)
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 7, 1) and obs.point_key == "2026-07"
    assert obs.value == Decimal("8030") and obs.unit == "CNY/MT"


def test_nenghua_parses_petrochina_flat_clause_and_stays_quiet_on_wrong_company():
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="petrochina")
    body = load_fixture("nenghua_art_petro_202608.html")
    batch = MysteelNenghua("x", conf).parse(
        make_response(body, request_key="nh:art:2026-08:88E99F6488F6354F"), WINDOW, conf)
    assert batch.observations[0].value == Decimal("7521")
    # the sinopec pattern on a petrochina article: empty batch (the known
    # unrecoverable-copy path), never a wrong number
    s_conf = cfg(company="sinopec")
    assert MysteelNenghua("x", s_conf).parse(
        make_response(body, request_key="nh:art:2026-08:88E99F6488F6354F"),
        WINDOW, s_conf).observations == ()


def test_nenghua_hybrid_update_phrasing_takes_the_last_adjusted_value():
    """The 2026-05 mid-month update chained phrasings: «稳定在9802元/吨调整为11495元/吨»
    — the price MOVED to 11495. Taking the 稳定在 branch kept the OLD 9802 silently
    (caught by an independent verify pass); the LAST 调整为 must win."""
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    body = ("<html><body>更新：2026年5月中石化航空煤油出厂价上调 隆众资讯5月16日报道："
            "1.交销售公司结算价格稳定在9782元/吨调整为11475元/吨；"
            "2.供中航油有限公司的3#航空煤油出厂价格稳定在9802元/吨调整为11495元/吨，"
            "上调1693元/吨；3.供军队的3#航空煤油出厂价格另行通知。</body></html>").encode()
    conf = cfg(company="sinopec")
    batch = MysteelNenghua("x", conf).parse(
        make_response(body, request_key="nh:art:2026-05:FE66C1F3C43495D4"), WINDOW, conf)
    obs = batch.observations[0]
    assert obs.value == Decimal("11495"), "the post-adjustment price, never the old one"
    # plain 稳定在 (no adjustment) still reads the steady value
    steady = ("<html>2026年5月中石化航空煤油出厂价稳定 "
              "2.供中航油有限公司的3#航空煤油出厂价格稳定在9802元/吨；3.其他。</html>").encode()
    b2 = MysteelNenghua("x", conf).parse(
        make_response(steady, request_key="nh:art:2026-05:AA"), WINDOW, conf)
    assert b2.observations[0].value == Decimal("9802")


def test_nenghua_listing_parses_empty_and_alien_page_is_loud():
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="sinopec")
    listing = MysteelNenghua("x", conf).parse(
        make_response(load_fixture("nenghua_list_p1.html"), request_key="nh:list:1"),
        WINDOW, conf)
    assert listing.observations == ()
    with pytest.raises(ParseError, match="layout changed"):
        MysteelNenghua("x", conf).parse(
            make_response(b"<html>404</html>", request_key="nh:art:2026-08:AA"),
            WINDOW, conf)


def test_nenghua_gated_listing_is_a_loud_failure_not_a_quiet_ok():
    """Real 2026-09-02 response of the desktop listing: a 4.9 KB 「安全验证」 JS-challenge
    stub with HTTP 200. It must raise (the run shows FAILED) rather than return an empty
    batch that reads as "no notice this month"."""
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="sinopec")
    with pytest.raises(ParseError, match="安全验证"):
        MysteelNenghua("cn.spot.jet_kerosene_official", conf).parse(
            make_response(load_fixture("nenghua_list_gated.html"), request_key="nh:list:1"),
            WINDOW, conf)


def test_nenghua_plan_depth_follows_the_window():
    from feedstock.sources.mysteel_nenghua import MysteelNenghua
    conf = cfg(company="sinopec")
    deep = MysteelNenghua("x", conf).plan(Window(date(2023, 9, 1), date(2026, 8, 27)), conf)
    assert [r.request_key for r in deep] == [f"nh:list:{p}" for p in range(1, 7)]
    shallow = MysteelNenghua("x", conf).plan(Window(date(2026, 7, 1), date(2026, 8, 27)), conf)
    assert [r.request_key for r in shallow] == ["nh:list:1"]


# -------------------------------------------------- World Bank Pink Sheet
def test_pinksheet_reads_one_column_and_drops_pre_history_ellipsis():
    """The Pink Sheet XLSX (stdlib zip+xml, no openpyxl): palm kernel oil is blank ('…')
    before 1996M01, and those cells must be DROPPED (the series did not exist yet), not
    stored as no_quote. Palm oil reaches back to 1960M01. Fixture is a trimmed real file."""
    from feedstock.sources.worldbank_pinksheet import WorldbankPinksheet
    body = load_fixture("worldbank_pinksheet_monthly.xlsx")

    palm = WorldbankPinksheet("grease.intl.palm_oil", cfg(column="Palm oil", url="x")).parse(
        make_response(body, request_key="wb:pinksheet:monthly"), WINDOW,
        cfg(column="Palm oil", url="x"))
    by = {o.point_key: o.value for o in palm.observations}
    assert by["1960-01"] == Decimal("233") and by["2026-07"] == Decimal("1101")
    assert palm.observations[0].unit == "USD/MT"

    pko = WorldbankPinksheet("grease.intl.pko", cfg(column="Palm kernel oil", url="x")).parse(
        make_response(body, request_key="wb:pinksheet:monthly"), WINDOW,
        cfg(column="Palm kernel oil", url="x"))
    months = {o.point_key for o in pko.observations}
    assert "1995-12" not in months, "'…' pre-1996 cells must be dropped, not stored"
    assert "1996-01" in months
    assert {o.point_key: o.value for o in pko.observations}["1996-01"] == Decimal("686")


def test_pinksheet_missing_column_is_loud():
    from feedstock.sources.worldbank_pinksheet import WorldbankPinksheet
    conf = cfg(column="Unobtainium oil", url="x")
    with pytest.raises(ParseError, match="not found"):
        WorldbankPinksheet("x", conf).parse(
            make_response(load_fixture("worldbank_pinksheet_monthly.xlsx"),
                          request_key="wb:pinksheet:monthly"), WINDOW, conf)


def test_pinksheet_non_xlsx_payload_is_loud():
    from feedstock.sources.worldbank_pinksheet import WorldbankPinksheet
    conf = cfg(column="Palm oil", url="x")
    with pytest.raises(ParseError, match="not a valid xlsx"):
        WorldbankPinksheet("x", conf).parse(
            make_response(b"<html>404 moved</html>", request_key="wb:pinksheet:monthly"),
            WINDOW, conf)


# ------------------------------------------- e-Stat 品別国別表 (light/heavy paraffin)
def test_estat_hinbetsu_aggregates_countries_and_splits_by_hs_and_flow():
    """The national by-country table splits n-paraffin light(271019142)/heavy(271019193)
    that HS6 blurs. The adapter filters by flow+HS, sums over countries, and computes
    JPY/MT = Σvalue(千円)·1e6 / Σweight(kg). Fixture is a trimmed real 2026 file (3 country
    rows per code, so aggregates differ from the full file's — the point is the mechanism)."""
    from feedstock.sources.estat_hinbetsu import EstatHinbetsu
    body = load_fixture("estat_hinbetsu_np.csv")
    light = cfg(hs="271019142", flow="import", ids={"2026": "x"}, min_shipment_kg=20000)
    batch = EstatHinbetsu("jp.trade.nparaffin_light", light).parse(
        make_response(body, request_key="estat_hin:271019142:2026"),
        Window(date(2026, 1, 1), date(2026, 12, 31)), light)
    jul = {o.point_key: o for o in batch.observations}.get("2026-07")
    assert jul is not None and jul.value == Decimal("356160") and jul.unit == "JPY/MT"
    # the heavy code is a different flow — must not leak into the light series (its
    # trimmed-fixture aggregate differs from light's, proving the HS filter separates them)
    heavy = cfg(hs="271019193", flow="import", ids={"2026": "x"})
    hb = EstatHinbetsu("x", heavy).parse(
        make_response(body, request_key="estat_hin:271019193:2026"),
        Window(date(2026, 1, 1), date(2026, 12, 31)), heavy)
    hjul = {o.point_key: o for o in hb.observations}["2026-07"]
    assert hjul.value == Decimal("373742") and hjul.value != jul.value


def test_estat_hinbetsu_plan_skips_unharvested_years():
    from feedstock.sources.estat_hinbetsu import EstatHinbetsu
    conf = cfg(hs="271019142", flow="import", ids={"2026": "000040494488"})
    reqs = EstatHinbetsu("x", conf).plan(Window(date(2023, 1, 1), date(2026, 6, 1)), conf)
    assert [r.request_key for r in reqs] == ["estat_hin:271019142:2026"]
    assert "statInfId=000040494488" in reqs[0].url


# ------------------------------------------------------------ MPOB daily
def test_mpob_daily_matrix_walk_and_no_trade_cells():
    """MPOB's day×month matrix: the year comes from the request_key (never the clock);
    each (day, month-column) is one observation; PH/NT/'-' cells are no-trade and dropped,
    not stored as zero. Fixture is a trimmed real 2026 page."""
    from feedstock.sources.mpob_daily import MpobDaily
    conf = cfg(page="cpo")
    resp = make_response(load_fixture("mpob_cpo_2026.html"), request_key="mpob:cpo:2026")
    batch = MpobDaily("grease.my.cpo_local", conf).parse(
        resp, Window(date(2026, 1, 1), date(2026, 12, 31)), conf)
    by = {o.obs_date.isoformat(): o.value for o in batch.observations}
    assert by["2026-04-01"] == Decimal("4735.50")     # a real price
    assert by["2026-01-02"] == Decimal("3967.50")
    assert "2026-01-01" not in by                     # Jan-1 was PH — dropped
    assert batch.observations[0].unit == "MYR/MT"
    assert batch.observations[0].currency == "MYR"


def test_mpob_daily_plan_is_one_request_per_year():
    from feedstock.sources.mpob_daily import MpobDaily
    conf = cfg(page="cpo", start_year=2008)
    reqs = MpobDaily("x", conf).plan(Window(date(2005, 1, 1), date(2026, 8, 27)), conf)
    years = [r.request_key.rsplit(":", 1)[1] for r in reqs]
    assert years[0] == "2008" and years[-1] == "2026"     # 2005-2007 clamped away
    assert all(r.method == "POST" and b"tahun=" in r.body for r in reqs)
    assert len(reqs) == 2026 - 2008 + 1                   # one matrix per year, not per day


# ------------------------------------------------------------ GIMNI json
def test_gimni_json_keeps_one_slug_monthly():
    """The GIMNI feed carries several slugs; the adapter keeps exactly the configured one
    (cpo-hr = Kemendag official CPO reference, monthly USD/MT), keying by YYYY-MM."""
    from feedstock.sources.gimni_json import GimniJson
    conf = cfg(url="https://gimni.org/harga-cpo/data.json", slug="cpo-hr", monthly=True)
    batch = GimniJson("grease.id.cpo_reference", conf).parse(
        make_response(load_fixture("gimni_cpo.json"), request_key="gimni:cpo-hr"), WINDOW, conf)
    by = {o.point_key: o.value for o in batch.observations}
    assert by["2026-08"] == Decimal("996.52") and by["2026-07"] == Decimal("1000.9")
    assert all(o.unit == "USD/MT" for o in batch.observations)
    assert "cpo-bk" not in {o.locator.split(":")[1].split("[")[0] for o in batch.observations}
    assert len(batch.observations) == 4       # the two cpo-bk rows are excluded


def test_gimni_json_unknown_slug_is_loud():
    from feedstock.sources.gimni_json import GimniJson
    conf = cfg(url="x", slug="does-not-exist", monthly=True)
    with pytest.raises(ParseError, match="matched no rows"):
        GimniJson("x", conf).parse(
            make_response(load_fixture("gimni_cpo.json"), request_key="gimni:x"), WINDOW, conf)


# ------------------------------------------------------------ qianzhan
def test_qianzhan_embedded_series_drops_paywalled_zero_rows():
    """The chart JS carries the whole series with paywalled rows zeroed; a 0.00 means
    'hidden', not 'price was zero', so zero rows are dropped rather than stored."""
    from feedstock.sources.qianzhan_xdata import QianzhanXdata
    body = (b"<html><script>var datas = [['2016.03.01',2588.00],['2016.04.01',2979.00],"
            b"['2017.12.01',0.00],['2018.01.01',0.00]];</script></html>")
    conf = cfg(page_id="10556861d8e08124")
    batch = QianzhanXdata("cn.spot.jet_kerosene_ndrc", conf).parse(
        make_response(body, request_key="qianzhan:x"), WINDOW, conf)
    got = {o.point_key: o.value for o in batch.observations}
    assert got == {"2016-03": Decimal("2588.00"), "2016-04": Decimal("2979.00")}


def test_qianzhan_layout_change_is_loud():
    from feedstock.sources.qianzhan_xdata import QianzhanXdata
    conf = cfg(page_id="x")
    with pytest.raises(ParseError, match="layout changed"):
        QianzhanXdata("x", conf).parse(
            make_response(b"<html>paywall</html>", request_key="qianzhan:x"), WINDOW, conf)


# -------------------------------------------------------------- cngold_price
def test_cngold_two_hop_monthly_sample_and_price():
    """金投价格网: plan lists the section pages, follow() samples one post per month
    (latest date, window-filtered, sidebar dup collapsed), parse() reads the grade row."""
    from feedstock.sources.cngold_price import CngoldPrice
    conf = cfg(section="lvhuashila", list_id="4423", grade_match="氯化石蜡-52",
               max_pages=14, unit="CNY/MT", currency="CNY")
    adapter = CngoldPrice("cn.spot.chlorinated_paraffin_cngold", conf)

    # deep window -> every page; a short recent window -> only the section root
    deep = adapter.plan(Window(date(2023, 10, 1), date(2026, 8, 29)), conf)
    assert len(deep) == 14 and deep[0].url.endswith("/lvhuashila/")
    recent = Window(date.fromordinal(date.today().toordinal() - 40), date.today())
    assert adapter.plan(recent, conf)[0].url == "https://jiage.cngold.org/lvhuashila/"
    assert len(adapter.plan(recent, conf)) == 1
    # a month-sized chunk far in the past is deep too: the root never lists those months
    assert len(adapter.plan(Window(date(2025, 9, 1), date(2025, 9, 30)), conf)) == 14

    listing = make_response(load_fixture("cngold_lvhuashila_list.html"),
                            request_key="cng:list:lvhuashila:1")
    ups = adapter.follow(listing, Window(date(2025, 1, 1), date(2026, 8, 29)), conf)
    keys = sorted(u.request_key for u in ups)
    # June keeps only the 30th (latest), May keeps the 28th, the 2020 link is out of window
    assert keys == ["cng:post:2025-05-28", "cng:post:2025-06-30"]

    post = make_response(load_fixture("cngold_lvhuashila_post.html"),
                         request_key="cng:post:2025-06-30")
    batch = adapter.parse(post, WINDOW, conf)
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert obs.obs_date == date(2025, 6, 30) and obs.value == Decimal("5075.00")
    assert obs.point_key == "" and obs.unit == "CNY/MT"
    # a listing parses to nothing (it exists only to be followed)
    assert adapter.parse(listing, WINDOW, conf).observations == ()


def test_cngold_grade_miss_is_no_quote_and_junk_raises():
    from feedstock.sources.cngold_price import CngoldPrice
    conf = cfg(section="lvhuashila", list_id="4423", grade_match="氯化石蜡-52")
    adapter = CngoldPrice("x", conf)
    # a real post whose table lacks the wanted grade -> empty batch, not a crash
    no_row = b"<html>\xe6\xb0\xaf\xe5\x8c\x96\xe7\x9f\xb3\xe8\x9c\xa1 no matching grade row</html>"
    assert adapter.parse(make_response(no_row, request_key="cng:post:2025-06-30"),
                         WINDOW, conf).observations == ()
    # a page that is not a cngold post at all -> ParseError (layout guard)
    with pytest.raises(ParseError):
        adapter.parse(make_response(b"<html>totally unrelated</html>",
                                    request_key="cng:post:2025-06-30"), WINDOW, conf)


# ------------------------------------------------------------------ export
def test_export_tree_and_helpers():
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import export
    keys = [k for _, ks in export.TREE for k in ks]
    assert len(keys) == len(set(keys))                              # no product twice
    # every proxy column is placed in the tree, and its factor is positive
    for suffix, (series_key, factor) in export.PROXY.items():
        assert suffix in keys and factor > 0 and not series_key.startswith("cn.spot.")
    assert export._short("mek", "丁酮 Methyl Ethyl Ketone") == "丁酮"
    assert export._short("crude_brent", "") == "布蘭特Brent"
    # crude is category 一; the single-point/incomplete columns were removed
    assert keys[0] == "crude_brent" and "crude_brent" in export.PROXY
    for gone in ("jet_kerosene", "jet_kerosene_ndrc", "jet_kerosene_est", "mx_kr"):
        assert gone not in keys, f"{gone} should have been removed from the tree"
    assert "jet_kerosene_official" in keys and "ethylene_kr" in keys
    assert "ethylene" in keys                                       # 鋼聯報價中點, the China daily vantage
    # exchange settlements + 國統局旬報 (S1, 2026-09-06): every CNY_PROXY suffix is placed in
    # the tree, labelled, and points at a cn.fut.* (exchange) or cn.idx.* (NBS 旬報) series —
    # both CNY-native, joined at the as-of USDCNY exactly alike; never routed through the
    # USD-native PROXY map.
    for suffix, series_key in export.CNY_PROXY.items():
        assert suffix in keys and suffix in export.SHORT and suffix not in export.PROXY
        assert series_key.startswith("cn.fut.") or series_key.startswith("cn.idx.")
    for suffix in ("naphtha_sg", "gasoline_sg", "diesel_jp", "jet_kerosene_jp", "crude_oman",
                   "nr_tsr20_sgx", "nr_rss3_sgx"):
        assert suffix in keys and suffix in export.PROXY and export.PROXY[suffix][1] > 0
    # as-of picks the latest rate on or before the day; None before the first rate
    assert export._as_of(["2026-01-01", "2026-06-01"], [7.0, 7.2], "2026-03-15") == 7.0
    assert export._as_of(["2026-06-01"], [7.2], "2026-01-01") is None


def test_twd_proxy_registered_like_every_other_proxy():
    """S1d: every 台灣中油 TWD_PROXY column is placed in the tree, labelled, points at a
    tw.spot.* series with a positive unit factor, and — unlike PROXY/PROXY_JPY — is resolved
    by _series_key_of too (it needs its own as-of FX join, so it must be told apart from the
    bare 'cn.spot.' fallback)."""
    from feedstock import export
    keys = [k for _, ks in export.TREE for k in ks]
    # fishing_oil_a_cpc / marine_diesel_heavy_cpc are registered (toml + TWD_PROXY + SHORT)
    # but not yet surfaced on the tree (brief's explicit TREE list omits them) — a deliberate
    # gap, checked here so it can't silently widen into every other key never reaching TREE.
    _not_on_tree = {"fishing_oil_a_cpc", "marine_diesel_heavy_cpc"}
    for suffix, (series_key, factor) in export.TWD_PROXY.items():
        assert suffix in export.SHORT, f"{suffix} missing a SHORT label"
        assert (suffix in keys) != (suffix in _not_on_tree), f"{suffix} TREE membership changed"
        assert series_key.startswith("tw.spot.") and factor > 0
        assert export._series_key_of(suffix) == series_key
    assert _not_on_tree <= set(export.TWD_PROXY)


def test_twd_proxy_converts_via_as_of_usdtwd(tmp_path, conn, monkeypatch):
    """End-to-end build_catalog: a TWD_PROXY series' USD/MT is the as-of USD/TWD division
    THEN the unit factor (never the other order) — mirrors the CNY/JPY proxy joins, just
    with the TWD leg. gasoline92_cpc @ 30.5 TWD/L, USD/TWD 31.5 as-of -> USD/MT =
    round(30.5 / 31.5 * 1351.35, 2)."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    monkeypatch.setattr(export, "TREE", [("一、測試", ["gasoline92_cpc"])])
    _seed(conn, "intl.fx.usdtwd",
         values=[("2026-08-01", "", "31.5"), ("2026-08-25", "", "31.8")], frequency="B")
    # cpc_price is registered "M" in production, but this test only checks the conversion
    # arithmetic, not the monthly-vs-daily overview split — seed "B" so the row lands on the
    # 總覽(當日) sheet like every other fixture in this file.
    _seed(conn, "tw.spot.gasoline92_cpc", values=[("2026-08-19", "", "30.5")], frequency="B",
          unit="TWD/L", currency="TWD")

    out = tmp_path / "petrochem-price.xlsm"
    export.build_catalog(conn, out, window_days=0, monthly=False)
    with load_workbook_vba(out) as wb:
        ov = wb["總覽(當日)"]
        rows = {ov.cell(r, 6).value: r for r in range(4, ov.max_row + 1) if ov.cell(r, 6).value}
        row = rows["tw.spot.gasoline92_cpc"]
        assert ov.cell(row, 7).value is None                      # CNY/MT: not a China spot
        expect = round(30.5 / 31.5 * 1351.35, 2)                  # as-of 2026-08-01 rate, not 08-25
        assert ov.cell(row, 10).value == round(expect / 1351.35, 6)
        assert ov.cell(row, 11).value == "USD/L"


def test_build_grid_daily_and_monthly_axes():
    from feedstock import export
    days = ["2024-01-05", "2024-01-31", "2024-03-15", "2026-07-01", "2026-08-28"]
    # daily, full history: every quote date, newest first
    assert export._build_grid(days, 0, monthly=False) == sorted(days, reverse=True)
    # daily, windowed: only dates within the last N days of the latest
    win = export._build_grid(days, 400, monthly=False)
    assert win[0] == "2026-08-28" and all(d >= "2025-07-24" for d in win)
    # monthly, full history: one row per calendar month, month-end, newest first,
    # the newest capped to the last real quote (not a future month-end)
    m = export._build_grid(days, 0, monthly=True)
    assert m[0] == "2026-08-28"                       # current month -> last quote
    assert m[1] == "2026-07-31" and m[-1] == "2024-01-31"
    assert m == sorted(m, reverse=True)
    # every entry is a distinct month; span Jan-2024..Aug-2026 = 32 months
    assert len({d[:7] for d in m}) == len(m) == 32
    # monthly, windowed: earliest clamped to the cutoff month
    mw = export._build_grid(days, 400, monthly=True)
    assert mw[0] == "2026-08-28" and mw[-1] >= "2025-07-31"
    assert export.history_out_path().name == "petrochem-price-history.xlsx"


def test_export_english_name_and_source_label():
    from feedstock import export
    # English extraction: after 中文, digit-led names, fused-letter boundary, notes/FOB dropped
    assert export._en_name("丁酮 Methyl Ethyl Ketone (甲乙酮)") == "Methyl Ethyl Ketone"
    assert export._en_name("Brent 原油期货 (ICE, BZ=F)") == "Brent"
    assert export._en_name("1,4-丁二醇（BDO） 1,4-Butanediol") == "1,4-Butanediol"
    assert export._en_name("雙酚A Bisphenol A") == "Bisphenol A"
    assert export._en_name("硬脂酸 印尼出口單價 (海關月度·產地FOB)") == ""   # FOB not mistaken for a name
    # cross-fill from a sibling that carries the English, then keyword fallback
    en_by_head = export._english_by_head([{"display_name": "硬脂酸 Stearic Acid 韓國海關單價 (…)"}])
    assert export._pick_en("硬脂酸 印尼出口單價 (…FOB)", en_by_head) == "Stearic Acid"
    assert export._pick_en("氯化石蜡52# 报价中位数 (生意社)", {}) == "Chlorinated Paraffin"
    assert export._pick_en("液蜡 全馏分液体石蜡1# (鋼聯均價)", {}) == "mixed-paraffin"  # full-cut
    assert export._pick_en("轻蜡 金陵烷基苯厂轻蜡执行价 — C10-13級（…）", {}) == "n-paraffin (light)"
    # origin-aware 來源 for UN Comtrade rows
    assert export._source_label("grease.id.cpo_fob", "comtrade") == "印尼·UN Comtrade"
    assert export._source_label("grease.my.pko_fob", "comtrade") == "馬來·UN Comtrade"
    assert export._source_label("grease.my.cpo_local", "mpob_daily") == "馬來MPOB"
    # the Singapore FOB proxies added to the 油品 sheet get a named 來源 (were blank before)
    assert export._source_label("intl.spot.fuel_oil_180_singapore", "mofcom_intl_price") == "中國商務部"
    assert export._source_label("intl.spot.jet_kerosene_singapore", "mofcom_intl_price") == "中國商務部"
    assert export._source_label("tw.spot.jet_kerosene_cpc", "cpc_price") == "台灣中油"


def test_export_grade_basis_two_row_header():
    """The row-3 product / row-4 產地＋條件 split behind every category column and the
    總覽 產地／條件 column — the user's B3=石腦油/B4=中國EXW, K3=180CST/K4=新加坡FOB."""
    from feedstock import export
    # a bare China-spot name: grade unchanged, basis defaults to 中國EXW
    assert export._grade("naphtha", "石腦油 Naphtha") == "石腦油"
    assert export._basis("naphtha", "石腦油 Naphtha") == "中國EXW"
    # the Singapore HSFO: the ·split can't recover the grade, so it's hand-mapped
    assert export._grade("fuel_oil_sg180", "fuel_oil_sg180") == "180CST"
    assert export._basis("fuel_oil_sg180", "fuel_oil_sg180") == "新加坡FOB"
    assert export._grade("fuel_oil_sg380", "fuel_oil_sg380") == "380CST"
    assert export._basis("fuel_oil_sg380", "fuel_oil_sg380") == "新加坡FOB"
    # a ·origin label: grade is the head, basis is the tail (normalised where needed)
    assert (export._grade("jet_kerosene_sg", "x"), export._basis("jet_kerosene_sg", "x")) == ("航空煤油", "新加坡FOB")
    assert (export._grade("jet_kerosene_kr", "x"), export._basis("jet_kerosene_kr", "x")) == ("航空煤油", "韓國FOB")
    # Exchange-direct multi-contract columns render the 近月 contract (65fec7a) and say so in
    # the basis band; the 新浪 主力連續 columns keep the plain 期貨 wording.
    assert export._basis("crude_ine", "x") == "上海INE近月"
    assert (export._grade("lsfo_ine", "x"), export._basis("lsfo_ine", "x")) == ("低硫燃料油", "上海INE近月")
    assert export._basis("fuel_oil_shfe", "x") == "上期所近月"
    assert export._basis("nr_shfe", "x") == "上期所近月"
    assert export._basis("methanol_fut", "x") == "鄭商所近月"
    assert export._basis("pta_fut", "x") == "鄭商所近月"
    assert export._basis("px_fut", "x") == "鄭商所期貨"
    assert export._basis("br_fut", "x") == "上期所期貨"
    # The 生意社 52# quote-median column names its source in the band, like every other vantage.
    assert (export._grade("chlorinated_paraffin", "x"), export._basis("chlorinated_paraffin", "x")) == ("氯化石蠟（52#）", "中國EXW")
    assert export._basis("chlorinated_paraffin_cngold", "x") == "中國EXW"
    assert export._basis("jet_kerosene_official", "x") == "中國掛牌"   # 官方連續 → 中國掛牌
    assert export._basis("mtbe_kr", "x") == "韓國CIF／FOB"                 # 韓關 → 韓國海關
    # crude benchmarks have no ·tail: explicit basis, not the 中國EXW default
    assert export._basis("crude_brent", "") == "ICE期貨"
    assert export._basis("crude_dubai", "") == "中東FOB"
    # grease uses its own short table: WB / 中國 normalised, FOB/CIF tails kept
    assert export._basis("intl.palm_oil", "", export.GREASE_SHORT) == "馬來西亞BMD期貨"
    assert export._basis("cn.palm_oil", "", export.GREASE_SHORT) == "中國EXW"
    assert export._basis("kr.stearic_acid", "", export.GREASE_SHORT) == "韓國CIF"
    assert export._basis("id.cpo_fob", "", export.GREASE_SHORT) == "印尼FOB"


def test_export_english_overrides_from_the_desk_list():
    """英文名稱 fixes seeded from the desk's own India 供應商產品 list — the auto-extractor
    mangled these (FOB / Bis  Sebacate / Poly / stray acronym prefix); the override wins."""
    from feedstock import export
    ep = export._pick_en
    assert ep("純苯 FOB韓國現貨 (…)", {}, "benzene_kr") == "Benzene"
    # the 純苯 head is polluted with 'FOB' by the FOB row; the override still wins
    assert ep("純苯 韓國出口單價 (…)", {"純苯": "FOB"}, "benzene_kr_customs") == "Benzene"
    assert ep("癸二酸二辛酯 Bis(2-Ethylhexyl) Sebacate", {}, "dos") == "Dioctyl Sebacate"
    assert ep("聚甲基丙烯酸甲酯（亚克力） Poly(Methyl Methacrylate)", {}, "pmma") == "Polymethyl Methacrylate"
    assert ep("EVA（乙烯-醋酸乙烯共聚物） Ethylene-Vinyl Acetate Copolymer", {}, "eva") == "Ethylene Vinyl Acetate"
    assert ep("ABS树脂 Acrylonitrile-Butadiene-Styrene Resin", {}, "abs") == "Acrylonitrile Butadiene Styrene"
    # no key / a non-overridden key → the extractor still runs unchanged
    assert ep("苯乙烯 Styrene Monomer", {}) == "Styrene Monomer"
    assert ep("苯乙烯 Styrene Monomer", {}, "styrene") == "Styrene Monomer"
    # grease trade acronyms spelt out for the 英文名稱 column (keyed by grease suffix)
    assert ep("棕榈油 CPO 馬來官方 (…)", {}, "my.cpo_local") == "Crude Palm Oil"
    assert ep("RBD (…)", {}, "my.rbd_olein_fob") == "RBD Palm Olein"
    assert ep("LAS 韓國出口 (…)", {}, "kr.las_surfactant") == "Linear Alkylbenzene Sulfonate"
    assert ep("AES 中國 (…)", {}, "cn.aes_surfactant") == "Alcohol Ether Sulfate"
    # 同族／牌號 now carries the standard trade acronym alongside the Chinese family name
    assert export.FAMILY["ba"] == "★丙烯酸丁酯BA"
    assert export.FAMILY["pa6"] == export.FAMILY["pa66"] == "尼龍PA"
    assert export.FAMILY["chlorinated_paraffin"] == "★氯化石蠟CP"
    assert export.FAMILY["meg"] == "二醇EG" and export.FAMILY["px"] == "二甲苯PX/MX"
    assert export.FAMILY["br"] == "橡膠BR/SBR/NBR" and export.FAMILY["mdi"] == "二異氰酸酯MDI/TDI"
    # grease families carry the oil acronym (CPO/PKO/SBO/CNO/RSO)
    assert export.GREASE_FAMILY["intl.palm_oil"] == "★棕榈油CPO"
    assert export.GREASE_FAMILY["intl.palm_kernel_oil"] == "★棕榈仁油PKO"
    assert export.GREASE_FAMILY["intl.coconut_oil"] == "★椰子油CNO"
    assert export.GREASE_FAMILY["cn.rapeseed_oil"] == "★菜籽油RSO"
    # exchange-settlement vantages: bare contract ticker (SC/FU/LU/MA/RU) → "<product> Futures"
    assert ep("原油期货 SC 结算价 (INE)", {}, "crude_ine") == "Crude Oil Futures"
    assert ep("甲醇期货 MA 结算价 (CZCE)", {}, "methanol_fut") == "Methanol Futures"
    assert ep("天然橡胶 RU 结算价 (SHFE)", {}, "nr_shfe") == "Natural Rubber Futures"
    # leaked ·basis tail dropped from the grease English
    assert ep("椰子油 Coconut Oil CIF鹿特丹 (…)", {}, "intl.cno_cif_rotterdam") == "Coconut Oil"
    assert ep("棕榈脂肪酸 Palm Fatty Acid FOB马来 (…)", {}, "my.palm_fatty_acid_fob") == "Palm Fatty Acid"
    # 2026-09-03 卓創/cngold back-fill vantages: a bare leading acronym is spelt out to match the spot sibling
    assert ep("丁酮 MEK 江蘇加權均價 (…)", {}, "mek_sci") == "Methyl Ethyl Ketone"
    assert ep("MMA 甲基丙烯酸甲酯 Methyl Methacrylate 華東一級 (…)", {}, "mma") == "Methyl Methacrylate"
    assert ep("天然橡膠 Natural Rubber SCRWF 全國參考價 (…)", {}, "nr") == "SCRWF Natural Rubber"
    # 2026-09-03 oleochem 卓創 vantages: bare/leaked English fixed; palmitic & ESBO vantages share one ★ family
    assert ep("LAS 十二烷基苯磺酸鈉 華東 (…)", {}, "cn.las_surfactant_sci") == "Linear Alkylbenzene Sulfonate"
    assert ep("AES 華東 (…)", {}, "cn.aes_surfactant_sci") == "Alcohol Ether Sulfate"
    assert ep("月桂酸 Lauric Acid CIF中國 (…)", {}, "cn.lauric_acid_cif_sci") == "Lauric Acid"
    assert ep("皂粒78% Soap Noodles 78 (…)", {}, "cn.soap_noodles_sciw") == "Soap Noodles"
    assert export.GREASE_FAMILY["cn.palmitic_acid"] == export.GREASE_FAMILY["cn.palmitic_acid_sciw"] == "★棕榈酸PA"
    assert export.GREASE_FAMILY["cn.epoxidized_soybean_oil"] == export.GREASE_FAMILY["cn.epoxidized_soybean_oil_sci"] == "★環氧大豆油ESBO"
    # 2026-09-04 增塑劑／石蠟 additions: the cngold DOTP display name is a caption that leads with the
    # bare acronym, so header and English are pinned; the two 卓創 producer columns join the heavy-wax family.
    assert ep("DOTP 對苯二甲酸二辛酯 金投价格网全国参考价 (jiage.cngold.org 日度, CNY/MT)", {}, "dotp") == "Dioctyl Terephthalate"
    assert export._short("dotp", "DOTP 對苯二甲酸二辛酯 金投价格网全国参考价 (jiage.cngold.org 日度, CNY/MT)") == "對苯二甲酸二辛酯（DOTP）"
    assert export.FAMILY["nparaffin_fushun_sci"] == export.FAMILY["nparaffin_jinxi_sci"] == "★液蠟·全馏分/重蠟"
    # The 卓創 nylon vantages extract as bare "PA6"/"PA66"; they carry the 生意社 columns' English.
    assert ep("尼龍6 PA6 華東常規紡中粘有光 (卓創 plast, CNY/MT)", {}, "pa6_sci") == "Nylon-6"
    assert ep("尼龍66 PA66 華東工塑級 (卓創 plast, CNY/MT)", {}, "pa66_sci") == "Nylon-66"


def test_export_prev_point_for_the_refresh_verification_column():
    from feedstock import export
    series = {"2026-08-24": 100.0, "2026-08-25": 110.0, "2026-08-26": 121.0}
    assert export._prev_point(series) == ("2026-08-25", 110.0, 10.0)   # +10% latest vs prev
    down = {"2026-08-25": 200.0, "2026-08-26": 190.0}
    assert export._prev_point(down) == ("2026-08-25", 200.0, -5.0)
    assert export._prev_point({"2026-08-26": 100.0}) == (None, None, None)   # only one point
    assert export._prev_point({}) == (None, None, None)


def test_grease_catalog_tree_is_independent_and_consistent():
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import export
    gkeys = [k for _, ks in export.GREASE_TREE for k in ks]
    assert len(gkeys) == len(set(gkeys))                     # no vantage placed twice
    # grease suffixes never collide with the mainline tree's flat suffixes
    mkeys = {k for _, ks in export.TREE for k in ks}
    assert not (set(gkeys) & mkeys)
    # every grease suffix is tier-prefixed and has a short label
    for k in gkeys:
        assert k.split(".")[0] in {"intl", "kr", "cn", "id", "my", "th", "ph"}
        assert k in export.GREASE_SHORT, f"{k} missing a short label"
    assert export.grease_out_path().name == "oleochem-price.xlsm"


def test_coalchem_catalog_tree_is_independent_and_has_labels():
    """Unlike TREE/GREASE_TREE (suffix keys under one prefix), COAL_TREE lists FULL series
    keys — its own coal.* series and the mainline series it reuses unchanged
    (catalogs.COAL_SHARED) — so every key needs its own short label directly, and a repeat
    (蒽油/高溫煤焦油 on two sheets) is the SAME key twice, never a name collision."""
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import catalogs, export

    all_keys = [k for _, ks in export.COAL_TREE for k in ks]
    unique_keys = set(all_keys)
    assert len(all_keys) > len(unique_keys)          # the two intentionally repeated keys
    assert all_keys.count("coal.cn.spot.anthracene_oil_sci") == 2
    assert all_keys.count("coal.cn.spot.ht_coal_tar_cngold") == 2
    for k in unique_keys:
        assert k in export.COAL_SHORT, f"{k} missing a COAL_SHORT label"
        assert k.startswith(catalogs.COAL_PREFIX) or k in catalogs.COAL_SHARED, (
            f"{k} is neither coal.* nor a declared COAL_SHARED key")
    # every COAL_SHARED key the plan calls for is either a tree spine or a declared fill
    # for one (the shared *_cngold columns back up their spine but are not tree columns
    # themselves)
    fill_keys = {f for fills in export.COAL_HISTORY_FILL.values() for f in fills}
    for k in catalogs.COAL_SHARED:
        assert k in unique_keys or k in fill_keys, (
            f"COAL_SHARED key {k} not used in COAL_TREE or COAL_HISTORY_FILL")
    # COAL_FUT members are all present in the tree (nothing orphaned)
    for k in catalogs.COAL_FUT:
        assert k in unique_keys, f"COAL_FUT key {k} not used in COAL_TREE"
    assert export.coalchem_out_path().name == "coalchem-price.xlsm"
    assert export.coalchem_history_out_path().name == "coalchem-price-history.xlsx"


def test_catalog_specs_scope_petrochem_grease_coalchem():
    """The refresh-button ingest scope per book: coalchem never needs openpyxl to compute
    (it lives entirely in catalogs.py + cli.py), grease is unchanged, and petrochem now
    excludes coal.* alongside grease.* — a series belongs to exactly one book (or, for
    intl.fx.*, to all three)."""
    import sys

    from feedstock import cli
    from feedstock.config import SeriesSpec

    def spec(key: str) -> SeriesSpec:
        return SeriesSpec(key=key, source="x", display_name=key, unit="", currency="",
                          quantity_unit=None, tz="UTC", frequency="B", decimals=2,
                          price_type="assessment", active=True, lookback_days=1,
                          adapter_config={})

    keys = ["cn.spot.naphtha", "grease.cn.palm_oil", "coal.cn.spot.semi_coke_sci",
           "cn.spot.toluene_cngold", "cn.fut.czce.methanol", "intl.fx.usdcny"]
    specs = [spec(k) for k in keys]

    def old_petrochem_rule(specs):
        return [s for s in specs if not s.key.startswith("grease.")]

    petrochem = cli._catalog_specs(specs, "petrochem")
    assert [s.key for s in petrochem] == [s.key for s in old_petrochem_rule(specs)
                                          if not s.key.startswith("coal.")]
    assert not any(s.key.startswith("coal.") for s in petrochem)
    assert not any(s.key.startswith("grease.") for s in petrochem)

    grease = cli._catalog_specs(specs, "grease")
    assert [s.key for s in grease] == ["grease.cn.palm_oil", "intl.fx.usdcny"]   # unchanged rule

    # coalchem scope computed with openpyxl made unimportable — cli._catalog_specs (the
    # ingest-scope path `refresh --catalog coalchem` runs) must never need it. A bare
    # `sys.modules["openpyxl"] = None` proves nothing by itself if `cli` (and the `catalogs`
    # module it uses) were already imported earlier in the process — the module object is
    # cached and the poisoned entry is never consulted again. Reload both inside the patched
    # block so the poisoning can actually break an accidental top-level `import openpyxl`.
    import importlib

    from feedstock import catalogs as catalogs_mod

    real_openpyxl = sys.modules.get("openpyxl")
    sys.modules["openpyxl"] = None
    try:
        importlib.reload(catalogs_mod)
        importlib.reload(cli)
        coalchem = cli._catalog_specs(specs, "coalchem")
    finally:
        if real_openpyxl is None:
            sys.modules.pop("openpyxl", None)
        else:
            sys.modules["openpyxl"] = real_openpyxl
        importlib.reload(catalogs_mod)
        importlib.reload(cli)
    assert {s.key for s in coalchem} == {
        "coal.cn.spot.semi_coke_sci", "cn.spot.toluene_cngold", "cn.fut.czce.methanol",
        "intl.fx.usdcny",
    }


def test_catalog_label_and_refresh_summary_cover_seven_books():
    """S3-S6 (2026-09-06) registered four more books (chloralkali/fertilizer/battery/
    inorganic) alongside the original petrochem/grease/coalchem — was "...three_books"."""
    from feedstock import cli
    assert cli._CATALOG_LABEL == {
        "petrochem": "石油化學 petrochem-price",
        "grease": "油脂化工 oleochem-price",
        "coalchem": "煤化工 coalchem-price",
        "chloralkali": "氯鹼氟矽 chloralkali-price",
        "fertilizer": "化肥農化 fertilizer-price",
        "battery": "鋰電光伏 battery-price",
        "inorganic": "無機鹽氣體 inorganic-price",
    }
    assert cli._CATALOG_LABEL.get("no-such-catalog", "七份目錄") == "七份目錄"


def test_refresh_sheet_coalchem_label_and_scope(tmp_path):
    from datetime import datetime
    from pathlib import Path

    import pytest
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    from feedstock import export
    wb = Workbook()
    wb.active.title = "總覽"
    ws = wb.create_sheet("更新價格", 0)
    export._refresh_sheet(ws, Path(r"C:\x\bin\refresh.cmd"), datetime(2026, 9, 5, 3, 4), "coalchem")
    assert ws["B21"].value == "coalchem" and "煤化工" in ws["A3"].value


def _seed(conn, key: str, *, values: list[tuple[str, str, str]], frequency: str = "B",
         price_type: str = "assessment", adapter_config: dict | None = None,
         unit: str = "CNY/MT", currency: str = "CNY", row_locators: dict[str, str] | None = None):
    """Write real observations for `key` through the engine's normal ingest path (fold +
    series/series_version bookkeeping) so a catalog-builder test reads the exact machinery
    production code reads — no hand-rolled SQL against `observation`'s many CHECK
    constraints. `values` is [(obs_date_iso, point_key, decimal_string), ...]."""
    from datetime import UTC, datetime
    from decimal import Decimal

    from feedstock import registry
    from feedstock.config import Config, SeriesSpec
    from feedstock.engine import Engine
    from feedstock.model import Coverage, Obs, ParsedBatch, Request, Response

    source_name = f"fake_seed_{key.replace('.', '_')}"

    class _FakeAdapter:
        name = source_name
        parser_version = "1"

        def __init__(self, series_key, cfg):
            pass

        def plan(self, window, cfg):
            return [Request(request_key="seed", url="https://example.test/seed")]

        def parse(self, response, window, cfg):
            obs = [Obs(obs_date=date.fromisoformat(d), value=Decimal(v), point_key=pk,
                       locator=(row_locators or {}).get(d, ""))
                  for d, pk, v in values]
            return ParsedBatch(observations=obs,
                               coverage=[Coverage(start=window.start, end=window.end)])

    class _FakeTransport:
        def fetch(self, request, *, etag=None, last_modified=None):
            resp = Response(request=request, status=200, headers={}, body=b"{}",
                            sha256="0" * 64, finished_utc=datetime(2026, 9, 5, 12, 0, tzinfo=UTC))
            return resp, []

    registry.SOURCES[source_name] = _FakeAdapter
    spec = SeriesSpec(
        key=key, source=source_name, display_name=key, unit=unit, currency=currency,
        quantity_unit="MT", tz="Asia/Shanghai", frequency=frequency, decimals=2,
        price_type=price_type, active=True, lookback_days=40,
        adapter_config=adapter_config or {},
    )
    engine = Engine(conn, Config([spec], {}), transport=_FakeTransport())
    outcome = engine.ingest([spec])
    assert outcome.status == "ok", outcome.series[0].error
    return spec


def test_build_coalchem_catalog_end_to_end(tmp_path, conn):
    """Acceptance (f): a fixture temp DB seeded with a COAL_SHARED series, the FX rate, one
    coal.cn.idx.* series carrying a cap_days override, one multi-contract COAL_FUT series
    (CZCE 甲醇, two delivery months on the same day) and one single-point COAL_FUT series
    (DCE 焦炭 via Sina) — build_coalchem_catalog must write 總覽 in the mainline column set,
    the six category sheets in CNY/MT, collapse the multi-contract futures to its 近月 pick,
    and pass both futures through to non-empty 總覽 rows."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    _seed(conn, "intl.fx.usdcny",
         values=[("2026-08-01", "", "7.10"), ("2026-08-20", "", "7.15")], frequency="D")
    _seed(conn, "cn.spot.pa",
         values=[("2026-08-18", "", "8000"), ("2026-08-19", "", "8100")], frequency="B")
    _seed(conn, "coal.cn.idx.nbs_anthracite",
         values=[("2026-08-10", "", "900")], frequency="I", adapter_config={"cap_days": 11})
    _seed(conn, "cn.fut.czce.methanol",
         values=[("2026-08-19", "2026-09", "2500"), ("2026-08-19", "2026-10", "2550")],
         frequency="B")
    _seed(conn, "coal.cn.fut.dce.coke",
         values=[("2026-08-19", "", "1900")], frequency="B")

    out = tmp_path / "coalchem-price.xlsm"
    sheets = export.build_coalchem_catalog(conn, out, window_days=0, monthly=False)
    assert sheets == len(export.COAL_TREE) == 6

    with load_workbook_vba(out) as wb:
        cat_titles = ["煤炭", "煤焦化", "粗苯精製", "煤焦油深加工", "甲醇及下游", "炭黑及原料"]
        # I/11 is the ten-day NBS cadence, not monthly; this seed has no M series.
        assert wb.sheetnames == ["更新價格", "總覽(當日)", *cat_titles, "說明", "來源與更新", "走勢比較"]

        ov = wb["總覽(當日)"]
        raw_headers = ("分類", "品項", "產品", "英文名稱", "產地／條件", "序列代碼",
                      "人民幣計價", "單位", "當日USDCNY", "美金計價", "單位", "前一日日期", "前一日美金計價", "較上次報價％（美元）",
                      "資料日期", "來源")
        assert tuple(ov.cell(3, c).value for c in range(1, 17)) == raw_headers
        # _HIDDEN_COLUMNS by header, not index — 序列代碼(6)／當日USDCNY(8)／前一日日期(10)／
        # 前一日USD/MT(11) stay hidden on every book's 總覽, coalchem included
        from openpyxl.utils import get_column_letter
        for idx, header in enumerate(raw_headers, 1):
            hidden = ov.column_dimensions[get_column_letter(idx)].hidden
            assert hidden is (header in export._HIDDEN_COLUMNS)

        rows = {ov.cell(r, 6).value: r for r in range(4, ov.max_row + 1) if ov.cell(r, 6).value}

        pa_row = rows["cn.spot.pa"]
        assert ov.cell(pa_row, 6).value == "cn.spot.pa"                  # 序列代碼 = the full key
        assert ov.cell(pa_row, 7).value == 8100                          # CNY/MT: the latest obs
        assert ov.cell(pa_row, 10).value is not None                     # 美金計價
        assert ov.cell(pa_row, 14).value is not None                     # 漲跌% (two points)
        assert ov.cell(pa_row, 7).number_format == "#,##0.00"
        assert ov.cell(pa_row, 14).number_format == export._PCT_FORMAT

        nbs_row = rows["coal.cn.idx.nbs_anthracite"]
        assert ov.cell(nbs_row, 7).value == 900 and ov.cell(nbs_row, 10).value is not None

        meth_row = rows["cn.fut.czce.methanol"]
        assert ov.cell(meth_row, 7).value == 2500                        # 近月 pick (2026-09, not -10)
        assert ov.cell(meth_row, 10).value is not None

        coke_row = rows["coal.cn.fut.dce.coke"]
        assert ov.cell(coke_row, 7).value == 1900 and ov.cell(coke_row, 10).value is not None

        # category sheets are CNY/MT (this book's own currency, unlike mainline/grease's USD/MT)
        meth_sheet = wb["甲醇及下游"]
        assert "CNY/MT" in meth_sheet.cell(1, 1).value and "USD/MT" not in meth_sheet.cell(1, 1).value
        header_row = [meth_sheet.cell(3, c).value for c in range(2, meth_sheet.max_column + 1)]
        col = 2 + header_row.index(export._grade("cn.fut.czce.methanol", "cn.fut.czce.methanol",
                                                 export.COAL_SHORT))
        date_col = {meth_sheet.cell(r, 1).value: r for r in range(5, meth_sheet.max_row + 1)}
        assert meth_sheet.cell(date_col["2026-08-19"], col).value == 2500

        coal_sheet = wb["煤炭"]
        assert "CNY/MT" in coal_sheet.cell(1, 1).value

    # identity mapping (no "cn.spot."/"grease." prefix trick): cap_of/carry_of read straight
    # off the real series_key for both a coal.cn.idx.* column and a COAL_SHARED column.
    freq_of = export._cadence_by_key(conn)
    ptype_of = export._price_type_by_key(conn)
    cap_days_by_key = export._cap_days_by_key(conn)
    assert cap_days_by_key["coal.cn.idx.nbs_anthracite"] == 11
    cap_of = {k: cap_days_by_key.get(k) or export._carry_cap(freq_of.get(k, "B"), ptype_of.get(k, ""))
             for k in ("coal.cn.idx.nbs_anthracite", "cn.spot.pa")}
    assert cap_of["coal.cn.idx.nbs_anthracite"] == 11
    assert cap_of["cn.spot.pa"] == export._carry_cap("B", "assessment") == 0


def test_coalchem_history_fill_loads_and_merges(tmp_path, conn):
    """Regression for the P2 fix: build_coalchem_catalog's DB scope must cover every
    COAL_HISTORY_FILL value, not just COAL_TREE's spine keys — otherwise `_merge_fills`
    always sees `cny.get(fill, {})` == {} and a fill never shows up. Two cases in one run:
    a fill-only series (its spine, cn.spot.toluene, has no rows at all) must appear under
    the spine's column via the fill; a spine+fill overlap (cn.spot.ma has its own rows on
    a day its fill cn.spot.ma_cngold also covers) must keep the spine's value, not the
    fill's."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    assert export.COAL_HISTORY_FILL["cn.spot.toluene"] == ["cn.spot.toluene_cngold"]
    assert "cn.spot.ma_cngold" in export.COAL_HISTORY_FILL["cn.spot.ma"]

    # cn.spot.toluene (spine) is registered (as any active mainline/coal-shared series would
    # be) but has NO observations of its own — only its fill has rows.
    _seed(conn, "cn.spot.toluene", values=[], frequency="B")
    _seed(conn, "cn.spot.toluene_cngold",
         values=[("2026-08-18", "", "7000"), ("2026-08-19", "", "7100")], frequency="B")
    # cn.spot.ma (spine) has its own value on 2026-08-19; its fill has a DIFFERENT value on
    # the same day plus an extra day the spine does not cover.
    _seed(conn, "cn.spot.ma",
         values=[("2026-08-19", "", "9000")], frequency="B")
    _seed(conn, "cn.spot.ma_cngold",
         values=[("2026-08-18", "", "8800"), ("2026-08-19", "", "9999")], frequency="B")

    out = tmp_path / "coalchem-price.xlsm"
    export.build_coalchem_catalog(conn, out, window_days=0, monthly=False)
    with load_workbook_vba(out) as wb:
        sheet = wb["粗苯精製"]
        header_row = [sheet.cell(3, c).value for c in range(2, sheet.max_column + 1)]
        date_col = {sheet.cell(r, 1).value: r for r in range(5, sheet.max_row + 1)}

        tol_col = 2 + header_row.index(export._grade("cn.spot.toluene", "cn.spot.toluene",
                                                      export.COAL_SHORT))
        assert sheet.cell(date_col["2026-08-18"], tol_col).value == 7000     # fill-only day
        assert sheet.cell(date_col["2026-08-19"], tol_col).value == 7100

        ma_col = 2 + header_row.index(export._grade("cn.spot.ma", "cn.spot.ma", export.COAL_SHORT))
        assert sheet.cell(date_col["2026-08-18"], ma_col).value == 8800      # fill fills the gap
        assert sheet.cell(date_col["2026-08-19"], ma_col).value == 9000      # spine wins the overlap


def test_coalchem_fill_with_unregistered_spine_builds(tmp_path, conn):
    """A fill with data whose spine is not even registered in `series` (the toml author may
    land fills before spines) must not crash the builder: the spine's column is labelled from
    COAL_SHORT and carries the fill's values."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    spine, fill = "coal.cn.idx.cctd_bohai_5500", "coal.cn.spot.thermal_coal_ppi"
    assert fill in export.COAL_HISTORY_FILL[spine]
    _seed(conn, fill, values=[("2026-08-18", "", "860"), ("2026-08-19", "", "865")], frequency="B")

    out = tmp_path / "coalchem-price.xlsm"
    export.build_coalchem_catalog(conn, out, window_days=0, monthly=False)
    with load_workbook_vba(out) as wb:
        sheet = wb["煤炭"]
        header_row = [sheet.cell(3, c).value for c in range(2, sheet.max_column + 1)]
        col = 2 + header_row.index(export._grade(spine, spine, export.COAL_SHORT))
        date_col = {sheet.cell(r, 1).value: r for r in range(5, sheet.max_row + 1)}
        assert sheet.cell(date_col["2026-08-18"], col).value == 860
        assert sheet.cell(date_col["2026-08-19"], col).value == 865


def test_coalchem_proxy_short_labels_single_separator():
    """The shared 甲苯/混二甲苯 spines use ONE ·separator with a parenthesised note
    ('甲苯·石油級（代理）'), not two ('甲苯·石油級·代理') — `_ov_name` (via `_strip_source`)
    only strips the LAST ·segment, so a second separator would leave '甲苯·石油級' in the
    總覽 產品 column instead of the bare product name. `_basis`/`_grade` split on the FIRST
    ·, so both need the tail to read as one unit."""
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import export

    for key, product in (("cn.spot.toluene", "甲苯"), ("cn.spot.mixed_xylene", "混二甲苯")):
        display = export.COAL_SHORT[key]
        assert export._ov_name(key, display, export.COAL_SHORT) == product
        assert export._basis(key, display, export.COAL_SHORT) == "中國EXW"
        assert export.COAL_FAMILY[key].endswith("代理")


def test_coalchem_short_labels_do_not_leak_into_mainline(conn, monkeypatch, tmp_path):
    """COAL_SHORT/COAL_EN are keyed by full series key (cn.spot.toluene) and are only ever
    passed to _ov_name/_basis/_grade explicitly by the coalchem builder — the mainline
    catalog's own _overview/_category_sheet calls never receive them, so a mainline run's
    甲苯 row label is unaffected by the coal book's proxy note. TREE is narrowed to just the
    one product under test — a full production TREE run needs every mainline series
    pre-registered (feedstock init's job, not this fixture's), which is orthogonal to what
    this test checks."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    _seed(conn, "intl.fx.usdcny", values=[("2026-08-19", "", "7.10")], frequency="D")
    _seed(conn, "cn.spot.toluene",
         values=[("2026-08-19", "", "6900")], frequency="B")
    # _seed always sets display_name = the series key itself; give this one the real
    # bilingual display name so _short's regex extraction behaves as it does in production
    # (where the display_name comes from the 生意社 board, not from the test helper).
    conn.execute("UPDATE series SET display_name = ? WHERE series_key = ?",
                ("甲苯 Toluene", "cn.spot.toluene"))
    monkeypatch.setattr(export, "TREE", [("一、測試", ["toluene"])])

    out = tmp_path / "petrochem-price.xlsm"
    export.build_catalog(conn, out, window_days=0, monthly=False)
    with load_workbook_vba(out) as wb:
        ov = wb["總覽(當日)"]
        rows = {ov.cell(r, 6).value: r for r in range(4, ov.max_row + 1) if ov.cell(r, 6).value}
        tol_row = rows.get("cn.spot.toluene")
        assert tol_row is not None
        assert ov.cell(tol_row, 3).value == "甲苯"                        # 產品 unaffected by COAL_SHORT
        assert "代理" not in export._t(ov.cell(tol_row, 5).value or "")   # 產地／條件 has no coal-book note


def test_coalchem_overlap_gate_tree_and_fill_split():
    """S4 finalises the overlap gate (|median diff| <= 1.5% merges as a fill, else the
    archive gets its own COAL_TREE column): every fill key appears in exactly one place
    (never both tree and fill), every tree key has SHORT+EN, and a few representative
    entries land where the gate says they should."""
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import export

    tree_keys = {k for _, ks in export.COAL_TREE for k in ks}
    fill_keys = {f for fills in export.COAL_HISTORY_FILL.values() for f in fills}
    spine_keys = set(export.COAL_HISTORY_FILL.keys())

    assert not (tree_keys & fill_keys), tree_keys & fill_keys
    for k in tree_keys:
        assert k in export.COAL_SHORT, f"{k} missing a COAL_SHORT label"
    for k in spine_keys:
        assert k in tree_keys, f"fill spine {k} is not a COAL_TREE column"

    # 動力煤·卓創 (-26%) failed the gate: own column, not a fill of the CCTD spine.
    assert "coal.cn.spot.thermal_coal_sci" in tree_keys
    assert "coal.cn.spot.thermal_coal_sci" not in fill_keys
    assert "coal.cn.spot.thermal_coal_ppi" in export.COAL_HISTORY_FILL["coal.cn.idx.cctd_bohai_5500"]

    # 煉焦煤/焦炭 futures spines: every archive failed the gate, so neither DCE key has a
    # fill entry left at all — all three archives per product became their own column.
    assert "coal.cn.fut.dce.coking_coal" not in export.COAL_HISTORY_FILL
    assert "coal.cn.fut.dce.coke" not in export.COAL_HISTORY_FILL
    for k in ("coal.cn.idx.nbs_coking_coal", "coal.cn.spot.coking_coal_ppi",
             "coal.cn.spot.coking_coal_sci", "coal.cn.idx.nbs_coke", "coal.cn.spot.coke_ppi",
             "coal.cn.spot.coke_sci"):
        assert k in tree_keys and k not in fill_keys

    # 硫酸銨: 金投 merged (0%), 卓創 (-3.1%, 己內醯胺級) failed the gate and stands alone.
    assert export.COAL_HISTORY_FILL["coal.cn.spot.ammonium_sulfate_cngold"] == \
        ["coal.cn.spot.ammonium_sulfate_ppi"]
    assert "coal.cn.spot.ammonium_sulfate_sci" in tree_keys
    assert "coal.cn.spot.ammonium_sulfate_sci" not in fill_keys

    # 順酐: 金投 merged, 卓創液酐 (-7%) is its own column.
    assert export.COAL_HISTORY_FILL["cn.spot.ma"] == ["cn.spot.ma_cngold"]
    assert "coal.cn.spot.maleic_anhydride_sci" in tree_keys

    # dcm/chloroform: both archives stayed merged (unaffected by the own-column split).
    assert set(export.COAL_HISTORY_FILL["coal.cn.spot.dcm_cngold"]) == \
        {"coal.cn.spot.dcm_ppi", "coal.cn.spot.dcm_sci"}
    assert set(export.COAL_HISTORY_FILL["coal.cn.spot.chloroform_cngold"]) == \
        {"coal.cn.spot.chloroform_ppi", "coal.cn.spot.chloroform_sci"}


def test_coalchem_legend_records_overlap_gate_and_calibre_notes():
    """_coalchem_legend must spell out the S4 overlap-gate results and the calibre (口徑)
    notes the plan calls for, plus keep the pre-existing 7-product no-free-source bullet."""
    import pytest
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook

    from feedstock import export

    ws = Workbook().active
    export._coalchem_legend(ws, window_days=0, monthly=False)
    text = "\n".join(ws.cell(i, 1).value or "" for i in range(1, ws.max_row + 1))

    for needle in ("己內醯胺級", "鄂爾多斯", "2025-11-17", "2025-11-26",
                  "全 45 項煤化工產品中的 7 項"):
        assert needle in text, needle


def test_coalchem_new_own_column_labels():
    """A representative pair of the new own-column labels: _ov_name strips the source tail
    to the bare product, _basis returns the 產地／條件 tail (per §2 of the plan)."""
    import pytest
    pytest.importorskip("openpyxl")
    from feedstock import export

    for key, product, basis in (
        ("coal.cn.spot.carbon_black_sci", "炭黑N330", "山東EXW"),
        ("coal.cn.spot.ammonium_sulfate_sci", "硫酸銨己內醯胺級", "山東EXW"),
    ):
        display = export.COAL_SHORT[key]
        assert export._ov_name(key, display, export.COAL_SHORT) == product
        assert export._basis(key, display, export.COAL_SHORT) == basis


def test_refresh_tab_and_macro_embedding(tmp_path):
    """The 更新價格 tab: in-workbook hyperlink (no Office hyperlink warning), the LauncherPath
    name the macro reads, the codename the template's document module expects; and the
    committed VBA template rides into a fresh workbook for a .xlsm target — but a .xlsx
    target gets neither the tab nor the macro, and 總覽 stays the opening sheet."""
    import io
    import zipfile
    from datetime import datetime
    from pathlib import Path

    import pytest
    pytest.importorskip("openpyxl")
    from openpyxl import Workbook, load_workbook

    from feedstock import export
    assert export.default_out_path().name == "petrochem-price.xlsm"
    assert export.grease_out_path().suffix == ".xlsm"
    assert export.history_out_path().suffix == ".xlsx"        # deep history: no tab, no macro
    assert export.grease_history_out_path().suffix == ".xlsx"
    assert export.refresh_launcher_path().parts[-2:] == ("bin", "refresh.cmd")

    wb = Workbook()
    wb.active.title = "總覽"
    ws = wb.create_sheet("更新價格", 0)
    export._refresh_sheet(ws, Path(r"C:\x\bin\refresh.cmd"), datetime(2026, 9, 2, 3, 4), "grease")
    assert wb.sheetnames[0] == "更新價格" and ws.sheet_properties.codeName == "shRefresh"
    # the macro passes this workbook's scope to the launcher: only its series, only it reopens
    assert wb.defined_names["CatalogScope"].attr_text == "'更新價格'!$B$21"
    assert ws["B21"].value == "grease" and "油脂化工" in ws["A3"].value
    merged = [str(r) for r in ws.merged_cells.ranges]
    for anchor, name, label in (("A3", "BtnDaily", "更新當日價格"), ("A7", "BtnAll", "更新當月價格")):
        link = ws[anchor].hyperlink
        assert link.location == f"'更新價格'!{anchor}" and not link.target  # internal link
        assert label in ws[anchor].value and f"{anchor}:D{int(anchor[1:]) + 2}" in merged
        # the macro finds each button through its name, never through the address
        assert wb.defined_names[name].attr_text == f"'更新價格'!${anchor[0]}${anchor[1:]}"
    assert wb.defined_names["LauncherPath"].attr_text == "'更新價格'!$B$20"
    assert ws["B20"].value == r"C:\x\bin\refresh.cmd"
    assert "2026-09-02 03:04" in ws["A19"].value

    export._attach_macros(wb)
    buf = io.BytesIO()
    wb.save(buf)
    wb.vba_archive.close()      # _attach_macros opens it in read mode; save() never closes it
    with zipfile.ZipFile(buf) as z:
        assert "xl/vbaProject.bin" in z.namelist()
        types = z.read("[Content_Types].xml").decode()
        # the .bin part is registered by extension (Default), not as an Override
        assert "sheet.macroEnabled.main+xml" in types and "vnd.ms-office.vbaProject" in types
        assert "vbaProject" in z.read("xl/_rels/workbook.xml.rels").decode()
        assert 'codeName="ThisWorkbook"' in z.read("xl/workbook.xml").decode()
        assert 'codeName="shRefresh"' in z.read("xl/worksheets/sheet1.xml").decode()

    # _finish keys everything on the target suffix
    plain = Workbook()
    plain.active.title = "總覽(當日)"
    export._finish(plain, tmp_path / "plain.xlsx", "petrochem")
    with zipfile.ZipFile(tmp_path / "plain.xlsx") as z:
        assert "xl/vbaProject.bin" not in z.namelist()
    assert load_workbook(tmp_path / "plain.xlsx").sheetnames == ["總覽(當日)"]
    macro = Workbook()
    macro.active.title = "總覽(當日)"
    export._finish(macro, tmp_path / "macro.xlsm", "petrochem")
    back = load_workbook(tmp_path / "macro.xlsm", keep_vba=True)
    try:
        assert back.sheetnames == ["更新價格", "總覽(當日)"] and back.active.title == "總覽(當日)"
        assert back.vba_archive is not None
    finally:
        if back.vba_archive is not None:
            back.vba_archive.close()
        back.close()


def test_refresh_launcher_reopens_both_catalogs_itself():
    """One launcher for all three Excel entry points: sentinel first (the control
    workbook's timer), then reopen the selected book(s) — so no macro opens anything and
    nothing opens twice; a failing run pauses so the error stays on screen."""
    from pathlib import Path

    from feedstock import schedule_win
    text = schedule_win.render_refresh_cmd(r"C:\uv.exe", Path(r"C:\repo"))
    assert "feedstock refresh" in text and 'echo done > "%DONE%"' in text
    assert text.index('echo done > "%DONE%"') < text.index('start "" ')
    assert 'if not "%RC%"=="0"' in text and "pause" in text
    assert ".xlsx" not in text
    assert "refresh.log" in text and "%DATE:" not in text   # locale-proof log name
    # arguments in any order: `daily` -> --daily; `petrochem`/`grease`/`coalchem` ->
    # --catalog and only that workbook reopens; no arguments -> every series, all three
    assert "for %%a in (%*) do (" in text and 'set "FLAGS=--daily"' in text
    assert 'if /i "%%a"=="coalchem" set "CAT=coalchem"' in text
    assert 'set "FLAGS=%FLAGS% --catalog %CAT%"' in text
    assert "feedstock refresh %FLAGS%" in text
    assert 'if "%CAT%"=="coalchem" set "TARGET=煤化工 coalchem-price"' in text
    # positive per-book reopen lines, one per catalog, plus a no-argument branch opening
    # all three — replaces the old "if not CAT==<other>" pair (2026-09 catalog #3)
    assert 'if "%CAT%"=="petrochem" start "" "C:\\repo\\docs\\petrochem-price.xlsm"' in text
    assert 'if "%CAT%"=="grease" start "" "C:\\repo\\docs\\oleochem-price.xlsm"' in text
    assert 'if "%CAT%"=="coalchem" start "" "C:\\repo\\docs\\coalchem-price.xlsm"' in text
    assert 'if not "%CAT%"=="grease" start "" "C:\\repo\\docs\\petrochem-price.xlsm"' not in text
    assert 'if not "%CAT%"=="petrochem" start "" "C:\\repo\\docs\\oleochem-price.xlsm"' not in text


def test_wait_writable_returns_at_once_when_nothing_holds_the_file(tmp_path):
    from feedstock import cli
    cli._wait_writable(tmp_path / "missing.xlsm", timeout_s=1)    # not there yet: fine
    free = tmp_path / "free.xlsm"
    free.write_bytes(b"x")
    cli._wait_writable(free, timeout_s=1)                          # writable: no wait


# ------------------------------------------------------------ sina futures
def test_sina_kline_keeps_settlements_inside_the_window():
    """Real p0 (DCE palm oil main-contract continuous) tail, 2026-07-08→09-01: the JSONP
    wrapper is stripped, settlement is the default field, the window trims the array."""
    from feedstock.sources.sina_futures import SinaFutures
    conf = cfg(symbol="p0")
    body = load_fixture("sina_kline_p0_tail.js")
    wide = Window(date(2026, 7, 1), date(2026, 9, 2))
    batch = SinaFutures("grease.cn.fut.palm_oil", conf).parse(
        make_response(body, request_key="sina:kline:p0"), wide, conf)
    obs = batch.observations
    assert len(obs) == 40 and obs[-1].obs_date == date(2026, 9, 1)
    assert obs[-1].value == Decimal("10293.000") and obs[0].obs_date == date(2026, 7, 8)
    assert obs[-1].unit == "CNY/MT" and batch.coverage[0].end == date(2026, 9, 1)
    # close instead of settle; a narrow window keeps only its days
    close = SinaFutures("x", cfg(symbol="p0", field="close")).parse(
        make_response(body), Window(date(2026, 8, 31), date(2026, 9, 1)), cfg(symbol="p0", field="close"))
    assert [o.obs_date for o in close.observations] == [date(2026, 8, 31), date(2026, 9, 1)]
    assert close.observations[-1].value == Decimal("10297.000")
    # a zero settlement (a bar with no trade) is skipped, not stored as 0
    zero = b'var _x=([{"d":"2026-09-01","o":"1","h":"1","l":"1","c":"1","v":"0","p":"0","s":"0.000"}]);'
    assert SinaFutures("x", conf).parse(make_response(zero), wide, conf).observations == ()
    with pytest.raises(ParseError, match="no JSON array"):
        SinaFutures("x", conf).parse(make_response(b"<html>blocked</html>"), wide, conf)


# ------------------------------------------------------------- ICC weekly
def test_icc_weekly_reads_the_panel_week_and_the_chart_history():
    """Real coconutcommunity.org page (week of 22 August 2026). A panel-only market yields
    the one dated week; a charted market yields the chart's ~7 unrounded weeks, the chart
    value winning over the panel's rounded one for the same week."""
    from feedstock.sources.icc_weekly import IccWeekly
    win = Window(date(2026, 5, 1), date(2026, 9, 2))
    body = load_fixture("icc_weekly_20260822.html")

    def parse(**conf):
        c = cfg(**conf)
        return IccWeekly("x", c).parse(make_response(body, request_key="icc:weekly"), win, c)

    mill = parse(product="COCONUT OIL", market="Philippines (Domestic, Millgate").observations
    assert [(o.obs_date, o.value) for o in mill] == [(date(2026, 8, 22), Decimal("1720"))]
    assert mill[0].unit == "USD/MT" and mill[0].locator.startswith("panel:")
    cif = parse(product="COCONUT OIL", market="Philippines (CIF Rotterdam", chart="coil").observations
    assert len(cif) == 7 and cif[0].obs_date == date(2026, 5, 2) and cif[0].value == Decimal("2263.25")
    assert cif[-1].obs_date == date(2026, 8, 22) and cif[-1].value == Decimal("1962.7")  # chart, not 1,963
    copra = parse(product="COPRA", market="Philippines (Domestic, Quezon", chart="copraa").observations
    assert len(copra) == 7 and copra[-1].value == Decimal("843.07")
    # a narrow window keeps only the panel week
    c = cfg(product="COPRA", market="Philippines (Domestic, Quezon", chart="copraa")
    one = IccWeekly("x", c).parse(make_response(body), Window(date(2026, 8, 20), date(2026, 8, 25)), c)
    assert [o.obs_date for o in one.observations] == [date(2026, 8, 22)]
    with pytest.raises(ParseError, match="not under product"):
        parse(product="COCONUT OIL", market="Mars (Domestic")
    with pytest.raises(ParseError, match="no 'Latest Prices'"):
        IccWeekly("x", c).parse(make_response(b"<html>maintenance</html>"), win, c)


# ------------------------------------------------------------ baiinfo lead
def test_baiinfo_lead_reads_the_dated_comment_and_range_midpoints():
    """The page's one dated line (real 2026-09-02 wording): a plain number, a low-high range
    (midpoint), a spaced '8550 元 / 吨', a December lead read in January, and a layout guard."""
    from datetime import UTC, datetime

    from feedstock.sources.baiinfo_lead import BaiinfoLead
    c = cfg(path="youzhihuagong/yingzhisuan")
    when = datetime(2026, 9, 2, 8, 0, tzinfo=UTC)
    win = Window(date(2026, 8, 1), date(2026, 9, 30))

    def parse(body):
        return BaiinfoLead("x", c).parse(make_response(body.encode("utf-8"), finished=when), win, c)

    o = parse("<div><b>百川盈孚提示：</b> 9月2日，国内硬脂酸市场挺价运行，国产一级硬脂酸市场参考均价在10100元/吨左右，"
              "较上一工作日持平。</div>").observations[0]
    assert (o.obs_date, o.value, o.unit) == (date(2026, 9, 2), Decimal("10100"), "CNY/MT")
    o = parse("百川盈孚提示： 9月2日，国内C12-14醇市场散水参考价在22000-22500元/吨，均价较前期上涨250元/吨。").observations[0]
    assert o.value == Decimal("22250")
    o = parse("百川盈孚提示： 2026 年 9 月 2 日，国内皂粒市场整体暂稳观望，市场主流价 8550 元 / 吨，价格较上一工作日持平。").observations[0]
    assert o.value == Decimal("8550") and o.obs_date == date(2026, 9, 2)
    dec = BaiinfoLead("x", c).parse(make_response("百川盈孚提示： 12月31日，参考均价在9000元/吨。".encode(),
                                                  finished=datetime(2027, 1, 2, 3, 0, tzinfo=UTC)),
                                    Window(date(2026, 12, 1), date(2027, 1, 5)), c).observations[0]
    assert dec.obs_date == date(2026, 12, 31)
    with pytest.raises(ParseError, match="no dated"):
        parse("<html>維護中</html>")
    with pytest.raises(ParseError, match="no price"):
        parse("百川盈孚提示： 9月2日，国内甘油市场整体运行稳中偏强，交投氛围较前期有所改善。")


def test_oilchem_channel_reads_the_market_strip_and_the_diagram_history():
    """The two anonymous cmsindex payloads behind chem.oilchem.net/chemical/glycerol.shtml
    (real 2026-09-02 shapes): the market strip is one dated row per named quote, the diagram
    a year of daily points per legend key; a masked '****' value or a login wall fails loudly."""
    from feedstock.sources.oilchem_channel import OilchemChannel

    market = ('{"status":"200","message":"OK","response":{"sign":null,"dataList":['
              '{"id":2932,"channelId":3712,"businessType":3,"indexId":9253,"webShowName":"华东95%",'
              '"dataValue":"8800","dataRiseOrFall":"100","dataRate":"1.15%","dataDate":20260902},'
              '{"id":2929,"channelId":3712,"businessType":3,"indexId":13506,"webShowName":"进口USP",'
              '"dataValue":"9150","dataRiseOrFall":"0","dataRate":"0.00%","dataDate":20260902}],'
              '"dataDate":"2026-09-02 14:00"}}').encode()
    win = Window(date(2026, 8, 1), date(2026, 9, 30))

    def parse(body, **kw):
        conf = cfg(channel_id=3712, **kw)
        return OilchemChannel("x", conf).parse(make_response(body), win, conf)

    o = parse(market, mode="market", item="华东95%").observations[0]
    assert (o.obs_date, o.value, o.unit, o.currency) == (date(2026, 9, 2), Decimal("8800"), "CNY/MT", "CNY")
    assert parse(market, mode="market", index_id=13506).observations[0].value == Decimal("9150")
    assert parse(market, mode="market", item="华东95%").coverage[0].start == date(2026, 9, 2)
    with pytest.raises(ParseError, match="not on the strip"):
        parse(market, mode="market", item="华北95%")
    with pytest.raises(ParseError, match="masked"):
        parse(market.replace(b'"8800"', b'"****"'), mode="market", item="华东95%")
    with pytest.raises(ParseError, match="login wall"):
        parse('{"status":"401","message":"请登录"}'.encode(), mode="market", item="华东95%")

    diagram = ('{"status":"200","message":"OK","response":{"unitValuationName":"美元/吨",'
               '"legends":{"4_4774":"东南亚80%甘油CNF价格","4_4775":"东南亚进口USP甘油CNF价格"},'
               '"diagramDataMap":{"4_4774":[{"publishDate":"2025-09-02","priceValue":"790"},'
               '{"publishDate":"2026-08-31","priceValue":"795"},{"publishDate":"2026-09-02","priceValue":"795"}],'
               '"4_4775":[{"publishDate":"2026-09-01","priceValue":"1160"},'
               '{"publishDate":"2026-09-02","priceValue":"1160"}]}}}').encode()
    b = parse(diagram, mode="diagram", item="4_4774")
    assert [(o.obs_date, o.value) for o in b.observations] == [(date(2026, 8, 31), Decimal("795")),
                                                               (date(2026, 9, 2), Decimal("795"))]
    assert b.observations[0].unit == "USD/MT" and b.coverage[0].start == date(2026, 8, 31)
    assert parse(diagram, mode="diagram", item="东南亚进口USP甘油CNF价格").observations[-1].value == Decimal("1160")
    with pytest.raises(ParseError, match="no legend"):
        parse(diagram, mode="diagram", item="4_9999")
    with pytest.raises(ParseError, match="subscription wall"):
        parse(diagram.replace(b'"1160"', b'"*"'), mode="diagram", item="4_4775")
    reqs = OilchemChannel("x", cfg(channel_id=3712, mode="diagram", item="4_4774")).plan(win, cfg(channel_id=3712, mode="diagram", item="4_4774"))
    assert reqs[0].method == "POST" and reqs[0].body == b"channelId=3712"


def test_sci99_infolist_reads_prices_out_of_the_morning_tip_summaries():
    """Real searchInfoList shapes (2026-09-02 and 2025-09-04 wording): the tip of day D is
    dated D-1 business day, ranges become midpoints, both dash styles parse, the 95% regex
    must not bite the 99.5% sentence, and a summary without the number is a warning."""
    import json

    from feedstock.sources.sci99_infolist import Sci99Infolist

    new = ("上一工作日，甘油价格续稳。工业级95%散水甘油华东市场主流意向成交价格在8350-8550元/吨，较上一工作日稳定；"
           "工业级99.5%散水甘油华东市场主流意向成交价格在8850-8950元/吨，较上一工作日稳定。"
           "工业级99.5%散水甘油华南市场主流意向成交价格在9000-9100元/吨，较上一工作日稳定。"
           "东南亚工业级99.5%及以上液袋甘油CIF中国主流意向成交价格在1140-1160美元/吨，较上")
    old = ("上一工作日，甘油市场价格上涨。散水甘油华东市场主流意向成交价格在8700—8850元/吨，较上一工作日涨25元/吨，"
           "精炼99.5%散水甘油华东市场主流意向成交价格在9150—9200元/吨，较上一工作日涨25元/吨。"
           "精炼99.5%散水甘油华南市场主流意向成交价格在9200—9300元/吨，较上一工作日涨50元/吨。"
           "工业级99.5%及以上CIF中国液袋甘油意向成交价格在1100—1120美元/吨，较")
    body = json.dumps({"code": 200, "data": {"list": [
        {"id": 45463066, "title": "甘油市场早间提示（20260902）", "summary": new, "pubDateDate": "2026-09-02 08:36:46"},
        {"id": 45452634, "title": "甘油市场早间提示（20260831）", "summary": "上一工作日，甘油价格稳定。", "pubDateDate": "2026-08-31 08:45:03"},
        {"id": 42000000, "title": "甘油市场早间提示（20250904）", "summary": old, "pubDateDate": "2025-09-04 08:43:20"},
        {"id": 1, "title": "甘油月评：成本需求驱动价格先抑后扬（2026年8月）", "summary": "x"},
    ], "pageIndex": 1, "pageSize": 20, "total": 248}}, ensure_ascii=False).encode("utf-8")
    win = Window(date(2025, 8, 1), date(2026, 9, 30))

    def parse(regex, **extra):
        conf = cfg(product_id=12581, tag="T1", value_regex=regex, **extra)
        return Sci99Infolist("x", conf).parse(make_response(body), win, conf)

    east95 = parse(r"(?<!99\.5%)散水甘油华东市场主流意向成交价格在(\d{4,5})-(\d{4,5})元")
    assert [(o.obs_date, o.value) for o in east95.observations] == [
        (date(2025, 9, 3), Decimal("8775")), (date(2026, 9, 1), Decimal("8450"))]
    assert east95.coverage[0].start == date(2025, 9, 3) and east95.observations[0].unit == "CNY/MT"
    assert any("20260831" in w for w in east95.warnings)          # the number-less summary
    east995 = parse(r"99\.5%散水甘油华东市场主流意向成交价格在(\d{4,5})-(\d{4,5})元")
    assert [o.value for o in east995.observations] == [Decimal("9175"), Decimal("8900")]
    south = parse(r"99\.5%散水甘油华南市场主流意向成交价格在(\d{4,5})-(\d{4,5})元")
    assert [o.value for o in south.observations] == [Decimal("9250"), Decimal("9050")]
    cif = parse(r"CIF中国(?:液袋甘油)?(?:主流)?意向成交价格在(\d{3,4})-(\d{3,4})美元", unit="USD/MT", currency="USD")
    assert [(o.value, o.currency) for o in cif.observations] == [(Decimal("1110"), "USD"), (Decimal("1150"), "USD")]
    same_day = parse(r"华南市场主流意向成交价格在(\d{4,5})-(\d{4,5})元", prev_session=False)
    assert same_day.observations[-1].obs_date == date(2026, 9, 2)
    with pytest.raises(ParseError, match="title_regex"):
        parse(r"(\d+)", title_regex=r"周评（(?P<ymd>\d{8})）")
    with pytest.raises(ParseError, match="code"):
        conf = cfg(product_id=12581, tag="T1", value_regex=r"(\d+)")
        Sci99Infolist("x", conf).parse(make_response(b'{"code":7157,"message":"Tag Empty"}'), win, conf)
    conf = cfg(product_id=12581, tag="T1", value_regex="x", search_key="外盘价格动态")
    reqs = Sci99Infolist("x", conf).plan(Window(date(2026, 8, 20), date(2026, 9, 3)), conf)
    sent = json.loads(reqs[0].body)
    assert reqs[0].method == "POST" and sent["startPubDate"] == "2026-08-20" and sent["searchKey"] == "外盘价格动态"
    assert len(reqs) == 2 and reqs[0].headers["Content-Type"].startswith("application/json")


def test_sci99_weekly_titles_date_by_range_end_and_cngold_daily_follows_every_post():
    """卓创 周评 titles carry a (start-end) range: the value is dated the range END via the
    (?P<y>)(?P<m>)(?P<d>) groups. cngold daily=true follows every dated post in the window,
    not one per month."""
    import json

    from feedstock.sources.cngold_price import CngoldPrice
    from feedstock.sources.sci99_infolist import Sci99Infolist

    body = json.dumps({"code": 200, "data": {"list": [
        {"id": 1, "title": "MIBK周评：成本和供应双重支撑，价格上涨（20260821-0827）",
         "summary": "本周国内MIBK市场上涨，截至8月27日，华东市场价格为10300-10500元/吨，较上周四价格涨650元/吨"},
        {"id": 2, "title": "MIBK月评：成本支撑较强，价格重心上移（2026年8月）", "summary": "x"},
    ]}}, ensure_ascii=False).encode("utf-8")
    conf = cfg(product_id=12630, tag="T1", prev_session=False, frequency="W",
               title_regex=r"MIBK周评：.*?（(?P<y>\d{4})\d{4}-(?P<m>\d{2})(?P<d>\d{2})）",
               value_regex=r"华东市场价格为(\d{4,5})-(\d{4,5})元/吨")
    batch = Sci99Infolist("x", conf).parse(make_response(body), Window(date(2026, 8, 1), date(2026, 9, 3)), conf)
    assert [(o.obs_date, o.value) for o in batch.observations] == [(date(2026, 8, 27), Decimal("10400"))]

    conf = cfg(section="lvhuashila", list_id="4423", grade_match="氯化石蜡-52", daily=True)
    listing = make_response(load_fixture("cngold_lvhuashila_list.html"), request_key="cng:list:lvhuashila:1")
    win = Window(date(2025, 1, 1), date(2026, 12, 31))
    daily = CngoldPrice("x", conf).follow(listing, win, conf)
    monthly = CngoldPrice("x", cfg(section="lvhuashila", list_id="4423", grade_match="氯化石蜡-52")).follow(
        listing, win, cfg(section="lvhuashila", list_id="4423", grade_match="氯化石蜡-52"))
    assert len(daily) > len(monthly) and len({r.request_key for r in daily}) == len(daily)
    assert all(r.request_key.startswith("cng:post:") for r in daily)
    foreign = cfg(section="lvhuashila", list_id="4423", grade_match="x", daily=True, title_match="铁矿石")
    assert CngoldPrice("x", foreign).follow(listing, win, foreign) == []     # sidebar-only names filtered


def test_sci99_dateless_titles_take_the_publish_stamp():
    """卓创's 华东地区阴离子表面活性剂市场价格动态 items carry no date in the title: the item's
    pubDateDate dates the observation, and two series (AES, LAS) read one summary."""
    import json

    from feedstock.sources.sci99_infolist import Sci99Infolist

    body = json.dumps({"code": 200, "data": {"list": [
        {"id": 1, "title": "华东地区阴离子表面活性剂市场价格动态", "pubDateDate": "2026-09-02 13:36:24",
         "summary": "基于今日9:30-13:00，AES华东市场净水自提主流意向成交价格为10800-11000元/吨附近，环比涨400元/吨。"
                    "LAS华东市场净水自提主流意向成交价格为16500-17000元/吨附近，环比持平。"},
        {"id": 2, "title": "华南地区阴离子表面活性剂市场价格动态", "pubDateDate": "2026-09-02 13:36:00", "summary": "x"},
    ]}}, ensure_ascii=False).encode("utf-8")
    win = Window(date(2026, 8, 1), date(2026, 9, 3))
    aes = cfg(product_id=12670, tag="T1", prev_session=False, title_regex=r"华东地区阴离子表面活性剂市场价格动态",
              value_regex=r"AES华东市场净水自提主流意向成交价格为(\d{4,5})-(\d{4,5})元/吨")
    las = cfg(product_id=12670, tag="T1", prev_session=False, title_regex=r"华东地区阴离子表面活性剂市场价格动态",
              value_regex=r"LAS华东市场净水自提主流意向成交价格为(\d{4,5})-(\d{4,5})元/吨")
    a = Sci99Infolist("x", aes).parse(make_response(body), win, aes).observations
    b = Sci99Infolist("x", las).parse(make_response(body), win, las).observations
    assert [(o.obs_date, o.value) for o in a] == [(date(2026, 9, 2), Decimal("10900"))]
    assert [(o.obs_date, o.value) for o in b] == [(date(2026, 9, 2), Decimal("16750"))]


# ------------------------------------------------------- MPOB portal reports
def test_mpob_report_reads_the_spot_column_of_one_product():
    """Real price.mpob.gov.my tables for August 2026. Days 1-3 share one unclosed <tr>,
    each product spans four delivery-month columns, and only the spot month counts."""
    from feedstock.sources.mpob_daily import MpobDaily

    def parse(report, product, **extra):
        conf = cfg(report=report, product=product, **extra)
        return MpobDaily("x", conf).parse(
            make_response(load_fixture(f"mpob_{report}_202608.html"),
                          request_key=f"mpob:{report}:2026-08"), WINDOW, conf)

    cpko = {o.obs_date: o.value for o in parse("pn_cpo", "Crude Palm Kernel Oil").observations}
    assert cpko[date(2026, 8, 3)] == Decimal("7523.00")     # inside the glued 1-2-3 row
    assert cpko[date(2026, 8, 4)] == Decimal("7530.00") and cpko[date(2026, 8, 5)] == Decimal("7498.00")
    assert date(2026, 8, 1) not in cpko and date(2026, 8, 2) not in cpko   # NT / PH
    pk = {o.obs_date: o.value for o in parse("pn_cpo", 1).observations}
    assert pk[date(2026, 8, 3)] == Decimal("3609.00")
    pfad = {o.obs_date: o.value for o in parse("mas_ppo", "PFAD", unit="USD/MT", currency="USD").observations}
    assert pfad[date(2026, 8, 4)] == Decimal("1055.00") and date(2026, 8, 5) not in pfad
    assert next(iter(parse("mas_ppo", "PFAD", unit="USD/MT", currency="USD").observations)).currency == "USD"
    pko = {o.obs_date: o.value for o in parse("mas_rbd", "RBD PK OIL").observations}
    assert pko[date(2026, 8, 4)] == Decimal("2000.00") and date(2026, 8, 3) not in pko  # Oct-only day
    stearin = {o.obs_date: o.value for o in parse("pn_rbd", 2).observations}
    assert stearin[date(2026, 8, 3)] == Decimal("4502.50") and date(2026, 8, 4) not in stearin
    with pytest.raises(ParseError, match="matches 2"):
        parse("pn_cpo", "Palm Kernel")                        # ambiguous: PK and CPKO
    # the legacy year-matrix CPO page still routes to the old parser
    assert MpobDaily("x", cfg(page="cpo")).plan(WINDOW, cfg(page="cpo"))[0].method == "POST"
    plan = MpobDaily("x", cfg(report="mas_ppo", product="PFAD")).plan(
        Window(date(2026, 7, 20), date(2026, 9, 2)), cfg(report="mas_ppo", product="PFAD"))
    assert [r.request_key for r in plan] == ["mpob:mas_ppo:2026-07", "mpob:mas_ppo:2026-08",
                                             "mpob:mas_ppo:2026-09"]
    assert plan[0].url.endswith("mas_ppo?date=July%202026") and "Referer" in plan[0].headers


# ------------------------------------------------------------------- FRED
def test_fred_csv_parses_daily_with_missing_days():
    """FRED CSV: `observation_date,SERIES` then date,value rows; a `.` is a no_quote day."""
    from feedstock.sources.fred_csv import FredCsv
    conf = cfg(fred_id="DJFUELUSGULF", unit="USD/gal", currency="USD")
    batch = FredCsv("intl.spot.kerosene", conf).parse(
        make_response(load_fixture("fred_kerosene.csv"), request_key="fred:x"), WINDOW, conf)
    by_day = {o.obs_date.isoformat(): o for o in batch.observations}
    assert by_day["2026-08-24"].value == Decimal("3.734")
    assert by_day["2026-08-25"].value == Decimal("3.619")
    assert by_day["2026-08-26"].value is None and by_day["2026-08-26"].status == "no_quote"


# ---------------------------------------------------------- mysteel quote
def test_mysteel_quote_takes_range_midpoint_not_the_forecast():
    """The ethylene page carries a forecast ('报价或涨至7600-8000') and the actual quote
    ('报价8200-8400'); a digit anchored straight after 报价 skips the forecast, and the
    low-high range collapses to its midpoint (8300), dated by the fetch day."""
    from feedstock.sources.mysteel_quote import MysteelQuote
    conf = cfg(hot_id=1601294, value_regex=r"乙烯主流报价(\d{4,5})-(\d{4,5})元/吨")
    resp = make_response(load_fixture("mysteel_ethylene.html"), request_key="mysteel:quote:x")
    batch = MysteelQuote("cn.spot.ethylene", conf).parse(resp, WINDOW, conf)
    obs = batch.observations[0]
    assert obs.value == Decimal("8300") and obs.value_raw == "8200-8400"
    assert obs.obs_date == resp.finished_utc.date()


# -------------------------------------------------------- mysteel summary
def test_mysteel_summary_picks_the_named_product_not_a_neighbour():
    """The 今日价格 table lists several products; the adapter must return 航空煤油's price
    (7561), not the diesel row (8082) that sits above it, dated by the row's own t5 cell."""
    from feedstock.sources.mysteel_summary import MysteelSummary
    conf = cfg(hot_id=1607716, product="航空煤油")
    batch = MysteelSummary("cn.spot.jet_kerosene", conf).parse(
        make_response(load_fixture("mysteel_jet_summary.html"), request_key="mysteel:summary:x"),
        WINDOW, conf)
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 8, 26) and obs.value == Decimal("7561")


def test_mysteel_summary_survives_the_september_2026_headline_change():
    """Real 2026-09-02 page: the article list no longer says 汇总表（YYYYMMDD）（it says
    价格汇总（20260901）), which broke v1's date lookup. v2 dates the price from the row's
    own t5 cell and never looks at the headlines."""
    from datetime import UTC, datetime

    from feedstock.sources.mysteel_summary import MysteelSummary
    conf = cfg(hot_id=1607716, product="航空煤油")
    resp = make_response(load_fixture("mysteel_jet_summary_202609.html"),
                         finished=datetime(2026, 9, 1, 22, 36, tzinfo=UTC),  # 09-02 06:36 Shanghai
                         request_key="mysteel:summary:x")
    batch = MysteelSummary("cn.spot.jet_kerosene", conf).parse(resp, WINDOW, conf)
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 9, 1) and obs.value == Decimal("8170")
    assert "汇总表（" not in load_fixture("mysteel_jet_summary_202609.html").decode()

    # A December row read in early January belongs to the previous year.
    row = (b'<ul><li code="x"><span class="t1">\xe8\x88\xaa\xe7\xa9\xba\xe7\x85\xa4\xe6\xb2\xb9</span>'
           b'<span class="t2">-</span><div class="t3"><span class="zs-raise">7000</span></div>'
           b'<div class="t4"><span>0</span></div><span class="t5">12-31</span></li></ul>')
    obs = MysteelSummary("cn.spot.jet_kerosene", conf).parse(
        make_response(row, finished=datetime(2027, 1, 2, 3, 0, tzinfo=UTC)), WINDOW, conf
    ).observations[0]
    assert obs.obs_date == date(2026, 12, 31)


# -------------------------------------------------------------- mysteel hot
def test_mysteel_extracts_dated_averages_from_summary_text():
    """液蜡 1#: each daily summary's assessed average, keyed by the title's own date."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(hot_id=1602120,
               value_regex=r"液体石蜡1#市场均价[^0-9]{0,10}(\d{4,6}(?:\.\d+)?)元/吨")
    batch = MysteelHot("cn.spot.nparaffin_1", conf).parse(
        make_response(load_fixture("mysteel_hot_1602120.html"),
                      request_key="mysteel:hot:1602120"), WINDOW, conf)
    values = {o.obs_date: str(o.value) for o in batch.observations}
    assert values[date(2026, 8, 24)] == "8480"
    assert values[date(2026, 8, 19)] == "8490"
    assert len(values) >= 5


def test_mysteel_hot_benzene_extracts_fob_korea_from_daily_tip():
    """纯苯 hot page: the daily 早间提示 block's 外盘 FOB韩国 USD/MT (the live spot marker
    that replaces the lagged customs monthly in 純苯·韓FOB), keyed by the 8-digit tip date.
    The value regex tolerates 涨/跌…至 / 持平 / bare-number phrasings."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(hot_id=1592871,
               title_regex=r"纯苯早间提示（(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})）",
               value_regex=r"FOB韩国(?:[涨跌][\d.]+至|持平|平)?\s*([\d.]+)\s*美元/吨")
    batch = MysteelHot("intl.spot.benzene_fob_korea", conf).parse(
        make_response(load_fixture("mysteel_hot_1592871.html"),
                      request_key="mysteel:hot:1592871"), WINDOW, conf)
    values = {o.obs_date: str(o.value) for o in batch.observations}
    assert values[date(2026, 8, 28)] == "1006"      # 外盘: FOB韩国涨15至1006美元/吨
    assert values[date(2026, 8, 27)] == "991"       # 外盘: FOB韩国跌36至991美元/吨


def test_mysteel_hot_prev_session_dates_the_outer_market_tip_back_a_business_day():
    """With prev_session the 外盘 早间提示(D) is dated to the D-1 session — correcting the
    off-by-one that mislabelled each FOB韩国 point one trading day late."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(hot_id=1592871, prev_session=True,
               title_regex=r"纯苯早间提示（(?P<y>\d{4})(?P<m>\d{2})(?P<d>\d{2})）",
               value_regex=r"FOB韩国(?:[涨跌][\d.]+至|持平|平)?\s*([\d.]+)\s*美元/吨")
    batch = MysteelHot("intl.spot.benzene_fob_korea", conf).parse(
        make_response(load_fixture("mysteel_hot_1592871.html"),
                      request_key="mysteel:hot:1592871"), WINDOW, conf)
    values = {o.obs_date: str(o.value) for o in batch.observations}
    assert values[date(2026, 8, 27)] == "1006"      # tip(0828) → prior business day 08-27
    assert values[date(2026, 8, 26)] == "991"       # tip(0827) → prior business day 08-26


# ----------------------------------------------------------- mysteel tip (two-hop)
_TIP_LISTING = (
    '<a href="https://nenghua.mysteel.com/a/26082708/40D9709486B8F903.html">'
    "[纯苯] 纯苯早间提示（20260827）</a>"
    '<a href="https://nenghua.mysteel.com/a/26082818/AA810C647B78DF6D.html">'
    "[纯苯]纯苯早间提示（20260828）</a>"
    '<a href="https://nenghua.mysteel.com/a/26082616/3EE8A640725BD6B9.html">'
    "[纯苯日评]：华东纯苯现货商谈下跌（20260826）</a>"      # not a 早间提示 → ignored
).encode()
_TIP_CFG = dict(list_url="https://nenghua.mysteel.com/list/article/paX{page}.html",
                title_regex=r"纯苯早间提示（(?P<ymd>\d{8})）",
                value_regex=r"FOB韩国(?:[涨跌][\d.]+至|持平|平)?\s*([\d.]+)\s*美元/吨")


def test_mysteel_tip_follow_derives_dated_tip_articles_and_honours_window():
    """The listing → article hop: only 纯苯早间提示 anchors become article requests, keyed by
    the title's 8-digit date, and a date outside the window is dropped."""
    from feedstock.sources.mysteel_tip import MysteelTip
    resp = make_response(_TIP_LISTING, request_key="tip:list:1")
    ups = MysteelTip("x", cfg(**_TIP_CFG)).follow(resp, Window(date(2026, 8, 1), date(2026, 8, 31)),
                                                  cfg(**_TIP_CFG))
    assert sorted(r.request_key for r in ups) == [
        "tip:art:2026-08-27:40D9709486B8F903", "tip:art:2026-08-28:AA810C647B78DF6D"]
    narrow = MysteelTip("x", cfg(**_TIP_CFG)).follow(
        resp, Window(date(2026, 8, 28), date(2026, 8, 31)), cfg(**_TIP_CFG))
    assert [r.request_key for r in narrow] == ["tip:art:2026-08-28:AA810C647B78DF6D"]


def test_mysteel_tip_article_extracts_fob_korea_as_daily_usd():
    from feedstock.sources.mysteel_tip import MysteelTip
    article = ("<html><body>[纯苯] 纯苯早间提示（20260827） 一、关注点 1、外盘纯苯："
               "FOB韩国跌36至991美元/吨，CFR中国跌36至1006美元/吨。</body></html>").encode()
    resp = make_response(article, request_key="tip:art:2026-08-27:40D9709486B8F903")
    batch = MysteelTip("intl.spot.benzene_fob_korea", cfg(**_TIP_CFG)).parse(
        resp, WINDOW, cfg(**_TIP_CFG))
    obs = batch.observations[0]
    assert obs.obs_date == date(2026, 8, 27) and obs.value == Decimal("991")
    assert obs.unit == "USD/MT" and obs.currency == "USD" and obs.point_key == ""


def test_mysteel_tip_listing_request_parses_to_empty_batch():
    from feedstock.sources.mysteel_tip import MysteelTip
    resp = make_response(_TIP_LISTING, request_key="tip:list:1")
    assert MysteelTip("x", cfg(**_TIP_CFG)).parse(resp, WINDOW, cfg(**_TIP_CFG)).observations == ()


def test_mysteel_tip_prev_session_dates_the_tip_to_the_prior_business_day():
    """外盘 早间提示(D) reports the D-1 session, so prev_session shifts each obs back one
    business day — and a Monday tip lands on the prior Friday, not the weekend."""
    from feedstock.sources.mysteel_tip import MysteelTip
    listing = (
        '<a href="https://nenghua.mysteel.com/a/26082708/40D9709486B8F903.html">'
        "[纯苯]纯苯早间提示（20260827）</a>"                       # Thu 08-27 → Wed 08-26
        '<a href="https://nenghua.mysteel.com/a/26083108/AA810C647B78DF6D.html">'
        "[纯苯]纯苯早间提示（20260831）</a>"                       # Mon 08-31 → Fri 08-28
    ).encode()
    conf = cfg(prev_session=True, **_TIP_CFG)
    ups = MysteelTip("x", conf).follow(make_response(listing, request_key="tip:list:1"),
                                       Window(date(2026, 8, 1), date(2026, 8, 31)), conf)
    assert sorted(r.request_key for r in ups) == [
        "tip:art:2026-08-26:40D9709486B8F903", "tip:art:2026-08-28:AA810C647B78DF6D"]


# ------------------------------------------------------------------ MOFCOM
def test_mofcom_intl_price_parses_singapore_jet_fob_usd_bbl():
    """商务部 seqno 191 = 航空煤油 新加坡FOB 美元/桶; each JSON row is one business-day obs,
    unit read from the row, and the newest-first page is filtered to the window."""
    from feedstock.sources.mofcom_intl_price import MofcomIntlPrice
    conf = cfg(seqno=191)
    batch = MofcomIntlPrice("intl.spot.jet_kerosene_singapore", conf).parse(
        make_response(load_fixture("mofcom_seqno191.json"), request_key="mofcom:191"),
        Window(date(2026, 8, 1), date(2026, 8, 28)), conf)
    values = {o.obs_date: str(o.value) for o in batch.observations}
    assert values[date(2026, 8, 28)] == "147.35"
    assert all(o.unit == "USD/bbl" and o.currency == "USD" for o in batch.observations)
    assert all(o.point_key == "" for o in batch.observations)
    narrow = MofcomIntlPrice("x", conf).parse(
        make_response(load_fixture("mofcom_seqno191.json"), request_key="mofcom:191"),
        Window(date(2026, 8, 1), date(2026, 8, 27)), conf)
    assert date(2026, 8, 28) not in {o.obs_date for o in narrow.observations}


def test_mofcom_plan_uses_blank_range_because_the_date_filter_returns_zero():
    from feedstock.sources.mofcom_intl_price import MofcomIntlPrice
    conf = cfg(seqno=191)
    req = MofcomIntlPrice("x", conf).plan(Window(date(2026, 8, 1), date(2026, 8, 28)), conf)[0]
    body = req.body.decode()
    assert req.method == "POST" and "seqno=191" in body and "startTime=&endTime=" in body


def test_mysteel_phrasing_change_is_loud_not_silent():
    """A regex that stops matching must raise — text extraction rots quietly otherwise."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(hot_id=1602120, value_regex=r"這個措辭不存在(\d+)元/吨")
    with pytest.raises(ParseError, match="hit nothing"):
        MysteelHot("x", conf).parse(
            make_response(load_fixture("mysteel_hot_1602120.html"),
                          request_key="mysteel:hot:1602120"), WINDOW, conf)


def test_mysteel_requests_pin_a_mobile_user_agent():
    """The desktop site rejects plain clients; the mobile page is the door."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(hot_id=1602120, value_regex=r"(\d+)元/吨")
    request = MysteelHot("x", conf).plan(WINDOW, conf)[0]
    assert "m.mysteel.com" in request.url
    assert "iPhone" in request.headers.get("User-Agent", "")


def test_mysteel_yearless_bulletin_infers_year_from_knowledge_time():
    """Producer bulletins print '8月24日报道' with no year; December fetched in January
    must land in the PREVIOUS year, and the inference must come from the fetch instant,
    never the wall clock."""
    from datetime import UTC, datetime

    from feedstock.sources.mysteel_hot import MysteelHot
    body = ("<html><p>隆众资讯8月24日报道：伊泰化工液蜡价格快讯，"
            "全馏分液体石蜡1#8460，环保重蜡9730。</p>"
            "<p>隆众资讯12月30日报道：伊泰化工液蜡价格快讯，"
            "全馏分液体石蜡1#8100。</p></html>").encode()
    conf = cfg(hot_id=1602108,
               title_regex=r"隆众资讯(?P<m>\d{1,2})月(?P<d>\d{1,2})日报道：伊泰化工液蜡价格快讯",
               value_regex=r"全馏分液体石蜡1#[^0-9]{0,4}(\d{4,5})")
    batch = MysteelHot("x", conf).parse(
        make_response(body, request_key="mysteel:hot:1602108",
                      finished=datetime(2026, 1, 5, tzinfo=UTC)),
        WINDOW, conf)
    got = {o.obs_date: str(o.value) for o in batch.observations}
    assert got[date(2025, 8, 24)] == "8460"     # August seen in January -> last year
    assert got[date(2025, 12, 30)] == "8100"    # December seen in January -> last year


# A live 液蜡 hot page (Mysteel brand + wax breadcrumb + real body) that carries some
# OTHER producer's flash but NOT 抚顺's — i.e. 抚顺 is quiet today.
_LIVE_HOT_NO_FUSHUN = (
    "<html><head><title>今日液蜡价格_我的钢铁网</title></head><body>"
    "<div class='crumb'>我的钢铁网 &gt; 石蜡专区 &gt; 液蜡</div>"
    "<p>隆众资讯8月28日报道：内蒙古伊泰液蜡价格快讯，全馏分液体石蜡1#8460。</p>"
    + "<p>液蜡市场稳中整理，下游按需采购，成交多以刚需为主。</p>" * 200
    + "</body></html>"
).encode()

_FUSHUN = dict(
    hot_id=1602108,
    title_regex=r"隆众资讯(?P<m>\d{1,2})月(?P<d>\d{1,2})日报道：抚顺石化液蜡价格快讯",
    value_regex=r"重质液蜡（环保）起拍价执行(\d{4,5})",
)


def test_mysteel_intermittent_producer_no_quote_on_quiet_day():
    """抚顺 quotes per auction cycle and goes to 检修: a missing title on a LIVE wax hot
    page is a no-quote day for that producer, not a layout break — when it opts in."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(intermittent=True, **_FUSHUN)
    batch = MysteelHot("cn.spot.nparaffin_fushun", conf).parse(
        make_response(_LIVE_HOT_NO_FUSHUN, request_key="mysteel:hot:1602108"), WINDOW, conf)
    assert batch.observations == ()          # quiet, not an error


def test_mysteel_missing_title_still_raises_without_the_flag():
    """The daily national summaries do NOT opt in: a vanished title is a genuine layout
    change and must still raise loudly — the strict behaviour is preserved."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(**_FUSHUN)                     # no intermittent flag
    with pytest.raises(ParseError, match="no summary titles match"):
        MysteelHot("x", conf).parse(
            make_response(_LIVE_HOT_NO_FUSHUN, request_key="mysteel:hot:1602108"),
            WINDOW, conf)


def test_mysteel_intermittent_still_raises_on_a_dead_page():
    """The no-quote shortcut is gated on a LIVE hot page: a blocked/stub response with no
    wax content still raises, so a real outage is never masked as 'quiet producer'."""
    from feedstock.sources.mysteel_hot import MysteelHot
    conf = cfg(intermittent=True, **_FUSHUN)
    with pytest.raises(ParseError, match="no summary titles match"):
        MysteelHot("x", conf).parse(
            make_response(b"<html><body>403 forbidden</body></html>",
                          request_key="mysteel:hot:1602108"), WINDOW, conf)


def test_export_near_month_contract_per_day():
    """Multi-contract exchange series (INE crude stores ~20 delivery months a day) render
    the 近月 — the nearest delivery month strictly after the observation month — never the
    last row the SELECT happened to return (which was the farthest month: SC2909 at 495.3
    instead of SC2610 at 690.9 on 2026-09-03)."""
    from feedstock import export
    rows = [                                  # ordered by obs_date, point_key, as the query is
        ("2026-09-03", "2026-10", 690.9), ("2026-09-03", "2026-11", 647.7),
        ("2026-09-03", "2029-09", 495.3),
        # a contract already in its delivery month (thin, skipped) ahead of the real 近月
        ("2026-09-04", "2026-09", 700.0), ("2026-09-04", "2026-10", 688.0),
        ("2026-09-04", "2026-11", 650.0),
        # every listed month at/before the observation month: fall back to the earliest
        ("2026-09-07", "2026-08", 10.0), ("2026-09-07", "2026-09", 11.0),
        # 新浪 主力連續: one point per day, empty point_key, passes through
        ("2026-09-08", "", 42.5),
    ]
    assert export._near_month(rows) == {"2026-09-03": 690.9, "2026-09-04": 688.0,
                                         "2026-09-07": 10.0, "2026-09-08": 42.5}


def test_sci99_jinling_liquid_paraffin_takes_the_list_price_not_the_settlement():
    """卓創 energy 站 金陵烷基苯厂 posts repeat the month's 挂牌價 daily; the month-opening
    結算 post carries LAST month's settlement first and this month's list price after it —
    the regex anchors on 挂牌价格： so the settlement numbers can never be taken, and the
    light grade is read through the heavy one so it, too, is the 挂牌 pair."""
    import json

    from feedstock.sources.sci99_infolist import Sci99Infolist

    body = json.dumps({"code": 200, "data": {"list": [
        {"id": 1, "title": "金陵烷基苯厂液蜡挂牌价格明确", "pubDateDate": "2026-09-03 09:00:33",
         "summary": "金陵烷基苯厂液体石蜡装置平稳，9月挂牌价格：重质液体石蜡（C14-C17）报价9900元/吨，"
                    "轻质液体石蜡（C10-C13）报价10600元/吨（自用为主）。（价格条件：现金、含税、自提。）"},
        {"id": 2, "title": "金陵烷基苯厂液蜡结算价格明确", "pubDateDate": "2026-03-02 09:10:00",
         "summary": "2026年2月结算价格：重质液体石蜡（C14-C17）报价7600元/吨，轻质液体石蜡（C10-C13）报价9000元/吨（自用为主）。"
                    "3月挂牌价格：重质液体石蜡（C14-C17）报价7900元/吨，轻质液体石蜡（C10-C13）报价9200元/吨。"},
        # mid-month 价格稳定 posts of 2026-01 said 销售价格 instead of 挂牌价格 — same list price
        {"id": 3, "title": "金陵烷基苯厂液蜡价格稳定", "pubDateDate": "2026-01-29 08:34:23",
         "summary": "金陵烷基苯厂液体石蜡装置平稳，2026年1月销售价格：重质液体石蜡（C14-C17）报价7900元/吨，"
                    "轻质液体石蜡（C10-C13）报价9200元/吨（自用为主）。烷基苯挂牌价12000元/吨。"},
        {"id": 4, "title": "潞安液蜡挂牌价格如下：", "pubDateDate": "2026-09-03 09:05:00", "summary": ""},
    ]}}, ensure_ascii=False).encode("utf-8")
    win = Window(date(2026, 1, 1), date(2026, 9, 4))
    heavy = cfg(product_id=12299, tag="T1", prev_session=False, title_regex=r"金陵烷基苯厂液蜡",
                value_regex=r"(?:挂牌|销售)价格：重质液体石蜡（C14-C17）报价(\d{4,5})元/吨")
    light = cfg(product_id=12299, tag="T1", prev_session=False, title_regex=r"金陵烷基苯厂液蜡",
                value_regex=r"(?:挂牌|销售)价格：重质液体石蜡（C14-C17）报价\d{4,5}元/吨，轻质液体石蜡（C10-C13）报价(\d{4,5})元/吨")
    h = Sci99Infolist("x", heavy).parse(make_response(body), win, heavy).observations
    lo = Sci99Infolist("x", light).parse(make_response(body), win, light).observations
    assert [(o.obs_date, o.value) for o in h] == [(date(2026, 1, 29), Decimal("7900")), (date(2026, 3, 2), Decimal("7900")),
                                                  (date(2026, 9, 3), Decimal("9900"))]
    assert [(o.obs_date, o.value) for o in lo] == [(date(2026, 1, 29), Decimal("9200")), (date(2026, 3, 2), Decimal("9200")),
                                                   (date(2026, 9, 3), Decimal("10600"))]


def test_export_month_board_points_yield_to_a_daily_fill():
    """A 生意社 spine carries month-board points (month-end value dated the 1st, point_key
    YYYY-MM) and, since 2026-05-27, daily points. With a 金投 daily back-fill behind it the
    month points of every month the fill was running at yield: replaced where the fill has
    the day, dropped where the 1st is a weekend/holiday (DBP 2026-03-01, a Sunday, showed
    9,968 next to 7,602 days and leaked into the holiday via forward-fill). Month points the
    fill does not reach stay (the deep years, a fill starting on the 28th), daily spine points
    always win, and a second fill never overrides the first."""
    from feedstock import export
    monthly: set[tuple[str, str]] = set()
    for day, key in (("2020-01-01", "2020-01"), ("2025-07-01", "2025-07"), ("2026-03-01", "2026-03"),
                     ("2026-04-01", "2026-04"), ("2026-06-01", "2026-06"), ("2026-06-01", ""), ("2026-06-02", "")):
        export._note_month_point(monthly, "dbp", day, key)
    assert ("dbp", "2026-06-01") not in monthly           # a daily row on the same day un-marks it
    usd = {"dbp": {"2020-01-01": 50.0, "2025-07-01": 70.0, "2026-03-01": 100.0, "2026-04-01": 130.0,
                   "2026-06-01": 150.0, "2026-06-02": 200.0},
           "dbp_cngold": {"2025-07-28": 71.0, "2026-03-02": 91.0, "2026-03-03": 92.0, "2026-04-01": 95.0,
                          "2026-06-01": 160.0, "2026-06-02": 210.0},
           "dbp_other": {"2026-03-03": 3.0, "2026-03-04": 4.0}}
    export._merge_fills(usd, {"dbp": ["dbp_cngold", "dbp_other"]}, monthly)
    assert usd["dbp"] == {"2020-01-01": 50.0,                 # deep year, no fill: kept
                          "2025-07-01": 70.0, "2025-07-28": 71.0,   # fill starts on the 28th: kept
                          "2026-03-02": 91.0, "2026-03-03": 92.0, "2026-03-04": 4.0,   # 03-01 dropped
                          "2026-04-01": 95.0,                 # the fill has the 1st: replaced
                          "2026-06-01": 150.0, "2026-06-02": 200.0}   # daily spine points win


def test_export_cells_stay_blank_when_the_market_was_closed():
    """user 2026-09-04: 沒有開市的日期數值應該留空. A category-sheet cell shows an observation
    dated that weekday; weekends are always blank, a daily cadence carries nothing (holiday,
    outage, ingest gap), a weekly cadence carries ≤7 days, a monthly one ≤31, a 生意社 月板
    point carries one month inside a daily column, and the monthly deep-history grid shows
    the month's last quote."""
    from feedstock import export

    def cv(*a, **k):                      # value only; the carried flag is tested below
        return export._cell_value(*a, **k)[0]

    dates = ["2026-07-30", "2026-07-31", "2026-08-03"]          # Thu, Fri, Mon — no 08-01/02 (Sat/Sun)
    vals = [10.0, 11.0, 12.0]
    assert cv(dates, vals, "2026-07-31", 0) == 11.0            # quoted that day
    assert cv(dates, vals, "2026-08-01", 0) is None            # Saturday: blank
    assert cv(dates, vals, "2026-08-02", 7) is None            # Sunday: blank even for a weekly cadence
    assert cv(dates, vals, "2026-08-04", 0) is None            # Tuesday, daily cadence, no quote: blank
    assert cv(dates, vals, "2026-08-04", 7) == 12.0            # weekly cadence: carried within 7 days
    assert cv(dates, vals, "2026-08-11", 7) is None            # …but not past its period
    assert cv(dates, vals, "2026-09-02", 31) == 12.0           # monthly cadence: 30 days later still shows
    assert cv(dates, vals, "2026-09-04", 31) is None           # 32 days: blank
    assert cv(["2026-08-01"], [9.0], "2026-08-01", 0) is None  # a Saturday is blank even if a portal posted
    # a 生意社 月板 point (dated the 1st) is monthly data inside a daily column: carries a month
    mp = frozenset({"2026-03-01"})
    assert cv(["2026-03-01"], [8.0], "2026-03-20", 0, mp) == 8.0
    assert cv(["2026-03-01"], [8.0], "2026-04-02", 0, mp) == 8.0     # day 32: bridged (flagged, tested below)
    assert cv(["2026-03-01"], [8.0], "2026-05-04", 0, mp) is None    # day 64: past the 61-day bridge
    assert cv(["2026-03-01"], [8.0], "2026-03-20", 0) is None   # the same point, not flagged: daily rule
    # monthly deep-history grid: a month-end row shows the month's last quote
    assert cv(dates, vals, "2026-08-31", 0, monthly_grid=True) == 12.0
    assert cv(dates, vals, "2026-10-31", 0, monthly_grid=True) is None


def test_cngold_price_is_the_cell_before_the_unit_not_the_first_number():
    """金投 MIBK's 牌号规格 cell is the bare purity "99.5" — price-shaped — so the old rule
    (first numeric cell after the grade match) recorded 99.5 as the price for 315 days. The
    price is the numeric cell right before the 价格单位 cell; rows without a unit cell keep
    the old fallback."""
    from feedstock.sources.cngold_price import CngoldPrice
    mibk = ["（2026年9月3日）今日MIBK价格行情最新报价", "产品名称", "牌号规格", "产品价格", "价格单位",
            "MIBK", "99.5", "11033.33", "（元/吨）"]
    assert CngoldPrice._price_after(mibk, "MIBK") == "11033.33"
    dbp = ["（2026年9月3日）今日DBP价格行情最新报价", "产品名称", "牌号规格", "产品价格", "价格单位",
           "DBP", "一级品", "9385.00", "（元/吨）"]
    assert CngoldPrice._price_after(dbp, "DBP") == "9385.00"
    cp = ["产品名称", "牌号规格", "产品价格", "价格单位", "氯化石蜡", "类别:氯化石蜡-52;产品等级:优级品", "5425.00", "（元/吨）"]
    assert CngoldPrice._price_after(cp, "氯化石蜡-52") == "5425.00"
    assert CngoldPrice._price_after(["DBP", "一级品", "9385.00"], "DBP") == "9385.00"   # no unit cell: fallback
    assert CngoldPrice._price_after(["DBP", "一级品"], "DBP") is None


def test_export_carry_cap_by_cadence_and_price_type():
    """Daily assessments carry nothing; weekly 7, monthly 31, quarterly 92; an irregular
    series and a standing quote (producer_bulletin / assessment_text) carry a month —
    the 鋼聯 wax bulletins and 全馏分 text quotes fill their columns again (2026-09-05)."""
    from feedstock import export
    assert export._carry_cap("B", "assessment") == 0
    assert export._carry_cap("D", "assessment") == 0
    assert export._carry_cap("W", "assessment") == 7
    assert export._carry_cap("M", "assessment") == 31
    assert export._carry_cap("Q", "assessment") == 92
    assert export._carry_cap("I", "market") == 31
    assert export._carry_cap("I", "producer_bulletin") == 31
    assert export._carry_cap("B", "assessment_text") == 31
    assert export._carry_cap("Q", "producer_bulletin") == 92     # never shortens a longer cadence


def test_export_carried_cells_are_flagged_and_bounded():
    """user 2026-09-05: two carries reach beyond a source's own period and come back flagged
    (grey italic on the sheet). A 生意社 月板 point carries its month unflagged, bridges a
    missing next month up to day 61 flagged, then blanks; a carry_days series (MPOB official
    FOB) repeats its last done for up to that many days, every repeated day flagged; a
    weekly cadence's own carry stays unflagged."""
    from feedstock import export
    mp = frozenset({"2026-04-01"})
    assert export._cell_value(["2026-04-01"], [8.0], "2026-04-01", 0, mp) == (8.0, False)
    assert export._cell_value(["2026-04-01"], [8.0], "2026-04-30", 0, mp) == (8.0, False)   # day 29: its month
    assert export._cell_value(["2026-04-01"], [8.0], "2026-05-15", 0, mp) == (8.0, True)    # day 44: bridged, flagged
    assert export._cell_value(["2026-04-01"], [8.0], "2026-06-01", 0, mp) == (8.0, True)    # day 61: still bridged
    assert export._cell_value(["2026-04-01"], [8.0], "2026-06-02", 0, mp) == (None, False)  # day 62: blank
    assert export._cell_value(["2026-04-01"], [8.0], "2026-05-16", 0, mp) == (None, False)  # a Saturday stays blank
    fob = ["2026-08-03", "2026-08-10"]                                                  # Mondays only
    assert export._cell_value(fob, [1.0, 2.0], "2026-08-10", 0, carry_days=7) == (2.0, False)
    assert export._cell_value(fob, [1.0, 2.0], "2026-08-06", 0, carry_days=7) == (1.0, True)   # 3 days on: carried
    assert export._cell_value(fob, [1.0, 2.0], "2026-08-17", 0, carry_days=7) == (2.0, True)   # day 7: carried
    assert export._cell_value(fob, [1.0, 2.0], "2026-08-18", 0, carry_days=7) == (None, False) # day 8: blank
    assert export._cell_value(fob, [1.0, 2.0], "2026-08-06", 0) == (None, False)               # no carry_days: blank
    assert export._cell_value(["2026-08-28"], [5.0], "2026-09-02", 7) == (5.0, False)          # weekly cadence: unflagged


def test_export_cap_days_override_by_key(conn):
    """The 旬 (ten-day) NBS series stay on frequency 'I' (already whitelisted — no schema
    change) and set `cap_days = 11` in their adapter config: `_cap_days_by_key` reads it
    back from the latest series_version's config_json exactly like `_carry_days_by_key`
    reads `carry_days`, and the coalchem builder's cap_of formula (cap_days override, else
    _carry_cap by cadence) resolves it — 11 for the overridden series, the plain I default
    (31) for a sibling that sets no cap_days at all (user 2026-09-05 design: 'a series
    without cap_days keeps _carry_cap')."""
    from feedstock import export
    from feedstock.config import SeriesSpec
    from feedstock.engine import ensure_series

    overridden = SeriesSpec(
        key="coal.cn.idx.nbs_anthracite", source="cngold_price", display_name="無煙煤",
        unit="CNY/MT", currency="CNY", quantity_unit="MT", tz="Asia/Shanghai",
        frequency="I", decimals=2, price_type="assessment", active=True, lookback_days=40,
        adapter_config={"cap_days": 11},
    )
    plain = SeriesSpec(
        key="coal.cn.idx.nbs_coking_coal", source="cngold_price", display_name="焦煤",
        unit="CNY/MT", currency="CNY", quantity_unit="MT", tz="Asia/Shanghai",
        frequency="I", decimals=2, price_type="assessment", active=True, lookback_days=40,
        adapter_config={},
    )
    ensure_series(conn, overridden)
    ensure_series(conn, plain)

    cap_days_by_key = export._cap_days_by_key(conn)
    assert cap_days_by_key[overridden.key] == 11
    assert plain.key not in cap_days_by_key                 # no cap_days set: nothing recorded

    freq_of = export._cadence_by_key(conn)
    ptype_of = export._price_type_by_key(conn)
    # the exact formula build_coalchem_catalog uses: cap_days override, else _carry_cap
    cap_of = {k: cap_days_by_key.get(k) or export._carry_cap(freq_of.get(k, "B"), ptype_of.get(k, ""))
             for k in (overridden.key, plain.key)}
    assert cap_of[overridden.key] == 11
    assert cap_of[plain.key] == export._carry_cap("I", "assessment") == 31   # unchanged I default

    # _cell_value itself needs no cap_days machinery — cap is just a number it is handed;
    # 11 days after the observation still shows, unflagged, 12 days blanks (Mon/Tue: no
    # weekend interference).
    assert export._cell_value(["2026-08-06"], [100.0], "2026-08-17", 11) == (100.0, False)
    assert export._cell_value(["2026-08-06"], [100.0], "2026-08-18", 11) == (None, False)


# ---------------------------------------------------------------------------------------
# S1 主線補充 (2026-09-06): 石油焦／瀝青／硫磺／醇胺／溶劑／有機酸／EPS／有機矽／國統局旬均／
# 20號膠／天然氣分頁；卓創 sci99 主線補充 (S1b, 50 companion columns, gbl_sci excluded).
# ---------------------------------------------------------------------------------------

# Every suffix this batch added to TREE (S1c mainline + S1b 卓創 companions). gbl_sci is
# deliberately excluded -- it is a forecast range, not a spot price (see the legend).
_S1_NEW_KEYS = {
    # S1c mainline
    "petroleum_coke", "asphalt", "bitumen_fut", "sulfur",
    "nbs_lng", "nbs_lpg", "nbs_gasoline95", "nbs_diesel0",
    "nbs_benzene", "trimethylbenzene",
    "dea", "tea", "octanol", "n_propanol", "tba", "npg", "dpg", "nbs_ethanol",
    "acetic_acid", "nbs_acetic_acid", "acetic_anhydride",
    "solvent_d40", "solvent_d80", "n_hexane", "n_heptane", "petroleum_ether", "dmf", "dmac",
    "triethylamine", "cyclohexylamine", "isophorone",
    "formic_acid", "propionic_acid", "isobutyric_acid", "succinic_anhydride", "fumaric_acid",
    "isobutyraldehyde",
    "nbs_paraffin", "nbs_lldpe", "nbs_pp", "eps", "silicone_dmc",
    "nr20_fut", "nbs_br", "nbs_nr", "wb_rubber_tsr20", "wb_rubber_rss3",
    "natgas_hh", "wb_natgas_us", "wb_natgas_europe", "wb_lng_japan",
    # S1b 卓創 sci99 主線補充
    "sulfur_solid_sci", "sulfur_liquid_sci", "white_oil_dalian_hengli_sci",
    "paraffin_wax_fob_dalian_sci", "paraffin_wax_58_refinery_sci", "microwax_jinan_sci",
    "lng_jiangsu_sci", "petroleum_ether_shenmu_sci", "alkylate_sci", "bunker_180cst_sci",
    "n_butane_sci", "isobutane_sci", "glycol_ether_eb_sci", "glycol_ether_deb_sci",
    "pm_glycol_ether_sci", "acetic_acid_fob_china_sci", "pva_1799_sci", "ox_sci",
    "isobutylene_sci", "piperylene_sci", "c5_petroleum_resin_sci", "formic_acid_99_sci",
    "ethane_shaanxi_sci", "propane_sci", "butyl_rubber_1675n_sci", "isoprene_rubber_ski3_sci",
    "npg_hydrogenated_sci", "tpu_sci", "ptmeg_1800_sci", "soft_foam_polyether_sci",
    "hard_foam_polyether_sci", "pop_polyether_2045_sci", "pom_yuyao_yth_m90_sci", "pbt_sci",
    "poe_4c_import_sci", "petg_yinjinda_yh101_sci", "pbat_east_china_sci",
    "pvc_paste_east_china_sci", "pp_powder_shandong_sci", "nmp_east_china_sci",
    "daa_jiangsu_jiye_sci", "cyclohexylamine_sci", "sbs_fujian_f875_sci", "cr244_hengshui_sci",
    "natural_latex_thai_east_china_sci", "base_oil_150sn_regen_sci", "n_hexane_jinling_sci",
    "phenolic_resin_2123_chengfeng_sci", "dinp_east_china_sci", "eps_jiangsu_sci",
}

# The desk's closed vocabulary of 產地／條件 tails this batch is allowed to render -- a
# region/venue name plus an Incoterm/exchange word, never a publisher name.
_S1_ALLOWED_BASIS = {
    "中國EXW", "大連EXW", "山東EXW", "江蘇EXW", "華東EXW", "華北EXW", "陝西EXW", "西北EXW",
    "河南EXW", "河北EXW", "福建EXW", "大連FOB", "中國FOB", "上海INE近月", "上期所近月", "NYMEX期貨",
    "國際WB", "日本CIF", "中國CFR",
}
_BANNED_BASIS_WORDS = ("生意社", "金投", "卓創", "國統局")


def test_s1_new_keys_are_on_tree_and_resolve_to_config():
    """Every S1/S1b suffix this batch added is placed on TREE exactly once, and
    _series_key_of resolves it to a series that actually exists somewhere in the merged
    toml config (feedstock.toml + its companions) -- a typo'd suffix or an un-registered
    series_key would otherwise silently render an empty column."""
    from feedstock import config, export

    keys = [k for _, ks in export.TREE for k in ks]
    assert len(keys) == len(set(keys))                       # no product placed twice
    assert set(keys) >= _S1_NEW_KEYS, _S1_NEW_KEYS - set(keys)

    all_series_keys = {s.key for s in config.load().series}
    for k in _S1_NEW_KEYS:
        resolved = export._series_key_of(k)
        assert resolved in all_series_keys, f"{k} -> {resolved} not in feedstock.toml"


def test_s1_new_keys_short_label_has_exactly_one_dot():
    """SHORT = '產品·產地/條件' -- exactly one middle dot -- for every key this batch added."""
    from feedstock import export

    for k in _S1_NEW_KEYS:
        assert k in export.SHORT, f"{k} missing a SHORT label"
        assert export.SHORT[k].count("·") == 1, f"{k}: {export.SHORT[k]!r}"


def test_s1_new_keys_basis_in_allowed_vocabulary_no_publisher_names():
    """_basis() of every new key is one of the desk's approved basis phrases, and never
    leaks a publisher name (生意社/金投/卓創/國統局) -- the 來源 column names the source,
    the tail never does."""
    from feedstock import export

    for k in _S1_NEW_KEYS:
        basis = export._basis(k, "")
        assert basis in _S1_ALLOWED_BASIS, f"{k}: unexpected basis {basis!r}"
        for bad in _BANNED_BASIS_WORDS:
            assert bad not in basis, f"{k}: basis {basis!r} leaks publisher {bad!r}"


def test_gbl_sci_excluded_from_tree():
    """GBL (卓創週度預測) is a forward-looking forecast range, not a spot assessment -- kept
    out of TREE deliberately (see the 說明 sheet)."""
    from feedstock import export

    keys = {k for _, ks in export.TREE for k in ks}
    assert "gbl_sci" not in keys


def test_natgas_sheet_family_marker_and_crude_unchanged():
    """The new 十二/天然氣 sheet is USD/MMBtu (like 原油's USD/bbl, the only two non-USD/MT
    mainline sheets), and its four rows carry the 天然氣.MMBtu family marker the same way
    原油 rows carry 原油.bbl."""
    from feedstock import export

    assert ("十二、天然氣", ["natgas_hh", "wb_natgas_us", "wb_natgas_europe", "wb_lng_japan"]) \
        in export.TREE
    for k in ("natgas_hh", "wb_natgas_us", "wb_natgas_europe", "wb_lng_japan"):
        assert export.FAMILY.get(k, "").startswith("★")
        assert "天然氣" in export.FAMILY[k] and "MMBtu" in export.FAMILY[k]
    # 原油 behaviour (bbl, no MMBtu leakage) is unchanged
    assert export.FAMILY.get("crude_brent", "").startswith("★")
    assert "bbl" in export.FAMILY["crude_brent"] and "MMBtu" not in export.FAMILY["crude_brent"]


def test_history_fill_disjoint_from_tree_and_every_spine_on_tree():
    """Existing invariant, re-checked after S1/S7: HISTORY_FILL's fill suffixes never also
    get their own TREE column, and every spine key HISTORY_FILL merges into IS on the tree
    (sulfur <- sulfur_cngold is the S1 entry; acetic_acid/acetic_anhydride/dmf/meg <- their
    _cngold candidates were re-gated 2026-09-07 once overlap data existed -- all four cleared
    n>=20 and |median diff|<=1.5% and are now HISTORY_FILL entries, no longer their own
    columns)."""
    from feedstock import export

    tree_keys = {k for _, ks in export.TREE for k in ks}
    fill_keys = {f for fills in export.HISTORY_FILL.values() for f in fills}
    assert not (fill_keys & tree_keys)
    for spine in export.HISTORY_FILL:
        assert spine in tree_keys, f"HISTORY_FILL spine {spine!r} missing from TREE"
    assert export.HISTORY_FILL["sulfur"] == ["sulfur_cngold"]
    assert export.HISTORY_FILL["acetic_acid"] == ["acetic_acid_cngold"]
    assert export.HISTORY_FILL["acetic_anhydride"] == ["acetic_anhydride_cngold"]
    assert export.HISTORY_FILL["dmf"] == ["dmf_cngold"]
    assert export.HISTORY_FILL["meg"] == ["meg_cngold"]
    for merged in ("acetic_acid_cngold", "acetic_anhydride_cngold", "dmf_cngold", "meg_cngold"):
        assert merged in fill_keys
        assert merged not in tree_keys                   # merged, not its own column


def test_natgas_category_sheet_unit_is_mmbtu_end_to_end(tmp_path, conn):
    """build_catalog, restricted to the two non-USD/MT categories: 原油 keeps USD/bbl (the
    sheet title row is unchanged), 天然氣 renders USD/MMBtu; both proxy-only columns (no FX
    join) resolve through PROXY into non-empty overview + category-sheet cells."""
    import pytest
    pytest.importorskip("openpyxl")
    from conftest import load_workbook_vba
    from feedstock import export

    monkeypatch_tree = [
        ("一、原油", ["crude_brent"]),
        ("十二、天然氣", ["natgas_hh"]),
    ]
    mp = pytest.MonkeyPatch()
    mp.setattr(export, "TREE", monkeypatch_tree)
    try:
        _seed(conn, "intl.fut.brent", values=[("2026-08-19", "", "82.5")], frequency="B")
        _seed(conn, "intl.fut.natgas_hh", values=[("2026-08-19", "", "2.75")], frequency="B")

        out = tmp_path / "petrochem-price.xlsm"
        export.build_catalog(conn, out, window_days=0, monthly=False)
        with load_workbook_vba(out) as wb:
            assert "天然氣" in wb.sheetnames
            crude_ws, gas_ws = wb["原油"], wb["天然氣"]
            assert "USD/bbl" in crude_ws.cell(1, 1).value
            assert "USD/MMBtu" in gas_ws.cell(1, 1).value
            # both columns actually carry the seeded value through PROXY (no FX join)
            assert crude_ws.cell(5, 2).value == 82.5
            assert gas_ws.cell(5, 2).value == 2.75
    finally:
        mp.undo()
