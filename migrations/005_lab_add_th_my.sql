-- 005: add Thailand (major exporter, FOB) and Malaysia (importer, CIF) to the same-month
-- comparison view. Thailand exports 5.6-9.2 kt/month of LAB (a real supply-side signal);
-- Malaysia is a pure importer sourcing from Taiwan/Korea. Both are direct filers (no mirror,
-- no region filter — their counterparties are already intra-Asian).

DROP VIEW IF EXISTS v_lab_monthly;

CREATE VIEW v_lab_monthly AS
SELECT o.point_key                                                   AS month,
       MAX(CASE WHEN s.series_key = 'ph.trade.lab_import'       THEN o.value_text END) AS ph_import_asia,
       MAX(CASE WHEN s.series_key = 'tw.trade.lab_export_asia'  THEN o.value_text END) AS tw_export_asia,
       MAX(CASE WHEN s.series_key = 'kr.trade.lab_mirror_asia'  THEN o.value_text END) AS kr_export_asia,
       MAX(CASE WHEN s.series_key = 'id.trade.lab_export'       THEN o.value_text END) AS id_export_asia,
       MAX(CASE WHEN s.series_key = 'th.trade.lab_export'       THEN o.value_text END) AS th_export_asia,
       MAX(CASE WHEN s.series_key = 'my.trade.lab_import'       THEN o.value_text END) AS my_import_asia,
       MAX(CASE WHEN s.series_key = 'sa.trade.lab_export'       THEN o.value_text END) AS sa_export_mideast
FROM observation o
JOIN series s ON s.series_id = o.series_id
WHERE s.series_key IN ('ph.trade.lab_import', 'tw.trade.lab_export_asia',
                       'kr.trade.lab_mirror_asia', 'id.trade.lab_export',
                       'th.trade.lab_export', 'my.trade.lab_import',
                       'sa.trade.lab_export')
  AND o.known_to_utc IS NULL AND o.status = 'ok' AND o.point_key <> ''
GROUP BY o.point_key;
