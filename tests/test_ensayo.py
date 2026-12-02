import csv
import io

import pytest

from scripts.ensayar_recorrido import comparar, comparar_referencia


def test_comparacion_de_informes_de_una_misma_carga():
    codigos = [f"hallazgo-{i}" for i in range(12)]
    estudio, huella = "ejemplo", "1" * 64
    informe = {"study_id": estudio, "raw_sha256": huella,
               "predictions": [{"code": code, "score": 0.25} for code in codigos]}
    salida = io.StringIO(newline="")
    writer = csv.writer(salida)
    writer.writerow(["study_id", *codigos])
    writer.writerow([estudio, *([0.25] * 12)])
    tabla = salida.getvalue()
    comparar(informe, tabla, estudio, huella)
    for cambio in (tabla.replace("0.25", "0.24", 1), tabla.replace("hallazgo-1,", "hallazgo-0,", 1),
                   tabla.replace(estudio, "otro"), tabla + tabla):
        with pytest.raises(ValueError):
            comparar(informe, cambio, estudio, huella)
    with pytest.raises(ValueError):
        comparar(informe, tabla, estudio, "0" * 64)


def test_referencia_comprueba_huellas_y_puntajes():
    informe = {
        "study_id": "artia", "raw_sha256": "1" * 64, "model_sha256": "2" * 64,
        "predictions": [{"code": f"hallazgo-{i}", "score": 0.25} for i in range(12)],
    }
    referencia = {**informe, "study_id": "original", "predictions": list(reversed(informe["predictions"]))}
    assert comparar_referencia(informe, referencia) == 0
    for clave in ("raw_sha256", "model_sha256"):
        with pytest.raises(ValueError, match="mismo ZIP y checkpoint"):
            comparar_referencia(informe, {**referencia, clave: "0" * 64})
    for score in (0.24, float("nan")):
        cambiado = [*referencia["predictions"][:-1], {"code": "hallazgo-0", "score": score}]
        with pytest.raises(ValueError):
            comparar_referencia(informe, {**referencia, "predictions": cambiado})
