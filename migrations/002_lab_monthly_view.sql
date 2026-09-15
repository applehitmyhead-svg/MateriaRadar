-- 002: same-month LAB comparison view (user's rule: compare 同年同月 only).
-- One row per calendar month, one column per customs vantage point, so the
-- cross-country comparison is a single SELECT with no date-alignment footguns.
CREATE VIEW v_lab_monthly AS
SELECT o.point_key                                                   AS month,
       MAX(CASE WHEN s.series_key = 'ph.trade.lab_import' THEN o.value_text END) AS ph_import_asia,
       MAX(CASE WHEN s.series_key = 'sa.trade.lab_export' THEN o.value_text END) AS sa_export_mideast,
       MAX(CASE WHEN s.series_key = 'kr.trade.lab_export' THEN o.value_text END) AS kr_export_primary,
       MAX(CASE WHEN s.series_key = 'vn.trade.lab_import' THEN o.value_text END) AS vn_import_mirror
FROM observation o
JOIN series s ON s.series_id = o.series_id
WHERE s.series_key IN ('ph.trade.lab_import', 'sa.trade.lab_export',
                       'kr.trade.lab_export', 'vn.trade.lab_import')
  AND o.known_to_utc IS NULL AND o.status = 'ok' AND o.point_key <> ''
GROUP BY o.point_key;
