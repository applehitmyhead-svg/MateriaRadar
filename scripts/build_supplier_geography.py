"""Offline identity joins. Run from repo root with the referenced public extracts in build/supplier-map/raw."""
import csv
import io
import json
import math
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from openpyxl import load_workbook

RAW = Path("build/supplier-map/raw")
ASSETS = Path("src/feedstock/assets")
ORIGINAL = Path("build/supplier-directory-20261106/public")
EPA = "https://www.epa.gov/chemical-data-reporting/access-cdr-data"
EIA = "https://gispublic.waterboards.ca.gov/portalserver/rest/services/Hosted/Ethanol_Plants_US_EIA/FeatureServer/0"
OXFORD = "https://doi.org/10.5281/zenodo.17866398"


def clean(s):
    return " ".join(str(s or "").split())


def normal(s):
    return unicodedata.normalize("NFKC", clean(s)).casefold()


def xy(lat, lon):
    try:
        a, b = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if math.isfinite(a) and math.isfinite(b) and -85 <= a <= 85 and -180 <= b <= 180 and (a or b):
        return (round(a, 6), round(b, 6))


def unique(items):
    values = set(items)
    return next(iter(values)) if len(values) == 1 else None


def write(name, obj):
    (ASSETS / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build():
    raw_countries = json.loads((RAW / "countries.json").read_bytes())["features"]
    countries, aliases, land = {}, {}, []
    for feature in raw_countries:
        p = feature["properties"]
        cc = p["ISO_A2_EH"]
        poly = feature["geometry"]
        polygons = poly["coordinates"] if poly["type"] == "MultiPolygon" else [poly["coordinates"]]
        # Generalized overview only. Roads and boundaries at street scale come from live tiles.
        for polygon in polygons:
            land.append([[round(x, 2), round(y, 2)] for x, y in polygon[0]])
        if cc == "-99":
            continue
        countries[cc] = {"names": [p[k] or p["NAME_EN"] for k in ("NAME_ZHT", "NAME_EN", "NAME_JA", "NAME_KO")],
                         "center": [p["LABEL_Y"], p["LABEL_X"]], "rank": p["LABELRANK"]}
        for k in ("NAME_EN", "ADMIN", "NAME_LONG", "NAME_ZHT", "NAME"):
            aliases[normal(p[k])] = cc
    for line in (RAW / "country.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            cols = line.split("\t")
            aliases[normal(cols[4])] = cols[0]
    aliases.update({normal(k): v for k, v in {
        "USA": "US", "United States of America": "US", "UAE": "AE", "UK": "GB", "UK North Sea": "GB",
        "Western Australia": "AU", "Russian Federation": "RU", "Iran (Islamic Republic of)": "IR",
        "Republic of Korea": "KR", "Korea, Republic of": "KR", "Czech Republic": "CZ", "Türkiye": "TR",
        "Trinidad & Tobago": "TT", "Viet Nam": "VN", "Taiwan, Province of China": "TW",
    }.items()})
    aliases.pop("", None)
    # Microstates / small islands are not all present at Natural Earth 1:110m.
    countries["SG"] = {"names": ["新加坡", "Singapore", "シンガポール", "싱가포르"], "center": [1.35, 103.82], "rank": 5}
    countries["TW"]["names"][0] = "台灣"
    countries["US"]["names"][0] = "美國"

    def country(place, source):
        if source.startswith("https://piat.org.tw/"):
            return "TW"
        if "中國" in place or "中国" in place:
            return "CN"
        val = normal(place)
        for label in sorted(aliases, key=len, reverse=True):
            if val == label or val.endswith(", " + label) or val.startswith(label + " · "):
                return aliases[label]
        return ""

    gaz = defaultdict(set)
    needs = set()
    def candidates(v, cc):
        place = v["place"]
        parts = [x.strip() for x in place.split(",")]
        if cc == "TW" and " · " not in place:
            # Use explicit district/town, then the city (never the street as a city).
            parts = re.findall(r"([^縣市區鄉鎮村里0-9 ]{2,4})[區鄉鎮]", place) + re.findall(r"([^0-9 ]{2,3})市", place)
        elif place.startswith("Japan · "):
            parts = [re.split(r"[\s（(]", place.split(" · ", 1)[1])[0]]
        elif place.startswith("South Korea · "):
            parts = [p.strip().removeprefix("South Korea · ") for p in reversed(parts)]
            parts = [p for p in parts if not re.search(r"\d|-(?:ro|gil|gu|gun)$", p, re.I)]
        elif cc == "CN" and ("中國" in place or "中国" in place):
            parts = [p for p in ("惠州", "哈密", "寧波", "神木", "克拉瑪依", "江门") if p in place]
        else:
            # First component must be the locality, not a state, country or general region.
            parts = [parts[0]] if len(parts) > 1 else []
            if cc == "US" and len(place.split(",")) < 3:
                parts = []
        return [normal(p) for p in parts if normal(p) not in aliases and len(p) >= 2]

    with open(ASSETS / "suppliers.json", encoding="utf-8") as stream:
        data = json.load(stream)
    for row in data["producers"]:
        for v in row["plants"]:
            cc = country(v["place"], v["source"])
            for term in candidates(v, cc):
                needs.add((cc, term))
    with zipfile.ZipFile(RAW / "cities.zip") as archive, archive.open("cities500.txt") as stream:
        for line in io.TextIOWrapper(stream, encoding="utf-8"):
            r = line.rstrip("\n").split("\t")
            if r[6] != "P" or r[7] in {"PPLH", "PPLQ", "PPLX"}:
                continue
            for label in (r[1], r[2], *r[3].split(",")):
                key = r[8], normal(label)
                if key in needs:
                    gaz[key].add((r[10], r[0], float(r[4]), float(r[5])))
    ox, gem, epa, ethanol = defaultdict(set), defaultdict(set), defaultdict(set), defaultdict(set)
    it = load_workbook(ORIGINAL / "oxford.xlsx", read_only=True, data_only=True).active.values
    cols = next(it)
    for values in it:
        r = dict(zip(cols, values, strict=True))
        coord = xy(r["latitude"], r["longitude"])
        if r["status"] != "Operating" or not coord:
            continue
        place = ", ".join(clean(r[k]) for k in ("city", "state", "country") if clean(r[k]).lower() not in {"", "unknown"})
        key = clean(r["plant_name"]) + " · " + clean(r["operator_name"]), place
        ox[key].add((*coord, "site" if r["accuracy"] == "Exact" else "reported", OXFORD))
    for feature in json.loads((ORIGINAL / "gchi2025.geojson").read_bytes())["features"]:
        p = feature["properties"]
        coord = xy(p["Latitude"], p["Longitude"])
        if p["status"] == "operating" and coord:
            gem[p["url"], p["name"], p["location-display"]].add((*coord, "reported", p["url"]))
    with zipfile.ZipFile("build/product-producer-review-20261106/epa-cdr.zip") as archive, archive.open(
        "2024 CDR Manufacture-Import Information.csv") as raw:
        for r in csv.DictReader(io.TextIOWrapper(raw, encoding="cp1252", errors="replace")):
            coord = xy(r["SITE LATITUDE"], r["SITE LONGITUDE"])
            if coord:
                key = tuple(normal(r[k]) for k in ("SITE NAME", "SITE CITY", "SITE STATE"))
                epa[key].add((*coord, "reported", EPA))
    states = dict(zip(['Alabama', 'Alaska', 'Arizona', 'Arkansas', 'California', 'Colorado', 'Connecticut', 'Delaware', 'Florida', 'Georgia', 'Hawaii', 'Idaho', 'Illinois', 'Indiana', 'Iowa', 'Kansas', 'Kentucky', 'Louisiana', 'Maine', 'Maryland', 'Massachusetts', 'Michigan', 'Minnesota', 'Mississippi', 'Missouri', 'Montana', 'Nebraska', 'Nevada', 'New Hampshire', 'New Jersey', 'New Mexico', 'New York', 'North Carolina', 'North Dakota', 'Ohio', 'Oklahoma', 'Oregon', 'Pennsylvania', 'Rhode Island', 'South Carolina', 'South Dakota', 'Tennessee', 'Texas', 'Utah', 'Vermont', 'Virginia', 'Washington', 'West Virginia', 'Wisconsin', 'Wyoming'],
                      ['AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA', 'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD', 'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ', 'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC', 'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY'], strict=True))
    def company(s):
        return re.sub(r"(?:llc|inc|corporation|corp|ltd)$", "", re.sub(r"[^a-z0-9]", "", normal(s)))
    for feat in json.loads((RAW / "ca.json").read_bytes())["features"]:
        r = feat["attributes"]
        coord = xy(r["latitude"], r["longitude"])
        if coord:
            ethanol[company(r["company"]), normal(r["site_name"]), states.get(r["state"])].add((*coord, "reported", EIA))

    admins = defaultdict(set)
    for cc in ("JP", "TW", "KR"):
        with zipfile.ZipFile(RAW / (cc + ".zip")) as archive, archive.open(cc + ".txt") as stream:
            for line in io.TextIOWrapper(stream, encoding="utf-8"):
                r = line.rstrip("\n").split("\t")
                if r[6] != "A" or r[7] not in {"ADM1", "ADM2", "ADM3"}:
                    continue
                rec = (float(r[4]), float(r[5]), "region" if r[7] == "ADM1" else "locality",
                       "https://www.geonames.org/" + r[0])
                for alias in (r[1], r[2], *r[3].split(",")):
                    if alias:
                        admins[cc, normal(alias)].add(rec)

    def admin_location(cc, place):
        labels = []
        if cc == "TW":
            # Exact district name with administrative suffix. City-only is coarser.
            labels = re.findall(r"([^縣市區鄉鎮村里0-9 ]{2,3}[區鄉鎮])", place)
            labels += re.findall(r"([^縣市區0-9 ]{2,3}[縣市])", place)
            labels = [x.replace("台", "臺") for x in labels] + labels
        if cc == "KR":
            labels = [x.strip().removeprefix("South Korea · ") for x in place.split(",")]
            labels = [x for x in labels if x.endswith(("-si", "-gun"))] + labels[-2:]
        if cc == "JP" and place.startswith("Japan · "):
            token = re.split(r"[\s（(]", place.split(" · ", 1)[1])[0].removesuffix("製油所").removesuffix("製造所")
            # The prefecture is safer when the industrial locality spans municipalities.
            known = {"水島": "倉敷市", "五井": "市原市", "姉崎": "市原市", "姉崎・袖ヶ浦": "千葉県",
                     "鹿島": "茨城県", "麻里布": "山口県", "戸畑": "北九州市", "徳山": "周南市",
                     "岩国大竹": "", "根岸": "横浜市", "茨城": "茨城県", "愛知": "愛知県",
                     "三重": "三重県", "千葉": "千葉県", "岡山": "岡山県", "大阪": "大阪府",
                     "福岡": "福岡県", "富山": "富山県", "大分": "大分県", "広島": "広島県",
                     "新潟": "新潟県"}
            labels = [known.get(token, token + "市")]
        for label in labels:
            if point := unique(admins[cc, normal(label)]):
                return point
        return None

    def corporate_site(row, v):
        if row["id"] == "sasol-limited" and "Secunda" in v["name"] and v["country"] == "ZA":
            return -26.591473, 29.182617, "reported", "https://www.gem.wiki/Sasol_Secunda_chemical_plant"
        if v["name"] == "Fateh field" and v["country"] == "AE" and "dubaipetroleum.ae" in v["source"]:
            # Offshore terminal reference inside the field; not an individual well/field centroid.
            return 25.586528, 54.429917, "reported", "https://memac-rsa.org/en/member_states_profile_uae"
        return None

    counts = Counter()
    unresolved = []
    for row in data["producers"]:
        for v in row["plants"]:
            if v.get("reviewed_on"):
                counts[v["precision"]] += 1
                continue
            key = v["name"], v["place"]
            cc = country(v["place"], v["source"])
            point = None
            if v["source"] == OXFORD:
                point = unique(ox[key])
            elif "www.gem.wiki/" in v["source"]:
                point = unique(gem[v["source"], *key])
            parts = [p.strip() for p in v["place"].split(",")]
            if cc == "US" and len(parts) == 3:
                city, state = parts[:2]
                if v["source"] == EPA:
                    point = unique(epa[normal(v["name"]), normal(city), normal(state)])
                elif v["source"].startswith("https://ethanolrfa.org/"):
                    point = unique(ethanol[company(v["name"].split(" · ")[0]), normal(city), state])
            v["country"] = cc
            point = point or corporate_site(row, v) or admin_location(cc, v["place"])
            if not point and not (cc == "JP" and v["place"].startswith("Japan · ")):
                for term in candidates(v, cc):
                    hits = gaz[cc, term]
                    if cc == "US" and len(parts) >= 3:
                        hits = [h for h in hits if h[0] == states.get(parts[-2], parts[-2].upper())]
                    hit = unique(hits)
                    if hit:
                        _, gid, lat, lon = hit
                        point = (lat, lon, "locality", "https://www.geonames.org/" + gid)
                        break
            if not cc or cc not in countries:
                raise ValueError(("Unclassified country", cc, key))
            v["country"] = cc
            if point:
                v["lat"], v["lon"], v["precision"], v["geo_source"] = point
            else:
                for k in ("lat", "lon", "geo_source"):
                    v.pop(k, None)
                v["precision"] = "country"
                unresolved.append([row["id"], *key, cc])
            counts[v["precision"]] += 1
    from supplier_localities import lookup_more

    missing = [v for p in data["producers"] for v in p["plants"] if v["precision"] == "country" and not v.get("reviewed_on")]
    extra = lookup_more(RAW, missing, states)
    for v in missing:
        if pt := extra.get((v["country"], v["name"], v["place"])):
            v["lat"], v["lon"], v["precision"], v["geo_source"] = pt
            counts["country"] -= 1
            counts[v["precision"]] += 1
    unresolved = [a for a in unresolved if (a[3], a[1], a[2]) not in extra]
    by_site = {(p["id"], v["name"], v["place"], v["country"]): v for p in data["producers"] for v in p["plants"]}
    for fix in json.loads(Path(__file__).with_name("supplier_geo_review.json").read_bytes()):
        key = fix["producer"], fix["plant"], fix["place"], fix["country"]
        plant = by_site[key]
        counts[plant["precision"]] -= 1
        for k in ("lat", "lon", "precision", "geo_source"):
            plant[k] = fix[k]
        counts[plant["precision"]] += 1
    unresolved = [list(k) for k, plant in by_site.items() if plant["precision"] == "country"]
    credits = {c["url"]: c for c in data["credits"]}
    for desc, url in (
        ("GeoNames · matching localities and administrative centres (CC BY 4.0), not surveyed plant positions.", "https://www.geonames.org/export/"),
        ("Natural Earth · public-domain generalized world geography, labels and ports.", "https://www.naturalearthdata.com/"),
        ("U.S. EIA · approximate ethanol plant locations, 2021 (California Water Boards copy).", EIA),
        ("U.S. Census Bureau · 2025 Gazetteer Files, place reference points only.", "https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html"),
    ):
        credits[url] = {"label": desc, "url": url}
    data["credits"] = list(credits.values())
    ports = [[p["properties"]["name"], *reversed(p["geometry"]["coordinates"])]
             for p in json.loads((RAW / "ports_sample.geojson").read_bytes())["features"]]
    write("supplier-world.json", {"countries": countries, "land": land, "ports": ports})
    (ASSETS / "suppliers.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (RAW.parent / "coarse-records.json").write_text(json.dumps(unresolved, ensure_ascii=False, indent=2))
    print(counts, len(ports), "named ports")


if __name__ == "__main__":
    build()
