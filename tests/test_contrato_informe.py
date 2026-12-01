import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest

from rsna_service.informe import FORMATO, HALLAZGOS, VERSION, validar_informe
from rsna_service.verificar_modelo import MANIFEST


def informe_de_prueba():
    manifiesto = json.loads(MANIFEST.read_text())
    return {
        "format": FORMATO, "study_id": str(uuid4()), "raw_sha256": "1" * 64,
        "prepared_sha256": "2" * 64, "model_name": manifiesto["experiment"],
        "model_sha256": manifiesto["checkpoint_sha256"], "pipeline_version": VERSION,
        "prepare_ms": 5, "inference_ms": 9, "scores": dict.fromkeys(HALLAZGOS, 0.25),
    }


def test_contrato_de_los_doce_puntajes():
    informe = informe_de_prueba()
    assert validar_informe(informe) == informe
    for invalido in (None, True, -0.01, 1.01, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="puntaje"):
            validar_informe({**informe, "scores": {**informe["scores"], "ACL": invalido}})
    for clave, valor in [("model_sha256", "0" * 64), ("scores", {}), ("raw_sha256", "corto"),
                         ("prepare_ms", True), ("study_id", None), ("pipeline_version", "otra")]:
        with pytest.raises(ValueError):
            validar_informe({**informe, clave: valor})


def test_checkpoint_incorrecto_detiene_la_ejecucion(tmp_path):
    pesos = tmp_path / "best.pt"
    pesos.write_bytes(b"fixture")
    informe = tmp_path / "informe.json"
    resultado = subprocess.run([sys.executable, "-m", "rsna_service.inferir_colab", str(tmp_path / "entrada.zip"),
                                str(pesos), str(uuid4()), str(informe)], capture_output=True, text=True)
    assert resultado.returncode != 0
    assert "tamaño del checkpoint" in resultado.stderr
    assert not informe.exists()


def test_cuaderno_distribuido_sin_salidas():
    path = Path(__file__).resolve().parents[1] / "notebooks/Train004_en_Colab.ipynb"
    contenido = json.loads(path.read_text())
    for celda in contenido["cells"]:
        if celda["cell_type"] == "code":
            assert celda["outputs"] == [] and celda["execution_count"] is None
            compile("".join(celda["source"]), str(path), "exec")
