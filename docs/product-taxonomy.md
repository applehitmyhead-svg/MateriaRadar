# 石化產品分類與中英對照表

> 來源："PETROCHEMICALS 石化产品流程图" wall chart, McKinn International Pte Ltd (敏健国际), www.mckinn.com.sg, © 2014, Third Edition (publisher block and disclaimer on tiles r4c1/r4c2/r4c3; QR codes at bottom)
>
> 由 12 塊圖磚視覺轉錄合成（249 個產品框 → 去重後 165 項）。分類跟隨掛圖自身的產業鏈
> 分區，非教科書式分類。「已抓價」欄列出 Feedstock 管線中對應的價格序列。
> 本檔由 scripts/gen_taxonomy_docs.py 產生，直接編輯會被覆蓋。

## 分類樹

- **炼油与馏分** Refining & Distillates (`refining`) — Crude oil backbone at the left of the poster: atmospheric/vacuum distillation, ethylene cracker feed, aromatics extraction, catalytic cracker and fuel products (orange/yellow boxes).
- **乙烯产业链** Ethylene Chain (`ethylene_chain`) — Light-blue band across rows 1: ethylene and all its derivatives (PE grades, EO/MEG tree, EDC/VCM/PVC, VAM/EVA, alpha-olefins).
- **丙烯产业链** Propylene Chain (`propylene_chain`) — Orange band in row 2: propylene and derivatives (PP, ACN tree, oxo alcohols and plasticizer esters, PO tree, IPA tree, nylon-66 precursors).
- **碳四产业链** C4 Chain (`c4_chain`) — Purple band in row 3: mixed C4, butenes, isobutylene derivatives, butadiene and the synthetic rubber family (SBR/SBL/SBS/BR/CR/NBR).
- **碳五产业链** C5 Chain (`c5_chain`) — Small green band: cracker C5 cut to petroleum resin.
- **芳烃** Aromatics (`aromatics`) — BTX complex fed by reformed gasoline via aromatics extraction; split by the chart into xylene (pink), toluene (yellow) and benzene (green) bands.
  - **二甲苯链** Xylene Chain (`xylene_chain`) — Pink band: mixed xylene to OX/MX/PX and to PA, PIA, PTA, DMT and phthalate plasticizers.
    - **聚酯** Polyester Band (`polyester`) — Polyester sub-band on tile r3c3: PTA/DMT + MEG to polyester chip, bottle chips, filament and staple fibre.
  - **甲苯链** Toluene Chain (`toluene_chain`) — Yellow band: toluene to TNT, DNT/TDI, benzoic acid, p-toluenesulfonic acid, p-cresol.
  - **纯苯链** Benzene Chain (`benzene_chain`) — Green band: benzene to EB/SM/PS, cyclohexane-caprolactam-nylon, aniline-MDI, maleic anhydride-BDO-THF, cumene-phenol/acetone-BPA.

## 產品對照表

### 炼油与馏分 Refining & Distillates

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Crude Oil | — | 原油 | 原油 | 原料 | — | `cn.fut.ine.crude`<br>`tw.crude.dubai`<br>`tw.crude.brent`<br>`tw.crude.wti`<br>`tw.crude.cif_usd`<br>`intl.fut.brent`<br>`intl.fut.wti` |
| Naphtha | — | 石脑油 | 輕油（石油腦） | 原料 | Crude Oil | `cn.spot.naphtha` |
| Heavy Distillate Oil | — | 重质馏分油 | 重質餾分油 | 中間體 | Crude Oil |  |
| N-Paraffin | — | 正构烷烃 | 正構烷烴 | 中間體 | — |  |
| Reformed Gasoline | — | 重整汽油 | 重組汽油 | 中間體 | Crude Oil |  |
| Diesel | — | 柴油 | 柴油 | 終端產品 | Crude Oil、Heavy Distillate Oil | `cn.spot.diesel`<br>`intl.fut.gasoil` |
| Fuel Gas | — | 燃料气 | 燃料氣 | 終端產品 | Heavy Distillate Oil |  |
| Fuel Oil | — | 燃料油 | 燃料油 | 終端產品 | Heavy Distillate Oil | `cn.spot.fuel_oil`<br>`cn.fut.shfe.fuel_oil`<br>`cn.fut.ine.lsfo` |
| Gasoline | — | 汽油 | 汽油 | 終端產品 | Heavy Distillate Oil | `cn.spot.gasoline` |
| Kerosene | — | 煤油 | 煤油 | 終端產品 | Crude Oil |  |
| Liquefied Petroleum Gas | LPG | 液化气（液化石油气） | 液化石油氣 | 終端產品 | Heavy Distillate Oil | `cn.spot.lpg` |

