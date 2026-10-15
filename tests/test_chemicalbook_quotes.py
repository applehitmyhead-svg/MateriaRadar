from datetime import date
from decimal import Decimal

import pytest

from conftest import load_fixture, make_response
from feedstock.config import load
from feedstock.errors import ParseError
from feedstock.model import Window
from feedstock.sources.chemicalbook_quotes import ChemicalbookQuotes

KEY = "cn.spot.dcpd_98_chuanheyuan_cb"
WINDOW = Window(date(2026, 1, 1), date(2026, 10, 15))


def parse(body, window=WINDOW):
    spec = load().by_key(KEY)
    assert spec.price_type == "producer"
    cfg = spec.source_config()
    return ChemicalbookQuotes(KEY, cfg).parse(make_response(body), window, cfg)


def test_exact_supplier_grade_date_unit():
    batch = parse(load_fixture("chemicalbook_dcpd.html"))
    assert batch.observations
    latest = batch.observations[-1]
    assert (latest.obs_date, latest.value, latest.unit) == (
        date(2026, 10, 14), Decimal("7000"), "CNY/MT")
    assert all("山东川禾源" in o.locator for o in batch.observations)


@pytest.mark.parametrize(("old", "new"), [
    ("山东川禾源化学科技有限公司", "其他公司"),
    ("规格：98%", "规格：80%"), ("元/吨", "元/公斤"),
    ("<th>厂家</th>", "<th>变化</th>"),
])
def test_rejects_changed_identity_or_structure(old, new):
    text = load_fixture("chemicalbook_dcpd.html").decode().replace(old, new)
    with pytest.raises(ParseError):
        parse(text.encode())


def test_never_redates_old_quotes_to_fetch_day():
    batch = parse(load_fixture("chemicalbook_dcpd.html"),
                  Window(date(2026, 10, 15), date(2026, 10, 15)))
    assert not batch.observations


def test_conflicting_same_day_quotes_fail_closed():
    import re
    text = load_fixture("chemicalbook_dcpd.html").decode()
    row = next(r for r in re.findall(r"<tr.*?</tr>", text, re.S)
               if "山东川禾源化学科技有限公司" in r)
    text = text.replace("</table>", row.replace("7000.00", "7100.00") + "</table>")
    with pytest.raises(ParseError, match="conflicting"):
        parse(text.encode())


def test_dcpd_bilingual_names_and_abbreviation():
    from feedstock.commodity_names import display_names
    names = display_names(KEY, "雙環戊二烯（98%，山東川禾源）", "Dicyclopentadiene (98%)")
    assert names.chinese.startswith("雙環戊二烯")
    assert names.english == "Dicyclopentadiene (98%)"
    assert names.abbreviation == "DCPD"
