"""Publicación transaccional y lectura de las mediciones de un estudio."""

from .informe import HALLAZGOS, validar_informe


def _resultados(conn, study_id):
    return conn.execute(
        """SELECT f.code, p.score FROM app.predictions AS p
           JOIN app.findings AS f ON f.code = p.finding_code
           WHERE p.study_id = %s ORDER BY f.sort_order""", (study_id,),
    ).fetchall()


def publicar(store, datos):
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
        if estudio["stage"] == "completed":
            previo = conn.execute(
                """SELECT prepared_sha256, model_name, model_sha256, pipeline_version
                   FROM app.reports WHERE study_id = %s""", (study_id,),
            ).fetchone()
            scores = {r["code"]: r["score"] for r in _resultados(conn, study_id)}
            if previo and all(informe[k] == v for k, v in previo.items()) and scores == informe["scores"]:
                return False
            raise ValueError("Ya existe otro informe para este estudio")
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
        conn.execute("UPDATE app.studies SET stage = 'completed' WHERE id = %s", (study_id,))
        store.log_event(conn, study_id, estudio["attempt"], "completed")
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