### 乙烯产业链 Ethylene Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Ethylene | — | 乙烯 | 乙烯 | 基礎原料 | Naphtha |  |
| 1,3-Propanediol | PDO | 1,3-丙二醇 | 1,3-丙二醇 | 中間體 | Ethylene Oxide |  |
| Acetaldehyde | — | 乙醛 | 乙醛 | 中間體 | Ethylene |  |
| Alpha-Olefin Sulfonate | AOS | α-烯基磺酸盐 | α-烯烴磺酸鹽 | 中間體 | Alpha-Olefins |  |
| Alpha-Olefins | AO | α-烯烃 | α-烯烴 | 中間體 | Ethylene |  |
| Diethylene Glycol | DEG | 二甘醇 | 二乙二醇 | 中間體 | Ethylene Oxide | `cn.spot.deg` |
| Ethanol | — | 乙醇 | 乙醇 | 中間體 | Ethylene | `cn.spot.ethanol` |
| Ethanolamine | — | 乙醇胺 | 乙醇胺 | 中間體 | Ethylene Oxide |  |
| Ethoxylates | AEO | 乙氧基化物 | 乙氧基化物 | 中間體 | Ethylene Oxide |  |
| Ethyl Acetate | EA | 醋酸乙酯 | 醋酸乙酯 | 中間體 | Acetaldehyde | `cn.spot.ea` |
| Ethylene Carbonate | EC | 碳酸乙烯酯 | 碳酸乙烯酯 | 中間體 | Ethylene Oxide |  |
| Ethylene Dichloride | EDC | 二氯乙烷 | 二氯乙烷 | 中間體 | Ethylene |  |
| Ethylene Glycol Ethers | — | 乙二醇醚 | 乙二醇醚 | 中間體 | Ethylene Oxide |  |
| Ethylene Oxide | EO | 环氧乙烷 | 環氧乙烷 | 中間體 | Ethylene | `cn.spot.eo` |
| Linear Alkyl Benzene | LAB | 直链烷基苯 | 直鏈烷基苯 | 中間體 | Alpha-Olefins |  |
| Mono-Ethylene Glycol | MEG | 乙二醇 | 乙二醇 | 中間體 | Ethylene Oxide | `cn.spot.meg` |
| Triethylene Glycol | TEG | 三甘醇 | 三乙二醇 | 中間體 | Ethylene Oxide | `cn.spot.teg` |
| Vinyl Acetate Monomer | VAM | 醋酸乙烯 | 醋酸乙烯酯 | 中間體 | Ethylene |  |
| Vinyl Chloride Monomer | VCM | 氯乙烯 | 氯乙烯 | 中間體 | Ethylene Dichloride |  |
| Alkyd Resin | — | 醇酸树脂 | 醇酸樹脂 | 聚合物 | Mono-Ethylene Glycol |  |
| Ethylene-Propylene Rubber | EPR/EPDM | 乙丙橡胶 | 乙丙橡膠 | 聚合物 | Ethylene、Propylene |  |
| Ethylene-Vinyl Acetate Copolymer | EVA | EVA（乙烯-醋酸乙烯共聚物） | EVA樹脂 | 聚合物 | Ethylene、Vinyl Acetate Monomer | `cn.spot.eva` |
| High-Density Polyethylene | HDPE | 高密度聚乙烯 | 高密度聚乙烯 | 聚合物 | Ethylene | `cn.spot.hdpe` |
| Linear Low-Density Polyethylene | LLDPE | 线性低密度聚乙烯 | 線性低密度聚乙烯 | 聚合物 | Ethylene | `cn.spot.lldpe` |
| Low-Density Polyethylene | LDPE | 低密度聚乙烯 | 低密度聚乙烯 | 聚合物 | Ethylene | `cn.spot.ldpe` |
| Poly Alpha Olefin | PAO | 聚α-烯烃 | 聚α-烯烴 | 聚合物 | Alpha-Olefins |  |
| Poly(Trimethylene Terephthalate) | PTT | PTT（聚对苯二甲酸丙二醇酯） | PTT聚酯 | 聚合物 | 1,3-Propanediol |  |
| Polyethylene Glycol | PEG | 聚乙二醇 | 聚乙二醇 | 聚合物 | Ethylene Oxide |  |
| Polyvinyl Chloride | PVC | 聚氯乙烯 | 聚氯乙烯 | 聚合物 | Vinyl Chloride Monomer | `cn.spot.pvc` |
| Antifreeze | — | 防冻液 | 防凍劑 | 終端產品 | Mono-Ethylene Glycol |  |
| Lubricant | — | 润滑剂 | 潤滑油 | 終端產品 | Polyethylene Glycol、Poly(Propylene Glycol) |  |
| Paints & Coatings | — | 涂料 | 塗料 | 終端產品 | Mono-Ethylene Glycol、Ethylene Glycol Ethers、Purified Isophthalic Acid |  |
| Plasticizers | — | 增塑剂 | 塑化劑 | 終端產品 | Triethylene Glycol、Diethylene Glycol、Polyethylene Glycol |  |

