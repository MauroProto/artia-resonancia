"""Preparar el paquete de un commit de Artia para desplegarlo con Compose."""

import argparse
import hashlib
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT_FILES = {
    ".dockerignore", ".gitignore", "Dockerfile", "README.md", "compose.yaml", "pyproject.toml",
    "compose.analitica.yaml", "analytics/Dockerfile", "analytics/.dockerignore", "analytics/requirements.txt",
    "docs/prd.md", "docs/srd.md", "docs/demo.md", "rsna_service/model_manifest.json",
    "notebooks/Train004_en_Colab.ipynb", "compose.airflow.yaml", "dags/rsna_study.py",
    "rsna_service/web/estudio-tcia.webp",
}
SOURCE_TYPES = {
    "requirements": {".txt"},
    "analytics": {".sql", ".yml"},
    "rsna_service": {".py", ".js", ".html", ".css"},
    "scripts": {".py", ".sh"},
    "sql": {".sql", ".sh"},
    "tests": {".py", ".sql"},
}


def included(path: Path):
    if any(part.casefold() in {"materias", "material de la materia"} for part in path.parts):
        return False
    if path.as_posix() in PROJECT_FILES or (path.parent == Path("docs/adr") and path.suffix == ".md"):
        return True
    return path.suffix in SOURCE_TYPES.get(path.parts[0], ())


def package(repo: Path, destination: Path):
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"La carpeta de salida ya existe: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    tree = subprocess.check_output(["git", "ls-tree", "-rz", revision], cwd=repo)
    paths = []
    for record in tree.split(b"\0"):
        if record:
            metadata, name = record.split(b"\t", 1)
            path = Path(name.decode("utf-8"))
            if metadata.split()[0] in (b"100644", b"100755") and included(path):
                paths.append(path.as_posix())
    if not paths:
        raise ValueError("El commit no contiene archivos de Artia para empaquetar")

    with TemporaryDirectory(dir=destination.parent) as temporary:
        release = Path(temporary) / "entrega"
        release.mkdir()
        archive = release / "artia-local.tar.gz"
        subprocess.run([
            # Sin conversión a CRLF: el paquete tiene los mismos bytes en Windows que en Linux o en Mac.
            "git", "-c", "core.autocrlf=false", "-c", "core.eol=lf",
            "--literal-pathspecs", "archive", "--format=tar.gz", "--prefix=artia/",
            "-o", str(archive), revision, "--", *paths,
        ], cwd=repo, check=True)
        commit = release / "COMMIT"
        commit.write_text(revision + "\n")
        with (release / "SHA256SUMS").open("w") as checksums:
            for item in (archive, commit):
                with item.open("rb") as data:
                    checksum = hashlib.file_digest(data, "sha256").hexdigest()
                checksums.write(f"{checksum}  {item.name}\n")
        release.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destino", type=Path, help="Carpeta nueva para el paquete y las sumas SHA-256")
    package(Path(__file__).resolve().parents[1], parser.parse_args().destino)
