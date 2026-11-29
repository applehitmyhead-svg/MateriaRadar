"""Map geometry and offline geography for supplier plants (Web Mercator, WGS84)."""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

LANGUAGES = ("zh-TW", "en", "ja", "ko")
PRECISION = {"site": "廠址座標", "reported": "廠區參考點", "locality": "城市／地區概位",
             "region": "行政區概位", "country": "僅知國家", "unmapped": "已核實地名，尚無座標"}
LIMIT = math.degrees(math.atan(math.sinh(math.pi)))


@lru_cache(maxsize=1)
def world():
    return json.loads((Path(__file__).with_name("assets") / "supplier-world.json").read_text(encoding="utf-8"))


def country_name(code, language):
    row = world()["countries"].get(code)
    if not row:
        return code
    return row["names"][LANGUAGES.index(language) if language in LANGUAGES else 1]


def project(lat, lon):
    angle = math.radians(max(-LIMIT, min(LIMIT, lat)))
    return ((lon + 180) / 360, (1 - math.asinh(math.tan(angle)) / math.pi) / 2)


def fit(points, width, height, maximum=14):
    """Smallest wrapped longitude interval, including sites on both sides of the dateline."""
    if not points:
        return (*project(14, 0), 1)
    xs, ys = zip(*(project(*p) for p in points), strict=True)
    xs = sorted(xs)
    gaps = [(b - a, b % 1) for a, b in zip(xs, [*xs[1:], xs[0] + 1], strict=True)]
    gap, start = max(gaps)
    span = max(0, 1 - gap)
    room = min(max(80, width - 60) / (256 * max(span, 1e-9)),
               max(80, height - 60) / (256 * max(max(ys) - min(ys), 1e-9)))
    return (start + span / 2) % 1, (min(ys) + max(ys)) / 2, min(maximum, max(0, math.floor(math.log2(room))))


def nearby_x(x, center):
    return center + ((x - center + 0.5) % 1 - 0.5)