### 丙烯产业链 Propylene Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Propylene | — | 丙烯 | 丙烯 | 基礎原料 | Naphtha | `cn.spot.propylene` |
| 2-Ethyl Hexanol | 2-EH | 辛醇 | 2-乙基己醇 | 中間體 | Propylene |  |
| Acrylamide | AM | 丙烯酰胺 | 丙烯醯胺 | 中間體 | Acrylonitrile | `cn.spot.am` |
| Acrylic Acid | AA | 丙烯酸 | 丙烯酸 | 中間體 | Propylene | `cn.spot.acrylic_acid` |
| Acrylic Ester | — | 丙烯酸酯 | 丙烯酸酯 | 中間體 | Propylene |  |
| Acrylonitrile | ACN/AN | 丙烯腈 | 丙烯腈 | 中間體 | Propylene | `cn.spot.acn_an` |
| Adiponitrile | ADN | 己二腈 | 己二腈 | 中間體 | Acrylonitrile |  |
| Butyl Acetate | BAC | 醋酸丁酯 | 醋酸丁酯 | 中間體 | N-Butanol | `cn.spot.bac` |
| Butyl Acrylate | BA | 丙烯酸丁酯 | 丙烯酸丁酯 | 中間體 | N-Butanol | `cn.spot.ba` |
| Butyraldehyde | — | 丁醛 | 丁醛 | 中間體 | Propylene |  |
| Diisopropylamine | DIPA | 二异丙胺 | 二異丙胺 | 中間體 | Isopropanol | `cn.spot.dipa` |
| Epichlorohydrin | ECH | 环氧氯丙烷 | 環氧氯丙烷 | 中間體 | Propylene | `cn.spot.ech` |
| Hexanediamine | HMDA | 己二胺 | 己二胺 | 中間體 | Adiponitrile |  |
| Isopropanol | IPA | 异丙醇 | 異丙醇 | 中間體 | Propylene | `cn.spot.ipa` |
| Isopropyl Acetate | IPAC | 醋酸异丙酯 | 醋酸異丙酯 | 中間體 | Isopropanol | `cn.spot.ipac` |
| Isopropyl Ether | DIPE | 异丙醚 | 異丙醚 | 中間體 | Isopropanol |  |
| Isopropylamine | MIPA | 异丙胺 | 異丙胺 | 中間體 | Isopropanol |  |
| N-Butanol | — | 正丁醇 | 正丁醇 | 中間體 | Propylene | `cn.spot.n_butanol` |
| Poly(Propylene Glycol) | PPG | 聚丙二醇 | 聚丙二醇 | 中間體 | Propylene Oxide |  |
| Polyether Polyol | — | 聚醚多元醇 | 聚醚多元醇 | 中間體 | Mono-Ethylene Glycol、Propylene Oxide |  |
| Propylene Glycol | PG | 丙二醇 | 丙二醇 | 中間體 | Propylene Oxide | `cn.spot.pg` |
| Propylene Glycol Ethers | — | 丙二醇醚 | 丙二醇醚 | 中間體 | Propylene Oxide |  |
| Propylene Oxide | PO | 环氧丙烷 | 環氧丙烷 | 中間體 | Propylene | `cn.spot.po` |
| Acrylonitrile-Butadiene-Styrene Resin | ABS | ABS树脂 | ABS樹脂 | 聚合物 | Acrylonitrile、Butadiene、Styrene Monomer | `cn.spot.abs` |
| Epoxy Resin | — | 环氧树脂 | 環氧樹脂 | 聚合物 | Bisphenol A、Epichlorohydrin | `cn.spot.epoxy_resin` |
| Nylon-610 | — | 尼龙610 | 尼龍610 | 聚合物 | Hexanediamine |  |
| Nylon-66 | PA66 | 尼龙66 | 尼龍66 | 聚合物 | Hexanediamine、Adipic Acid | `cn.spot.pa66` |
| Polyacrylamide | PAM | 聚丙烯酰胺 | 聚丙烯醯胺 | 聚合物 | Acrylamide | `cn.spot.pam` |
| Polypropylene | PP | 聚丙烯 | 聚丙烯 | 聚合物 | Propylene | `cn.spot.pp`<br>`cn.spot.pp_fiber` |
| Styrene Acrylonitrile Resin | SAN | SAN树脂（苯乙烯-丙烯腈塑料） | SAN樹脂 | 聚合物 | Acrylonitrile、Styrene Monomer |  |
| Acrylic Acid Fiber | — | 丙烯酸纤维 | 丙烯酸纖維 | 終端產品 | Acrylonitrile |  |
| Acrylic Fiber | AF | 腈纶 | 亞克力纖維 | 終端產品 | Acrylonitrile |  |
| Bis(2-Ethylhexyl) Sebacate | DOS | 癸二酸二辛酯 | 癸二酸二辛酯 | 終端產品 | 2-Ethyl Hexanol | `cn.spot.dos` |
| Di(2-Ethylhexyl) Azelate | DOZ | 壬二酸二辛酯 | 壬二酸二辛酯 | 終端產品 | 2-Ethyl Hexanol |  |
| Dibutyl Sebacate | DBS | 癸二酸二丁酯 | 癸二酸二丁酯 | 終端產品 | N-Butanol |  |
| Dioctyl Adipate | DOA | 己二酸二辛酯 | 己二酸二辛酯 | 終端產品 | 2-Ethyl Hexanol |  |

