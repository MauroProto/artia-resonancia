"""Publicación transaccional y lectura de las mediciones de un estudio."""

from .informe import HALLAZGOS, validar_informe


def _resultados(conn, study_id):
    return conn.execute(
        """SELECT f.code, p.score FROM app.predictions AS p
           JOIN app.findings AS f ON f.code = p.finding_code
           WHERE p.study_id = %s ORDER BY f.sort_order""", (study_id,),
    ).fetchall()


def _completar(conn, store, study_id, attempt):
    estudio = conn.execute(
        """UPDATE app.studies AS s SET stage = 'completed' FROM app.reports AS r
           WHERE s.id = %s AND s.attempt = %s AND s.stage = 'validated' AND r.study_id = s.id
           RETURNING s.id""", (study_id, attempt),
    ).fetchone()
    if estudio:
        store.log_event(conn, study_id, attempt, "completed")
    return bool(estudio)


def publicar_pendiente(store, study_id, attempt):
    with store.connect() as conn:
        return _completar(conn, store, study_id, attempt)


def publicar(store, datos, *, diferir=False):
    informe = validar_informe(datos)
    study_id = informe["study_id"]
    with store.connect() as conn:
        estudio = conn.execute(
            "SELECT stage, attempt, raw_sha256 FROM app.studies WHERE id = %s FOR UPDATE", (study_id,),
        ).fetchone()
        if not estudio:
            raise ValueError("El UUID no corresponde a un estudio de Artia")
        if estudio["raw_sha256"] != informe["raw_sha256"]:
            raise ValueError("La huella del ZIP difiere de la carga original")
        previo = conn.execute(
            """SELECT prepared_sha256, model_name, model_sha256, pipeline_version
               FROM app.reports WHERE study_id = %s""", (study_id,),
        ).fetchone()
        if previo:
            scores = {r["code"]: r["score"] for r in _resultados(conn, study_id)}
            if any(informe[k] != v for k, v in previo.items()) or scores != informe["scores"]:
                raise ValueError("Ya existe otro informe para este estudio")
            return not diferir and _completar(conn, store, study_id, estudio["attempt"])
        if estudio["stage"] != "validated":
            raise ValueError("El estudio debe estar validado antes de importar el informe")
        conn.execute(
            """INSERT INTO app.reports (study_id, prepared_sha256, model_name, model_sha256,
                                        pipeline_version, prepare_ms, inference_ms)
               VALUES (%(study_id)s, %(prepared_sha256)s, %(model_name)s, %(model_sha256)s,
                       %(pipeline_version)s, %(prepare_ms)s, %(inference_ms)s)""", informe,
        )
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO app.predictions (study_id, finding_code, score) VALUES (%s, %s, %s)",
                [(study_id, codigo, puntaje) for codigo, puntaje in informe["scores"].items()],
            )
        if not diferir:
            _completar(conn, store, study_id, estudio["attempt"])
        return True


def consultar(store, study_id):
    with store.connect() as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        fila = conn.execute(
            """SELECT s.id AS study_id, s.stage, s.raw_sha256, r.prepared_sha256, r.model_name,
                      r.model_sha256, r.pipeline_version, r.prepare_ms, r.inference_ms
               FROM app.studies AS s LEFT JOIN app.reports AS r ON r.study_id = s.id
               WHERE s.id = %s""", (study_id,),
        ).fetchone()
        if fila and fila["stage"] == "completed":
            fila["predictions"] = [
                {**r, "label": HALLAZGOS[r["code"]]} for r in _resultados(conn, study_id)
            ]
        return fila
