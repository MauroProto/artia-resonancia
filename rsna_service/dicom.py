"""Validate one study and organize ephemeral DICOM files for the RSNA reader."""

import csv
import io
import math
import re
import shutil
import stat
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

import numpy as np
import pydicom
from pydicom.errors import InvalidDicomError

from .config import MAX_DICOM, MAX_EXPANDED, MAX_SLICE_BYTES
from .domain import InvalidStudy

PLANES = ("Sagittal", "Coronal", "Axial")
UID = re.compile(r"[0-9]+(?:\.[0-9]+)+\Z")
SERIES_CSV = {
    "StudyInstanceUID", "SeriesInstanceUID", "Anatomical_Plane", "Fluid_Sensitive",
}
MAX_CATALOG = 192 * 1024
HEADER_TAGS = [
    "StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID", "Modality",
    "Rows", "Columns", "BitsAllocated", "SamplesPerPixel", "NumberOfFrames",
    "PixelSpacing", "ImageOrientationPatient", "ImagePositionPatient",
    "PhotometricInterpretation", "SeriesDescription", "ProtocolName", "EchoTime",
]


@dataclass
class Exam:
    uid: str
    rows: list[dict]
    quality: dict


def valid_uid(value):
    value = str(value)
    if len(value) > 64 or not UID.fullmatch(value):
        raise InvalidStudy("invalid_dicom_id")
    return value


def plane_of(header):
    try:
        iop = np.asarray(header.ImageOrientationPatient, dtype=float)
        position = np.asarray(header.ImagePositionPatient, dtype=float)
        spacing = np.asarray(header.PixelSpacing, dtype=float)
        if iop.shape != (6,) or position.shape != (3,) or spacing.shape != (2,):
            raise ValueError("shape")
        if not np.isfinite(np.r_[iop, position, spacing]).all() or not ((0.05 <= spacing) & (spacing <= 20)).all():
            raise ValueError("geometry")
        normal = np.cross(iop[:3], iop[3:])
        norm = float(np.linalg.norm(normal))
        if not 0.8 <= norm <= 1.15:
            raise ValueError("orientation")
        axis = int(np.argmax(np.abs(normal)))
        if abs(normal[axis]) / norm < 0.75:
            raise ValueError("oblique")
        return PLANES[axis]
    except (ValueError, TypeError, AttributeError):
        raise InvalidStudy("invalid_geometry") from None


def header_of(path):
    try:
        header = pydicom.dcmread(path, stop_before_pixels=True, specific_tags=HEADER_TAGS)
        rows, columns = int(header.Rows), int(header.Columns)
        if (
            str(header.Modality).upper() != "MR"
            or int(getattr(header, "NumberOfFrames", 1)) != 1
            or int(header.SamplesPerPixel) != 1
            or int(header.BitsAllocated) not in (8, 16, 32)
            or str(header.PhotometricInterpretation) not in ("MONOCHROME1", "MONOCHROME2")
            or not (1 <= rows <= 2048 and 1 <= columns <= 2048)
            or not getattr(header.file_meta, "TransferSyntaxUID", None)
        ):
            raise InvalidStudy("unsupported_dicom")
        return header
    except InvalidStudy:
        raise
    except (InvalidDicomError, ValueError, TypeError, AttributeError, EOFError):
        raise InvalidStudy("invalid_dicom") from None


def fluid_of(header):
    description = " ".join(
        str(getattr(header, key, "")) for key in ("SeriesDescription", "ProtocolName")
    ).casefold()
    if re.search(r"(?<![a-z0-9])(?:t2|stir|pd|pdfs|tirm)(?![a-z0-9])", description):
        return 1
    if re.search(r"(?<![a-z0-9])t1(?![a-z0-9])", description):
        return 0
    try:
        echo = float(getattr(header, "EchoTime", 0))
    except (ValueError, TypeError):
        echo = 0
    return int(math.isfinite(echo) and echo >= 35)


