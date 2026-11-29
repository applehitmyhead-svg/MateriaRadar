"""Distinguish a dated manufacturing disclosure from an import, quote or matching grade."""
import importlib.util
from pathlib import Path

import pytest

from feedstock.suppliers import directory

spec = importlib.util.spec_from_file_location(
    "epa_domestic_review", Path(__file__).resolve().parents[1] / "scripts/epa_domestic_review.py",
)
epa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(epa)


@pytest.mark.parametrize(("change", "accept"), [
    ({}, True), ({"ACTIVITY": "Both"}, True),
    ({"ACTIVITY": "Import"}, False), ({"2023 DOMESTIC PV": "CBI"}, False),
    ({"2023 DOMESTIC PV": "0"}, False), ({"2023 DOMESTIC PV": "1,2"}, False),
    ({"PCT BYP CODE": "B4"}, False), ({"PCT BYP CODE": ""}, False),
    ({"CHEMICAL ID TYPE": "Accession Number"}, False), ({"CHEMICAL ID": "75-28-5"}, False),
    ({"SITE NAME": "CBI"}, False), ({"CHEM NEVER AT SITE": "Yes"}, False),
])
def test_filing_requires_named_site_and_positive_domestic_manufacture(change, accept):
    row = {"CHEMICAL ID TYPE": "CASRN", "CHEMICAL ID": "106-97-8", "ACTIVITY": "Manufacture",
           "2023 DOMESTIC PV": "1,234", "PCT BYP CODE": "B1", "CHEM NEVER AT SITE": "",
           "STANDARDIZED PARENT COMPANY NAME": "Example", "SITE NAME": "Plant",
           "SITE CITY": "City", "SITE STATE": "TX"}
    assert epa.disclosed(row | change, "106-97-8") is accept


def test_manufacturing_evidence_is_dated_and_not_a_quote_or_capacity():
    data = directory()
    filings = [(p, x) for p in data.by_id.values() for x in p.products if x.basis == "domestic_report"]
    assert filings and all(x.as_of == "2023" and "epa.gov/" in x.source for _, x in filings)
    assert not any(x.key in {"brent", "dubai", "electrolytic_manganese", "ulsd"} for _, x in filings)
    assert not any(c.source == x.source for p, x in filings for c in p.capacities)
    lab = {p.id for p in data.by_product["lab"]}
    normal = {p.id for p in data.by_product["nparaffin"]}
    assert {"labix-co-ltd", "farabi-petrochemicals-group"} <= lab
    assert "labix-co-ltd" not in normal and "farabi-petrochemicals-group" in normal
