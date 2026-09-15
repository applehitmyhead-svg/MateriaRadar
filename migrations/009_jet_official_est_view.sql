-- 009: 航空煤油官方出廠價的公式推估 (user 2026-08-28: 「用公式推導把航煤 2017-12→2023-08
-- 缺檔補上」). Derived view — no synthetic observations enter the store.
--
-- The public NDRC mechanism prices month M off the PREVIOUS month's import parity:
--   est(M) = MOPS-proxy(M-1) × FX(M) × (1 + VAT_era)          [tariff = 0, no premium]
-- MOPS Singapore is paid, so the proxy is the average of two free transaction-based
-- legs that bracket it: Korea customs jet FOB (kr.customs.jet_export, USD/MT) and the
-- EIA US Gulf jet monthly mean (intl.spot.kerosene USD/gal × 330.96). VAT era:
-- 17% before 2018-05, 16% to 2019-03, 13% since 2019-04.
--
-- Calibrated on the 137 months where the official price is KNOWN (NDRC archive
-- 2005-2017 + 中石化 notices 2023-26): zero fitted parameters, era bias -4.3%/+0.6%,
-- sd ~3-4%. Blind mid-gap checks: 2020-05 est 1,661 vs official 1,680 (-1.2%);
-- transition months lag (2020-04 -12.5%, 2022-06 +8.4%) — the mechanism itself lags
-- shocks by design (last-month pricing), so spike-month error is structural, not a bug.
--
-- actual_cny_mt carries the known official where one exists, so est vs actual is
-- inspectable in one query; consumers fill gaps with est only where actual is NULL.

CREATE VIEW v_jet_official_est AS
WITH fxm AS (
    SELECT substr(obs_date, 1, 7) AS ym, AVG(value_num) AS rate
    FROM v_price
    WHERE series_key = 'intl.fx.usdcny' AND value_num IS NOT NULL
    GROUP BY 1
),
kr AS (
    SELECT substr(obs_date, 1, 7) AS ym, value_num AS usd_mt
    FROM v_price
    WHERE series_key = 'kr.customs.jet_export' AND value_num IS NOT NULL
),
usg AS (
    SELECT substr(obs_date, 1, 7) AS ym, AVG(value_num) * 330.96 AS usd_mt
    FROM v_price
    WHERE series_key = 'intl.spot.kerosene' AND value_num IS NOT NULL
    GROUP BY 1
),
act AS (
    -- Known officials: NDRC archive + 中石化 canonical + 中石油 backup (a month the
    -- twin carries — 2026-08's empty-body Sinopec article — is KNOWN, not estimable).
    SELECT ym, cny_mt FROM (
        SELECT substr(obs_date, 1, 7) AS ym, value_num AS cny_mt,
               ROW_NUMBER() OVER (PARTITION BY substr(obs_date, 1, 7) ORDER BY
                 CASE series_key WHEN 'cn.spot.jet_kerosene_official' THEN 0
                                 WHEN 'cn.spot.jet_kerosene_ndrc' THEN 1
                                 ELSE 2 END) AS pick
        FROM v_price
        WHERE series_key IN ('cn.spot.jet_kerosene_ndrc', 'cn.spot.jet_kerosene_official',
                             'cn.spot.jet_kerosene_official_petro')
          AND value_num IS NOT NULL
    ) WHERE pick = 1
)
SELECT fxm.ym,
       ROUND((kr.usd_mt + usg.usd_mt) / 2 * fxm.rate
             * (CASE WHEN fxm.ym < '2018-05' THEN 1.17
                     WHEN fxm.ym < '2019-04' THEN 1.16
                     ELSE 1.13 END)) AS est_cny_mt,
       act.cny_mt AS actual_cny_mt
FROM fxm
JOIN kr  ON kr.ym  = strftime('%Y-%m', date(fxm.ym || '-01', '-1 month'))
JOIN usg ON usg.ym = strftime('%Y-%m', date(fxm.ym || '-01', '-1 month'))
LEFT JOIN act ON act.ym = fxm.ym;
