"""Offline evidence filter for the EPA 2024 CDR manufacture/import public CSV (2023 PV)."""
import re
from decimal import Decimal


def positive_volume(raw):
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", raw.strip()):
        return False
    return Decimal(raw.replace(",", "")) > 0


def disclosed(row, cas):
    """Require corroborating activity, actual volume, known nonexclusive byproduct and site."""
    return (
        row["CHEMICAL ID TYPE"] == "CASRN" and row["CHEMICAL ID"] == cas
        and row["ACTIVITY"] in {"Manufacture", "Both"}
        and positive_volume(row["2023 DOMESTIC PV"])
        and row["PCT BYP CODE"] in {"B1", "B2", "B3"}
        and row["CHEM NEVER AT SITE"] != "Yes"
        and all(row[k].strip().upper() not in {"", "CBI", "NKRA", "N/A", "UNKNOWN"}
                for k in ("STANDARDIZED PARENT COMPANY NAME", "SITE NAME", "SITE CITY", "SITE STATE"))
    )
