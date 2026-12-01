"""Validar estudios de Artia y publicar informes devueltos por Colab."""

from datetime import UTC, datetime, timedelta

from airflow.sdk import dag, task
from airflow.sdk.exceptions import AirflowFailException

from rsna_service.config import Settings
from rsna_service.db import StudyStore

ETIQUETA = "{{ task.op_kwargs['study_id'] }} · intento {{ task.op_kwargs['attempt'] }}"


@dag(
    dag_id="rsna_study",
    schedule=timedelta(seconds=30),
    start_date=datetime(2026, 1, 1, tzinfo=UTC),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 1, "retry_delay": timedelta(seconds=15)},
    tags=["artia"],
)
def rsna_study():
    @task
    def estudios_en_cola():
        with StudyStore(Settings.load().dsn).connect() as conn:
            return conn.execute(
                """SELECT id::text AS study_id, attempt FROM app.studies WHERE stage = 'queued'
                   ORDER BY created_at, id LIMIT 16"""
            ).fetchall()

    @task(map_index_template=ETIQUETA)
    def validar_dicom(study_id, attempt):
        from rsna_service.procesar import validar_intento
        from rsna_service.storage import Artifacts

        settings = Settings.load()
        etapa = validar_intento(StudyStore(settings.dsn), Artifacts(settings.root), study_id, attempt)
        if etapa == "failed":
            raise AirflowFailException("Consultá el error del estudio en Artia y reintentá después de corregirlo")
        return etapa

    @task
    def informes_recibidos():
        with StudyStore(Settings.load().dsn).connect() as conn:
            return conn.execute(
                """SELECT s.id::text AS study_id, s.attempt FROM app.studies AS s
                   JOIN app.reports AS r ON r.study_id = s.id WHERE s.stage = 'validated'
                   ORDER BY s.created_at, s.id LIMIT 16"""
            ).fetchall()

    @task(map_index_template=ETIQUETA)
    def publicar_informe_colab(study_id, attempt):
        from rsna_service.informes_db import publicar_pendiente

        publicar_pendiente(StudyStore(Settings.load().dsn), study_id, attempt)

    validar_dicom.expand_kwargs(estudios_en_cola())
    publicar_informe_colab.expand_kwargs(informes_recibidos())


rsna_study()
