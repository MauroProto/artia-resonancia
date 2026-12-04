import hashlib
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import pytest

from scripts import recrear_estudio_demo as demo


def test_reconstruye_zip_exactamente_o_descarta_la_salida(tmp_path, monkeypatch):
    uid, series = "1.2", "1.2.3"
    relative = tmp_path / "train_series" / uid
    (relative / series).mkdir(parents=True)
    cut = relative / series / "corte.dcm"
    cut.write_bytes(b"corte sintetico")
    catalog = tmp_path / "train_series.csv"
    header = b"StudyInstanceUID,SeriesInstanceUID,Anatomical_Plane,Fluid_Sensitive,Fat_Suppression"
    row = b"1.2,1.2.3,Axial,1,1"
    catalog.write_bytes(header + b"\n" + row + b"\n")
    monkeypatch.setattr(demo, "STUDY_UID_SHA256", hashlib.sha256(uid.encode()).hexdigest())
    monkeypatch.setattr(demo, "EXPECTED_CUTS", 1)
    monkeypatch.setattr(demo, "EXPECTED_SERIES", 1)

    reference = tmp_path / "referencia.zip"
    with ZipFile(reference, "w") as archive:
        for filename, date, mode, payload in (
            ("1.2.3/corte.dcm", (2026, 10, 3, 21, 32, 18), 0o100664, cut.read_bytes()),
            ("series.csv", (2026, 11, 18, 20, 26, 48), 0o600, header + b"\r\n" + row + b"\r\n"),
        ):
            info = ZipInfo(filename, date)
            info.create_system = 3
            info.external_attr = mode << 16
            archive.writestr(info, payload, compress_type=ZIP_DEFLATED, compresslevel=3)
    digest = hashlib.sha256(reference.read_bytes()).hexdigest()
    monkeypatch.setattr(demo, "ZIP_SHA256", digest)

    assert demo.locate(catalog) == relative.relative_to(tmp_path)
    output = tmp_path / "salida.zip"
    assert demo.rebuild(tmp_path, output) == digest
    assert output.read_bytes() == reference.read_bytes()
    with pytest.raises(FileExistsError):
        demo.rebuild(tmp_path, output)

    cut.write_bytes(b"corte modificado")
    rejected = tmp_path / "alterado.zip"
    with pytest.raises(ValueError, match="SHA-256 difiere"):
        demo.rebuild(tmp_path, rejected)
    assert not rejected.exists()
    cut.unlink()
    with pytest.raises(ValueError, match="Se esperaban"):
        demo.rebuild(tmp_path, rejected)


def test_localizar_exige_el_estudio_de_referencia(tmp_path):
    catalog = tmp_path / "train_series.csv"
    catalog.write_text("StudyInstanceUID\n9.9\n")
    with pytest.raises(ValueError, match="no aparece"):
        demo.locate(catalog)
