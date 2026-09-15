-- 004: point the same-month comparison view at the CLEAN Asian-mirror columns.
-- Path A (user 2026-08-27): keep the raw full-mirror series (tw.trade.lab_export,
-- kr.trade.lab_mirror) as the honest customs record, but the cross-vantage comparison
-- reads the Asian-filtered CIF, which shares a logistics basis (no ISO-tank/tank-rental
-- European distortion). Korea returns here via its Asian mirror (own-export filing stalled
-- at 2025-12; see kr.trade.lab_export, deactivated). The raw full-mirror series remain
-- directly queryable — they are simply not columns in this comparison view.

DROP VIEW IF EXISTS v_lab_monthly;

CREATE VIEW v_lab_monthly AS
SELECT o.point_key                                                   AS month,
       MAX(CASE WHEN s.series_key = 'ph.trade.lab_import'       THEN o.value_text END) AS ph_import_asia,
       MAX(CASE WHEN s.series_key = 'tw.trade.lab_export_asia'  THEN o.value_text END) AS tw_export_asia,
       MAX(CASE WHEN s.series_key = 'kr.trade.lab_mirror_asia'  THEN o.value_text END) AS kr_export_asia,
       MAX(CASE WHEN s.series_key = 'id.trade.lab_export'       THEN o.value_text END) AS id_export_asia,
       MAX(CASE WHEN s.series_key = 'sa.trade.lab_export'       THEN o.value_text END) AS sa_export_mideast
FROM observation o
JOIN series s ON s.series_id = o.series_id
WHERE s.series_key IN ('ph.trade.lab_import', 'tw.trade.lab_export_asia',
                       'kr.trade.lab_mirror_asia', 'id.trade.lab_export',
                       'sa.trade.lab_export')
  AND o.known_to_utc IS NULL AND o.status = 'ok' AND o.point_key <> ''
GROUP BY o.point_key;
