-- migrations/001_init.sql — feedstock schema v1 (SQLite, stdlib sqlite3)
--
-- Connection pragmas are set on every connect() in db.py, NOT here:
--   journal_mode=WAL, foreign_keys=ON, busy_timeout=10000, synchronous=NORMAL
-- PRAGMA user_version is persistent database state and is written ONLY by migrate().
--
-- TIME FORMAT: every *_utc column is TEXT, exactly 'YYYY-MM-DDTHH:MM:SS.mmmZ' (24 chars,
-- milliseconds always present) so lexical order == chronological order. clock.ts() is the
-- only producer.
-- OPEN INTERVAL: known_to_utc IS NULL. No '9999-12-31' sentinel anywhere — a sentinel is
-- one formatting slip away from silently disabling the uniqueness guarantee.

CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

-- ------------------------------------------------------------------ registry
CREATE TABLE series (
  series_id        INTEGER PRIMARY KEY,
  series_key       TEXT NOT NULL UNIQUE,   -- 'cn.spot.100ppi.丁酮'
  source_type      TEXT NOT NULL,          -- registry key: 'ppi_board' | 'czce_daily' | 'yahoo_chart'
  display_name     TEXT NOT NULL DEFAULT '',
  active           INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
  created_utc      TEXT NOT NULL,
  cursor_obs_date  TEXT,                   -- MAX obs_date ever RECEIVED; never retreats
  last_success_utc TEXT,
  last_attempt_utc TEXT,
  CHECK (cursor_obs_date IS NULL OR
         cursor_obs_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]')
);

-- Every semantic property of a series is VERSIONED; `series` holds identity only.
-- Mutating unit/tz in place would silently re-interpret years of stored history.
CREATE TABLE series_version (
  sv_id          INTEGER PRIMARY KEY,
  series_id      INTEGER NOT NULL REFERENCES series(series_id),
  version        INTEGER NOT NULL,
  unit           TEXT NOT NULL,            -- 'CNY/MT', 'USD/bbl', 'CNY/index'
  currency       TEXT NOT NULL,            -- ISO-4217 or 'IDX'
  quantity_unit  TEXT,                     -- 'MT', 'bbl', NULL for indices
  tz             TEXT NOT NULL,            -- IANA name, never an offset
  frequency      TEXT NOT NULL CHECK (frequency IN ('D','B','W','M','Q','I')),
  price_type     TEXT NOT NULL DEFAULT 'assessment',
  decimals       INTEGER NOT NULL DEFAULT 6 CHECK (decimals BETWEEN 0 AND 10),
  on_duplicate   TEXT NOT NULL DEFAULT 'error' CHECK (on_duplicate IN ('error','last_wins')),
  parser_version TEXT NOT NULL DEFAULT '1',
  config_json    TEXT NOT NULL,            -- frozen copy of the [[series]] block, secrets stripped
  config_hash    TEXT NOT NULL,            -- sha256 over canonical config_json
  valid_from_utc TEXT NOT NULL,
  UNIQUE (series_id, version)
);
CREATE INDEX ix_sv_series ON series_version(series_id, version DESC);

-- ----------------------------------------------------------------------- run
CREATE TABLE run (
  run_id       INTEGER PRIMARY KEY,
  mode         TEXT NOT NULL CHECK (mode IN ('ingest','backfill','reparse','capture','check')),
  trigger      TEXT NOT NULL CHECK (trigger IN ('cli','scheduler')),
  started_utc  TEXT NOT NULL,
  finished_utc TEXT,
  status       TEXT NOT NULL CHECK (status IN ('running','ok','partial','failed','crashed')),
  argv         TEXT NOT NULL,              -- redacted
  host         TEXT NOT NULL,
  pid          INTEGER NOT NULL,
  code_version TEXT NOT NULL,
  n_series    INTEGER NOT NULL DEFAULT 0, n_failed    INTEGER NOT NULL DEFAULT 0,
  n_new       INTEGER NOT NULL DEFAULT 0, n_revised   INTEGER NOT NULL DEFAULT 0,
  n_unchanged INTEGER NOT NULL DEFAULT 0,
  exit_code INTEGER, error TEXT
);
CREATE INDEX ix_run_started ON run(started_utc DESC);

