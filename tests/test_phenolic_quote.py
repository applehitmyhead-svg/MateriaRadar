import json
from datetime import date
from decimal import Decimal

import pytest

from conftest import make_response
from feedstock.config import load
from feedstock.model import Window
from feedstock.sources.sci99_infolist import Sci99Infolist


@pytest.mark.parametrize("connector", ["在", "为", ""])
def test_phenolic_2123_quote_wording_keeps_grade_and_same_day(connector):
    key = "cn.spot.phenolic_resin_2123_chengfeng_sci"
    conf = load().by_key(key).source_config()
    payload = {"code": 200, "data": {"list": [{
        "id": "fixture", "title": "河北任县成丰树脂厂酚醛树脂产销动态",
        "pubDateDate": "2026-10-15 09:39:33",
        "summary": f"年产能8000吨/年，涨300元/吨，2123固体酚醛树脂报价{connector}12500元/吨出厂，2127液体酚醛树脂报价11500元/吨。",
    }]}}
    batch = Sci99Infolist(key, conf).parse(
        make_response(json.dumps(payload).encode()),
        Window(date(2026, 10, 1), date(2026, 10, 15)), conf)
    assert len(batch.observations) == 1
    obs = batch.observations[0]
    assert (obs.obs_date, obs.value, obs.unit) == (
        date(2026, 10, 15), Decimal("12500"), "CNY/MT")
