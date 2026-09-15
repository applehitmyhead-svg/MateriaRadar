"""MOEA Taiwan and Korea Opinet adapter tests.

The MOEA fixtures are real captured payloads. The Opinet ones are SYNTHETIC — the live
API needs a key only the account holder can obtain, and it answers with an empty result
set without one. The empty-result fixture is real in shape: it is exactly what the live
service returns unauthenticated.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from conftest import cfg, load_fixture, make_response
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.moea_oil import MoeaOil
from feedstock.sources.opinet import Opinet

WINDOW = Window(date(2026, 8, 1), date(2026, 8, 27))
CRUDE = "moea_oil_crude_day.json"
CIF = "moea_oil_cif_month.json"


def _moea(fixture: str, **conf):
    conf_obj = cfg(**conf)
    return MoeaOil("tw.test", conf_obj).parse(
        make_response(load_fixture(fixture)), WINDOW, conf_obj)


# --------------------------------------------------------------------- MOEA
def test_reads_the_dubai_benchmark():
    """Dubai is the reason this source is here: the Asian crude benchmark, free."""
    batch = _moea(CRUDE, dataset="crude", field="Dubit", unit_period="day")
    assert batch.observations
    priced = [o for o in batch.observations if o.status == "ok"]
    assert priced and all(o.value > 0 for o in priced)
    assert all(o.point_key == "" for o in batch.observations)
    assert batch.coverage[0].basis == "payload"


def test_each_column_is_a_separate_series_from_one_payload():
    """One response carries WTI, Dubai, Brent and the TWD rate."""
    values = {}
    for field in ("WestT", "Dubit", "Burant", "Trade"):
        batch = _moea(CRUDE, dataset="crude", field=field, unit_period="day")
        latest = max(batch.observations, key=lambda o: o.obs_date)
        values[field] = latest.value
    assert len({str(v) for v in values.values()}) == 4, values
    # The FX rate is an order of magnitude away from the crude prices; a mix-up would show.
    assert values["Trade"] > Decimal("20")
    assert values["Dubit"] < Decimal("200")


def test_null_becomes_no_quote_not_zero():
    """Dubai is genuinely absent on some Taiwanese holidays; JSON null must not read as 0."""
    batch = _moea(CRUDE, dataset="crude", field="Dubit", unit_period="day")
    gaps = [o for o in batch.observations if o.status == "no_quote"]
    assert gaps, "the captured payload should contain at least one null Dubai value"
    assert all(o.value is None for o in gaps)
    assert all(o.value != Decimal(0) for o in gaps)


def test_adapter_leaves_unit_and_currency_to_the_series():
    """The payload asserts neither; hard-coding USD would mislabel the TWD/USD rate."""
    batch = _moea(CRUDE, dataset="crude", field="Trade", unit_period="day")
    assert all(o.unit == "" and o.currency == "" for o in batch.observations)


def test_monthly_cif_is_anchored_and_carries_its_month():
    batch = _moea(CIF, dataset="cif", field="UnitUSD", unit_period="month")
    assert batch.observations
    for obs in batch.observations:
        assert obs.obs_date.day == 1, "a monthly figure anchors to the first of the month"
        assert obs.point_key == obs.obs_date.strftime("%Y-%m")


def test_field_must_belong_to_the_dataset():
    """Asking for a crude column out of the CIF dataset is a config error, not a silent empty."""
    conf = cfg(dataset="cif", field="Dubit", unit_period="month")
    with pytest.raises(ParseError, match="not in the cif dataset"):
        MoeaOil("x", conf).parse(make_response(load_fixture(CIF)), WINDOW, conf)


def test_plan_is_one_request_because_the_endpoint_ignores_dates():
    conf = cfg(dataset="crude", unit_period="day")
    wide = MoeaOil("x", conf).plan(Window(date(2020, 1, 1), date(2026, 8, 27)), conf)
    narrow = MoeaOil("x", conf).plan(Window(date(2026, 8, 26), date(2026, 8, 27)), conf)
    assert len(wide) == len(narrow) == 1
    assert wide[0].url == narrow[0].url
    assert wide[0].method == "POST"
    assert wide[0].body == b"unit=day"
    assert wide[0].cacheable is False, "a POST must not seed a conditional-GET cursor"


def test_numeric_unit_is_rejected_at_plan_time():
    """unit=1 returns HTTP 500 upstream; catch it before the request goes out."""
    conf = cfg(dataset="crude", unit_period="1")
    with pytest.raises(ParseError, match="unsupported unit_period"):
        MoeaOil("x", conf).plan(WINDOW, conf)


def test_empty_data_object_explains_the_unit_trap():
    conf = cfg(dataset="crude", field="Dubit", unit_period="day")
    body = b'{"res":"","msg":"","data":{}}'
    with pytest.raises(ParseError, match="unit must be 'day' or 'month'"):
        MoeaOil("x", conf).parse(make_response(body), WINDOW, conf)


# ------------------------------------------------------------------- Opinet
def test_opinet_parses_the_documented_envelope():
    conf = cfg(endpoint="avgRecentPrice", field="PRICE")
    batch = Opinet("kr.test", conf).parse(
        make_response(load_fixture("opinet_avgRecentPrice.json")), WINDOW, conf)
    assert len(batch.observations) == 3
    priced = [o for o in batch.observations if o.status == "ok"]
    assert [str(o.value) for o in priced] == ["1712.34", "1713.54"]
    assert [o.obs_date for o in priced] == [date(2026, 8, 25), date(2026, 8, 24)]
    assert any(o.status == "no_quote" for o in batch.observations)


def test_opinet_says_so_when_the_key_is_missing():
    """The keyless response is an empty list, which would otherwise look like a quiet day.

    Reporting it as a quiet day would leave a dead feed sitting green in `status`.
    """
    conf = cfg(endpoint="avgRecentPrice")
    with pytest.raises(ParseError, match="opinet_key"):
        Opinet("kr.test", conf).parse(
            make_response(load_fixture("opinet_empty_no_key.json")), WINDOW, conf)


def test_opinet_requires_the_secret_before_building_a_url():
    conf = cfg(endpoint="avgRecentPrice")          # no secrets supplied
    with pytest.raises(KeyError, match="opinet_key"):
        Opinet("kr.test", conf).plan(WINDOW, conf)


def test_opinet_key_is_redacted_from_stored_urls():
    """The archive is append-only: a key that reaches a stored URL cannot be scrubbed."""
    from feedstock.engine import _redact
    from feedstock.model import SourceConfig

    conf = SourceConfig({"endpoint": "avgRecentPrice", "prodcd": "B027"},
                        {"opinet_key": "F1234567890SECRET"})
    request = Opinet("kr.test", conf).plan(WINDOW, conf)[0]
    assert "F1234567890SECRET" in request.url          # it must travel on the wire...
    assert "F1234567890SECRET" not in _redact(request.url)   # ...but never be stored
    assert "code=***" in _redact(request.url)


@pytest.mark.parametrize("bad", ["2026-08-25", "260825", "", "2026082x"])
def test_opinet_rejects_malformed_dates(bad):
    with pytest.raises(ParseError):
        Opinet._date(bad)
