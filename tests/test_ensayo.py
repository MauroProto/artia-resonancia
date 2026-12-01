import csv
import io

import pytest

from scripts.ensayar_recorrido import comparar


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