def checked_members(archive):
    entries = archive.infolist()
    if len(entries) > 2 * MAX_DICOM or sum(e.file_size for e in entries) > MAX_EXPANDED:
        raise InvalidStudy("expanded_archive_too_large")
    seen, slices, catalog = set(), [], None
    for entry in entries:
        name = PurePosixPath(entry.filename)
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (name.is_absolute() or not name.parts or ".." in name.parts
                or "\\" in entry.filename or ":" in entry.filename
                or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                or entry.flag_bits & 1 or name in seen):
            raise InvalidStudy("unsafe_archive")
        seen.add(name)
        if entry.is_dir():
            continue
        if name.name == "series.csv":
            if catalog or entry.file_size > MAX_CATALOG:
                raise InvalidStudy("invalid_series_catalog")
            catalog = entry
        elif name.suffix.casefold() in (".dcm", ".dicom"):
            if not 0 < entry.file_size <= MAX_SLICE_BYTES:
                raise InvalidStudy("unsupported_dicom_size")
            slices.append(entry)
        else:
            raise InvalidStudy("unexpected_zip_member")
    if not 3 <= len(slices) <= MAX_DICOM:
        raise InvalidStudy("invalid_slice_count")
    return sorted(slices, key=lambda entry: entry.filename), catalog


def rows_from_catalog(payload, study_uid, series):
    try:
        reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
        if not SERIES_CSV.issubset(reader.fieldnames or ()):
            raise ValueError("schema")
        result = []
        seen = set()
        for row in reader:
            sid = row["SeriesInstanceUID"]
            if (
                row["StudyInstanceUID"] != study_uid or sid not in series or sid in seen
                or row["Anatomical_Plane"] != series[sid]["Anatomical_Plane"]
                or row["Fluid_Sensitive"] not in ("0", "1")
            ):
                raise ValueError("catalog")
            seen.add(sid)
            result.append({**series[sid], "Fluid_Sensitive": int(row["Fluid_Sensitive"])})
        if seen != set(series):
            raise ValueError("coverage")
        return result
    except (ValueError, csv.Error, KeyError):
        raise InvalidStudy("invalid_series_catalog") from None


def materialize(raw: Path, directory: Path) -> Exam:
    """The transient file names are generated from validated DICOM identifiers."""

    series, instances = {}, set()
    study_uid = None
    try:
        with ZipFile(raw) as archive:
            slices, catalog = checked_members(archive)
            pending = directory / "pending.dcm"
            for index, entry in enumerate(slices):
                with archive.open(entry) as member, pending.open("wb") as output:
                    shutil.copyfileobj(member, output, length=1024 * 1024)
                header = header_of(pending)
                sid = valid_uid(header.get("SeriesInstanceUID", ""))
                sop = valid_uid(header.get("SOPInstanceUID", ""))
                uid = valid_uid(header.get("StudyInstanceUID", ""))
                if study_uid is None:
                    study_uid = uid
                if study_uid != uid:
                    raise InvalidStudy("multiple_studies")
                if sop in instances:
                    raise InvalidStudy("duplicate_instance")
                instances.add(sop)

                plane = plane_of(header)
                row = series.setdefault(sid, {
                    "SeriesInstanceUID": sid, "Anatomical_Plane": plane,
                    "Fluid_Sensitive": fluid_of(header),
                })
                if row["Anatomical_Plane"] != plane:
                    raise InvalidStudy("mixed_series_geometry")
                target = directory / uid / sid
                target.mkdir(parents=True, exist_ok=True)
                pending.replace(target / f"{index:05d}.dcm")
            rows = (
                rows_from_catalog(archive.read(catalog), study_uid, series)
                if catalog else [series[sid] for sid in sorted(series)]
            )
    except (BadZipFile, EOFError, NotImplementedError, zlib.error):
        raise InvalidStudy("invalid_zip") from None
    return Exam(study_uid, rows, {
        "dicom_count": len(instances), "series_count": len(rows),
        "planes": [plane for plane in PLANES if any(r["Anatomical_Plane"] == plane for r in rows)],
        "series_source": "catalog" if catalog else "dicom",
    })
