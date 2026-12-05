"""Preparar los archivos que recibe Vercel en un directorio nuevo."""

import argparse
import hashlib
import subprocess
import tarfile
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

DEPLOY = Path(__file__).resolve().parent
REPO = DEPLOY.parents[1]
SERVICE_COMMIT = '1f28d417082231a2c896ed16eb5a84c40422d4a7'
TCIA_SHA256 = 'aa8a03b29a7fab281e14cf979285edaddb50f86b1105d8ddcf25dee897d959ac'
WEB_FILES = (
    'app.js', 'dicom-zip.js', 'index.html', 'servicio.html', 'style.css', 'estudio-tcia.webp',
)


def prepare(study: Path, destination: Path):
    with study.open('rb') as raw:
        if hashlib.file_digest(raw, 'sha256').hexdigest() != TCIA_SHA256:
            raise ValueError('El ZIP de la demo difiere del estudio público documentado')
    with TemporaryDirectory(prefix='artia-vercel-') as temporary:
        release = Path(temporary) / 'artefacto.tar'
        subprocess.run([
            'git', 'archive', '-o', str(release), SERVICE_COMMIT, 'rsna_service', 'requirements',
        ], cwd=REPO, check=True)
        destination.mkdir(parents=True)
        with tarfile.open(release) as archive:
            archive.extractall(destination, filter='data')
    copyfile(REPO / 'rsna_service' / 'exportar.py', destination / 'rsna_service' / 'exportar.py')
    for filename in ('.vercelignore', 'Dockerfile', 'app.py', 'blob_state.py', 'vercel.json'):
        copyfile(DEPLOY / filename, destination / filename)
    web = Path('rsna_service/web')
    (destination / web).mkdir()
    for filename in WEB_FILES:
        copyfile(REPO / web / filename, destination / web / filename)
    copyfile(study, destination / 'estudio-tcia.zip')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('estudio', type=Path)
    parser.add_argument('destino', type=Path)
    options = parser.parse_args()
    prepare(options.estudio, options.destino.resolve())