### 碳四产业链 C4 Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Mixed Carbon 4 | C4 | 混合碳四 | 混合碳四 | 原料 | Naphtha |  |
| Butadiene | BD | 丁二烯 | 丁二烯 | 基礎原料 | Naphtha、Butylene | `cn.spot.bd` |
| 2-Hydroxyethyl Methacrylate | HEMA | 甲基丙烯酸羟乙酯 | 甲基丙烯酸羥乙酯 | 中間體 | Methacrylic Acid | `cn.spot.hema` |
| 2-Hydroxypropyl Methacrylate | HPMA | 甲基丙烯酸羟丙酯 | 甲基丙烯酸羥丙酯 | 中間體 | Methacrylic Acid |  |
| Butylene | — | 正丁烯 | 正丁烯 | 中間體 | Mixed Carbon 4 |  |
| Epoxybutane | BO | 环氧丁烷 | 環氧丁烷 | 中間體 | Butylene |  |
| Isobutylene | — | 异丁烯 | 異丁烯 | 中間體 | Mixed Carbon 4 |  |
| Methacrylic Acid | MAA | 甲基丙烯酸 | 甲基丙烯酸 | 中間體 | Isobutylene | `cn.spot.maa` |
| Methyl Ethyl Ketone | MEK | 丁酮 | 甲基乙基酮（丁酮） | 中間體 | Secondary Butyl Alcohol | `cn.spot.mek` |
| Methyl Tertiary Butyl Ether | MTBE | 甲基叔丁基醚（MTBE） | 甲基第三丁基醚 | 中間體 | Isobutylene | `cn.spot.mtbe` |
| Secondary Butyl Alcohol | SBA | 仲丁醇 | 第二丁醇 | 中間體 | Butylene | `cn.spot.sba` |
| Chloroprene Rubber | CR | 氯丁橡胶 | 氯丁二烯橡膠 | 聚合物 | Butadiene |  |
| Nitrile-Butadiene Rubber | NBR | 丁腈橡胶 | 丁腈橡膠 | 聚合物 | Acrylonitrile、Butadiene | `cn.spot.nbr` |
| Polybutadiene Rubber | BR | 顺丁橡胶 | 聚丁二烯橡膠 | 聚合物 | Butadiene | `cn.spot.br` |
| Polybutylene | PB | 聚丁烯 | 聚丁烯 | 聚合物 | Butylene |  |
| Styrene-Butadiene Latex | SBL | 丁苯胶乳 | 丁苯乳膠 | 聚合物 | Styrene Monomer、Butadiene |  |
| Styrene-Butadiene Rubber | SBR | 丁苯橡胶 | 丁苯橡膠 | 聚合物 | Styrene Monomer、Butadiene | `cn.spot.sbr` |
| Styrene-Butadiene-Styrene Rubber | SBS | SBS（热塑性丁苯橡胶） | SBS熱可塑性橡膠 | 聚合物 | Styrene Monomer、Butadiene |  |

