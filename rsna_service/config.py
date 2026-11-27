import os
from dataclasses import dataclass
from pathlib import Path

MAX_UPLOAD = 800 * 1024 * 1024
MAX_EXPANDED = 1536 * 1024 * 1024
MAX_DICOM = 2200
MAX_SLICE_BYTES = 24 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    dsn: str
    root: Path

    @classmethod
    def load(cls):
        return cls(
            dsn=os.environ["RSNA_DATABASE_URL"],
            root=Path(os.getenv("RSNA_STORAGE_ROOT", "/state")),
        )