CREATE TABLE run_series (
  run_id    INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
  series_id INTEGER NOT NULL REFERENCES series(series_id),
  status    TEXT NOT NULL CHECK (status IN ('ok','skipped','failed','no_data','not_modified')),
  window_start TEXT, window_end TEXT,
  n_new INTEGER NOT NULL DEFAULT 0, n_revised INTEGER NOT NULL DEFAULT 0,
  n_unchanged INTEGER NOT NULL DEFAULT 0, n_rejected INTEGER NOT NULL DEFAULT 0,
  duration_ms INTEGER NOT NULL DEFAULT 0,
  error_type TEXT, error_msg TEXT,
  PRIMARY KEY (run_id, series_id)
);

-- ------------------------------------------------------ bronze: raw payloads
CREATE TABLE blob (
  sha256         TEXT PRIMARY KEY,
  byte_len       INTEGER NOT NULL,
  stored_len     INTEGER NOT NULL,
  rel_path       TEXT NOT NULL,            -- 'raw/ab/<sha>.bin.gz' under the data dir
  media_type     TEXT,
  first_seen_utc TEXT NOT NULL
);

-- One row per HTTP ATTEMPT. The provenance spine AND the replay input.
CREATE TABLE fetch (
  fetch_id     INTEGER PRIMARY KEY AUTOINCREMENT,  -- ids never reused => replay order stable
  run_id       INTEGER NOT NULL REFERENCES run(run_id) ON DELETE CASCADE,
  series_id    INTEGER NOT NULL REFERENCES series(series_id),
  sv_id        INTEGER NOT NULL REFERENCES series_version(sv_id),
  request_key  TEXT NOT NULL,              -- stable logical id (the cursor / conditional-GET key)
  label        TEXT NOT NULL DEFAULT '',
  window_start TEXT NOT NULL,              -- the window this payload was requested for;
  window_end   TEXT NOT NULL,              -- without these, reparse cannot reproduce its input
  host         TEXT NOT NULL,
  url_redacted TEXT NOT NULL,
  attempt      INTEGER NOT NULL DEFAULT 1,
  started_utc  TEXT NOT NULL,
  finished_utc TEXT NOT NULL,              -- KNOWLEDGE TIME for everything parsed from this payload
  latency_ms   INTEGER,
  http_status  INTEGER,
  outcome      TEXT NOT NULL CHECK (outcome IN
                 ('ok','not_modified','http_error','network_error','timeout','rate_limited','skipped')),
  sha256       TEXT REFERENCES blob(sha256),   -- NULL for 304 / errors
  etag TEXT, last_modified TEXT,
  error_kind TEXT, error_detail TEXT
);
CREATE INDEX ix_fetch_series_order ON fetch(series_id, fetch_id);
CREATE INDEX ix_fetch_run  ON fetch(run_id);
CREATE INDEX ix_fetch_host ON fetch(host, finished_utc DESC);

CREATE TABLE source_cursor (               -- mutable, NOT part of the audit trail
  series_id   INTEGER NOT NULL REFERENCES series(series_id),
  request_key TEXT NOT NULL,
  etag TEXT, last_modified TEXT,
  last_ok_utc TEXT,
  consecutive_failures INTEGER NOT NULL DEFAULT 0,
  next_allowed_utc TEXT,                   -- Retry-After / rate floor; survives process exit
  PRIMARY KEY (series_id, request_key)
);

-- Per-series replay watermark. A parser_version or config_hash mismatch means the archived
-- payloads must be re-folded before new data is trusted.
CREATE TABLE fold_state (
  series_id      INTEGER PRIMARY KEY REFERENCES series(series_id),
  last_fetch_id  INTEGER NOT NULL DEFAULT 0,
  parser_version TEXT NOT NULL DEFAULT '',
  config_hash    TEXT NOT NULL DEFAULT '',
  folded_utc     TEXT
);

