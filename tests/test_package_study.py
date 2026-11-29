import csv
import io
import os
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.package_study import CATALOG_COLUMNS, package_study


def test_zip_reproducible_con_catalogo(tmp_path, monkeypatch):
    study = tmp_path / "1.2"
    for series in ("1.2.1", "1.2.2"):
        folder = study / series
        folder.mkdir(parents=True)
        (folder / "corte.DCM").write_bytes(series.encode())
    catalog = tmp_path / "catalogo.csv"
    catalog.write_text(",".join((*CATALOG_COLUMNS, "otra_columna")) + "\n"
                       "1.2,1.2.2,Axial,1,local\n9.1,9.1.1,Axial,1,local\n1.2,1.2.1,Coronal,0,local\n")
    first, second = tmp_path / "uno.zip", tmp_path / "dos.zip"
    assert package_study(study, first, catalog) == 2
    os.utime(study / "1.2.1/corte.DCM", (946684800, 946684800))
    monkeypatch.chdir(study)
    package_study(Path("."), second, catalog)
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as archive:
        assert archive.namelist() == ["1.2.1/corte.DCM", "1.2.2/corte.DCM", "series.csv"]
        rows = csv.DictReader(io.StringIO(archive.read("series.csv").decode()))
        assert rows.fieldnames == list(CATALOG_COLUMNS)
        assert [row["SeriesInstanceUID"] for row in rows] == ["1.2.2", "1.2.1"]


def test_sin_catalogo_y_sin_sobrescritura(tmp_path):
    study = tmp_path / "estudio"
    study.mkdir()
    (study / "corte.dicom").write_bytes(b"corte de prueba")
    out = tmp_path / "estudio.zip"
    package_study(study, out)
    with ZipFile(out) as archive:
        assert archive.namelist() == ["corte.dicom"]
        assert archive.read("corte.dicom") == b"corte de prueba"
    before = out.read_bytes()
    with pytest.raises(FileExistsError):
        package_study(study, out)
    assert out.read_bytes() == before


@pytest.mark.parametrize("rows", ["", "1.2,1.3,Axial,1\n1.2,1.3,Axial,1\n"])
def test_catalogo_incompleto_o_repetido(tmp_path, rows):
    study = tmp_path / "1.2"
    (study / "1.3").mkdir(parents=True)
    (study / "1.3/1.dcm").write_bytes(b"corte")
    catalog = tmp_path / "origen.csv"
    catalog.write_text(",".join(CATALOG_COLUMNS) + "\n" + rows)
    out = tmp_path / "estudio.zip"
    with pytest.raises(ValueError):
        package_study(study, out, catalog)
    assert not out.exists()
