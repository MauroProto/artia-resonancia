BEGIN;
SELECT pg_advisory_xact_lock(hashtext('artia.analitica'));
SELECT 'CREATE ROLE artia_analitica LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'artia_analitica')
\gexec
ALTER ROLE artia_analitica PASSWORD :'clave';
GRANT CONNECT ON DATABASE rsna TO artia_analitica;
GRANT USAGE ON SCHEMA app TO artia_analitica;
GRANT SELECT (id, created_at, raw_bytes, stage) ON app.studies TO artia_analitica;
GRANT SELECT (study_id, stage, event_at) ON app.study_events TO artia_analitica;
GRANT SELECT (study_id, model_name, prepare_ms, inference_ms) ON app.reports TO artia_analitica;
GRANT SELECT (study_id, finding_code, score) ON app.predictions TO artia_analitica;
GRANT SELECT (code, sort_order) ON app.findings TO artia_analitica;
CREATE SCHEMA IF NOT EXISTS mart AUTHORIZATION artia_analitica;
COMMIT;
