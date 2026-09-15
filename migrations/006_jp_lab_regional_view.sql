-- 006: Japan Kanto/Kansai LAB import price, tonnage-weighted from the four port series.
-- Kanto = 東京 + 横浜, Kansai = 大阪 + 神戸 (user 2026-08-27). Each port observation carries
-- its month's tonnage in value_raw as "<t>t/n=<n>"; the weight is recovered by reading the
-- number before 't', so the regional price is a true weight-weighted mean of its ports, not
-- a flat average. Values are JPY/MT (the customs-native basis); convert with FX when
-- comparing to the USD customs series.

CREATE VIEW v_jp_lab_regional AS
WITH port AS (
    SELECT o.point_key AS month,
           CASE s.series_key
               WHEN 'jp.trade.lab_import_tokyo'    THEN 'kanto'
               WHEN 'jp.trade.lab_import_yokohama' THEN 'kanto'
               WHEN 'jp.trade.lab_import_osaka'    THEN 'kansai'
               WHEN 'jp.trade.lab_import_kobe'     THEN 'kansai'
           END                                      AS region,
           CAST(o.value_text AS REAL)               AS jpy_mt,
           CAST(substr(o.value_raw, 1, instr(o.value_raw, 't') - 1) AS REAL) AS tonnes
    FROM observation o
    JOIN series s ON s.series_id = o.series_id
    WHERE s.series_key IN ('jp.trade.lab_import_tokyo', 'jp.trade.lab_import_yokohama',
                           'jp.trade.lab_import_osaka', 'jp.trade.lab_import_kobe')
      AND o.known_to_utc IS NULL AND o.status = 'ok' AND o.point_key <> ''
)
SELECT month,
       ROUND(SUM(CASE WHEN region = 'kanto' THEN jpy_mt * tonnes END)
             / NULLIF(SUM(CASE WHEN region = 'kanto' THEN tonnes END), 0))  AS kanto_jpy_mt,
       ROUND(SUM(CASE WHEN region = 'kansai' THEN jpy_mt * tonnes END)
             / NULLIF(SUM(CASE WHEN region = 'kansai' THEN tonnes END), 0)) AS kansai_jpy_mt
FROM port
GROUP BY month;
