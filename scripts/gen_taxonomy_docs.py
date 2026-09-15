# Regenerate docs/product-taxonomy.{md,csv} from docs/product-taxonomy.json.
#
# The JSON is the source of truth (transcribed from the McKinn wall chart); this script
# only renders it and stamps the tracked-series cross-reference. Update TRACKED when new
# series land in feedstock.toml, then:  uv run python scripts/gen_taxonomy_docs.py

import csv
import json
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# EXACT English-name match -> feedstock series keys. Exact, not substring: substring
# matching mislabels Ethylbenzene as tracked-benzene and Polystyrene as tracked-styrene.
TRACKED = {
    "Crude Oil": ["cn.fut.ine.crude", "tw.crude.dubai", "tw.crude.brent", "tw.crude.wti",
                  "tw.crude.cif_usd", "intl.fut.brent", "intl.fut.wti"],
    "Naphtha": ["cn.spot.naphtha"],
    "Gasoline": ["cn.spot.gasoline"],
    "Diesel": ["cn.spot.diesel", "intl.fut.gasoil"],
    "Fuel Oil": ["cn.spot.fuel_oil", "cn.fut.shfe.fuel_oil", "cn.fut.ine.lsfo"],
    "Benzene": ["cn.spot.benzene"],
    "Toluene": ["cn.spot.toluene"],
    "Styrene Monomer": ["cn.spot.styrene"],
    "Methyl Ethyl Ketone": ["cn.spot.mek"],
    "Acetone": ["cn.spot.acetone"],
    "Polyvinyl Chloride": ["cn.spot.pvc"],
    "Polystyrene": ["cn.spot.ps"],
    "Purified Terephthalic Acid": ["cn.fut.czce.pta"],
    "Methyl Tertiary Butyl Ether": ["cn.spot.mtbe"],
    "Mono-Ethylene Glycol": ["cn.spot.meg"],
    "Polypropylene": ["cn.spot.pp", "cn.spot.pp_fiber"],
    "High-Density Polyethylene": ["cn.spot.hdpe"],
    "Linear Low-Density Polyethylene": ["cn.spot.lldpe"],
    "Low-Density Polyethylene": ["cn.spot.ldpe"],
    "Acrylonitrile-Butadiene-Styrene Resin": ["cn.spot.abs"],
    "Polycarbonate": ["cn.spot.pc"],
    "Polyethylene Terephthalate": ["cn.spot.pet"],
    "Polyester Chip": ["cn.spot.pet"],
}

STAGE_ZH = {"feedstock": "原料", "primary": "基礎原料", "intermediate": "中間體",
            "polymer": "聚合物", "end_use": "終端產品"}
STAGE_ORDER = {"feedstock": 0, "primary": 1, "intermediate": 2, "polymer": 3, "end_use": 4}


def merged_tracked() -> dict[str, list[str]]:
    """Hand map + the generator's docs/tracked-series.json (76 board-matched series)."""
    combined = {k: list(v) for k, v in TRACKED.items()}
    generated = ROOT / "docs/tracked-series.json"
    if generated.exists():
        for en, keys in json.loads(generated.read_text(encoding="utf-8")).items():
            slot = combined.setdefault(en, [])
            slot += [k for k in keys if k not in slot]
    return combined


def main() -> int:
    tracked_map = merged_tracked()
    tax = json.loads((ROOT / "docs/product-taxonomy.json").read_text(encoding="utf-8"))
    cats = OrderedDict((c["key"], c) for c in tax["categories"])
    products = tax["products"]

    # ------------------------------------------------------------------- CSV
    # utf-8-sig so Excel opens the Chinese columns correctly.
    with (ROOT / "docs/product-taxonomy.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["en", "abbrev", "zh_cn", "zh_tw", "category", "category_zh",
                    "stage", "upstream", "tracked_series", "notes"])
        for p in products:
            w.writerow([p["en"], p.get("abbrev", ""), p["zh_cn"], p["zh_tw"],
                        p["category"], cats.get(p["category"], {}).get("zh", ""),
                        p["stage"], "; ".join(p.get("upstream", [])),
                        "; ".join(tracked_map.get(p["en"], [])), p.get("notes", "")])

    # -------------------------------------------------------------- Markdown
    by_cat: OrderedDict[str, list] = OrderedDict((k, []) for k in cats)
    for p in products:
        by_cat.setdefault(p["category"], []).append(p)

    out: list[str] = []
    a = out.append
    a("# 石化產品分類與中英對照表")
    a("")
    a(f"> 來源：{tax['chartIdentity']}")
    a(">")
    a("> 由 12 塊圖磚視覺轉錄合成（249 個產品框 → 去重後 165 項）。分類跟隨掛圖自身的產業鏈")
    a("> 分區，非教科書式分類。「已抓價」欄列出 Feedstock 管線中對應的價格序列。")
    a("> 本檔由 scripts/gen_taxonomy_docs.py 產生，直接編輯會被覆蓋。")
    a("")
    a("## 分類樹")
    a("")
    for k, c in cats.items():
        depth, parent = 0, c.get("parent")
        while parent:
            depth += 1
            parent = cats.get(parent, {}).get("parent")
        a("  " * depth + f"- **{c['zh']}** {c['en']} (`{k}`) — {c['description']}")
    a("")
    a("## 產品對照表")
    a("")
    tracked_count = 0
    for k, plist in by_cat.items():
        if not plist:
            continue
        c = cats[k]
        a(f"### {c['zh']} {c['en']}")
        a("")
        a("| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |")
        a("|---|---|---|---|---|---|---|")
        for p in sorted(plist, key=lambda x: (STAGE_ORDER[x["stage"]], x["en"])):
            series = tracked_map.get(p["en"], [])
            if series:
                tracked_count += 1
            upstream = "、".join(p.get("upstream", [])[:3]) or "—"
            cell = "`" + "`<br>`".join(series) + "`" if series else ""
            a(f"| {p['en']} | {p.get('abbrev', '') or '—'} | {p['zh_cn']} | {p['zh_tw']} "
              f"| {STAGE_ZH[p['stage']]} | {upstream} | {cell} |")
        a("")
    a("## 主要產業鏈")
    a("")
    for chain in tax["chains"]:
        a(f"- {chain}")
    a("")
    a("## 轉錄品質備註")
    a("")
    for note in tax["coverageNotes"]:
        a(f"- {note}")
    a("")
    a(f"---\n共 **{len(products)}** 項產品、**{len(cats)}** 個分類、**{len(tax['chains'])}** 條產業鏈；")
    a(f"其中 **{tracked_count}** 項已有價格序列在抓。")
    a("")
    (ROOT / "docs/product-taxonomy.md").write_text("\n".join(out), encoding="utf-8")
    print(f"regenerated: {len(products)} products, {tracked_count} tracked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
