-- 003: reshape the LAB same-month view after the 2026-08-27 vantage cleanup.
-- Out: China (annual, stale 2024) and Vietnam (stopped 2023) — no time value.
-- Out: Korea own-export (stuck at 2025-12; deep 2016-2025 history stays in the store,
--      just active=0, one flag from return). In: Taiwan (mirror) and Indonesia (direct).
-- The view keeps the 同年同月 discipline: one row per month, one column per vantage.

DROP VIEW IF EXISTS v_lab_monthly;

CREATE VIEW v_lab_monthly AS
SELECT o.point_key                                                   AS month,
       MAX(CASE WHEN s.series_key = 'ph.trade.lab_import' THEN o.value_text END) AS ph_import_asia,
       MAX(CASE WHEN s.series_key = 'tw.trade.lab_export' THEN o.value_text END) AS tw_export_asia,
       MAX(CASE WHEN s.series_key = 'id.trade.lab_export' THEN o.value_text END) AS id_export_asia,
       MAX(CASE WHEN s.series_key = 'sa.trade.lab_export' THEN o.value_text END) AS sa_export_mideast
FROM observation o
JOIN series s ON s.series_id = o.series_id
WHERE s.series_key IN ('ph.trade.lab_import', 'tw.trade.lab_export',
                       'id.trade.lab_export', 'sa.trade.lab_export')
  AND o.known_to_utc IS NULL AND o.status = 'ok' AND o.point_key <> ''
GROUP BY o.point_key;

-- Retire the dropped vantages from the active set. Their observations are preserved
-- (bitemporal, append-only) — reactivate with UPDATE series SET active=1 if ever wanted.
UPDATE series SET active = 0
WHERE series_key IN ('cn.trade.lab_import', 'cn.trade.lab_export',
                     'vn.trade.lab_import', 'kr.trade.lab_export');
