"""Empaquetar un estudio local de RSNA para cargarlo en Artia."""

import argparse
import csv
import io
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

CATALOG_COLUMNS = ("StudyInstanceUID", "SeriesInstanceUID", "Anatomical_Plane", "Fluid_Sensitive")


def study_catalog(path, study_id, series_ids, *, original_layout=False):
    buffer = io.StringIO(newline="")
    found = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not set(CATALOG_COLUMNS).issubset(reader.fieldnames or ()):
            raise ValueError("Al catálogo le faltan columnas de RSNA")
        columns = reader.fieldnames if original_layout else CATALOG_COLUMNS
        writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\r\n" if original_layout else "\n")
        writer.writeheader()
        for row in reader:
            series_id = row["SeriesInstanceUID"]
            if row["StudyInstanceUID"] != study_id or series_id not in series_ids:
                continue
            if series_id in found:
                raise ValueError("El catálogo repite una serie del estudio")
            found.add(series_id)
            writer.writerow({key: row[key] for key in columns})
    if found != series_ids:
        raise ValueError("El catálogo no incluye todas las series del estudio")
    return buffer.getvalue().encode("utf-8")


def member(name, *, timestamp=(1980, 1, 1, 0, 0, 0), mode=0o100600):
    # Las fechas y permisos de la computadora no forman parte del estudio.
    entry = ZipInfo(name, date_time=timestamp)
    entry.create_system = 3
    entry.external_attr = mode << 16
    entry.compress_type = ZIP_DEFLATED
    return entry


def study_files(study):
    return sorted(path for path in study.rglob("*")
                  if path.suffix.lower() in (".dcm", ".dicom") and path.is_file() and not path.is_symlink())


def package_study(study: Path, output: Path, catalog: Path | None = None):
    study = study.resolve()
    files = study_files(study)
    if not files:
        raise ValueError("El directorio no contiene archivos DICOM")
    if output.exists():
        raise FileExistsError("El ZIP de salida ya existe")
    metadata = study_catalog(catalog, study.name, {p.parent.name for p in files}) if catalog else None

    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent) as temporary:
        with ZipFile(temporary, "w") as archive:
            for path in files:
                entry = member(path.relative_to(study).as_posix())
                with path.open("rb") as source, archive.open(entry, "w") as target:
                    shutil.copyfileobj(source, target)
            if metadata is not None:
                archive.writestr(member("series.csv"), metadata)
        temporary.flush()
        os.link(temporary.name, output)
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path, help="Directorio train_series/<StudyInstanceUID>")
    parser.add_argument("output", type=Path, help="ZIP de salida")
    parser.add_argument("--catalog", type=Path, help="train_series.csv o test_series.csv")
    args = parser.parse_args()
    try:
        count = package_study(args.study, args.output, args.catalog)
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(1, f"{error}\n")
    print(f"{args.output} · {count} cortes")


if __name__ == "__main__":
    main()
