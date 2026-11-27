import os
from dataclasses import dataclass
from pathlib import Path

MAX_UPLOAD = 800 * 1024 * 1024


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
