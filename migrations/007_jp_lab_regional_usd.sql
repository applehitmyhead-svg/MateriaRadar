-- 007: Japan Kanto/Kansai LAB import price in USD, converting the JPY/MT regional view
-- with a month-average USD/JPY (Yahoo intl.fx.usdjpy). Month-average (not month-end) so a
-- single volatile session cannot swing the conversion. This lets the Japan customs numbers
-- sit on the same USD/MT scale as the Comtrade LAB vantages.

CREATE VIEW v_jp_lab_regional_usd AS
WITH fx AS (
    SELECT substr(o.obs_date, 1, 7)          AS month,
           AVG(CAST(o.value_text AS REAL))    AS usdjpy
    FROM observation o
    JOIN series s ON s.series_id = o.series_id
    WHERE s.series_key = 'intl.fx.usdjpy'
      AND o.known_to_utc IS NULL AND o.status = 'ok'
    GROUP BY substr(o.obs_date, 1, 7)
)
SELECT r.month,
       ROUND(r.kanto_jpy_mt  / f.usdjpy)  AS kanto_usd_mt,
       ROUND(r.kansai_jpy_mt / f.usdjpy)  AS kansai_usd_mt,
       ROUND(f.usdjpy, 2)                 AS usdjpy_avg
FROM v_jp_lab_regional r
JOIN fx f ON f.month = r.month;
