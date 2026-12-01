"""Verificar el checkpoint local de Train004 mediante su manifiesto."""

import argparse
import hashlib
import json
import os
from pathlib import Path

MANIFEST = Path(__file__).with_name("model_manifest.json")


def verify_checkpoint(path: Path, manifest: dict) -> str:
    with path.open("rb") as checkpoint:
        if os.fstat(checkpoint.fileno()).st_size != manifest["checkpoint_bytes"]:
            raise ValueError("El tamaño del checkpoint difiere del manifiesto")
        digest = hashlib.file_digest(checkpoint, "sha256").hexdigest()
    if digest != manifest["checkpoint_sha256"]:
        raise ValueError("La huella SHA-256 del checkpoint difiere del manifiesto")
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path, help="Ruta al archivo best.pt de Germán")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    try:
        digest = verify_checkpoint(args.checkpoint, manifest)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"{manifest['experiment']} · SHA-256 {digest}")


if __name__ == "__main__":
    main()
