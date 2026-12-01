from contextlib import contextmanager
from datetime import date
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row


class RetryNotAllowed(RuntimeError):
    """El estudio existe, pero su estado actual impide reintentarlo."""


class StudyStore:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=3)

    def ready(self):
        with self.connect() as conn:
            conn.execute("SELECT quality FROM app.studies LIMIT 1")

    @staticmethod
    def log_event(conn, study_id, attempt, stage):
        conn.execute(
            "INSERT INTO app.study_events (study_id, attempt, stage) VALUES (%s, %s, %s)",
            (study_id, attempt, stage),
        )

    @contextmanager
    def register(self, digest: str, size: int):
        """El alta se confirma cuando el llamador termina de guardar el ZIP."""
        with self.connect() as conn:
            row = conn.execute(
                """INSERT INTO app.studies (id, raw_sha256, raw_bytes)
                   VALUES (%s, %s, %s) ON CONFLICT (raw_sha256) DO NOTHING
                   RETURNING id, raw_sha256, raw_bytes, stage, attempt, created_at""",
                (uuid4(), digest, size),
            ).fetchone()
            created = row is not None
            if created:
                self.log_event(conn, row["id"], row["attempt"], row["stage"])
            else:
                row = conn.execute(
                    """SELECT id, raw_sha256, raw_bytes, stage, attempt, created_at
                       FROM app.studies WHERE raw_sha256 = %s""", (digest,)
                ).fetchone()
            yield row, created

    def get(self, study_id: UUID):
        with self.connect() as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            row = conn.execute(
                """SELECT id, raw_sha256, raw_bytes, stage, attempt, created_at, quality, error_code
                   FROM app.studies WHERE id = %s""", (study_id,)
            ).fetchone()
            if row is not None:
                row["events"] = conn.execute(
                    """SELECT attempt, stage, event_at FROM app.study_events
                       WHERE study_id = %s ORDER BY id""", (study_id,)
                ).fetchall()
            return row

    def retry_failed(self, study_id: UUID):
        with self.connect() as conn:
            row = conn.execute(
                """UPDATE app.studies SET stage = 'queued', attempt = attempt + 1, error_code = NULL
                   WHERE id = %s AND stage = 'failed' RETURNING id, attempt, stage""",
                (study_id,),
            ).fetchone()
            if row is None:
                if conn.execute("SELECT 1 FROM app.studies WHERE id = %s", (study_id,)).fetchone():
                    raise RetryNotAllowed
                return None
            self.log_event(conn, study_id, row["attempt"], row["stage"])
            return row

    def latest(self):
        with self.connect() as conn:
            return conn.execute(
                """SELECT id, stage, attempt, created_at FROM app.studies
                   ORDER BY created_at DESC, id LIMIT 15"""
            ).fetchall()

    def daily_activity(self, day: date):
        with self.connect() as conn:
            rows = conn.execute(
                """SELECT stage, count(*) AS studies, sum(raw_bytes) AS raw_bytes
                   FROM app.studies
                   WHERE created_at >= (%s::date::timestamp AT TIME ZONE 'UTC')
                     AND created_at < ((%s::date + 1)::timestamp AT TIME ZONE 'UTC')
                   GROUP BY stage ORDER BY stage""",
                (day, day),
            ).fetchall()
        return {
            "day": day,
            "studies": sum(row["studies"] for row in rows),
            "raw_bytes": sum(int(row["raw_bytes"]) for row in rows),
            "by_stage": {row["stage"]: row["studies"] for row in rows},
        }
