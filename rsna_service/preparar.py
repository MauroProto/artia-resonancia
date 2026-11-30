"""Preparar la entrada de Train004 a partir de un ZIP de un solo estudio."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import numpy as np

from .dicom import materialize
from .domain import InvalidStudy
from .geometria import preparar_ventanas

VERSION = "artia-train004-44-v1"


def preparar(raw: Path, destino: Path):
    if destino.exists():
        raise FileExistsError(f"La carpeta de salida ya existe: {destino}")
    destino.parent.mkdir(parents=True, exist_ok=True)
    manifiesto = json.loads(Path(__file__).with_name("model_manifest.json").read_text())
    inicio = perf_counter()
    with TemporaryDirectory(dir=destino.parent) as temporal:
        raiz = Path(temporal)
        with raw.open("rb") as entrada:
            raw_sha = hashlib.file_digest(entrada, "sha256").hexdigest()
            entrada.seek(0)
            exam = materialize(entrada, raiz)
        arrays, elegidas = preparar_ventanas(exam, raiz, manifiesto["eval_per_slot"], manifiesto["resolution"])
        salida = raiz / "salida"
        salida.mkdir()
        ventanas = salida / "ventanas.npz"
        np.savez_compressed(ventanas, **arrays)
        with ventanas.open("rb") as datos:
            huella = hashlib.file_digest(datos, "sha256").hexdigest()
        recibo = {
            "raw_sha256": raw_sha, "prepared_sha256": huella, "pipeline_version": VERSION,
            "quality": {**exam.quality, "slots_selected": elegidas, "valid_windows": int(arrays["valid"].sum()),
                        "total_windows": len(arrays["valid"])},
            "prepare_ms": round((perf_counter() - inicio) * 1000),
        }
        (salida / "preparacion.json").write_text(json.dumps(recibo, indent=2) + "\n")
        salida.rename(destino)
    return recibo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("salida", type=Path, help="Carpeta nueva para las ventanas y el recibo")
    args = parser.parse_args()
    try:
        recibo = preparar(args.zip, args.salida)
    except (OSError, InvalidStudy) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(recibo["quality"]))


if __name__ == "__main__":
    main()
