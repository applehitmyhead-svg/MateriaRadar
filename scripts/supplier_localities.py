"""Find defensible administrative/locality references for remaining named locations only."""
import csv
import io
import re
import unicodedata
import zipfile
from collections import defaultdict

GAZ = "https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html"
# Only names present in the plant's published name/place, including romanisation variants.
EXTRA = {
    "Renxian Chengfeng Resin Factory": ["Xingtai"], "淖毛湖鎮工業園 · 炭化裝置": ["Naomaohu", "Yiwu Xian"],
    "蘭炭廠": ["Shenmu"], "柠条塔工业园区": ["Shenmu"], "Kaohsiung Plant": ["Kaohsiung City"],
    "Bayport acrylic acid facility": ["Bayport"], "Calvert City refrigerant plant": ["Calvert City"],
    "Calvert City PVOH facility": ["Calvert City"], "Tonawanda persulfates plant": ["Tonawanda"],
    "Trainer refinery": ["Trainer"], "Oyster Creek site": ["Oyster Creek"], "Lakota ethanol plant": ["Lakota"],
    "Statesville": ["Statesville"], "Geismar": ["Geismar"], "Beaumont": ["Beaumont"], "Charleston": ["Charleston"],
    "Nanjing site": ["Nanjing Shi"], "Zhanjiang Verbund site": ["Zhanjiang Shi"],
    "Polyether polyols plant": ["Huantai Xian", "Zibo Shi"], "Taloja PA complex": ["Raigad"],
    "Bhiwadi fluorochemicals facility": ["Bhiwadi"], "Mithapur soda ash facility": ["Mithapur"],
    "Dahej manufacturing complex": ["Dahej"], "Kooragang Island": ["Kooragang Island"],
    "Greenbushes mine": ["Greenbushes"], "JFC I": ["Jorf Lasfar"], "JFC II": ["Jorf Lasfar"],
    "JFC IV": ["Jorf Lasfar"], "Obrenovac": ["Obrenovac"], "Stenungsund facility": ["Stenungsund"],
    "Al-Zour Refinery": ["Az Zour", "Az Zawr"], "Medicine Hat": ["Medicine Hat"],
    "Redwater nitrogen plant": ["Redwater"], "Matamoros plant": ["Matamoros"], "Altamira": ["Altamira"],
    "Zhangjiagang": ["Zhangjiagang Shi"], "Anju": ["Anju Qu"], "Shehong": ["Shehong Xian"],
    "Mizushima plant": ["Kurashiki Shi"], "Refinery Unit IV Cilacap": ["Cilacap"], "Ehime": ["Ehime-ken"],
    "Kertih ethanolamines plant": ["Kertih"], "Phenolic resins plant · Rasnov": ["Râșnov"],
    "La Chambre amines plant": ["La Chambre"], "Singapore bio-factory": ["Jurong Island"],
    "Sinochem Huachang · Sinochem Group Co Ltd": ["Meizhou Wan", "Fujian"],
}
# Only choose one populated place within the documented state/region, not the first search result.
def term(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s.casefold()) if not unicodedata.combining(c))
    return s.replace("’", "'").replace("'", "").strip()


def lookup_more(raw, missing, states):
    """Return (coordinates, precision, public evidence) by country/site pair."""
    result = {}
    admin = defaultdict(dict)
    for line in (raw / "admin1.txt").read_text(encoding="utf-8").splitlines():
        code, name, ascii_name, _id = line.split("\t")
        cc, sub = code.split(".", 1)
        for label in (name, ascii_name):
            admin[cc][term(label)] = sub
    groups = defaultdict(list)
    for plant in missing:
        groups[plant["country"]].append(plant)
    for cc, rows in groups.items():
        terms = {}
        terms_needed = set()
        for g in rows:
            key = g["name"], g["place"]
            bits = [v.strip() for v in g["place"].split(",")]
            # Country itself is never a geocoded locality; the last component is the country.
            candidates = EXTRA.get(g["name"], []) + bits[:-1]
            if cc == "US" and len(bits) == 2:
                candidates = EXTRA.get(g["name"], [])
            terms[key] = [term(v) for v in candidates if v]
            terms_needed.update(terms[key])
        if cc == "US":
            idx = defaultdict(list)
            with zipfile.ZipFile(raw / "usplaces.zip") as archive, archive.open(archive.namelist()[0]) as stream:
                for r in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"), delimiter="|"):
                    city = term(re.sub(r" (city|town|village|municipality|borough|CDP)$", "", r["NAME"]))
                    city = city.replace("st.", "saint")
                    idx[r["USPS"], city].append((float(r["INTPTLAT"]), float(r["INTPTLONG"]), "locality", GAZ))
            for key, requested in terms.items():
                bits = [v.strip() for v in key[1].split(",")]
                if len(bits) < 2:
                    continue
                state = states.get(bits[-2], bits[-2].upper())
                for name in requested:
                    hits = idx[state, name.replace("st.", "saint")]
                    if len(hits) == 1:
                        result[cc, *key] = hits[0]
                        break
            continue
        src = raw / (cc + ".zip")
        if not src.is_file():
            continue
        hits = defaultdict(list)
        with zipfile.ZipFile(src) as archive, archive.open(cc + ".txt") as stream:
            for line in io.TextIOWrapper(stream, encoding="utf-8"):
                r = line.rstrip("\n").split("\t")
                if r[6] not in {"P", "A", "T", "H", "L"} or r[7].endswith(("H", "Q")):
                    continue
                # Use present administrative entities, populated places or named physical features.
                if r[6] == "A" and r[7] not in {"ADM1", "ADM2", "ADM3", "ADM4"}:
                    continue
                variants = {term(r[1]), term(r[2])}
                if not variants & terms_needed:
                    continue
                for name in variants & terms_needed:
                    hits[name].append((r[10], r[6], r[7], r[0], float(r[4]), float(r[5])))
        for key, requested in terms.items():
            regions = {admin[cc][t] for t in requested if t in admin[cc]}
            for name in requested:
                pool = [r for r in hits[name] if not regions or r[0] in regions]
                if name in admin[cc]:
                    pool = [r for r in pool if r[2] == "ADM1"]
                if len(pool) != 1:
                    continue
                r = pool[0]
                result[cc, *key] = (r[4], r[5], "region" if r[2] == "ADM1" else "locality",
                                     "https://www.geonames.org/" + r[3])
                break
    return result
