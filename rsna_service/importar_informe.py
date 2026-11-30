"""Registrar en Artia el informe JSON descargado de Colab por la entrada estándar."""

import argparse
import json
import sys

from .config import Settings
from .db import StudyStore
from .informes_db import publicar


def claves_unicas(pares):
    salida = {}
    for clave, valor in pares:
        if clave in salida:
            raise ValueError("El informe contiene una clave repetida")
        salida[clave] = valor
    return salida


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    try:
        datos = json.load(sys.stdin, object_pairs_hook=claves_unicas)
        creado = publicar(StudyStore(Settings.load().dsn), datos)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print("Informe registrado" if creado else "El mismo informe ya estaba registrado")


if __name__ == "__main__":
    main()
