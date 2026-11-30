"""Contrato de intercambio entre la ejecución en Colab y el servicio local."""

import json
import math
import re
from uuid import UUID

from .verificar_modelo import MANIFEST

VERSION = "artia-train004-44-v1"
FORMATO = "artia.train004.v1"
HALLAZGOS = {
    "ACL": "Ligamento cruzado anterior", "MCL": "Ligamento colateral medial",
    "Medial Meniscus": "Menisco medial", "Lateral Meniscus": "Menisco lateral",
    "Medial OA": "Osteoartritis medial", "Lateral OA": "Osteoartritis lateral",
    "PF OA": "Osteoartritis femoropatelar", "Effusion": "Derrame articular",
    "Synovitis": "Sinovitis", "Baker's": "Quiste de Baker",
    "Contusion": "Contusión ósea", "Fracture": "Fractura",
}
CAMPOS = {
    "format", "study_id", "raw_sha256", "prepared_sha256", "model_name", "model_sha256",
    "pipeline_version", "prepare_ms", "inference_ms", "scores",
}


def validar_informe(datos):
    if not isinstance(datos, dict) or set(datos) != CAMPOS or datos["format"] != FORMATO:
        raise ValueError("Formato de informe desconocido")
    if not isinstance(datos["study_id"], str):
        raise ValueError("El identificador del estudio es inválido")
    identificador = str(UUID(datos["study_id"]))
    manifiesto = json.loads(MANIFEST.read_text())
    if (datos["model_name"] != manifiesto["experiment"] or datos["model_sha256"] != manifiesto["checkpoint_sha256"]
            or datos["pipeline_version"] != VERSION):
        raise ValueError("El modelo o la preparación difieren del contrato de Train004")
    for clave in ("raw_sha256", "prepared_sha256"):
        if not isinstance(datos[clave], str) or not re.fullmatch(r"[0-9a-f]{64}", datos[clave]):
            raise ValueError(f"Huella inválida en {clave}")
    for clave in ("prepare_ms", "inference_ms"):
        if type(datos[clave]) is not int or not 0 <= datos[clave] <= 2147483647:
            raise ValueError(f"Duración inválida en {clave}")
    scores = datos["scores"]
    if not isinstance(scores, dict) or set(scores) != set(HALLAZGOS):
        raise ValueError("El informe debe contener los 12 hallazgos de Train004")
    for valor in scores.values():
        if type(valor) not in (int, float) or not 0 <= valor <= 1 or not math.isfinite(valor):
            raise ValueError("Cada puntaje debe ser finito y estar entre 0 y 1")
    return {**datos, "study_id": identificador, "scores": {k: float(scores[k]) for k in HALLAZGOS}}