### 碳五产业链 C5 Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Carbon 5 | C5 | 碳五（裂解碳五） | 碳五 | 原料 | Naphtha |  |
| Petroleum Resin | — | 石油树脂 | 石油樹脂 | 聚合物 | Carbon 5 |  |

### 二甲苯链 Xylene Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Mixed Xylene | MX | 混合二甲苯 | 混合二甲苯 | 原料 | Reformed Gasoline |  |
| Meta-Xylene | MX | 间二甲苯 | 間二甲苯 | 基礎原料 | Mixed Xylene | `cn.spot.mx` |
| Ortho-Xylene | OX | 邻二甲苯 | 鄰二甲苯 | 基礎原料 | Mixed Xylene |  |
| Para-Xylene | PX | 对二甲苯（PX） | 對二甲苯 | 基礎原料 | Mixed Xylene | `cn.spot.px` |
| Dimethyl Terephthalate | DMT | 对苯二甲酸二甲酯 | 對苯二甲酸二甲酯 | 中間體 | Para-Xylene |  |
| Metaxylenediamine | MXDA | 间苯二甲胺 | 間苯二甲胺 | 中間體 | Meta-Xylene |  |
| Phthalic Anhydride | PA | 苯酐 | 苯酐 | 中間體 | Ortho-Xylene | `cn.spot.pa` |
| Purified Isophthalic Acid | PIA | 精间苯二甲酸 | 純間苯二甲酸 | 中間體 | Meta-Xylene |  |
| Purified Terephthalic Acid | PTA | PTA（精对苯二甲酸） | 純對苯二甲酸 | 中間體 | Para-Xylene | `cn.fut.czce.pta`<br>`cn.spot.pta` |
| Sodium Dimethyl 5-Sulphonatoisophthalate | SIPM | 间苯二甲酸二甲酯-5-磺酸钠（三单体） | 間苯二甲酸二甲酯-5-磺酸鈉 | 中間體 | Purified Isophthalic Acid |  |
| Unsaturated Polyester Resin | UPR | 不饱和聚酯树脂 | 不飽和聚酯樹脂 | 聚合物 | Mono-Ethylene Glycol、Diethylene Glycol、Propylene Glycol |  |
| Dibutyl Phthalate | DBP | 邻苯二甲酸二丁酯 | 鄰苯二甲酸二丁酯 | 終端產品 | N-Butanol、Phthalic Anhydride | `cn.spot.dbp` |
| Diisobutyl Phthalate | DIBP | 邻苯二甲酸二异丁酯 | 鄰苯二甲酸二異丁酯 | 終端產品 | N-Butanol、Phthalic Anhydride |  |
| Diisononyl Phthalate | DINP | 邻苯二甲酸二异壬酯 | 鄰苯二甲酸二異壬酯 | 終端產品 | Phthalic Anhydride |  |
| Dioctyl Phthalate | DOP | 邻苯二甲酸二辛酯（DOP） | 鄰苯二甲酸二辛酯 | 終端產品 | 2-Ethyl Hexanol、Phthalic Anhydride | `cn.spot.dop` |

### 聚酯 Polyester Band

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| PET Bottle Grade Chips | — | 瓶级聚酯切片（瓶片） | 瓶用聚酯粒 | 聚合物 | Polyester Chip |  |
| Polyester Chip | PET | 聚酯切片 | 聚酯粒 | 聚合物 | Purified Terephthalic Acid、Dimethyl Terephthalate、Mono-Ethylene Glycol | `cn.spot.pet` |
| Polyethylene Terephthalate | PET | 聚对苯二甲酸乙二酯（PET） | 聚對苯二甲酸乙二酯 | 聚合物 | Mono-Ethylene Glycol | `cn.spot.pet` |
| Polyester Fiber | — | 聚酯纤维（涤纶） | 聚酯纖維 | 終端產品 | Purified Terephthalic Acid、Dimethyl Terephthalate |  |
| Polyester Filament Yarn | PFY | 涤纶长丝 | 聚酯長纖 | 終端產品 | Polyester Chip |  |
| Polyester Staple Fiber | PSF | 涤纶短纤 | 聚酯棉（聚酯短纖） | 終端產品 | Polyester Chip | `cn.spot.psf` |

