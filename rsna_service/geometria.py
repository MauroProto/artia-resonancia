"""Geometría de Train004, adaptada del lector de Germán y del corpus Knee RAPTOR."""

from pathlib import Path

import cv2
import numpy as np
import pydicom
from pydicom.pixels import apply_modality_lut

from .domain import InvalidStudy

SLOTS = [("Sagittal", 1, 12), ("Sagittal", 0, 10), ("Coronal", 1, 8),
         ("Coronal", 0, 6), ("Axial", -1, 8)]
CORPUS_SPEC = {
    "shape": [44, 336, 336], "crop_mm": 140.0, "span": [0.15, 0.85],
    "intensity_percentiles": [2.0, 98.0], "interpolation": "cv2.INTER_AREA",
    "slot_specs": SLOTS,
}


def elegir_series(rows):
    """Mantener el orden del catálogo y usar cada adquisición una sola vez."""
    pendientes = list(rows)
    elegidas = []
    for plano, contraste, _ in SLOTS:
        opciones = [r for r in pendientes if r["Anatomical_Plane"] == plano]
        elegida = next((r for r in opciones if r["Fluid_Sensitive"] == contraste), None)
        if elegida is None and opciones:
            elegida = opciones[0]
        if elegida is not None:
            pendientes.remove(elegida)
        elegidas.append(elegida)
    return elegidas


def cortes_ordenados(directorio):
    cortes = []
    for path in directorio.glob("*.dcm"):
        h = pydicom.dcmread(path, stop_before_pixels=True,
                            specific_tags=["ImageOrientationPatient", "ImagePositionPatient", "PixelSpacing"])
        orientacion = np.asarray(h.ImageOrientationPatient, dtype=float)
        normal = np.cross(orientacion[:3], orientacion[3:])
        posicion = float(np.dot(np.asarray(h.ImagePositionPatient, dtype=float), normal))
        cortes.append((posicion, path, float(h.PixelSpacing[0])))
    return sorted(cortes)


def leer_pixeles(path):
    try:
        ds = pydicom.dcmread(path)
        imagen = apply_modality_lut(ds.pixel_array, ds).astype(np.float32)
        if imagen.ndim != 2 or not np.isfinite(imagen).all():
            raise ValueError("pixeles")
        if ds.PhotometricInterpretation == "MONOCHROME1":
            imagen = imagen.max() - imagen
        return imagen
    except (AttributeError, ValueError, RuntimeError, OSError) as error:
        raise InvalidStudy("undecodable_pixels") from error


def recortar_serie(directorio, cantidad):
    cortes = cortes_ordenados(directorio)
    if not cortes:
        raise InvalidStudy("invalid_pixel_geometry")
    inicio, fin = CORPUS_SPEC["span"]
    primero = int(len(cortes) * inicio)
    ultimo = max(int(len(cortes) * fin) - 1, primero)
    indices = np.linspace(primero, ultimo, cantidad).round().astype(int)
    muestras = [(leer_pixeles(cortes[i][1]), cortes[i][2]) for i in indices]
    minimo, maximo = np.percentile(np.concatenate([p.ravel() for p, _ in muestras]),
                                   CORPUS_SPEC["intensity_percentiles"])
    resultados = []
    for pixeles, espaciado in muestras:
        imagen = np.clip((pixeles - minimo) / (maximo - minimo + 1e-6), 0, 1)
        alto, ancho = imagen.shape
        lado = min(round(CORPUS_SPEC["crop_mm"] / espaciado), alto, ancho)
        y, x = (alto - lado) // 2, (ancho - lado) // 2
        recorte = cv2.resize(imagen[y:y + lado, x:x + lado], (336, 336), interpolation=cv2.INTER_AREA)
        resultados.append((recorte * 255).astype(np.uint8))
    return np.stack(resultados)


def preparar_ventanas(exam, raiz: Path, por_serie: int, resolucion: int):
    """Armar tripletes dentro de una serie, con una máscara para los planos ausentes."""
    forma = (len(SLOTS) * por_serie, 3, resolucion, resolucion)
    images = np.zeros(forma, np.uint8)
    slots = np.repeat(np.arange(len(SLOTS), dtype=np.int64), por_serie)
    positions = np.zeros(len(slots), np.float32)
    valid = np.zeros(len(slots), bool)
    elegidas = elegir_series(exam.rows)
    for slot, ((_, _, cantidad), serie) in enumerate(zip(SLOTS, elegidas, strict=True)):
        tramo = slice(slot * por_serie, (slot + 1) * por_serie)
        positions[tramo] = 1 / (cantidad - 1)
        if serie is None:
            continue
        volumen = recortar_serie(raiz / exam.uid / serie["SeriesInstanceUID"], cantidad)
        presentes = volumen.any(axis=(1, 2))
        centros = np.flatnonzero(presentes[:-2] & presentes[1:-1] & presentes[2:]) + 1
        if not len(centros):
            continue
        elecciones = centros[np.linspace(0, len(centros) - 1, por_serie).round().astype(int)]
        positions[tramo] = elecciones / (cantidad - 1)
        valid[tramo] = True
        for i, centro in enumerate(elecciones, start=tramo.start):
            canales = np.moveaxis(volumen[centro - 1:centro + 2], 0, -1)
            vista = cv2.resize(canales, (resolucion, resolucion), interpolation=cv2.INTER_LINEAR)
            images[i] = np.moveaxis(vista, -1, 0)
    if not valid.any():
        raise InvalidStudy("no_valid_windows")
    return {"images": images, "slots": slots, "positions": positions, "valid": valid}, sum(
        serie is not None for serie in elegidas
    )
