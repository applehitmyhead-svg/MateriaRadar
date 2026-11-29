"""Plant-country filters must not turn headquarters or city centres into factory points."""
import io

import pytest

from feedstock import suppliers
from feedstock.app.map_tiles import TileStore
from feedstock.errors import FetchError
from feedstock.supplier_geo import PRECISION, country_name, fit, nearby_x, project, world


def test_plant_filter_uses_all_sites_and_combines_with_search_and_scope():
    directory = suppliers.directory()
    for country in ("US", "TW", "CL"):
        if country != "TW":
            assert "methanex" in {p.id for p in directory.search("methanol", "all", country)}
        for p in directory.search(scope="all", country=country):
            assert any(g.country == country for g in p.plants)
    usa = directory.search("methanex", "major", "US")
    assert len(usa) == 1 and usa[0].id == "methanex"
    assert directory.search("methanex", "major", "TW") == []
    assert all(not p.plants for p in directory.search(scope="all", country="?"))
    assert directory.search(scope="all", country="?")


def test_catalog_covers_every_plant_without_synthetic_site_points():
    catalog = suppliers.directory()
    atlas = world()
    for p in catalog.by_id.values():
        for g in p.plants:
            assert g.country in atlas["countries"] and g.precision in PRECISION
            assert (g.lat is None) == (g.precision in {"country", "unmapped"})
            assert (g.lon is None) == (g.precision in {"country", "unmapped"})
            if g.lat is not None:
                assert suppliers.public_link(g.geo_source)
    assert country_name("TW", "zh-TW") == "台灣"
    assert any(name == "Rotterdam" for name, lat, lon in atlas["ports"])
    assert any(g.precision == "site" for g in catalog.by_id["cpc-taiwan"].plants)
    assert any(g.country == "TW" for g in catalog.by_id["formosa-petrochemical-corporation"].plants)
    assert any(g.precision == "locality" and g.geo_source == "https://www.geonames.org/1848370"
               for p in catalog.by_id.values() for g in p.plants if g.place == "Japan · 四日市")


def test_wrapped_fit_and_projection():
    x, y, z = fit([(10, -179.9), (11, 179.9)], 800, 500)
    assert min(x, 1 - x) < 0.01 and z > 5 and 0 < y < 1
    assert abs(nearby_x(0.99, 0.01) + 0.01) < 1e-9
    assert project(90, 0)[1] == pytest.approx(0, abs=1e-12)
    assert project(-90, 0)[1] == pytest.approx(1, abs=1e-12)


def test_visible_tiles_cache_and_reject_invalid_images(tmp_path, monkeypatch):
    from PIL import Image

    file = io.BytesIO()
    Image.new("RGB", (256, 256), "grey").save(file, "PNG")
    payload = file.getvalue()

    class Reply(io.BytesIO):
        def __init__(self, value):
            super().__init__(value)
            self.headers = {"Cache-Control": "max-age=7200", "ETag": '"tile"'}

    calls = []

    class Server:
        def open(self, req, timeout):
            assert timeout > 0 and req.full_url.startswith("https://tile.openstreetmap.org/")
            assert "MateriaRadar" in req.get_header("User-agent")
            calls.append(req.full_url)
            return Reply(payload if len(calls) == 1 else b"<html>not a tile</html>")

    monkeypatch.setattr("feedstock.app.map_tiles.web_opener", Server)
    tile = TileStore(tmp_path)
    assert tile.fetch(("street", 8, 2, 9)) == payload
    tile.close()
    tile = TileStore(tmp_path)
    assert tile.fetch(("street", 8, 2, 9)) == payload and len(calls) == 1
    with pytest.raises(ValueError):
        tile.fetch(("street", 8, 3, 9))
    with pytest.raises(ValueError):
        tile.fetch(("street", 2, 5, 0))
    def offline(req, timeout):
        raise FetchError("offline")

    monkeypatch.setattr(tile.opener, "open", offline)
    with tile.db:
        tile.db.execute("UPDATE tile SET valid=0")
    assert tile.fetch(("street", 8, 2, 9)) == payload
    with pytest.raises(FetchError):
        tile.fetch(("street", 8, 2, 10))
    tile.close()
