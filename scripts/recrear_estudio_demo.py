"""Recrear el ZIP de referencia a partir de una copia autorizada de RSNA."""

import argparse
import csv
import hashlib
import os
import re
import zlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from .package_study import member, study_catalog, study_files

STUDY_UID_SHA256 = "9bcf8430ccec9bee8b53d02a59edb4328975d72588c86e8c4a985e4b99102976"
ZIP_SHA256 = "d6a7cb369887913924e2158df431f5ae12e9d87e66d2812e96d6fba81a7d756d"
EXPECTED_CUTS = 144
EXPECTED_SERIES = 5

# Metadatos del archivo de referencia, independientes de la copia de origen.
DICOM_TIMESTAMP = (2026, 10, 3, 21, 32, 18)
CATALOG_TIMESTAMP = (2026, 11, 18, 20, 26, 48)


def locate(catalog: Path) -> Path:
    with catalog.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if "StudyInstanceUID" not in (reader.fieldnames or ()):
            raise ValueError("El catálogo debe incluir StudyInstanceUID")
        for row in reader:
            uid = row["StudyInstanceUID"]
            if uid and hashlib.sha256(uid.encode("utf-8")).hexdigest() == STUDY_UID_SHA256:
                if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", uid):
                    raise ValueError("El identificador de estudio no tiene formato DICOM")
                return Path("train_series") / uid
    raise ValueError("El estudio de referencia no aparece en ese train_series.csv")


def rebuild(root: Path, output: Path) -> str:
    catalog = root / "train_series.csv"
    relative = locate(catalog)
    study = root / relative
    if not study.is_dir():
        raise ValueError(f"Falta la carpeta {relative} en tu copia autorizada")
    cuts = study_files(study)
    series = {cut.parent.name for cut in cuts}
    if len(cuts) != EXPECTED_CUTS or len(series) != EXPECTED_SERIES:
        raise ValueError(f"Se esperaban {EXPECTED_CUTS} cortes en {EXPECTED_SERIES} series")
    metadata = study_catalog(catalog, study.name, series, original_layout=True)

    if output.exists():
        raise FileExistsError("El ZIP de salida ya existe")
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent) as temporary:
        with ZipFile(temporary, "w") as archive:
            for cut in cuts:
                entry = member(cut.relative_to(study).as_posix(), timestamp=DICOM_TIMESTAMP, mode=0o100664)
                archive.writestr(entry, cut.read_bytes(), compresslevel=3)
            entry = member("series.csv", timestamp=CATALOG_TIMESTAMP, mode=0o600)
            archive.writestr(entry, metadata, compresslevel=3)
        temporary.flush()
        temporary.seek(0)
        digest = hashlib.file_digest(temporary, "sha256").hexdigest()
        if digest != ZIP_SHA256:
            raise ValueError(
                f"El SHA-256 difiere de la referencia ({digest}). "
                f"Revisá el catálogo y los DICOM. zlib actual: {zlib.ZLIB_RUNTIME_VERSION}."
            )
        os.link(temporary.name, output)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("localizar", help="Mostrar la carpeta del estudio según el catálogo").add_argument(
        "catalogo", type=Path, help="train_series.csv de la competencia",
    )
    reconstruct = actions.add_parser("reconstruir", help="Generar y verificar el ZIP de referencia")
    reconstruct.add_argument("raiz", type=Path, help="Carpeta con train_series.csv y train_series/")
    reconstruct.add_argument("salida", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "localizar":
            print(locate(args.catalogo).as_posix())
        else:
            print(f"{rebuild(args.raiz, args.salida)}  {args.salida}")
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
