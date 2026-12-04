"""Validar la cola de estudios y registrar un resultado por intento."""

import argparse
import hashlib
import logging
import time
from pathlib import Path

from psycopg.types.json import Jsonb

from .config import Settings
from .db import StudyStore
from .domain import InvalidStudy
from .storage import Artifacts
from .validar import validate


def inspect_archive(path: Path, expected_sha: str):
    try:
        with path.open("rb") as archive:
            if hashlib.file_digest(archive, "sha256").hexdigest() != expected_sha:
                return "failed", None, "archive_checksum_mismatch"
        return "validated", validate(path), None
    except InvalidStudy as error:
        return "rejected", None, error.code
    except OSError:
        return "failed", None, "storage_unavailable"
    except Exception as error:
        logging.error("Falló el lector DICOM (%s)", type(error).__name__)
        return "failed", None, "validation_error"


def _validar(conn, store, files, study):
    stage, quality, error = inspect_archive(files.archive(study["id"]), study["raw_sha256"])
    conn.execute(
        """UPDATE app.studies SET stage = %s, quality = %s, error_code = %s WHERE id = %s""",
        (stage, Jsonb(quality) if quality is not None else None, error, study["id"]),
    )
    store.log_event(conn, study["id"], study["attempt"], stage)
    return stage


def validar_intento(store: StudyStore, files: Artifacts, study_id: str, attempt: int):
    with store.connect() as conn:
        study = conn.execute(
            """SELECT id, attempt, raw_sha256, stage FROM app.studies
               WHERE id = %s AND attempt = %s FOR UPDATE""", (study_id, attempt),
        ).fetchone()
        if not study or study["stage"] != "queued":
            return study["stage"] if study else None
        return _validar(conn, store, files, study)


def process_one(store: StudyStore, files: Artifacts):
    with store.connect() as conn:
        study = conn.execute(
            """SELECT id, attempt, raw_sha256 FROM app.studies WHERE stage = 'queued'
               ORDER BY created_at, id LIMIT 1 FOR UPDATE SKIP LOCKED"""
        ).fetchone()
        if study is None:
            return False
        _validar(conn, store, files, study)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--una-vez", action="store_true", help="Procesar a lo sumo un estudio y salir")
    args = parser.parse_args()
    settings = Settings.load()
    store, files = StudyStore(settings.dsn), Artifacts(settings.root)
    if args.una_vez:
        process_one(store, files)
        return
    while True:
        if not process_one(store, files):
            time.sleep(1)


if __name__ == "__main__":
    main()
