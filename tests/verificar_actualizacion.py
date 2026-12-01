"""Probar la actualización desde el esquema inicial en un proyecto nuevo de Compose."""

import hashlib
import io
import os
import subprocess
import time
from uuid import uuid4
from zipfile import ZipFile

import httpx


def result(client, path, stage):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        response = client.get(path)
        response.raise_for_status()
        receipt = response.json()
        if receipt["stage"] != "queued":
            assert receipt["stage"] == stage, receipt
            return receipt
        time.sleep(0.1)
    raise AssertionError(f"El estudio sigue en la cola después de 30 segundos: {path}")


def main():
    compose = ["docker", "compose", "-p", os.environ["COMPOSE_PROJECT_NAME"]]
    subprocess.run([*compose, "up", "-d", "--wait", "db"], check=True)
    study_id = str(uuid4())
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("prueba.txt", study_id)
    body = buffer.getvalue()
    # El esquema inicial guarda una carga cuyo archivo todavía debe recuperarse.
    subprocess.run([
        *compose, "exec", "-T", "db", "psql", "-X", "-U", "postgres", "-d", "rsna",
        "-v", "ON_ERROR_STOP=1", "-v", f"id={study_id}", "-v", f"size={len(body)}",
        "-v", f"sha={hashlib.sha256(body).hexdigest()}",
    ], input="""BEGIN;
        INSERT INTO app.studies (id, raw_sha256, raw_bytes) VALUES (:'id', :'sha', :size);
        INSERT INTO app.study_events (study_id, attempt, stage) VALUES (:'id', 1, 'queued');
        COMMIT;""", text=True, check=True)

    subprocess.run([*compose, "up", "-d", "--build", "--wait"], check=True)
    path = f"/api/studies/{study_id}"
    with httpx.Client(base_url=f"http://127.0.0.1:{os.environ['RSNA_PORT']}", trust_env=False) as client:
        failure = result(client, path, "failed")
        assert failure["error_code"] == "storage_unavailable"
        restored = client.post("/api/studies", content=body, headers={"Content-Type": "application/zip"})
        assert restored.status_code == 200 and restored.json()["id"] == study_id
        assert client.post(path + "/retry").status_code == 202
        rejected = result(client, path, "rejected")
        assert rejected["error_code"] == "unexpected_zip_member"
        assert [(e["attempt"], e["stage"]) for e in rejected["events"]] == [
            (1, "queued"), (1, "failed"), (2, "queued"), (2, "rejected"),
        ]


if __name__ == "__main__":
    main()