### 甲苯链 Toluene Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Toluene | — | 甲苯 | 甲苯 | 基礎原料 | Reformed Gasoline | `cn.spot.toluene` |
| Benzoic Acid | — | 苯甲酸 | 苯甲酸 | 中間體 | Toluene |  |
| Dinitrotoluene | DNT | 二硝基甲苯 | 二硝基甲苯 | 中間體 | Toluene |  |
| P-Cresol | — | 对甲酚 | 對甲酚 | 中間體 | P-Toluenesulfonic Acid |  |
| P-Toluenesulfonic Acid | PTSA | 对甲苯磺酸 | 對甲苯磺酸 | 中間體 | Toluene | `cn.spot.ptsa` |
| Toluene Diisocyanate | TDI | TDI（甲苯二异氰酸酯） | 甲苯二異氰酸酯 | 中間體 | Dinitrotoluene | `cn.spot.tdi` |
| Trinitrotoluene | TNT | 三硝基甲苯 | 三硝基甲苯 | 終端產品 | Toluene |  |

### 纯苯链 Benzene Chain

| 英文 | 縮寫 | 简中（大陸行情用語） | 繁中（台灣業界用語） | 階段 | 上游 | 已抓價 |
|---|---|---|---|---|---|---|
| Benzene | — | 纯苯 | 苯 | 基礎原料 | Reformed Gasoline | `cn.spot.benzene` |
| 1,4-Butanediol | BDO | 1,4-丁二醇（BDO） | 1,4-丁二醇 | 中間體 | Maleic Anhydride | `cn.spot.bdo` |
| Acetone | — | 丙酮 | 丙酮 | 中間體 | Cumene | `cn.spot.acetone` |
| Acetone Cyanohydrin | ACH | 丙酮氰醇 | 丙酮氰醇 | 中間體 | Acetone |  |
| Adipic Acid | AA | 己二酸 | 己二酸 | 中間體 | Cyclohexane、Cyclohexanol | `cn.spot.adipic_acid` |
| Alkylbenzene | — | 烷基苯 | 烷基苯 | 中間體 | Benzene |  |
| Aniline | — | 苯胺 | 苯胺 | 中間體 | Nitrobenzene | `cn.spot.aniline` |
| Bisphenol A | BPA | 双酚A | 雙酚A | 中間體 | Propylene、Acetone | `cn.spot.bpa` |
| Caprolactam | CPL | 己内酰胺 | 己內醯胺 | 中間體 | Cyclohexane、Phenol | `cn.spot.cpl` |
| Chlorobenzene | — | 氯化苯（氯苯） | 氯苯 | 中間體 | Benzene | `cn.spot.chlorobenzene` |
| Cumene | — | 异丙苯 | 異丙苯 | 中間體 | Propylene、Benzene |  |
| Cyclohexane | — | 环己烷 | 環己烷 | 中間體 | Benzene | `cn.spot.cyclohexane` |
| Cyclohexanol | — | 环己醇 | 環己醇 | 中間體 | Benzene |  |
| Cyclohexanone | — | 环己酮 | 環己酮 | 中間體 | Cyclohexane | `cn.spot.cyclohexanone` |
| Diphenylmethane Diisocyanate | MDI | MDI（二苯基甲烷二异氰酸酯） | 二苯基甲烷二異氰酸酯 | 中間體 | Aniline | `cn.spot.mdi` |
| Ethylbenzene | EB | 乙苯 | 乙苯 | 中間體 | Ethylene、Benzene |  |
| Isophorone | — | 异佛尔酮 | 異佛爾酮 | 中間體 | Acetone |  |
| Isophorone Diisocyanate | IPDI | 异佛尔酮二异氰酸酯 | 異佛爾酮二異氰酸酯 | 中間體 | Isophorone |  |
| Maleic Anhydride | MA | 顺酐 | 順丁烯二酸酐 | 中間體 | Benzene | `cn.spot.ma` |
| Methyl Isobutyl Ketone | MIBK | 甲基异丁基酮 | 甲基異丁基酮 | 中間體 | Acetone | `cn.spot.mibk` |
| Methyl Methacrylate | MMA | 甲基丙烯酸甲酯 | 甲基丙烯酸甲酯 | 中間體 | Acetone Cyanohydrin |  |
| Nitrobenzene | — | 硝基苯 | 硝基苯 | 中間體 | Benzene |  |
| Nonyl Phenol | NP | 壬基酚 | 壬基酚 | 中間體 | Phenol |  |
| Phenol | — | 苯酚 | 苯酚 | 中間體 | Cumene | `cn.spot.phenol` |
| Salicylic Acid | — | 水杨酸 | 水楊酸 | 中間體 | Phenol |  |
| Styrene Monomer | SM | 苯乙烯 | 苯乙烯 | 中間體 | Ethylbenzene | `cn.spot.styrene` |
| Tetrahydrofuran | THF | 四氢呋喃 | 四氫呋喃 | 中間體 | 1,4-Butanediol | `cn.spot.thf` |
| BPA-Epoxy Resin | — | 双酚A型环氧树脂 | 雙酚A型環氧樹脂 | 聚合物 | Bisphenol A |  |
| Nylon-6 | PA6 | 尼龙6 | 尼龍6 | 聚合物 | Caprolactam | `cn.spot.pa6` |
| Phenolic Resin | PF | 酚醛树脂 | 酚醛樹脂 | 聚合物 | Phenol |  |
| Poly(Methyl Methacrylate) | PMMA | 聚甲基丙烯酸甲酯（亚克力） | 壓克力（PMMA） | 聚合物 | Methyl Methacrylate | `cn.spot.pmma` |
| Polycarbonate | PC | 聚碳酸酯（PC） | 聚碳酸酯 | 聚合物 | Bisphenol A | `cn.spot.pc` |
| Polystyrene | PS | 聚苯乙烯 | 聚苯乙烯 | 聚合物 | Styrene Monomer | `cn.spot.ps` |
| Polytetrahydrofuran | PTMEG | 聚四氢呋喃（PTMEG） | 聚四亞甲基醚二醇 | 聚合物 | Tetrahydrofuran |  |
| Polyurethane | PU | 聚氨酯 | 聚胺酯 | 聚合物 | Polyether Polyol、Propylene Glycol、Toluene Diisocyanate |  |
| Rubber Antioxidant | — | 橡胶防老剂 | 橡膠防老劑 | 終端產品 | Methyl Isobutyl Ketone |  |
| Spandex | — | 氨纶 | 彈性纖維（Spandex） | 終端產品 | Diphenylmethane Diisocyanate | `cn.spot.spandex` |

