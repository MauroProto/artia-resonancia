"""Medir una carga desde el primer byte enviado hasta la recuperación del informe."""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.request import Request, urlopen
from uuid import UUID

TOLERANCIA_PUNTAJES = 1e-5


def comparar(informe, tabla, estudio, huella):
    filas = list(csv.DictReader(io.StringIO(tabla)))
    puntajes = informe.get("predictions", [])
    if informe.get("study_id") != estudio or informe.get("raw_sha256") != huella:
        raise ValueError("El JSON pertenece a otra carga")
    if len(filas) != 1 or filas[0].get("study_id") != estudio or len(puntajes) != 12:
        raise ValueError("Los informes deben identificar el estudio y sus doce puntajes")
    fila = filas[0]
    codigos = [p["code"] for p in puntajes]
    if len(set(codigos)) != 12 or list(fila) != ["study_id", *codigos]:
        raise ValueError("Las columnas del CSV difieren de los hallazgos del JSON")
    for item in puntajes:
        valor = item["score"]
        if (type(valor) not in (float, int) or not 0 <= valor <= 1 or not math.isfinite(valor)
                or float(fila[item["code"]]) != valor):
            raise ValueError("Los puntajes de JSON y CSV deben coincidir y estar entre 0 y 1")


def comparar_referencia(informe, referencia):
    """Comparar puntajes del mismo ZIP y checkpoint aunque cambie el UUID."""
    if any(informe[clave] != referencia.get(clave) for clave in ("raw_sha256", "model_sha256")):
        raise ValueError("La referencia debe corresponder al mismo ZIP y checkpoint")
    esperado = referencia.get("predictions")
    if not isinstance(esperado, list) or len(esperado) != 12:
        raise ValueError("La referencia debe contener doce puntajes")
    scores = {}
    for item in esperado:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str):
            raise ValueError("La referencia contiene un hallazgo inválido")
        score = item.get("score")
        if type(score) not in (int, float) or not 0 <= score <= 1:
            raise ValueError("La referencia contiene un puntaje inválido")
        scores[item["code"]] = score
    if scores.keys() != {item["code"] for item in informe["predictions"]}:
        raise ValueError("Los hallazgos del informe difieren de la referencia")
    delta = max(abs(item["score"] - scores[item["code"]]) for item in informe["predictions"])
    if delta > TOLERANCIA_PUNTAJES:
        raise ValueError(f"Los puntajes difieren de la referencia (máximo {delta:.8g})")
    return delta


def ejecutar_en_cpu(archivo, checkpoint, estudio, limite):
    def restante():
        segundos = limite - time.monotonic()
        if segundos <= 0:
            raise TimeoutError("Venció la espera durante la ejecución local")
        return segundos

    with TemporaryDirectory(prefix="artia-ensayo-") as temporal:
        informe = Path(temporal) / "informe.json"
        subprocess.run(
            [sys.executable, "-m", "rsna_service.inferir_colab", archivo, checkpoint, estudio, informe],
            env={**os.environ, "CUDA_VISIBLE_DEVICES": ""}, check=True, timeout=restante(), stdout=sys.stderr,
        )
        with informe.open("rb") as entrada:
            subprocess.run(
                ["docker", "compose", "exec", "-T", "api", "python", "-m", "rsna_service.importar_informe"],
                stdin=entrada, stdout=sys.stderr, check=True, timeout=restante(),
            )


def ensayar(archivo, base, hasta, espera, *, checkpoint=None, referencia=None):
    base = base.rstrip("/") + "/api/studies"
    with archivo.open("rb") as entrada:
        huella = hashlib.file_digest(entrada, "sha256").hexdigest()
        entrada.seek(0)
        solicitud = Request(base, data=entrada, method="POST", headers={
            "Content-Type": "application/zip", "Content-Length": str(archivo.stat().st_size),
        })
        inicio = time.monotonic()
        with urlopen(solicitud, timeout=espera) as respuesta:
            http = respuesta.status
            alta = json.load(respuesta)
    estudio = str(UUID(alta["id"]))
    if http not in (200, 202) or alta["raw_sha256"] != huella or alta["duplicate"] != (http == 200):
        raise ValueError("La recepción difiere del ZIP enviado")
    url = f"{base}/{estudio}"
    print(f"Estudio {estudio}", file=sys.stderr, flush=True)
    estado = None
    limite = inicio + espera
    inferencia_local = False

    def descargar(direccion):
        restante = limite - time.monotonic()
        if restante <= 0:
            raise TimeoutError(f"Venció la espera con el estudio en {estado or 'recepción'}")
        with urlopen(direccion, timeout=min(30, restante)) as respuesta:
            return respuesta.read()

    while True:
        ficha = json.loads(descargar(url))
        if ficha["stage"] != estado:
            estado = ficha["stage"]
            print(estado, file=sys.stderr, flush=True)
        if estado in ("rejected", "failed"):
            raise ValueError(f"El estudio quedó en {estado}: {ficha.get('error_code')}")
        if estado == "completed" or (hasta == "validacion" and estado == "validated"):
            break
        if estado == "validated" and checkpoint is not None and not inferencia_local:
            ejecutar_en_cpu(archivo, checkpoint, estudio, limite)
            inferencia_local = True
        time.sleep(min(0.5, max(0, limite - time.monotonic())))

    comprobante = {"study_id": estudio, "raw_sha256": huella, "http_carga": http,
                   "etapa": estado, "calidad": ficha.get("quality")}
    if hasta == "informe":
        informe = json.loads(descargar(url + "/report.json"))
        comparar(informe, descargar(url + "/report.csv").decode("utf-8"), estudio, huella)
        comprobante.update(puntajes_verificados=12, preparacion_ms=informe["prepare_ms"],
                           inferencia_ms=informe["inference_ms"], modelo=informe["model_name"])
        if checkpoint is not None:
            comprobante["inferencia_local_ejecutada"] = inferencia_local
        if referencia is not None:
            comprobante["diferencia_maxima_puntajes"] = comparar_referencia(informe, referencia)
            comprobante["tolerancia_puntajes"] = TOLERANCIA_PUNTAJES
    segundos = time.monotonic() - inicio
    comprobante["tiempo_observado_s"] = round(segundos, 3)
    comprobante["cumple_90_s"] = segundos <= 90 if hasta == "informe" and http == 202 else None
    return comprobante


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--url", default="http://127.0.0.1:8086")
    parser.add_argument("--hasta", choices=["validacion", "informe"], default="informe")
    parser.add_argument("--espera", type=int, default=600, help="Tiempo máximo del ensayo en segundos")
    parser.add_argument("--checkpoint-local", type=Path, help="Ejecutar Train004 en CPU e importar el informe")
    parser.add_argument("--referencia", type=Path, help="JSON de puntajes publicado para el mismo ZIP y checkpoint")
    args = parser.parse_args()
    if args.espera <= 0:
        parser.error("La espera debe ser mayor que cero")
    if args.hasta == "validacion" and (args.checkpoint_local or args.referencia):
        parser.error("Las opciones de inferencia y referencia requieren esperar el informe")
    try:
        referencia = json.loads(args.referencia.read_text()) if args.referencia else None
        if args.referencia and not isinstance(referencia, dict):
            raise ValueError("La referencia debe ser un objeto JSON")
        resultado = ensayar(
            args.zip, args.url, args.hasta, args.espera, checkpoint=args.checkpoint_local, referencia=referencia,
        )
    except (OSError, ValueError, URLError, subprocess.SubprocessError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
