import io
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pytest
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid


@pytest.fixture()
def zip_study():
    """Generate a three-plane MR fixture with no source patient data."""

    def make(*, mixed_study=False, duplicate=False, malformed_catalog=False):
        study = generate_uid()
        series = [generate_uid() for _ in range(3)]
        first = generate_uid()
        orientations = (
            [0, 1, 0, 0, 0, 1],
            [1, 0, 0, 0, 0, 1],
            [1, 0, 0, 0, 1, 0],
        )
        archive = io.BytesIO()
        with ZipFile(archive, "w", ZIP_DEFLATED) as zipped:
            for axis in range(3):
                for position in range(5):
                    instance = first if duplicate or (axis == 0 and position == 0) else generate_uid()
                    meta = FileMetaDataset()
                    meta.MediaStorageSOPClassUID = MRImageStorage
                    meta.MediaStorageSOPInstanceUID = instance
                    meta.TransferSyntaxUID = ExplicitVRLittleEndian
                    dcm = FileDataset(None, {}, file_meta=meta, preamble=b"\0" * 128)
                    dcm.SOPClassUID = MRImageStorage
                    dcm.SOPInstanceUID = instance
                    dcm.StudyInstanceUID = generate_uid() if mixed_study and axis == 2 else study
                    dcm.SeriesInstanceUID = series[axis]
                    dcm.PatientName = "SYNTHETIC^FIXTURE"
                    dcm.Modality = "MR"
                    dcm.SeriesDescription = "PD fat sat"
                    dcm.Rows, dcm.Columns = 32, 32
                    dcm.SamplesPerPixel = 1
                    dcm.PhotometricInterpretation = "MONOCHROME2"
                    dcm.BitsAllocated = dcm.BitsStored = 16
                    dcm.HighBit = 15
                    dcm.PixelRepresentation = 0
                    dcm.PixelSpacing = [.8, .8]
                    dcm.ImageOrientationPatient = orientations[axis]
                    dcm.ImagePositionPatient = [position if i == axis else 0 for i in range(3)]
                    dcm.PixelData = (np.arange(1024, dtype="<u2") + position).tobytes()
                    data = io.BytesIO()
                    dcm.save_as(data, enforce_file_format=True)
                    zipped.writestr(f"serie-{axis}/{position}.dcm", data.getvalue())
            if malformed_catalog:
                zipped.writestr("series.csv", "incorrect_header\nvalue")
        return archive.getvalue()

    return make
