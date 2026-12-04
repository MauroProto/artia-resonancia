import subprocess
import tarfile
from pathlib import Path

from scripts.empaquetar_version import included, package


def test_entrega_usa_los_archivos_del_commit(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    public = ["README.md", "rsna_service/api.py", "sql/001_schema.sql", "docs/adr/001-ejemplo.md",
              "notebooks/Train004_en_Colab.ipynb", "docs/demo.md", "compose.airflow.yaml", "dags/rsna_study.py"]
    local = ["datos/estudio.dcm", ".env", "docs/Materias/privado.md", "docs/nota-interna.md",
             "Material de la materia/clase.md", "tests/materias/ejemplo.py", "notebooks/prueba-ejecutada.ipynb",
             ".env.airflow", "dags/ensayo_local.py"]
    files = public + local
    for name in files:
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("contenido de prueba\n")
    subprocess.run(["git", "add", "--", *files], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=Prueba", "-c", "user.email=prueba@example.invalid",
                    "commit", "-qm", "Carga de prueba"], cwd=repo, check=True)
    (repo / "README.md").write_text("cambio todavía local")
    (repo / "rsna_service/local.py").write_text("pendiente")

    first, second = tmp_path / "primera", tmp_path / "segunda"
    package(repo, first)
    package(repo, second)
    assert (first / "SHA256SUMS").read_bytes() == (second / "SHA256SUMS").read_bytes()
    with tarfile.open(first / "artia-local.tar.gz") as archive:
        assert archive.pax_headers["comment"] == (first / "COMMIT").read_text().strip()
        assert {m.name for m in archive if m.isfile()} == {f"artia/{p}" for p in public}
        assert archive.extractfile("artia/README.md").read() == b"contenido de prueba\n"


def test_entrega_incluye_configuracion_y_modelos_de_dbt():
    for archivo in (
        "compose.analitica.yaml", "analytics/Dockerfile", "analytics/.dockerignore",
        "analytics/dbt_project.yml", "analytics/profiles.yml", "analytics/requirements.txt",
        "analytics/models/actividad_diaria.sql", "analytics/tests/integridad_publicacion.sql", "sql/analitica.sql",
    ):
        assert included(Path(archivo))
    assert not included(Path("analytics/.env"))
