CREATE SCHEMA app;

CREATE TABLE app.studies (
    id uuid PRIMARY KEY,
    raw_sha256 text NOT NULL UNIQUE CHECK (raw_sha256 ~ '^[0-9a-f]{64}$'),
    raw_bytes bigint NOT NULL CHECK (raw_bytes > 0),
    stage text NOT NULL DEFAULT 'queued' CHECK (stage = 'queued'),
    attempt integer NOT NULL DEFAULT 1 CHECK (attempt > 0),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app.study_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    study_id uuid NOT NULL REFERENCES app.studies(id),
    attempt integer NOT NULL CHECK (attempt > 0),
    stage text NOT NULL CHECK (stage = 'queued'),
    event_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (study_id, attempt, stage)
);