CREATE TABLE parse_result (                -- a parse FAILURE is a record, never a lost payload
  parse_id       INTEGER PRIMARY KEY,
  fetch_id       INTEGER NOT NULL REFERENCES fetch(fetch_id) ON DELETE CASCADE,
  series_id      INTEGER NOT NULL REFERENCES series(series_id),
  parser_version TEXT NOT NULL,
  ok             INTEGER NOT NULL CHECK (ok IN (0,1)),
  n_obs          INTEGER NOT NULL DEFAULT 0,
  cover_start TEXT, cover_end TEXT,        -- what the payload is AUTHORITATIVE for
  error_kind TEXT, error_detail TEXT,
  parsed_utc     TEXT NOT NULL,
  UNIQUE (fetch_id, parser_version)
);

-- ------------------------------------------------ silver: the bitemporal fact
CREATE TABLE observation (
  obs_id       INTEGER PRIMARY KEY,
  series_id    INTEGER NOT NULL REFERENCES series(series_id),
  sv_id        INTEGER NOT NULL REFERENCES series_version(sv_id),
  obs_date     TEXT NOT NULL,              -- as the provider stated it, in sv.tz. Never converted.
  point_key    TEXT NOT NULL DEFAULT '',   -- '' daily | 'HH:MM' | 'YYYY-MM' | 'YYYY-Qn'
  revision     INTEGER NOT NULL CHECK (revision >= 0),
  status       TEXT NOT NULL CHECK (status IN ('ok','no_quote','withdrawn')),
  value_text   TEXT,                       -- canonical decimal string; the authoritative number
  value_num    REAL,                       -- convenience for charts; written by Python, never CAST in SQL
  high_text TEXT, low_text TEXT,           -- assessments are ranges: one row, one transaction
  value_raw    TEXT NOT NULL DEFAULT '',   -- verbatim provider token, e.g. '8,333.33'
  content_hash TEXT NOT NULL,              -- PROVIDER-ASSERTED FIELDS ONLY (see fold.py)
  known_from_utc   TEXT NOT NULL,          -- = fetch.finished_utc of the fetch that first asserted it
  known_from_fetch INTEGER NOT NULL REFERENCES fetch(fetch_id),
  known_to_utc     TEXT,                   -- NULL == currently believed
  known_to_fetch   INTEGER REFERENCES fetch(fetch_id),
  last_confirmed_utc TEXT NOT NULL,
  confirmations    INTEGER NOT NULL DEFAULT 1,
  observed_utc     TEXT,                   -- provider's own instant, when one genuinely exists
  row_locator      TEXT NOT NULL DEFAULT '',
  blob_sha256      TEXT REFERENCES blob(sha256),
  parser_version   TEXT NOT NULL,
  UNIQUE (series_id, obs_date, point_key, revision),
  CHECK (obs_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
  CHECK (point_key = ''
      OR point_key GLOB '[0-9][0-9]:[0-9][0-9]'
      OR point_key GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
      OR point_key GLOB '[0-9][0-9][0-9][0-9]-Q[1-4]'),
  -- value_text is a strict decimal: optional '-', at least one digit, at most one '.'
  CHECK (value_text IS NULL OR (
         length(value_text) BETWEEN 1 AND 32
     AND value_text GLOB '*[0-9]*'
     AND (value_text GLOB '[0-9]*' OR value_text GLOB '-[0-9]*')
     AND value_text NOT GLOB '*[^0-9.-]*'
     AND value_text NOT GLOB '*.*.*'
     AND value_text NOT GLOB '?*-*')),
  CHECK ((status = 'ok') = (value_text IS NOT NULL)),
  CHECK (known_to_utc IS NULL OR known_from_utc <= known_to_utc)  -- <= : same-ms revisions are legal
);

-- THE guarantee: at most one currently-believed value per point.
CREATE UNIQUE INDEX ux_obs_open ON observation(series_id, obs_date, point_key)
  WHERE known_to_utc IS NULL;
CREATE INDEX ix_obs_asof    ON observation(series_id, obs_date, known_from_utc);
CREATE INDEX ix_obs_series  ON observation(series_id, obs_date);
CREATE INDEX ix_obs_revised ON observation(series_id, obs_date) WHERE revision > 0;

-- The fact table is append-only. A stray DELETE must fail loudly, not vanish silently.
CREATE TRIGGER trg_obs_no_delete BEFORE DELETE ON observation
  WHEN (SELECT value FROM schema_meta WHERE key='rebuild_unlock') IS NULL
  BEGIN SELECT RAISE(ABORT,'observation is append-only; use `feedstock reparse --rebuild`'); END;
CREATE TRIGGER trg_blob_no_update BEFORE UPDATE ON blob
  BEGIN SELECT RAISE(ABORT,'blob is immutable'); END;
CREATE TRIGGER trg_fetch_no_update BEFORE UPDATE OF sha256, finished_utc ON fetch
  BEGIN SELECT RAISE(ABORT,'fetch provenance is immutable'); END;

-- ------------------------------------------------------------------ quality
-- Issues are deduplicated on a natural key and auto-close when the condition clears.
CREATE TABLE issue (
  issue_id   INTEGER PRIMARY KEY,
  code       TEXT NOT NULL,
  series_id  INTEGER REFERENCES series(series_id),
  obs_date   TEXT, point_key TEXT NOT NULL DEFAULT '',
  severity   TEXT NOT NULL CHECK (severity IN ('info','warn','error')),
  detail_json TEXT NOT NULL DEFAULT '{}',
  first_seen_utc TEXT NOT NULL, last_seen_utc TEXT NOT NULL,
  occurrences INTEGER NOT NULL DEFAULT 1,
  resolved_utc TEXT,
  UNIQUE (code, series_id, obs_date, point_key)
);
CREATE INDEX ix_issue_open ON issue(severity, last_seen_utc DESC) WHERE resolved_utc IS NULL;

-- --------------------------------------------------------------------- views
-- v_price SHOWS flagged values with their flags; it never filters them out.
CREATE VIEW v_price AS
SELECT s.series_key, o.obs_date, o.point_key, o.value_text, o.value_num,
       o.high_text, o.low_text, v.unit, v.currency, o.revision,
       (SELECT group_concat(i.code) FROM issue i
         WHERE i.series_id = o.series_id AND i.obs_date = o.obs_date
           AND i.point_key = o.point_key AND i.resolved_utc IS NULL) AS flags,
       o.known_from_utc, o.observed_utc
FROM observation o
JOIN series s ON s.series_id = o.series_id
JOIN series_version v ON v.sv_id = o.sv_id
WHERE o.known_to_utc IS NULL AND o.status = 'ok';

CREATE VIEW v_revision AS
SELECT s.series_key, o.obs_date, o.point_key, o.revision, o.status, o.value_text,
       o.value_raw, o.known_from_utc, o.known_to_utc, o.confirmations,
       o.blob_sha256, o.row_locator, o.parser_version
FROM observation o JOIN series s ON s.series_id = o.series_id
WHERE o.revision > 0 OR o.status <> 'ok';

-- last_ok_fetch_utc and latest_obs_date sit side by side on purpose: fetch success is not
-- data freshness, and their divergence is the failure mode nothing else catches.
CREATE VIEW v_health AS
SELECT s.series_key, s.active, v.frequency, s.cursor_obs_date,
       s.last_success_utc, s.last_attempt_utc,
       (SELECT max(f.finished_utc) FROM fetch f
         WHERE f.series_id = s.series_id AND f.outcome IN ('ok','not_modified')) AS last_ok_fetch_utc,
       (SELECT max(o.obs_date) FROM observation o
         WHERE o.series_id = s.series_id AND o.status='ok' AND o.known_to_utc IS NULL) AS latest_obs_date,
       (SELECT count(*) FROM issue i WHERE i.series_id = s.series_id
          AND i.resolved_utc IS NULL AND i.severity IN ('warn','error')) AS n_open_issues
FROM series s
JOIN series_version v ON v.sv_id = (SELECT max(sv_id) FROM series_version x WHERE x.series_id = s.series_id);

-- ------------------------------------------------------------ the as-of query
-- SELECT obs_date, point_key, value_text FROM observation
--  WHERE series_id = :sid AND obs_date BETWEEN :d0 AND :d1 AND status = 'ok'
--    AND known_from_utc <= :as_of
--    AND (known_to_utc IS NULL OR :as_of < known_to_utc)
--  ORDER BY obs_date, point_key;
