"""Descargar el informe terminado como JSON o como una fila de CSV."""

import csv
import io
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response

from .informes_db import consultar


def csv_data(study_id, informe):
    columnas = informe["predictions"]
    texto = io.StringIO(newline="")
    writer = csv.writer(texto)
    writer.writerow(["study_id", *(r["code"] for r in columnas)])
    writer.writerow([str(study_id), *(r["score"] for r in columnas)])
    return texto.getvalue()


def rutas_informes(store):
    router = APIRouter()

    def obtener(study_id):
        informe = consultar(store, study_id)
        if informe is None:
            raise HTTPException(404, "study_not_found")
        if informe["stage"] != "completed":
            raise HTTPException(409, "result_not_ready")
        return informe

    @router.get("/api/studies/{study_id}/report.json", summary="Descargar los puntajes y su procedencia")
    def json_report(study_id: UUID):
        return JSONResponse(jsonable_encoder(obtener(study_id)), headers={
            "Content-Disposition": f'attachment; filename="artia-{study_id}.json"',
        })

    @router.get("/api/studies/{study_id}/report.csv", summary="Descargar los doce puntajes en CSV",
                response_class=Response, responses={200: {"content": {"text/csv": {}}}})
    def csv_report(study_id: UUID):
        informe = obtener(study_id)
        return Response(csv_data(study_id, informe), media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="artia-{study_id}.csv"',
        })

    return router