## 主要產業鏈

- Crude Oil -> [Atmospheric & Vacuum Distillation 常减压蒸馏] -> Naphtha / Diesel / Kerosene / Reformed Gasoline
- Naphtha -> [Ethylene Cracker 乙烯裂解装置] -> Ethylene + Propylene + Mixed C4 + Butadiene + Carbon 5
- Reformed Gasoline -> [Aromatics Extraction 芳烃抽提] -> Benzene / Toluene / Mixed Xylene / N-Paraffin / Heavy Distillate Oil
- Heavy Distillate Oil -> [Catalytic Cracker 催化裂化装置] -> Fuel Gas / Gasoline / Diesel / Fuel Oil / LPG
- Ethylene -> HDPE / LDPE / LLDPE; Ethylene + VAM -> EVA; Ethylene + Propylene -> EPR
- Ethylene -> EDC -> VCM -> PVC
- Ethylene -> EO -> MEG -> Antifreeze / UPR / Alkyd Resin / PET; EO -> DEG / TEG / PEG -> Plasticizers / Lubricant
- Ethylene -> Acetaldehyde -> Ethyl Acetate; Ethylene -> Alpha-Olefins -> PAO / AOS / LAB
- Propylene -> PP; Propylene -> Butyraldehyde -> Butanol -> Butyl Acrylate / Butyl Acetate / DBP / DIBP
- Propylene -> ACN -> Acrylic Fiber / NBR / SAN / ABS; ACN -> Acrylamide -> Polyacrylamide; ACN -> Adiponitrile -> Hexanediamine -> Nylon-66 / Nylon-610 / PU
- Propylene -> 2-EH -> DOP / DOA / DOS / DOZ (plasticizer esters)
- Propylene -> PO -> Polyether Polyol / PG / PPG / PG Ethers -> PU / UPR / Plasticizers / Lubricant / Coating
- Propylene -> IPA -> Isopropylamine / Diisopropylamine / Isopropyl Ether / IPAC
- Benzene + Propylene -> Cumene -> Phenol + Acetone; Phenol -> Phenolic Resin / CPL / Salicylic Acid / NP; Acetone -> BPA / ACH / MIBK / Isophorone
- Acetone -> ACH -> MMA -> PMMA; BPA -> PC / BPA-Epoxy Resin; BPA + ECH -> Epoxy Resin
- Mixed C4 -> Isobutylene -> MTBE / Methacrylic Acid -> HEMA / HPMA; Mixed C4 -> Butylene -> SBA -> MEK, Butylene -> Polybutylene / Epoxybutane / Butadiene
- Ethylene + Benzene -> Ethylbenzene -> SM -> PS / SAN / UPR; SM + Butadiene -> SBL / SBR / SBS; Butadiene -> CR / BR / NBR; SM + BD + ACN -> ABS
- Carbon 5 -> Petroleum Resin
- Mixed Xylene -> OX -> Phthalic Anhydride -> DBP / DIBP / DINP / DOP / UPR; MX -> MXDA / PIA -> SIPM / Coating
- Mixed Xylene -> PX -> PTA / DMT (+ MEG) -> Polyester Chip -> PET Bottle Grade Chips / PFY / PSF; PTA/DMT -> Polyester Fiber
- Toluene -> DNT -> TDI -> PU; Toluene -> TNT / Benzoic Acid / p-TSA -> p-Cresol
- Benzene -> Cyclohexane -> Cyclohexanone / CPL -> Nylon-6; Cyclohexane & Cyclohexanol -> Adipic Acid -> Nylon-66 / PU
- Benzene -> MA -> BDO -> THF -> PTMEG; MA -> UPR
- Benzene -> Nitrobenzene -> Aniline -> MDI -> PU / Spandex

