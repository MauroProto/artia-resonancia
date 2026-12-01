"""Comprobar la calidad de un ZIP de resonancia antes de preparar sus imágenes."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .config import MAX_UPLOAD
from .dicom import materialize
from .domain import InvalidStudy


def validate(archive: Path):
    if archive.stat().st_size > MAX_UPLOAD:
        raise InvalidStudy("archive_too_large")
    with TemporaryDirectory(prefix="artia-dicom-") as directory:
        return materialize(archive, Path(directory)).quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    args = parser.parse_args()
    try:
        quality = validate(args.zip)
    except InvalidStudy as error:
        parser.exit(1, json.dumps({"error": error.code}) + "\n")
    except OSError:
        parser.exit(2, "No se pudo leer o procesar el archivo local.\n")
    print(json.dumps(quality, ensure_ascii=False))


if __name__ == "__main__":
    main()
