"""Full commodity captions and conventional short labels, never price identities.

The registry describes presentation only. Series keys, grades, parser input names,
quote conditions and history-fill decisions remain authoritative elsewhere.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .product_names import source_free_name

NAME_REFERENCE_URLS = {
    "petrochem": (
        "https://www.npc.com.tw/j2npc/zhcn/prod/Chemicals/Alcohols/Monoethylene%20Glycol",
        "https://chemicals.basf.com/global/en/Monomers/isocyanates-and-polyols",
        "https://www.eastman.com/HiResImages/Eastman_Eastar6763_APET_Whitepaper_v1.pdf",
    ),
    "grease": (
        "https://bepi.mpob.gov.my/images/overview/Overview2022.pdf",
        "https://www.petronas.com/pcg/sites/default/files/2024-10/PDS%20NP-10.pdf",
    ),
    "fertilizer": (
        "https://documents.worldbank.org/curated/en/226981468744342156/pdf/multi0page.pdf",
    ),
}


@dataclass(frozen=True)
class CommodityName:
    chinese: str
    english: str
    abbreviation: str


# Prefer an established trade abbreviation; otherwise use the chemical formula
# or an existing short English commodity name rather than inventing an acronym.
_NAMES = {
    "carbon_fiber": ("碳纖維", "Carbon Fiber", "CF"),
    "dcpd": ("雙環戊二烯", "Dicyclopentadiene", "DCPD"),
    "acidified_oil": ("酸化油", "Acidified Oil", "AO"),
    "abs": ("丙烯腈－丁二烯－苯乙烯共聚樹脂", "Acrylonitrile Butadiene Styrene Resin", "ABS"),
    "acetic_acid": ("醋酸", "Acetic Acid", "AcOH"),
    "acetic_anhydride": ("醋酸酐", "Acetic Anhydride", "Ac2O"),
    "acetone": ("丙酮", "Acetone", "Acetone"),
    "acetylene": ("乙炔", "Acetylene", "C2H2"),
    "acn_an": ("丙烯腈", "Acrylonitrile", "AN"),
    "acrylic_acid": ("丙烯酸", "Acrylic Acid", "AA"),
    "activated_carbon": ("活性炭", "Activated Carbon", "AC"),
    "adipic_acid": ("己二酸", "Adipic Acid", "ADA"),
    "alkylate": ("烷基化油", "Alkylate Oil", "Alkylate"),
    "allyl_chloride": ("氯丙烯", "Allyl Chloride", "AC"),
    "aluminum_fluoride": ("氟化鋁", "Aluminum Fluoride", "AlF3"),
    "am": ("丙烯醯胺", "Acrylamide", "AM"),
    "ammonia": ("液氨", "Liquid Ammonia", "NH3"),
    "ammonium_bicarbonate": ("碳酸氫銨", "Ammonium Bicarbonate", "NH4HCO3"),
    "ammonium_chloride": ("氯化銨", "Ammonium Chloride", "NH4Cl"),
    "ammonium_nitrate": ("硝酸銨", "Ammonium Nitrate", "NH4NO3"),
    "ammonium_persulfate": ("過硫酸銨", "Ammonium Persulfate", "APS"),
    "ammonium_sulfate": ("硫酸銨", "Ammonium Sulfate", "AS"),
    "aniline": ("苯胺", "Aniline", "ANI"),
    "anthracene_oil": ("蒽油", "Anthracene Oil", "Anthracene Oil"),
    "anthracite": ("無煙煤", "Anthracite", "Anthracite"),
    "asphalt": ("石油瀝青", "Asphalt", "Bitumen"),
    "ba": ("丙烯酸丁酯", "Butyl Acrylate", "BA"),
    "bac": ("醋酸丁酯", "Butyl Acetate", "BAC"),
    "base_oil": ("基礎油", "Base Oil", "Base Oil"),
    "bd": ("丁二烯", "Butadiene", "BD"),
    "bdo": ("1,4-丁二醇", "1,4-Butanediol", "BDO"),
    "benzene": ("苯", "Benzene", "BZ"),
    "borax": ("硼砂", "Borax", "Borax"),
    "bpa": ("雙酚 A", "Bisphenol A", "BPA"),
    "br": ("聚丁二烯橡膠", "Polybutadiene Rubber", "BR"),
    "brent": ("布蘭特原油", "Brent Crude Oil", "Brent"),
    "bromine": ("溴", "Bromine", "Br2"),
    "bromobutane": ("1-溴丁烷", "1-Bromobutane", "1-Bromobutane"),
    "bunker": ("船用燃料油", "Bunker Fuel Oil", "Bunker Fuel"),
    "butane": ("丁烷", "Butane", "C4H10"),
    "butyl_rubber": ("丁基橡膠", "Butyl Rubber", "IIR"),
    "c5_petroleum_resin": ("碳五石油樹脂", "C5 Petroleum Resin", "C5 Resin"),
    "calcium_carbide": ("碳化鈣", "Calcium Carbide", "CaC2"),
    "calcium_chloride": ("氯化鈣", "Calcium Chloride", "CaCl2"),
    "calcium_hydroxide": ("氫氧化鈣", "Calcium Hydroxide", "Ca(OH)2"),
    "carbolic_oil": ("酚油", "Carbolic Oil", "Carbolic Oil"),
    "carbon_black": ("炭黑", "Carbon Black", "CB"),
    "carbon_dioxide": ("二氧化碳", "Carbon Dioxide", "CO2"),
    "caustic_soda": ("氫氧化鈉", "Sodium Hydroxide", "NaOH"),
    "chloroacetic_acid": ("氯乙酸", "Chloroacetic Acid", "MCAA"),
    "chlorinated_paraffin": ("氯化石蠟", "Chlorinated Paraffin", "CP"),
    "chlorobenzene": ("氯苯", "Chlorobenzene", "MCB"),
    "chloroform": ("三氯甲烷", "Chloroform", "TCM"),
    "chloroprene_rubber": ("氯丁二烯橡膠", "Chloroprene Rubber", "CR"),
    "coal_tar_pitch": ("煤焦油瀝青", "Coal Tar Pitch", "CTP"),
    "cobalt": ("鈷", "Cobalt", "Co"),
    "coconut_oil": ("椰子油", "Coconut Oil", "CNO"),
    "coking_coal": ("煉焦煤", "Coking Coal", "Coking Coal"),
    "coke": ("焦炭", "Coke", "Coke"),
    "compound_fertilizer": ("氮磷鉀複合肥料", "Nitrogen Phosphorus Potassium Compound Fertilizer", "NPK"),
    "copper_sulfate": ("硫酸銅", "Copper Sulfate", "CuSO4"),
    "copra": ("椰乾", "Copra", "Copra"),
    "cpl": ("己內醯胺", "Caprolactam", "CPL"),
    "cpo": ("粗棕櫚油", "Crude Palm Oil", "CPO"),
    "cpko": ("粗棕櫚仁油", "Crude Palm Kernel Oil", "CPKO"),
    "crude": ("原油", "Crude Oil", "Crude Oil"),
    "crude_benzene": ("粗苯", "Crude Benzene", "Crude Benzene"),
    "crude_glycerin": ("粗甘油", "Crude Glycerin", "Crude Glycerin"),
    "cryolite": ("冰晶石", "Cryolite", "Na3AlF6"),
    "cyclohexane": ("環己烷", "Cyclohexane", "CH"),
    "cyclohexanone": ("環己酮", "Cyclohexanone", "Anone"),
    "cyclohexylamine": ("環己胺", "Cyclohexylamine", "CHA"),
    "daa": ("二丙酮醇", "Diacetone Alcohol", "DAA"),
    "dap": ("磷酸二銨", "Diammonium Phosphate", "DAP"),
    "dbp": ("鄰苯二甲酸二丁酯", "Dibutyl Phthalate", "DBP"),
    "dcm": ("二氯甲烷", "Dichloromethane", "DCM"),
    "dcp": ("磷酸氫鈣", "Dicalcium Phosphate", "DCP"),
    "dea": ("二乙醇胺", "Diethanolamine", "DEA"),
    "deg": ("二乙二醇", "Diethylene Glycol", "DEG"),
    "diatomite": ("矽藻土", "Diatomite", "Diatomite"),
    "dichloropropane": ("二氯丙烷", "Dichloropropane", "Dichloropropane"),
    "diesel": ("柴油", "Diesel", "Diesel"),
    "dinp": ("鄰苯二甲酸二異壬酯", "Diisononyl Phthalate", "DINP"),
    "dipa": ("二異丙胺", "Diisopropylamine", "DIPA"),
    "dmac": ("N,N-二甲基乙醯胺", "N,N-Dimethylacetamide", "DMAc"),
    "dmf": ("N,N-二甲基甲醯胺", "N,N-Dimethylformamide", "DMF"),
    "dme": ("二甲醚", "Dimethyl Ether", "DME"),
    "dop": ("鄰苯二甲酸二辛酯", "Dioctyl Phthalate", "DOP"),
    "dos": ("癸二酸二辛酯", "Dioctyl Sebacate", "DOS"),
    "dotp": ("對苯二甲酸二辛酯", "Dioctyl Terephthalate", "DOTP"),
    "dpg": ("二丙二醇", "Dipropylene Glycol", "DPG"),
    "dubai": ("杜拜原油", "Dubai Crude Oil", "Dubai"),
    "ea": ("醋酸乙酯", "Ethyl Acetate", "EA"),
    "ech": ("環氧氯丙烷", "Epichlorohydrin", "ECH"),
    "edc": ("1,2-二氯乙烷", "Ethylene Dichloride", "EDC"),
    "electrolytic_manganese": ("電解錳", "Electrolytic Manganese", "EMM"),
    "eo": ("環氧乙烷", "Ethylene Oxide", "EO"),
    "epoxy_resin": ("環氧樹脂", "Epoxy Resin", "EP"),
    "eps": ("可發性聚苯乙烯", "Expandable Polystyrene", "EPS"),
    "esbo": ("環氧大豆油", "Epoxidized Soybean Oil", "ESBO"),
    "ethane": ("乙烷", "Ethane", "C2H6"),
    "ethanol": ("乙醇", "Ethanol", "EtOH"),
    "ethylene": ("乙烯", "Ethylene", "C2H4"),
    "eva": ("乙烯－醋酸乙烯酯共聚樹脂", "Ethylene Vinyl Acetate Copolymer", "EVA"),
    "fatty_alcohol": ("脂肪醇", "Fatty Alcohol", "FA"),
    "fatty_amine": ("脂肪胺", "Fatty Amine", "Fatty Amine"),
    "fluorite": ("螢石", "Fluorite", "CaF2"),
    "formaldehyde": ("甲醛", "Formaldehyde", "HCHO"),
    "formic_acid": ("甲酸", "Formic Acid", "HCOOH"),
    "fuel_oil": ("燃料油", "Fuel Oil", "FO"),
    "fumaric_acid": ("反丁烯二酸", "Fumaric Acid", "Fumaric Acid"),
    "gasoline": ("汽油", "Gasoline", "Gasoline"),
    "gbl": ("γ-丁內酯", "Gamma-Butyrolactone", "GBL"),
    "glass": ("浮法玻璃", "Float Glass", "Float Glass"),
    "glycerin": ("甘油", "Glycerin", "Glycerin"),
    "glycerol": ("精製甘油", "Refined Glycerol", "Glycerol"),
    "gms": ("單硬脂酸甘油酯", "Glycerol Monostearate", "GMS"),
    "glycol_ether_eb": ("乙二醇單丁醚", "Ethylene Glycol Monobutyl Ether", "EB"),
    "glycol_ether_deb": ("二乙二醇單丁醚", "Diethylene Glycol Monobutyl Ether", "DEB"),
    "glyphosate": ("草甘膦", "Glyphosate", "Glyphosate"),
    "groundnut_oil": ("花生油", "Groundnut Oil", "GNO"),
    "hdpe": ("高密度聚乙烯", "High-Density Polyethylene", "HDPE"),
    "heavy_benzol": ("重苯", "Heavy Benzol", "Heavy Benzol"),
    "hema": ("甲基丙烯酸羥乙酯", "2-Hydroxyethyl Methacrylate", "HEMA"),
    "hexamine": ("六亞甲基四胺", "Hexamethylenetetramine", "HMTA"),
    "ht_coal_tar": ("高溫煤焦油", "High-Temperature Coal Tar", "HTCT"),
    "hydrobromic_acid": ("氫溴酸", "Hydrobromic Acid", "HBr"),
    "hydrochloric_acid": ("鹽酸", "Hydrochloric Acid", "HCl"),
    "hydrofluoric_acid": ("氫氟酸", "Hydrofluoric Acid", "HF"),
    "hydrogen_peroxide": ("過氧化氫", "Hydrogen Peroxide", "H2O2"),
    "hydrogenated_benzene": ("加氫苯", "Hydrogenated Benzene", "Hydrogenated Benzene"),
    "hydrogenated_palm": ("氫化棕櫚油", "Hydrogenated Palm Oil", "HPO"),
    "industrial_naphthalene": ("工業萘", "Industrial Naphthalene", "Naphthalene"),
    "iodine": ("碘", "Iodine", "I2"),
    "ipa": ("異丙醇", "Isopropanol", "IPA"),
    "ipac": ("醋酸異丙酯", "Isopropyl Acetate", "IPAC"),
    "iron_phosphate": ("磷酸鐵", "Iron Phosphate", "FePO4"),
    "isobutane": ("異丁烷", "Isobutane", "i-C4H10"),
    "isobutylene": ("異丁烯", "Isobutylene", "IB"),
    "isobutyraldehyde": ("異丁醛", "Isobutyraldehyde", "IBA"),
    "isobutyric_acid": ("異丁酸", "Isobutyric Acid", "Isobutyric Acid"),
    "isophorone": ("異佛爾酮", "Isophorone", "IP"),
    "isoprene_rubber": ("聚異戊二烯橡膠", "Polyisoprene Rubber", "IR"),
    "jet_kerosene": ("航空煤油", "Jet Fuel", "Jet Fuel"),
    "lab": ("直鏈烷基苯", "Linear Alkylbenzene", "LAB"),
    "las_surfactant": ("直鏈烷基苯磺酸鹽", "Linear Alkylbenzene Sulfonate", "LAS"),
    "aes_surfactant": ("脂肪醇聚氧乙烯醚硫酸鹽", "Alcohol Ether Sulfate", "AES"),
    "lauric_acid": ("月桂酸", "Lauric Acid", "LA"),
    "lco": ("鈷酸鋰", "Lithium Cobalt Oxide", "LCO"),
    "ldpe": ("低密度聚乙烯", "Low-Density Polyethylene", "LDPE"),
    "lfp": ("磷酸鐵鋰", "Lithium Iron Phosphate", "LFP"),
    "light_oil": ("輕油", "Light Oil", "Light Oil"),
    "liquid_chlorine": ("液氯", "Liquid Chlorine", "Cl2"),
    "lithium_carbonate": ("碳酸鋰", "Lithium Carbonate", "Li2CO3"),
    "lithium_hydroxide": ("氫氧化鋰", "Lithium Hydroxide", "LiOH"),
    "lldpe": ("線性低密度聚乙烯", "Linear Low-Density Polyethylene", "LLDPE"),
    "lmo": ("錳酸鋰", "Lithium Manganese Oxide", "LMO"),
    "lng": ("液化天然氣", "Liquefied Natural Gas", "LNG"),
    "lpg": ("液化石油氣", "Liquefied Petroleum Gas", "LPG"),
    "lsfo": ("低硫燃料油", "Low-Sulfur Fuel Oil", "LSFO"),
    "ma": ("順丁烯二酸酐", "Maleic Anhydride", "MA"),
    "maa": ("甲基丙烯酸", "Methacrylic Acid", "MAA"),
    "map": ("磷酸一銨", "Monoammonium Phosphate", "MAP"),
    "mdi": ("二苯基甲烷二異氰酸酯", "Diphenylmethane Diisocyanate", "MDI"),
    "mea": ("一乙醇胺", "Monoethanolamine", "MEA"),
    "meg": ("乙二醇", "Monoethylene Glycol", "MEG"),
    "mek": ("甲基乙基酮", "Methyl Ethyl Ketone", "MEK"),
    "melamine": ("三聚氰胺", "Melamine", "Melamine"),
    "metal_silicon": ("金屬矽", "Metal Silicon", "Si"),
    "methanol": ("甲醇", "Methanol", "MeOH"),
    "methylal": ("二甲氧基甲烷", "Dimethoxymethane", "DMM"),
    "mibk": ("甲基異丁基酮", "Methyl Isobutyl Ketone", "MIBK"),
    "microwax": ("微晶蠟", "Microcrystalline Wax", "MCW"),
    "mixed_xylene": ("混合二甲苯", "Mixed Xylenes", "MX"),
    "mma": ("甲基丙烯酸甲酯", "Methyl Methacrylate", "MMA"),
    "mt_coal_tar": ("中溫煤焦油", "Medium-Temperature Coal Tar", "MTCT"),
    "mtbe": ("甲基叔丁基醚", "Methyl Tertiary Butyl Ether", "MTBE"),
    "mx": ("間二甲苯", "Meta-Xylene", "m-Xylene"),
    "n_butane": ("正丁烷", "n-Butane", "n-C4H10"),
    "n_butanol": ("正丁醇", "n-Butanol", "NBA"),
    "n_heptane": ("正庚烷", "n-Heptane", "n-Heptane"),
    "n_hexane": ("正己烷", "n-Hexane", "n-Hexane"),
    "n_propanol": ("正丙醇", "n-Propanol", "NPA"),
    "naphtol": ("2-萘酚", "2-Naphthol", "2-Naphthol"),
    "naphtha": ("石腦油", "Naphtha", "Naphtha"),
    "natgas": ("天然氣", "Natural Gas", "NG"),
    "natural_latex": ("天然乳膠", "Natural Latex", "NR Latex"),
    "ncm": ("鋰鎳鈷錳氧化物正極材料", "Lithium Nickel Cobalt Manganese Oxide", "NCM"),
    "nbr": ("丙烯腈－丁二烯橡膠", "Nitrile-Butadiene Rubber", "NBR"),
    "nickel": ("鎳", "Nickel", "Ni"),
    "nitric_acid": ("硝酸", "Nitric Acid", "HNO3"),
    "nitrogen": ("氮氣", "Nitrogen", "N2"),
    "nmp": ("N-甲基吡咯烷酮", "N-Methyl-2-Pyrrolidone", "NMP"),
    "np10": ("壬基酚聚氧乙烯醚", "Nonylphenol Ethoxylate", "NP-10"),
    "nparaffin": ("正構烷烴", "Normal Paraffin", "n-Paraffin"),
    "npg": ("新戊二醇", "Neopentyl Glycol", "NPG"),
    "nr": ("天然橡膠", "Natural Rubber", "NR"),
    "oleic_acid": ("油酸", "Oleic Acid", "OA"),
    "oman": ("阿曼原油", "Oman Crude Oil", "Oman"),
    "ox": ("鄰二甲苯", "Ortho-Xylene", "OX"),
    "oxygen": ("氧氣", "Oxygen", "O2"),
    "pa": ("鄰苯二甲酸酐", "Phthalic Anhydride", "PA"),
    "pa6": ("聚醯胺 6", "Polyamide 6", "PA6"),
    "pa66": ("聚醯胺 66", "Polyamide 66", "PA66"),
    "pac": ("聚合氯化鋁", "Polyaluminum Chloride", "PAC"),
    "palm_fatty_acid": ("棕櫚脂肪酸", "Palm Fatty Acid", "PFA"),
    "palm_oil": ("棕櫚油", "Palm Oil", "PO"),
    "palm_stearin": ("棕櫚硬脂", "Palm Stearin", "Palm Stearin"),
    "palmitic_acid": ("棕櫚酸", "Palmitic Acid", "Palmitic Acid"),
    "pam": ("聚丙烯醯胺", "Polyacrylamide", "PAM"),
    "paraffin_wax": ("石蠟", "Paraffin Wax", "PW"),
    "paraformaldehyde": ("多聚甲醛", "Paraformaldehyde", "PFA"),
    "pbat": ("聚己二酸／對苯二甲酸丁二醇酯", "Polybutylene Adipate Terephthalate", "PBAT"),
    "pbt": ("聚對苯二甲酸丁二醇酯", "Polybutylene Terephthalate", "PBT"),
    "pc": ("聚碳酸酯", "Polycarbonate", "PC"),
    "pentaerythritol": ("季戊四醇", "Pentaerythritol", "PER"),
    "pet": ("聚對苯二甲酸乙二醇酯", "Polyethylene Terephthalate", "PET"),
    "petg": ("乙二醇改質聚對苯二甲酸乙二醇酯", "Polyethylene Terephthalate, Glycol-Modified", "PETG"),
    "petroleum_coke": ("石油焦", "Petroleum Coke", "Petcoke"),
    "petroleum_ether": ("石油醚", "Petroleum Ether", "Petroleum Ether"),
    "pfad": ("棕櫚脂肪酸蒸餾物", "Palm Fatty Acid Distillate", "PFAD"),
    "pg": ("丙二醇", "Propylene Glycol", "PG"),
    "phenol": ("苯酚", "Phenol", "Phenol"),
    "phenolic_resin": ("酚醛樹脂", "Phenolic Resin", "PF"),
    "phosphate_rock": ("磷礦石", "Phosphate Rock", "Phosphate Rock"),
    "phosphoric_acid": ("磷酸", "Phosphoric Acid", "H3PO4"),
    "phosphorus_pentachloride": ("五氯化磷", "Phosphorus Pentachloride", "PCl5"),
    "phosphorus_trichloride": ("三氯化磷", "Phosphorus Trichloride", "PCl3"),
    "piperylene": ("間戊二烯", "Piperylene", "Piperylene"),
    "pk": ("棕櫚仁", "Palm Kernel", "PK"),
    "pke": ("棕櫚仁粕", "Palm Kernel Expeller", "PKE"),
    "pko": ("棕櫚仁油", "Palm Kernel Oil", "PKO"),
    "pm_glycol_ether": ("丙二醇單甲醚", "Propylene Glycol Monomethyl Ether", "PM"),
    "pmma": ("聚甲基丙烯酸甲酯", "Polymethyl Methacrylate", "PMMA"),
    "po": ("環氧丙烷", "Propylene Oxide", "PO"),
    "poe": ("聚烯烴彈性體", "Polyolefin Elastomer", "POE"),
    "polysilicon": ("多晶矽", "Polysilicon", "Poly-Si"),
    "pom": ("聚甲醛", "Polyoxymethylene", "POM"),
    "pop_polyether": ("聚合物聚醚多元醇", "Polymer Polyether Polyol", "POP"),
    "potassium_carbonate": ("碳酸鉀", "Potassium Carbonate", "K2CO3"),
    "potassium_chloride": ("氯化鉀", "Potassium Chloride", "KCl"),
    "potassium_hydroxide": ("氫氧化鉀", "Potassium Hydroxide", "KOH"),
    "potassium_nitrate": ("硝酸鉀", "Potassium Nitrate", "KNO3"),
    "potassium_sulfate": ("硫酸鉀", "Potassium Sulfate", "SOP"),
    "pp": ("聚丙烯", "Polypropylene", "PP"),
    "propylene": ("丙烯", "Propylene", "C3H6"),
    "propane": ("丙烷", "Propane", "C3H8"),
    "propionic_acid": ("丙酸", "Propionic Acid", "Propionic Acid"),
    "ps": ("聚苯乙烯", "Polystyrene", "PS"),
    "psf": ("聚酯短纖", "Polyester Staple Fiber", "PSF"),
    "pta": ("純對苯二甲酸", "Purified Terephthalic Acid", "PTA"),
    "ptmeg": ("聚四亞甲基醚二醇", "Polytetramethylene Ether Glycol", "PTMEG"),
    "ptsa": ("對甲苯磺酸", "p-Toluenesulfonic Acid", "PTSA"),
    "pva": ("聚乙烯醇", "Polyvinyl Alcohol", "PVA"),
    "pvc": ("聚氯乙烯", "Polyvinyl Chloride", "PVC"),
    "px": ("對二甲苯", "Para-Xylene", "PX"),
    "r134a": ("1,1,1,2-四氟乙烷冷媒", "1,1,1,2-Tetrafluoroethane Refrigerant", "R134a"),
    "r22": ("二氟一氯甲烷冷媒", "Chlorodifluoromethane Refrigerant", "R22"),
    "r32": ("二氟甲烷冷媒", "Difluoromethane Refrigerant", "R32"),
    "rapeseed_oil": ("菜籽油", "Rapeseed Oil", "RSO"),
    "rbd_olein": ("精製脫色脫臭棕櫚液油", "Refined, Bleached and Deodorized Palm Olein", "RBDPOo"),
    "rbd_palm": ("精製脫色脫臭棕櫚油", "Refined, Bleached and Deodorized Palm Oil", "RBDPO"),
    "rbd_pko": ("精製脫色脫臭棕櫚仁油", "Refined, Bleached and Deodorized Palm Kernel Oil", "RBDPKO"),
    "rbd_stearin": ("精製脫色脫臭棕櫚硬脂", "Refined, Bleached and Deodorized Palm Stearin", "RBDPOs"),
    "refined_naphthalene": ("精萘", "Refined Naphthalene", "Naphthalene"),
    "sba": ("仲丁醇", "sec-Butanol", "SBA"),
    "sbac": ("醋酸仲丁酯", "sec-Butyl Acetate", "SBAC"),
    "sbr": ("苯乙烯－丁二烯橡膠", "Styrene-Butadiene Rubber", "SBR"),
    "sbs": ("苯乙烯－丁二烯－苯乙烯嵌段共聚物", "Styrene-Butadiene-Styrene Block Copolymer", "SBS"),
    "semi_coke": ("半焦", "Semi-Coke", "Semi-Coke"),
    "sf6": ("六氟化硫", "Sulfur Hexafluoride", "SF6"),
    "silica_white": ("沉澱二氧化矽", "Precipitated Silica", "SiO2"),
    "silicone_dmc": ("二甲基環矽氧烷混合物", "Dimethyl Cyclosiloxane Mixture", "DMC"),
    "silicone_oil": ("二甲基矽油", "Dimethyl Silicone Oil", "PDMS"),
    "silicone_rubber": ("矽橡膠", "Silicone Rubber", "Silicone Rubber"),
    "soap_noodles": ("皂粒", "Soap Noodles", "SN"),
    "soda_ash": ("碳酸鈉", "Sodium Carbonate", "Na2CO3"),
    "sodium_bicarbonate": ("碳酸氫鈉", "Sodium Bicarbonate", "NaHCO3"),
    "sodium_bromide": ("溴化鈉", "Sodium Bromide", "NaBr"),
    "sodium_hypochlorite": ("次氯酸鈉", "Sodium Hypochlorite", "NaClO"),
    "sodium_nitrite": ("亞硝酸鈉", "Sodium Nitrite", "NaNO2"),
    "sodium_persulfate": ("過硫酸鈉", "Sodium Persulfate", "SPS"),
    "sodium_pyrophosphate": ("焦磷酸鈉", "Sodium Pyrophosphate", "TSPP"),
    "sodium_sulfate": ("硫酸鈉", "Sodium Sulfate", "Na2SO4"),
    "sodium_sulfide": ("硫化鈉", "Sodium Sulfide", "Na2S"),
    "solvent": ("溶劑油", "Solvent Oil", "Solvent"),
    "soybean_oil": ("大豆油", "Soybean Oil", "SBO"),
    "spandex": ("聚氨酯彈性纖維", "Spandex", "Spandex"),
    "spodumene": ("鋰輝石", "Spodumene", "Spodumene"),
    "stearic_acid": ("硬脂酸", "Stearic Acid", "SA"),
    "styrene": ("苯乙烯", "Styrene Monomer", "SM"),
    "succinic_anhydride": ("丁二酸酐", "Succinic Anhydride", "SAH"),
    "sulfur": ("硫磺", "Sulfur", "S"),
    "sulfuric_acid": ("硫酸", "Sulfuric Acid", "H2SO4"),
    "sunflower_oil": ("葵花油", "Sunflower Oil", "SFO"),
    "tba": ("叔丁醇", "tert-Butanol", "TBA"),
    "tdi": ("甲苯二異氰酸酯", "Toluene Diisocyanate", "TDI"),
    "tea": ("三乙醇胺", "Triethanolamine", "TEA"),
    "teg": ("三乙二醇", "Triethylene Glycol", "TEG"),
    "tetrachloroethylene": ("四氯乙烯", "Tetrachloroethylene", "PCE"),
    "thermal_coal": ("動力煤", "Thermal Coal", "Thermal Coal"),
    "thf": ("四氫呋喃", "Tetrahydrofuran", "THF"),
    "titanium_dioxide": ("二氧化鈦", "Titanium Dioxide", "TiO2"),
    "toluene": ("甲苯", "Toluene", "Toluene"),
    "tpu": ("熱塑性聚氨酯", "Thermoplastic Polyurethane", "TPU"),
    "trichloroethylene": ("三氯乙烯", "Trichloroethylene", "TCE"),
    "triethylamine": ("三乙胺", "Triethylamine", "Et3N"),
    "trifluoroacetic_acid": ("三氟乙酸", "Trifluoroacetic Acid", "TFA"),
    "trimethylbenzene": ("三甲苯", "Trimethylbenzene", "TMB"),
    "trisodium_phosphate": ("磷酸三鈉", "Trisodium Phosphate", "TSP"),
    "tsp": ("重過磷酸鈣", "Triple Superphosphate", "TSP"),
    "ulsd": ("超低硫柴油", "Ultra-Low-Sulfur Diesel", "ULSD"),
    "urea": ("尿素", "Urea", "Urea"),
    "wash_oil": ("洗油", "Wash Oil", "Wash Oil"),
    "white_oil": ("白油", "White Oil", "White Oil"),
    "wti": ("西德州中級原油", "West Texas Intermediate Crude Oil", "WTI"),
    "yellow_phosphorus": ("黃磷", "Yellow Phosphorus", "P4"),
    "zinc_chloride": ("氯化鋅", "Zinc Chloride", "ZnCl2"),
    "zinc_oxide": ("氧化鋅", "Zinc Oxide", "ZnO"),
    "zinc_stearate": ("硬脂酸鋅", "Zinc Stearate", "ZnSt"),
    "zinc_sulfate": ("硫酸鋅", "Zinc Sulfate", "ZnSO4"),
}
NAMES = {key: CommodityName(*values) for key, values in _NAMES.items()}

_KEY_ALIASES = {
    "intl.spot.kerosene": "jet_kerosene",
    "cn.spot.pure_mdi_sci": "mdi", "cn.fut.ine.crude": "crude",
    "tw.crude.cif_usd": "crude", "intl.fut.gasoil": "ulsd",
    "cn.fut.ine.lsfo": "lsfo", "cn.spot.octanol": "octanol",
}
NAMES["octanol"] = CommodityName("2-乙基己醇", "2-Ethylhexanol", "2-EH")
NAMES["soft_foam_polyether"] = CommodityName("軟泡聚醚多元醇", "Polyether Polyol (Soft Foam)", "Polyol")
NAMES["hard_foam_polyether"] = CommodityName("硬泡聚醚多元醇", "Polyether Polyol (Rigid Foam)", "Polyol")

_EN_ALIASES = {
    "Caustic Soda": "caustic_soda",
    "Compound Fertilizer": "compound_fertilizer",
    "FU": "fuel_oil", "40D": "spandex", "GBL": "gbl", "ULSD": "ulsd",
    "NP-10": "np10", "Nylon-6": "pa6", "Nylon-66": "pa66",
    "RBD Palm Oil": "rbd_palm", "RBD Palm Olein": "rbd_olein", "RBD Palm Stearin": "rbd_stearin",
    "RBD Palm Kernel Oil": "rbd_pko", "LNG Japan": "lng", "Hydrogenated Palm": "hydrogenated_palm",
    "Ternary Material": "ncm", "Lithium Manganate": "lmo", "Hexamine": "hexamine",
    "Silicone DMC": "silicone_dmc", "POP Polyether": "pop_polyether", "PETG": "petg",
    "EVA": "eva", "PMMA": "pmma", "PP": "pp", "PVC": "pvc", "PX": "px",
    "MEG": "meg", "MTBE": "mtbe", "MDI": "mdi", "TDI": "tdi", "ABS": "abs",
    "PC": "pc", "PS": "ps", "SBR": "sbr", "NBR": "nbr",
    "HDPE": "hdpe", "LDPE": "ldpe", "LLDPE": "lldpe", "BDO": "bdo",
    "MAP": "map", "DAP": "dap", "MIBK": "mibk", "DBP": "dbp", "DOP": "dop",
    "DMF": "dmf", "DMAC": "dmac", "PTA": "pta", "LAB": "lab", "LPG": "lpg",
    "Polymethyl Methacrylate": "pmma", "N-Methylpyrrolidone": "nmp",
    "Mono-Ethylene Glycol": "meg", "Monoethylene glycol": "meg", "Isoprene Rubber": "isoprene_rubber",
    "Brent crude oil": "brent", "WTI crude oil": "wti", "Brent": "brent", "WTI": "wti",
    "Dubai": "dubai", "Oman": "oman", "n-paraffin": "nparaffin", "mixed-paraffin": "nparaffin",
    "Pure MDI": "mdi", "TSR20 Futures": "nr", "POP": "pop_polyether",
    "Industrial Silicon": "metal_silicon", "Bitumen": "asphalt", "Methylal": "methylal",
    "Coal Australian Newcastle": "thermal_coal", "Coal South African Richards Bay": "thermal_coal",
    "Gasoil ICE": "diesel", "RSS3 Natural Rubber": "nr", "TSR20 Natural Rubber": "nr",
    "Rubber RSS3": "nr", "Rubber TSR20": "nr", "Henry Hub natural gas": "natgas",
    "Unleaded Gasoline": "gasoline", "Marine Heavy Diesel": "diesel", "Marine Light Diesel": "diesel",
    "Fishing Boat Fuel Oil": "fuel_oil", "Marine Fuel Oil": "fuel_oil", "Low-Sulfur Marine Fuel Oil": "lsfo",
}
_ZH_ALIASES = {
    "丁苯橡膠": "sbr", "順丁橡膠": "br", "順丁膠": "br", "氯丁橡膠": "chloroprene_rubber",
    "澳洲煤": "thermal_coal", "南非煤": "thermal_coal", "低硫船用燃油": "lsfo",
    "低硫船用燃料油": "lsfo", "船用燃油": "fuel_oil", "船用燃料油": "fuel_oil",
    "丁酮": "mek", "船用油": "bunker", "複合肥": "compound_fertilizer",
    "製冷劑R134a": "r134a", "製冷劑R32": "r32", "製冷劑R22": "r22",
    "天膠": "nr", "異戊二烯橡膠": "isoprene_rubber",
    "ABS樹脂": "abs", "ABS": "abs", "EVA": "eva", "PMMA": "pmma", "PP": "pp",
    "PETG": "petg", "PBT": "pbt", "PBAT": "pbat", "PET": "pet", "PX": "px", "PC": "pc",
    "PS": "ps", "HDPE": "hdpe", "LDPE": "ldpe", "LLDPE": "lldpe", "TPU": "tpu",
    "PTA": "pta", "MTBE": "mtbe", "NMP": "nmp", "MIBK": "mibk", "GBL": "gbl",
    "LNG": "lng", "LPG": "lpg", "LAB": "lab", "LAS": "las_surfactant", "AES": "aes_surfactant",
    "SBS": "sbs", "DINP": "dinp", "DMF": "dmf", "DMAC": "dmac", "NP-10": "np10",
    "RBD軟脂": "rbd_olein", "棕櫚液油": "rbd_olein", "RBD硬脂": "rbd_stearin",
    "RBD棕櫚仁油": "rbd_pko", "精煉棕櫚": "rbd_palm", "PFAD": "pfad", "DOS族": "dos",
    "氨綸": "spandex", "尼龍66": "pa66", "尼龍6": "pa6", "順酐": "ma", "苯酐": "pa",
    "甲基丙烯酸羥乙酯 2-Hydroxyethyl": "hema", "醋酐": "acetic_anhydride",
    "丙烯酰胺": "am", "聚丙烯酰胺": "pam", "二甘醇": "deg", "三甘醇": "teg",
    "燒鹼": "caustic_soda", "片鹼": "caustic_soda", "純鹼": "soda_ash", "電石": "calcium_carbide",
    "雙氧水": "hydrogen_peroxide", "元明粉": "sodium_sulfate", "烏洛托品": "hexamine",
    "富馬酸": "fumaric_acid", "蘭炭": "semi_coke", "溴素": "bromine", "航煤": "jet_kerosene",
    "直鏈烷基苯": "lab", "烷基苯": "lab", "二丙酮醇": "daa", "硬化棕櫚": "hydrogenated_palm",
    "純苯": "benzene", "二乙二醇丁醚DEB": "glycol_ether_deb", "乙二醇丁醚EB": "glycol_ether_eb",
    "丙二醇甲醚PM": "pm_glycol_ether", "有機矽DMC": "silicone_dmc",
    "聚對苯二甲酸乙二酯": "pet", "滌綸短纖": "psf", "POP聚醚": "pop_polyether",
    "POM": "pom", "PTMEG": "ptmeg", "POE": "poe", "EPS": "eps",
    "三元材料NCM": "ncm", "三元材料": "ncm",
    "布蘭特Brent": "brent", "西德州WTI": "wti", "杜拜Dubai": "dubai", "阿曼Oman": "oman",
    "辛醇2-EH": "octanol", "辛醇": "octanol", "己內酰胺": "cpl",
    "單甘酯": "gms", "精煉棕櫚油": "rbd_palm", "瓶片PET": "pet",
    "甲縮醛": "methylal", "鈦白粉": "titanium_dioxide",
    "磷酸三鈣": "tsp",
}
_KEY_ORDER = sorted(NAMES, key=len, reverse=True)
_EN_ORDER = sorted({**{name.english: key for key, name in NAMES.items()}, **_EN_ALIASES}.items(),
                   key=lambda item: len(item[0]), reverse=True)
_ZH_ORDER = sorted({**{name.chinese: key for key, name in NAMES.items()}, **_ZH_ALIASES}.items(),
                   key=lambda item: len(item[0]), reverse=True)
_COMPLETE_EN_PREFIXES = (
    "Unleaded Gasoline", "Marine Heavy Diesel", "Marine Light Diesel", "Fishing Boat Fuel Oil",
    "Marine Fuel Oil", "Low-Sulfur Marine Fuel Oil", "RSS3 Natural Rubber", "TSR20 Natural Rubber",
    "Isoprene Rubber", "Industrial Silicon", "Coal Australian Newcastle", "Coal South African Richards Bay",
    "Henry Hub natural gas", "Bitumen",
)

_ZH_DISPLAY_MAINS = {
    "br": ("順丁橡膠", "順丁膠"), "sbr": ("丁苯橡膠",),
    "chloroprene_rubber": ("氯丁橡膠",), "thermal_coal": ("澳洲煤", "南非煤"),
    "fuel_oil": ("船用燃料油", "船用燃油"),
    "lsfo": ("低硫船用燃料油", "低硫船用燃油"),
}

_EN_DISPLAY_MAINS = {
    "fuel_oil": ("Marine Fuel Oil",), "lsfo": ("Low-Sulfur Marine Fuel Oil",),
    "isoprene_rubber": ("Isoprene Rubber",),
}


def _starts(text: str, prefix: str) -> bool:
    return text.casefold().startswith(prefix.casefold()) and (
        len(text) == len(prefix) or not text[len(prefix)].isalpha())


@lru_cache(maxsize=4096)
def identify(key: str, chinese: str, english: str) -> str | None:
    """Resolve an individual display label without grouping price series."""
    if key in _KEY_ALIASES:
        return _KEY_ALIASES[key]
    token = re.sub(r"^(?:nbs_|wb_)", "", key.rsplit(".", 1)[-1])
    for benchmark in ("brent", "wti", "dubai", "oman"):
        if token.startswith("crude_" + benchmark):
            return benchmark
    for product in _KEY_ORDER:
        if token == product or token.startswith(product + "_"):
            return product
    for prefix, product in _EN_ORDER:
        if _starts(english, prefix):
            return product
    for prefix, product in _ZH_ORDER:
        if chinese.startswith(prefix):
            return product
    return None


def _full_name(text: str, product: str, *, english: bool) -> str:
    label = NAMES[product]
    full = label.english if english else label.chinese
    if not english and any(text.startswith(prefix) for prefix in _ZH_DISPLAY_MAINS.get(product, ())):
        return text
    if english and product == "mdi":
        modified = re.match(r"^(Pure|Polymeric|Monomeric) MDI\b(.*)$", text, re.I)
        if modified:
            return modified[1] + " " + full + modified[2]
    if english and any(_starts(text, prefix) for prefix in _COMPLETE_EN_PREFIXES):
        return text
    candidates = _EN_ORDER if english else _ZH_ORDER
    candidates = [(prefix, target) for prefix, target in candidates if target == product]
    if label.abbreviation != full:
        candidates.append((label.abbreviation, product))
    for prefix, target in sorted(candidates, key=lambda item: len(item[0]), reverse=True):
        if target == product and (_starts(text, prefix) if english else text.startswith(prefix)):
            tail = text[len(prefix):]
            # Existing complete English names and user spelling remain valid.
            if english and prefix == label.english:
                return text
            if not english and tail.startswith(full):
                return tail
            if not english and prefix == "片鹼":
                return full + "（片鹼）" + tail
            if english and prefix == label.abbreviation and tail[:1].isdigit():
                return full + " " + prefix + tail
            return full + (" " if english and tail and tail[0].isalnum() else "") + tail
    if not text or (english and not re.search(r"[A-Za-z]{3}", text)):
        return full + (" " + text if text else "")
    return text


_DELIVERY_TERMS = re.compile(r"((?<![A-Za-z])(?:EXW|FOB|CFR|CIF|FCA|CPT|CIP|DAP|DPU|DDP)(?![A-Za-z]))", re.I)


def _qualifiers(text: str, *, english: bool) -> str:
    """Keep existing qualifiers, with each delivery term in its own brackets."""
    opening, closing = (" (", ")") if english else ("（", "）")
    parts, buffer, depth = [], [], 0
    for char in text:
        if char in "(（":
            if depth == 0:
                parts.append("".join(buffer))
                buffer = []
            else:
                buffer.append(char)
            depth += 1
        elif char in ")）" and depth:
            depth -= 1
            if depth == 0:
                parts.append("".join(buffer))
                buffer = []
            else:
                buffer.append(char)
        else:
            buffer.append(char)
    parts.append("".join(buffer))
    pieces = []
    for part in parts:
        for piece in _DELIVERY_TERMS.split(part):
            piece = piece.strip(" \t-—–·,，;；/／")
            if piece:
                pieces.append(opening + piece + closing)
    return "".join(pieces)


def bracket_name(text: str, product: str | None, *, english: bool) -> str:
    """Separate the commodity from grades, origins and quotation conditions.

    Match a known chemical name as a whole, so chemical locants and formula
    parentheses are never mistaken for a grade. Unrecognized user names stay.
    """
    if product is not None:
        definition = NAMES[product]
        main = definition.english if english else definition.chinese
        if english and product == "glycerol":
            text = re.sub(r"\s*[（(]\s*refined\s*[）)]", "", text, flags=re.I)
        if english and main.endswith(" Refrigerant") and text.startswith(main + " Refrigerant"):
            text = main + text[len(main + " Refrigerant"):]
        # Pure and polymeric MDI are distinct products, not delivery conditions.
        mains = [*(_EN_DISPLAY_MAINS if english else _ZH_DISPLAY_MAINS).get(product, ()), main]
        if product == "mdi":
            prefixes = ("Pure ", "Polymeric ", "Monomeric ") if english else ("純", "聚合", "單體")
            mains = [prefix + main for prefix in prefixes] + mains
        if english and product == "thermal_coal" and text.startswith("Coal "):
            return main + _qualifiers(text[5:], english=True)
        for candidate in mains:
            pattern = (r"(?<![A-Za-z])" + re.escape(candidate) + r"(?![A-Za-z])"
                       if english else re.escape(candidate))
            match = re.search(pattern, text, re.I if english else 0)
            if match:
                prefix, suffix = text[:match.start()], text[match.end():]
                return candidate + _qualifiers(prefix, english=english) + _qualifiers(suffix, english=english)
    # Normalize an already separated custom caption without guessing its name.
    match = re.search(r"[（(]", text)
    if match:
        return text[:match.start()].strip() + _qualifiers(text[match.start():], english=english)
    return text


@lru_cache(maxsize=4096)
def display_names(key: str, chinese: str, english: str, family: str = "") -> CommodityName:
    """Return complete names plus one short label, retaining quotation qualifiers."""
    chinese, english = source_free_name(chinese), source_free_name(english)
    product = identify(key, chinese, english)
    if product is None:
        short = family.removeprefix("★").strip()
        if not short or re.search(r"[\u3400-\u9fff]", short):
            short = english.split(" (", 1)[0].strip()
        return CommodityName(bracket_name(chinese, None, english=False),
                             bracket_name(english, None, english=True), short)
    definition = NAMES[product]
    zh = _full_name(chinese, product, english=False)
    en = _full_name(english, product, english=True)
    if product == "thermal_coal":
        grade = re.search(r"(?:RB|NEWC)\d{4}", chinese)
        if grade and grade[0] not in en:
            en += " (" + grade[0] + ")"
    # These captions were reduced to a ticker, grade, or delivery term by the
    # legacy extractor; repair the caption, leaving economic metadata intact.
    if key == "tw.crude.cif_usd":
        zh, en = "原油（台灣進口）（CIF）", "Crude Oil (Taiwan Import) (CIF)"
    elif key == "cn.fut.ine.crude" and chinese == "INE原油":
        zh = "原油期貨"
    elif product == "spandex" and english == "40D":
        en = "Spandex 40D"
    elif product == "fuel_oil" and english == "FU":
        fuel_grade = re.search(r"fuel_oil_(180|380)(?:_|$)", key)
        if fuel_grade:
            en = "Fuel Oil " + fuel_grade[1] + "CST"
            zh = "燃料油" + fuel_grade[1] + "CST"
        else:
            en = definition.english
    elif product == "mdi":
        for prefix, qualifier in (("聚合", "Polymeric"), ("純", "Pure")):
            if chinese.startswith(prefix) and not en.startswith(qualifier):
                en = qualifier + " " + en
                if "PM200" in chinese and "PM200" not in en:
                    en += " PM200"
            if zh.startswith(prefix + "MDI"):
                zh = prefix + definition.chinese + zh[len(prefix + "MDI"):]
    elif product == "rbd_palm" and zh.endswith("油油"):
        zh = zh[:-1]
    elif product == "nparaffin" and not zh.startswith(definition.chinese):
        zh = definition.chinese + "（" + zh + "）"
    elif product == "nr" and english.startswith("Rubber "):
        en = "Natural " + english
    elif product == "nr" and english == "TSR20 Futures":
        en = "Natural Rubber TSR20 Futures"
    return CommodityName(bracket_name(zh, product, english=False),
                         bracket_name(en, product, english=True), definition.abbreviation)
