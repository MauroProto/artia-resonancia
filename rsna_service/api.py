import hashlib
import os
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID
from zipfile import is_zipfile

import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import MAX_UPLOAD, Settings
from .db import RetryNotAllowed, StudyStore
from .exportar import rutas_informes
from .storage import Artifacts


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.load()
    studies = StudyStore(settings.dsn)
    files = Artifacts(settings.root)
    app = FastAPI(title="Artia Resonancia", version="0.1.0", description="Recepción de estudios de rodilla.")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def response_headers(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(psycopg.Error)
    @app.exception_handler(OSError)
    async def storage_error(_request, _error):
        return JSONResponse(status_code=503, content={"detail": "storage_unavailable"})

    @app.get("/api/health", summary="Comprobar la conexión con la base")
    def health():
        studies.ready()
        return {"status": "ready"}

    @app.get("/api/metrics/daily", summary="Contar los estudios recibidos en un día UTC por su estado actual")
    def daily_metrics(day: date | None = None):
        return studies.daily_activity(day or datetime.now(timezone.utc).date())

    def register_upload(path: Path, digest: str, size: int):
        if not is_zipfile(path):
            raise HTTPException(422, "invalid_zip")
        with studies.register(digest, size) as (study, created):
            files.publish(path, study["id"])
        return study, created

    @app.post(
        "/api/studies",
        status_code=202,
        summary="Recibir un ZIP de un estudio",
        responses={200: {"description": "El mismo archivo ya estaba registrado"}},
        openapi_extra={"requestBody": {"required": True, "content": {
            "application/zip": {"schema": {"type": "string", "format": "binary"}}
        }}},
    )
    async def upload(request: Request):
        media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media_type not in ("application/zip", "application/octet-stream"):
            raise HTTPException(415, "zip_required")
        length = request.headers.get("content-length")
        if length is not None and (not length.isdecimal() or int(length) > MAX_UPLOAD):
            raise HTTPException(413, "archive_too_large")

        digest = hashlib.sha256()
        size = 0
        with files.incoming() as path:
            with path.open("xb") as stream:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_UPLOAD:
                        raise HTTPException(413, "archive_too_large")
                    digest.update(chunk)
                    await run_in_threadpool(stream.write, chunk)
                if not size:
                    raise HTTPException(400, "empty_archive")
                stream.flush()
                await run_in_threadpool(os.fsync, stream.fileno())
            study, created = await run_in_threadpool(register_upload, path, digest.hexdigest(), size)

        return JSONResponse(
            status_code=202 if created else 200,
            headers={"Location": f"/api/studies/{study['id']}"},
            content=jsonable_encoder({**study, "duplicate": not created}),
        )

    @app.get("/api/studies", summary="Listar las últimas 15 cargas")
    def recent():
        return studies.latest()

    @app.get("/api/studies/{study_id}", summary="Consultar la recepción y sus eventos")
    def status(study_id: UUID):
        study = studies.get(study_id)
        if study is None:
            raise HTTPException(404, "study_not_found")
        return study

    @app.post("/api/studies/{study_id}/retry", status_code=202, summary="Reintentar una falla de procesamiento")
    def retry(study_id: UUID):
        try:
            study = studies.retry_failed(study_id)
        except RetryNotAllowed:
            raise HTTPException(409, "study_not_failed") from None
        if study is None:
            raise HTTPException(404, "study_not_found")
        return study

    app.include_router(rutas_informes(studies))
    app.mount("/", StaticFiles(directory=Path(__file__).with_name("web"), html=True), name="web")
    return app
