"""Recorrido de integración para el proyecto Compose de pruebas con Airflow."""

import os
import subprocess
import time

import httpx
from test_informes import importar, informe_de_prueba

from scripts.ensayar_recorrido import comparar


def esperar(client, ruta, etapa):
    limite = time.monotonic() + 180
    while time.monotonic() < limite:
        respuesta = client.get(ruta)
        respuesta.raise_for_status()
        ficha = respuesta.json()
        if ficha["stage"] == etapa:
            return ficha
        assert ficha["stage"] in {"queued", "validated"}, ficha
        time.sleep(1)
    raise AssertionError(f"El estudio {ruta} sigue en {ficha['stage']}, se esperaba {etapa}")


def test_airflow_valida_y_publica_al_recibir_el_informe(zip_study):
    proyecto = os.environ["COMPOSE_PROJECT_NAME"]
    compose = ["docker", "compose", "-p", proyecto]
    cabeceras = {"Content-Type": "application/zip"}
    with httpx.Client(base_url=os.environ["ARTIA_TEST_URL"], timeout=20, trust_env=False) as client:
        alta = client.post("/api/studies", content=zip_study(), headers=cabeceras)
        assert alta.status_code == 202
        ruta = alta.headers["Location"]
        estudio = esperar(client, ruta, "validated")
        assert client.get(ruta + "/report.json").status_code == 409

        # Otro estudio avanza aunque el primero todavía espere a Colab.
        otro = client.post("/api/studies", content=zip_study(mixed_study=True), headers=cabeceras)
        assert otro.status_code == 202
        esperar(client, otro.headers["Location"], "rejected")

        informe = informe_de_prueba(estudio)
        subprocess.run([*compose, "stop", "procesador"], check=True)
        try:
            recibido = importar(informe)
            assert recibido.returncode == 0 and "para publicar con Airflow" in recibido.stdout
            assert importar({**informe, "inference_ms": 99}).returncode == 0
            conflicto = importar({**informe, "scores": {**informe["scores"], "ACL": 0.75}})
            assert conflicto.returncode and "otro informe" in conflicto.stderr
            assert client.get(ruta + "/report.json").status_code == 409
        finally:
            subprocess.run([*compose, "start", "procesador"], check=True)

        publicado = esperar(client, ruta, "completed")
        assert [(e["attempt"], e["stage"]) for e in publicado["events"]] == [
            (1, "queued"), (1, "validated"), (1, "completed"),
        ]
        reporte = client.get(ruta + "/report.json")
        tabla = client.get(ruta + "/report.csv")
        assert reporte.status_code == tabla.status_code == 200
        comparar(reporte.json(), tabla.text, estudio["id"], estudio["raw_sha256"])
        assert {p["code"]: p["score"] for p in reporte.json()["predictions"]} == informe["scores"]
        assert reporte.json()["inference_ms"] == informe["inference_ms"]
        assert importar(informe).returncode == 0
