import csv
import io
import json
import subprocess
import sys
from zipfile import ZipFile

import pydicom
import pytest

from rsna_service.domain import InvalidStudy
from rsna_service.validar import validate


def test_calidad_agregada_desde_la_terminal(tmp_path, zip_study):
    path = tmp_path / "estudio.zip"
    path.write_bytes(zip_study())
    result = subprocess.run([sys.executable, "-m", "rsna_service.validar", str(path)],
                            capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == {
        "dicom_count": 15, "series_count": 3,
        "planes": ["Sagittal", "Coronal", "Axial"], "series_source": "dicom",
    }


def test_catalogo_oficial_completo(tmp_path, zip_study):
    path = tmp_path / "estudio.zip"
    path.write_bytes(zip_study())
    catalog = io.StringIO(newline="")
    writer = csv.writer(catalog)
    writer.writerow(["StudyInstanceUID", "SeriesInstanceUID", "Anatomical_Plane", "Fluid_Sensitive"])
    with ZipFile(path, "a") as archive:
        for axis, plane in enumerate(["Sagittal", "Coronal", "Axial"]):
            header = pydicom.dcmread(io.BytesIO(archive.read(f"serie-{axis}/0.dcm")), stop_before_pixels=True)
            writer.writerow([header.StudyInstanceUID, header.SeriesInstanceUID, plane, "1"])
        archive.writestr("series.csv", catalog.getvalue())
    assert validate(path)["series_source"] == "catalog"


@pytest.mark.parametrize(("options", "reason"), [
    ({"mixed_study": True}, "multiple_studies"),
    ({"duplicate": True}, "duplicate_instance"),
    ({"malformed_catalog": True}, "invalid_series_catalog"),
])
def test_rechazo_con_motivo(tmp_path, zip_study, options, reason):
    path = tmp_path / "estudio.zip"
    path.write_bytes(zip_study(**options))
    with pytest.raises(InvalidStudy) as rejected:
        validate(path)
    assert rejected.value.code == reason
