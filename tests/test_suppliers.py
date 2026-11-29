"""Manufacturer navigation must never turn a market benchmark into a producer quote."""
from types import SimpleNamespace

import pytest

from feedstock.suppliers import directory, public_link


def quotation(key, adapter, url, *, observed_key=None):
    series = SimpleNamespace(key=key, name="", english="")
    point = SimpleNamespace(key=observed_key or key, source_type=adapter, source_url=url)
    return SimpleNamespace(series=series, latest=point)


def test_major_directory_and_cross_product_evidence():
    catalog = directory()
    major = catalog.search()
    assert len(major) == len({p.name.casefold() for p in major}) == 200
    assert all(p.plants and p.products and p.capacities and p.website and p.address and p.references for p in major)
    assert {p.id for p in catalog.search(scope="quoted")} == {"chengfeng", "guotai-dacheng"}
    assert "tasco-chemical-corporation" in {p.id for p in catalog.search("甲基乙基酮")}
    assert "tasco-chemical-corporation" in {p.id for p in catalog.search("MEK")}
    assert "methanex" in {p.id for p in catalog.search("Methanex Canada")}
    tasco = catalog.by_id["tasco-chemical-corporation"]
    assert any(c.amount == 120_000 and c.unit == "t/y" and c.year == 2024 for c in tasco.capacities)
    assert any(c.amount == 42_000 and c.unit == "t/day" for c in catalog.by_id["air-liquide"].capacities)
    assert catalog.by_id["sherwin"].capacities[0].display == "40–50 L/day"
    assert catalog.by_id["lg-chem-ltd"].website == "https://www.lgchem.com/"
    assert catalog.by_id["lx-mma-corporation"].website != catalog.by_id["lg-chem-ltd"].website
    assert catalog.by_id["cpc-taiwan"].address_kind == "hq"
    assert catalog.by_id["ecogreen"].address_kind == "business"
    assert not catalog.by_id["chengfeng"].phone
    assert all(public_link(c["url"]) for c in catalog.credits)


@pytest.mark.parametrize("key,adapter,url,expected", [
    ("intl.asia.reference.methanol_methanex", "methanex", "https://www.methanex.com/pricing", "methanex"),
    ("tw.spot.gasoline95_cpc", "cpc_price", "https://vipmbr.cpc.com.tw/mbwebs", "cpc-taiwan"),
    ("tw.event.lpg_industrial_cpc", "cpc_lpg_notice", "https://www.cpc.com.tw/News.aspx", "cpc-taiwan"),
    ("cn.spot.carbon_fiber_t700_12k_guotai", "oilchem_supplier", "https://list.oilchem.net/column-list/articles", "guotai-dacheng"),
    ("cn.spot.phenolic_resin_2123_chengfeng_oilchem", "oilchem_phenolic", "https://list.oilchem.net/column-list/articles", "chengfeng"),
    ("cn.spot.phenolic_resin_2123_chengfeng_sci", "sci99_infolist", "https://ochem.sci99.com/infocolumn/searchInfoList", "chengfeng"),
])
def test_observed_producer_link(key, adapter, url, expected):
    direct, related = directory().for_quote(quotation(key, adapter, url))
    assert direct.id == expected
    assert direct not in related


def test_publisher_seller_and_other_histories_do_not_imply_manufacturer():
    key = "intl.asia.reference.methanol_methanex"
    cases = [
        quotation("kr.trade.methanol", "krcustoms", "https://unipass.customs.go.kr/example"),
        quotation("cn.spot.dcpd_98_chuanheyuan_cb", "chemicalbook_quotes", "https://www.chemicalbook.com/"),
        quotation(key, "methanex", "https://methanex.com.example.org/"),
        quotation(key, "comtrade", "https://www.methanex.com/"),
        quotation(key, "methanex", "https://www.methanex.com/", observed_key="other.key"),
    ]
    for quote in cases:
        assert directory().for_quote(quote)[0] is None
    customs, brokers = cases[:2]
    assert "methanex" in {p.id for p in directory().for_quote(customs)[1]}
    assert "yeochun-ncc-co-ltd" in {p.id for p in directory().for_quote(brokers)[1]}
    customs.latest = None
    assert directory().for_quote(customs)[0] is None


@pytest.mark.parametrize("url", [
    "file:///C:/path", "https://user@internal.example/", "http://127.0.0.1/",
    "https://169.254.169.254/", "https://evil.com\\@example.com/", "https://localhost/",
    "https://example.com:4567/", "javascript:alert(1)",
])
def test_directory_does_not_open_unsafe_links(url):
    assert not public_link(url)

def test_business_contacts_keep_a_product_scope_and_source():
    catalog = directory()
    formosa = catalog.by_id["formosa-plastics-corporation"]
    assert any("林鈞華" in c.name and "PP" in c.products and "北區" in c.region
               and c.email and c.source.startswith("https://www.fpc.com.tw/") for c in formosa.sales_contacts)
    yeochun = catalog.by_id["yeochun-ncc-co-ltd"]
    assert any(c.name == "Choi Gwang-su" and "DCPD" in c.products for c in yeochun.sales_contacts)
    tasco = catalog.by_id["tasco-chemical-corporation"]
    assert any("MEK" in m.purpose and m.source in tasco.references for m in tasco.mailboxes)
    assert not catalog.by_id["chengfeng"].sales_contacts
    assert all(c.source in p.references for p in catalog.by_id.values()
               for c in (*p.mailboxes, *p.sales_contacts))


def test_reverse_directory_preserves_manufacturer_roles():
    catalog = directory()
    assert len(catalog.search(scope="all")) > len(catalog.search(scope="major"))
    assert {p.id for p in catalog.search("Glycerol Monostearate", scope="product")}
    assert "kumho-petrochemical-co-ltd" not in {p.id for p in catalog.by_product["hydrobromic_acid"]}
    assert "lg-chem-ltd" not in {p.id for p in catalog.by_product["sodium_persulfate"]}
    assert "isu-chemical-co-ltd" not in {p.id for p in catalog.by_product["las_surfactant"]}
    series = quotation("kr.trade.ethanol", "customs", "https://unipass.customs.go.kr/").series
    producer = catalog.by_id["absolute-energy-llc"]
    matches = catalog.matching_products(producer, series)
    assert matches and all(p.basis == "capacity" and p.as_of == "2025-12" for p in matches)
    assert all(c.unit == "million US gal/y" for c in producer.capacities)
    assert "dairy-distillery-alliance-llc" not in catalog.by_id
    for key, family in [("kr.customs.liquid_paraffin_export", "white_oil"), ("intl.spot.gasoil_ice", "ulsd")]:
        direct, other = catalog.for_quote(quotation(key, "customs", "https://unipass.customs.go.kr/"))
        assert direct is None and set(p.id for p in other) == {p.id for p in catalog.by_product[family]}
    oil = catalog.by_id["masar-petroleum"]
    assert any(p.key == "oman" and p.basis == "underlying" for p in oil.products)
