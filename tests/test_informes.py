import csv
import io
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import httpx
from verificar_actualizacion import result

from rsna_service.informe import FORMATO, HALLAZGOS, VERSION
from rsna_service.verificar_modelo import MANIFEST


def importar(informe):
    proyecto = os.environ.get("COMPOSE_PROJECT_NAME", "artia-pruebas")
    return subprocess.run(
        ["docker", "compose", "-p", proyecto, "exec", "-T", "api", "python", "-m", "rsna_service.importar_informe"],
        input=json.dumps(informe), capture_output=True, text=True, timeout=30,
    )


def test_publicar_y_descargar_sin_duplicar(zip_study):
    url = os.environ.get("ARTIA_TEST_URL", "http://127.0.0.1:8088")
    manifiesto = json.loads(MANIFEST.read_text())
    with httpx.Client(base_url=url, timeout=20, trust_env=False) as client:
        nuevo = client.post("/api/studies", content=zip_study(), headers={"Content-Type": "application/zip"})
        assert nuevo.status_code == 202
        ruta = nuevo.headers["Location"]
        estudio = result(client, ruta, "validated")
        assert client.get(ruta + "/report.json").status_code == 409
        scores = {codigo: i / 11 for i, codigo in enumerate(HALLAZGOS)}
        # Sólo el entorno de pruebas recibe un vector sintético de puntajes conocidos.
        informe = {
            "format": FORMATO, "study_id": estudio["id"], "raw_sha256": estudio["raw_sha256"],
            "model_name": manifiesto["experiment"], "model_sha256": manifiesto["checkpoint_sha256"],
            "pipeline_version": VERSION, "prepared_sha256": "1" * 64, "prepare_ms": 10,
            "inference_ms": 15, "scores": scores,
        }
        desasociado = importar({**informe, "raw_sha256": "0" * 64})
        assert desasociado.returncode and "huella del ZIP" in desasociado.stderr
        assert client.get(ruta + "/report.csv").status_code == 409
        with ThreadPoolExecutor(max_workers=2) as pool:
            respuestas = list(pool.map(importar, [informe, informe]))
        assert all(r.returncode == 0 for r in respuestas), respuestas
        assert {r.stdout.strip() for r in respuestas} == {"Informe registrado", "El mismo informe ya estaba registrado"}
        assert importar({**informe, "inference_ms": 42}).returncode == 0
        cambio = importar({**informe, "scores": {**scores, "ACL": 0.4}})
        assert cambio.returncode and "otro informe" in cambio.stderr
        completo = client.get(ruta).json()
        assert [r["stage"] for r in completo["events"]] == ["queued", "validated", "completed"]
        respuesta = client.get(ruta + "/report.json")
        assert respuesta.status_code == 200
        reporte = respuesta.json()
        assert reporte["raw_sha256"] == estudio["raw_sha256"] and reporte["model_sha256"] == informe["model_sha256"]
        assert reporte["inference_ms"] == 15
        assert [r["code"] for r in reporte["predictions"]] == list(HALLAZGOS)
        assert {r["code"]: r["score"] for r in reporte["predictions"]} == scores
        exportado = client.get(ruta + "/report.csv")
        assert exportado.status_code == 200 and "text/csv" in exportado.headers["Content-Type"]
        assert estudio["id"] in exportado.headers["Content-Disposition"]
        fila, = csv.DictReader(io.StringIO(exportado.text))
        assert fila.pop("study_id") == estudio["id"] and list(fila) == list(HALLAZGOS)
        assert {k: float(v) for k, v in fila.items()} == scores
        assert client.get(f"/api/studies/{uuid4()}/report.json").status_code == 404
        rechazado = client.post("/api/studies", content=zip_study(mixed_study=True),
                                headers={"Content-Type": "application/zip"})
        otro = result(client, rechazado.headers["Location"], "rejected")
        error = importar({**informe, "study_id": otro["id"], "raw_sha256": otro["raw_sha256"]})
        assert error.returncode and "debe estar validado" in error.stderr
