"""Ejecutar Train004 en Colab y escribir el informe de un estudio de Artia."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import UUID

from .informe import FORMATO, HALLAZGOS, validar_informe
from .verificar_modelo import MANIFEST, verify_checkpoint


def puntuar(checkpoint, ventanas, manifiesto):
    import numpy as np
    import torch

    from .geometria import CORPUS_SPEC
    from .red_train004 import KneeClassifier

    guardado = torch.load(checkpoint, map_location="cpu", weights_only=True)
    config = guardado["config"]
    campos = ("experiment", "backbone", "resolution", "eval_per_slot", "normalization")
    if (any(config.get(k, "imagenet" if k == "normalization" else None) != manifiesto[k] for k in campos)
            or json.dumps(guardado["corpus_spec"], sort_keys=True) != json.dumps(CORPUS_SPEC, sort_keys=True)):
        raise ValueError("La configuración interna del checkpoint difiere del manifiesto")
    dispositivo = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if dispositivo.type == "cpu":
        torch.set_num_threads(4)
    red = KneeClassifier(config["backbone"], dropout=config["dropout"])
    red.load_state_dict(guardado["model"], strict=True)
    del guardado
    red.to(dispositivo).eval()
    with np.load(ventanas, allow_pickle=False) as datos, torch.inference_mode():
        images, slots, positions, valid = (
            torch.from_numpy(datos[k]).unsqueeze(0).to(dispositivo) for k in ("images", "slots", "positions", "valid")
        )
        x = images.float() / 255.0
        media = x.new_tensor([0.485, 0.456, 0.406]).view(1, 1, 3, 1, 1)
        desvio = x.new_tensor([0.229, 0.224, 0.225]).view(1, 1, 3, 1, 1)
        valores = red((x - media) / desvio, slots, positions, valid).sigmoid()[0]
        if valores.shape != (len(HALLAZGOS),):
            raise ValueError("La red devolvió una cantidad inesperada de puntajes")
        return dict(zip(HALLAZGOS, valores.cpu().tolist(), strict=True))


def ejecutar(raw: Path, checkpoint: Path, estudio: UUID, salida: Path):
    if salida.exists():
        raise FileExistsError(f"El informe ya existe: {salida}")
    manifiesto = json.loads(MANIFEST.read_text())
    huella = verify_checkpoint(checkpoint, manifiesto)
    from .preparar import preparar

    salida.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=salida.parent) as temporal:
        carpeta = Path(temporal)
        recibo = preparar(raw, carpeta / "entrada")
        inicio = perf_counter()
        scores = puntuar(checkpoint, carpeta / "entrada/ventanas.npz", manifiesto)
        informe = validar_informe({
            "format": FORMATO, "study_id": str(estudio), "raw_sha256": recibo["raw_sha256"],
            "prepared_sha256": recibo["prepared_sha256"], "pipeline_version": recibo["pipeline_version"],
            "model_name": manifiesto["experiment"], "model_sha256": huella, "scores": scores,
            "prepare_ms": recibo["prepare_ms"], "inference_ms": round((perf_counter() - inicio) * 1000),
        })
        archivo = carpeta / "informe.json"
        archivo.write_text(json.dumps(informe, ensure_ascii=False, allow_nan=False, indent=2) + "\n")
        # Publicar el archivo completo y conservar cualquier informe que ya exista.
        os.link(archivo, salida)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("estudio", type=UUID, help="UUID devuelto al recibir el ZIP en Artia")
    parser.add_argument("salida", type=Path)
    args = parser.parse_args()
    try:
        ejecutar(args.zip, args.checkpoint, args.estudio, args.salida)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