## 轉錄品質備註

- Tile r1c1 is mostly blank title space. An unidentified box at its right edge (~y=1560) receives a blue arrow down from Ethylene and a yellow arrow up from below; by color logic and overlap with r1c2 this is almost certainly the Ethylene-Propylene Rubber (EPR) junction, but the box itself was not legible on r1c1.
- All left-edge fragments on column-3 tiles were resolved against the 140px overlap with column-2 tiles (e.g. '...es/...物' = Ethoxylates, '...ine' = Ethanolamine, '...hine' = Isopropylamine tail, unreadable box feeding MDI = Aniline, '...id' feeding Nylon-66 = Adipic Acid). One exception below.
- Orange box printed '...(AE)' cut off at the left and bottom edges of r1c3 could not be matched to any box on r1c2 or r2c3; it may be a misreading of '(AF)' (Acrylic Fiber). Left out of products[]; flagged as the only unresolved box.
- Chart misprints kept as-is and normalized in canonical names: 'Adipic Dinitrile' (= adiponitrile), 'Liquified Petroleum Gas', 'PTA )' with stray space, Nylon-610 Chinese printed 聚癸二酰已二胺 (已 for 己).
- 'Acrylic Acid Fiber 丙烯酸纤维' is a nonstandard name as printed (separate box from Acrylic Fiber 腈纶); recorded verbatim.
- Boxes drawn multiple times were merged into single products: PU (6+ boxes), UPR (5+), Plasticizers (3), Coatings (4), Nylon-66 (3), CPL (2 routes), Adipic Acid (2), NBR, ABS, SAN, Cumene/Acetone/Phenol/BPA (propylene vs benzene bands), Ethylbenzene, SM, Butadiene, Polyether Polyol(s), DIBP/DBP/DOP (butanol/2-EH vs phthalic anhydride feeds), Diesel (distillation vs cat cracker).
- PET appears twice by design: 'Polyethylene Terephthalate (PET)' fed from MEG (r1c3) and 'Polyester Chip (PET) 聚酯切片' in the polyester band (r3c3). Both kept because mainland pricing treats 聚酯切片 as its own commodity.
- The chart draws a direct Propylene -> Bisphenol A edge (r2c2); chemically this runs via cumene/acetone — both feeds recorded.
- Process units excluded from products[] and used as 'via' steps in chains[]: 常减压蒸馏 Atmospheric & Vacuum Distillation, 乙烯裂解装置 Ethylene Cracker, 芳烃抽提 Aromatics Extraction, 催化裂化装置 Catalytic Cracker.
- zh_tw names for niche items (SIPM, AOS, Ethoxylates, Acrylic Acid Fiber, Spandex 彈性纖維, MEK 甲基乙基酮, Reformed Gasoline 重組汽油, PSF 聚酯棉) are best-effort standard Taiwan usage and flagged in per-product notes where uncertain.
- No legend appears anywhere on the poster; band colors were inferred from usage (blue = ethylene, orange/yellow = propylene & refinery, purple = C4, green = cracker feed / C5 / benzene, pink = xylene).

---
共 **165** 項產品、**10** 個分類、**24** 條產業鏈；
其中 **78** 項已有價格序列在抓。
