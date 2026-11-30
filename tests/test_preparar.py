import hashlib
import io
import json
from zipfile import ZipFile

import numpy as np
import pydicom
import pytest

from rsna_service.domain import InvalidStudy
from rsna_service.preparar import preparar


def test_forma_orden_y_repeticion(tmp_path, zip_study):
    original = tmp_path / "original.zip"
    original.write_bytes(zip_study())
    invertido = tmp_path / "invertido.zip"
    with ZipFile(original) as entrada, ZipFile(invertido, "w") as salida:
        for indice, nombre in enumerate(reversed(entrada.namelist())):
            salida.writestr(f"{indice:03d}.dcm", entrada.read(nombre))

    for archivo in (original, invertido):
        destino = tmp_path / archivo.stem
        recibo = preparar(archivo, destino)
        ventanas = destino / "ventanas.npz"
        assert recibo["raw_sha256"] == hashlib.sha256(archivo.read_bytes()).hexdigest()
        assert recibo["prepared_sha256"] == hashlib.sha256(ventanas.read_bytes()).hexdigest()
        assert json.loads((destino / "preparacion.json").read_text()) == recibo
        with np.load(ventanas, allow_pickle=False) as datos:
            assert datos["images"].shape == (30, 3, 224, 224)
            assert datos["images"].dtype == np.uint8
            assert datos["valid"].sum() == recibo["quality"]["valid_windows"] == 18
            assert set(datos["slots"][datos["valid"]]) == {0, 2, 4}
            assert not np.any(datos["images"][~datos["valid"]])
        with pytest.raises(FileExistsError):
            preparar(archivo, destino)
    assert (tmp_path / "original/ventanas.npz").read_bytes() == (tmp_path / "invertido/ventanas.npz").read_bytes()


def test_rechazo_de_pixeles_sin_publicacion_parcial(tmp_path, zip_study):
    raw = tmp_path / "estudio.zip"
    with ZipFile(io.BytesIO(zip_study())) as entrada, ZipFile(raw, "w") as salida:
        for nombre in entrada.namelist():
            ds = pydicom.dcmread(io.BytesIO(entrada.read(nombre)))
            del ds.PixelData
            buffer = io.BytesIO()
            ds.save_as(buffer, enforce_file_format=True)
            salida.writestr(nombre, buffer.getvalue())
    with pytest.raises(InvalidStudy, match="undecodable_pixels"):
        preparar(raw, tmp_path / "preparado")
    assert set(tmp_path.iterdir()) == {raw}
