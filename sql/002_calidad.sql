BEGIN;
SELECT pg_advisory_xact_lock(hashtext('artia.schema_migrations'));
CREATE TABLE IF NOT EXISTS app.schema_migrations (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
SELECT NOT EXISTS (SELECT 1 FROM app.schema_migrations WHERE version = 2) AS aplicar \gset
\if :aplicar
ALTER TABLE app.studies
    DROP CONSTRAINT studies_stage_check,
    ADD COLUMN quality jsonb,
    ADD COLUMN error_code text,
    ADD CONSTRAINT studies_stage_check CHECK (stage IN ('queued', 'validated', 'rejected', 'failed')),
    ADD CHECK ((stage = 'validated') = (quality IS NOT NULL)),
    ADD CHECK (quality IS NULL OR jsonb_typeof(quality) = 'object'),
    ADD CHECK ((stage IN ('rejected', 'failed')) = (error_code IS NOT NULL));
ALTER TABLE app.study_events
    DROP CONSTRAINT study_events_stage_check,
    ADD CONSTRAINT study_events_stage_check CHECK (stage IN ('queued', 'validated', 'rejected', 'failed'));
CREATE INDEX studies_queue ON app.studies (created_at, id) WHERE stage = 'queued';
INSERT INTO app.schema_migrations (version) VALUES (2);
\endif
COMMIT;
