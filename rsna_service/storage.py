import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID


class Artifacts:
    def __init__(self, root: Path):
        self.bronze = root / "bronze"

    def archive(self, study_id: UUID):
        return self.bronze / f"{study_id}.zip"

    @contextmanager
    def incoming(self):
        self.bronze.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".part-", dir=self.bronze) as directory:
            yield Path(directory) / "upload.zip"

    def publish(self, upload: Path, study_id: UUID):
        destination = self.archive(study_id)
        if destination.exists():
            return
        # El temporal y el destino comparten volumen para que el cambio sea atómico.
        upload.replace(destination)
        directory = os.open(self.bronze, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
