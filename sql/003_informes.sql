BEGIN;
SELECT pg_advisory_xact_lock(hashtext('artia.schema_migrations'));
SELECT NOT EXISTS (SELECT 1 FROM app.schema_migrations WHERE version = 3) AS aplicar \gset
\if :aplicar
ALTER TABLE app.studies
    DROP CONSTRAINT studies_stage_check,
    DROP CONSTRAINT studies_check,
    ADD CONSTRAINT studies_stage_check CHECK (stage IN ('queued', 'validated', 'rejected', 'failed', 'completed')),
    ADD CONSTRAINT studies_quality_stage CHECK ((stage IN ('validated', 'completed')) = (quality IS NOT NULL));
ALTER TABLE app.study_events
    DROP CONSTRAINT study_events_stage_check,
    ADD CONSTRAINT study_events_stage_check CHECK (stage IN ('queued', 'validated', 'rejected', 'failed', 'completed'));

CREATE TABLE app.reports (
    study_id uuid PRIMARY KEY REFERENCES app.studies(id),
    prepared_sha256 text NOT NULL CHECK (prepared_sha256 ~ '^[0-9a-f]{64}$'),
    model_name text NOT NULL,
    model_sha256 text NOT NULL CHECK (model_sha256 ~ '^[0-9a-f]{64}$'),
    pipeline_version text NOT NULL,
    prepare_ms integer NOT NULL CHECK (prepare_ms >= 0),
    inference_ms integer NOT NULL CHECK (inference_ms >= 0)
);
CREATE TABLE app.findings (
    code text PRIMARY KEY,
    sort_order smallint UNIQUE NOT NULL CHECK (sort_order BETWEEN 1 AND 12)
);
INSERT INTO app.findings (code, sort_order) VALUES
    ('ACL', 1), ('MCL', 2), ('Medial Meniscus', 3), ('Lateral Meniscus', 4),
    ('Medial OA', 5), ('Lateral OA', 6), ('PF OA', 7), ('Effusion', 8),
    ('Synovitis', 9), ('Baker''s', 10), ('Contusion', 11), ('Fracture', 12);
CREATE TABLE app.predictions (
    study_id uuid NOT NULL REFERENCES app.reports(study_id),
    finding_code text NOT NULL REFERENCES app.findings(code),
    score double precision NOT NULL CHECK (score >= 0 AND score <= 1),
    PRIMARY KEY (study_id, finding_code)
);
INSERT INTO app.schema_migrations (version) VALUES (3);
\endif
COMMIT;
