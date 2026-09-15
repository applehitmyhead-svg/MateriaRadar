-- 008: mainline CNY/MT spot prices in USD/MT, at each day's USD/CNY (user 2026-08-27).
-- Scope: every CNY/MT series EXCEPT Chinese futures (cn.fut.*) — i.e. the 生意社/鋼聯 spot
-- and producer quotes. The rate is as-of: the latest intl.fx.usdcny on or before the price's
-- own day, so a Chinese trading day that is an FX holiday still converts (nearest prior rate)
-- rather than dropping out. Derived view — the store keeps prices in their native currency.

CREATE VIEW v_spot_usd AS
SELECT series_key,
       obs_date,
       cny_mt,
       usdcny,
       ROUND(cny_mt / usdcny, 2) AS usd_mt
FROM (
    SELECT p.series_key,
           p.obs_date,
           p.value_num AS cny_mt,
           (SELECT f.value_num FROM v_price f
            WHERE f.series_key = 'intl.fx.usdcny' AND f.obs_date <= p.obs_date
            ORDER BY f.obs_date DESC LIMIT 1) AS usdcny
    FROM v_price p
    WHERE p.unit = 'CNY/MT'
      AND p.series_key NOT LIKE 'cn.fut.%'
      AND p.value_num IS NOT NULL
)
WHERE usdcny IS NOT NULL;
