"""Crear las credenciales del entorno local."""

import argparse
import os
import secrets
from pathlib import Path


def crear(nombre, claves):
    ruta = Path(__file__).resolve().parents[1] / nombre
    try:
        descriptor = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print(f"Se conserva la configuración local de {nombre}")
        return
    with os.fdopen(descriptor, "w") as stream:
        for clave in claves:
            stream.write(f"{clave}={secrets.token_hex(24)}\n")
    print(f"Configuración local creada en {nombre}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--airflow", action="store_true", help="Configurar también la base del orquestador")
    args = parser.parse_args()
    crear(".env", ("POSTGRES_PASSWORD", "RSNA_DB_PASSWORD"))
    if args.airflow:
        crear(".env.airflow", ("AIRFLOW_DB_PASSWORD",))
