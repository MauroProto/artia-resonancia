import hashlib
import hmac
import json
import logging
import os
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4, uuid5
from zipfile import BadZipFile, ZipFile

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from vercel.blob.sync import BlobError

import blob_state as blob
from rsna_service.exportar import csv_data
from rsna_service.inferir_colab import ejecutar
from rsna_service.informe import HALLAZGOS
from rsna_service.procesar import inspect_archive

SINGLE_UPLOAD = 4_000_000
CHUNK_BYTES = 3_500_000
MAX_UPLOAD = CHUNK_BYTES * 7
MAX_EXPANDED = 128 * 1024 * 1024
DEMO = Path(__file__).with_name('estudio-tcia.zip')
COOKIE = 'artia_session'
PUBLIC_WEB = Path(__file__).with_name('rsna_service') / 'web'
app = FastAPI(title='Artia Resonancia', description='Demostración académica de Train004.')


@app.middleware('http')
async def session_middleware(request: Request, call_next):
    secret = os.environ['ARTIA_SESSION_SECRET'].encode()

    def sign(sid):
        return hmac.new(secret, sid.encode(), 'sha256').hexdigest()

    cookie = request.cookies.get(COOKIE, '')
    sid, _, signature = cookie.partition('.')
    known = len(sid) == 32 and sid.isascii() and hmac.compare_digest(sign(sid), signature)
    if not known:
        sid = uuid4().hex
    request.state.session = sid
    origin = request.headers.get('origin')
    if request.method in {'POST', 'PUT'} and origin and origin != f'https://{request.headers.get("host")}':
        return JSONResponse({'detail': 'invalid_origin'}, status_code=403)
    response = await call_next(request)
    if not known:
        response.set_cookie(COOKIE, f'{sid}.{sign(sid)}', httponly=True, secure=True, samesite='lax', max_age=604800)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@app.exception_handler(BlobError)
def unavailable(_request, _error):
    return JSONResponse({'detail': 'storage_unavailable'}, status_code=503)


def utc_now():
    return datetime.now(UTC).isoformat()


def process(data: bytes, sid: str):
    if not data:
        raise HTTPException(400, 'empty_archive')
    digest = hashlib.sha256(data).hexdigest()
    study_id = uuid5(UUID(hex=sid), digest)
    existing = blob.find(sid, study_id)
    if existing and existing['study']['stage'] != 'failed':
        return existing['study'], False
    if existing:
        original = existing['study']
        attempt = original['attempt'] + 1
        if attempt > 3:
            raise HTTPException(409, 'retry_limit')
        created, events = original['created_at'], list(original['events'])
    else:
        attempt, created, events = 1, utc_now(), []

    def advance(stage):
        events.append({'attempt': attempt, 'stage': stage, 'event_at': utc_now()})

    advance('queued')
    archive = blob.archive_path(sid, study_id)
    report = None
    with TemporaryDirectory(prefix='artia-web-') as directory:
        root = Path(directory)
        raw = root / 'estudio.zip'
        raw.write_bytes(data)
        try:
            with ZipFile(raw) as zipped:
                if sum(member.file_size for member in zipped.infolist()) > MAX_EXPANDED:
                    raise HTTPException(413, 'expanded_archive_too_large')
        except BadZipFile:
            raise HTTPException(422, 'invalid_zip') from None
        stage, quality, error = inspect_archive(raw, digest)
        advance(stage)
        if stage == 'validated':
            try:
                output = root / 'informe.json'
                ejecutar(raw, blob.model_path(Path('/tmp/artia-model')), study_id, output)
                inference = json.loads(output.read_bytes())
                if inference['raw_sha256'] != digest:
                    raise ValueError('ZIP checksum mismatch')
            except (BlobError, OSError, RuntimeError, ValueError) as cause:
                logging.error('Train004 falló: %s', type(cause).__name__)
                stage, error = 'failed', 'inference_unavailable'
            else:
                stage = 'completed'
                report = {key: inference[key] for key in (
                    'raw_sha256', 'prepared_sha256', 'model_name', 'model_sha256',
                    'pipeline_version', 'prepare_ms', 'inference_ms',
                )}
                report.update(study_id=str(study_id), stage=stage, predictions=[
                    {'code': code, 'label': label, 'score': inference['scores'][code]}
                    for code, label in HALLAZGOS.items()
                ])
            advance(stage)
    study = {'id': str(study_id), 'stage': stage, 'raw_sha256': digest, 'raw_bytes': len(data),
             'attempt': attempt, 'created_at': created, 'events': events, 'quality': quality, 'error_code': error}
    if stage == 'failed':
        blob.put_once(archive, data, 'application/zip')
    record, saved = blob.publish(sid, study_id, study, report)
    if existing and saved and stage != 'failed':
        try:
            blob.delete([archive])
        except BlobError:
            logging.warning('Quedó una copia de recuperación pendiente de limpieza')
    return record['study'], saved


async def limited_body(request: Request, limit: int):
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, 'archive_too_large')
        data.extend(chunk)
    return bytes(data)


def registered(sid: str, study_id: UUID):
    result = blob.find(sid, study_id)
    if result is None:
        raise HTTPException(404, 'study_not_found')
    return result


def upload_reply(study, created):
    return JSONResponse({**study, 'duplicate': not created}, status_code=202 if created else 200,
                        headers={'Location': f'/api/studies/{study["id"]}'})


@app.get('/api/health')
def health():
    blob.model_ready()
    return {'status': 'ready', 'archive_limit_bytes': MAX_UPLOAD}


@app.post('/api/demo', status_code=202)
def demo(request: Request):
    return upload_reply(*process(DEMO.read_bytes(), request.state.session))


@app.get('/ejemplo.zip')
def example_archive():
    return FileResponse(DEMO, media_type='application/zip', filename='estudio-tcia.zip')


@app.post('/api/studies', status_code=202)
async def upload(request: Request):
    if request.headers.get('content-type', '').split(';')[0].lower() not in {'application/zip', 'application/octet-stream'}:
        raise HTTPException(415, 'zip_required')
    data = await limited_body(request, SINGLE_UPLOAD)
    return upload_reply(*await run_in_threadpool(process, data, request.state.session))


def part_key(sid: str, upload_id: UUID, index: int):
    return f'artia/parts/{sid}/{upload_id}/{index}'


@app.put('/api/uploads/{upload_id}/{index}', status_code=204)
async def put_part(request: Request, upload_id: UUID, index: int):
    if not 0 <= index < 7:
        raise HTTPException(400, 'invalid_upload_part')
    data = await limited_body(request, CHUNK_BYTES)
    if not data:
        raise HTTPException(400, 'empty_archive')
    path = part_key(request.state.session, upload_id, index)
    if not await run_in_threadpool(blob.put_once, path, data) and await run_in_threadpool(blob.get, path) != data:
        raise HTTPException(409, 'upload_part_conflict')
    return Response(status_code=204)


class CompleteUpload(BaseModel):
    parts: int = Field(ge=2, le=7)


@app.post('/api/uploads/{upload_id}/complete')
def complete_upload(request: Request, upload_id: UUID, payload: CompleteUpload):
    sid = request.state.session
    key = f'artia/uploads/{sid}/{upload_id}.txt'
    previous = blob.get(key)
    if previous is not None:
        return upload_reply(registered(sid, UUID(previous.decode()))['study'], False)
    paths = [part_key(sid, upload_id, i) for i in range(payload.parts)]
    parts = [blob.get(path) for path in paths]
    if any(part is None for part in parts):
        previous = blob.get(key)
        if previous is None:
            raise HTTPException(409, 'upload_incomplete')
        return upload_reply(registered(sid, UUID(previous.decode()))['study'], False)
    study, created = process(b''.join(parts), sid)
    if not blob.put_once(key, study['id'].encode(), 'text/plain') and blob.get(key) != study['id'].encode():
        raise HTTPException(409, 'upload_part_conflict')
    try:
        blob.delete(paths)
    except BlobError:
        logging.warning('Quedaron partes de una carga pendientes de limpieza')
    return upload_reply(study, created)


@app.get('/api/studies')
def studies(request: Request):
    return blob.recent(request.state.session)[:15]


@app.get('/api/studies/{study_id}')
def status(request: Request, study_id: UUID):
    return registered(request.state.session, study_id)['study']


@app.post('/api/studies/{study_id}/retry')
def retry(request: Request, study_id: UUID):
    sid = request.state.session
    if registered(sid, study_id)['study']['stage'] != 'failed':
        raise HTTPException(409, 'study_not_failed')
    data = blob.get(blob.archive_path(sid, study_id))
    if data is None:
        raise HTTPException(409, 'upload_again')
    return upload_reply(*process(data, sid))


@app.get('/api/metrics/daily')
def daily(request: Request, day: date | None = None):
    day = day or datetime.now(UTC).date()
    records = [study for study in blob.recent(request.state.session) if study['created_at'][:10] == day.isoformat()]
    by_stage = {}
    for entry in records:
        by_stage[entry['stage']] = by_stage.get(entry['stage'], 0) + 1
    return {'day': day, 'studies': len(records), 'raw_bytes': sum(x['raw_bytes'] for x in records), 'by_stage': by_stage}


@app.get('/api/studies/{study_id}/report.{extension}')
def download(request: Request, study_id: UUID, extension: str):
    if extension not in {'csv', 'json'}:
        raise HTTPException(404, 'format_not_supported')
    report = registered(request.state.session, study_id)['report']
    if report is None:
        raise HTTPException(409, 'result_not_ready')
    headers = {'Content-Disposition': f'attachment; filename="artia-{study_id}.{extension}"'}
    if extension == 'json':
        return JSONResponse(report, headers=headers)
    return Response(csv_data(study_id, report), media_type='text/csv', headers=headers)


app.mount('/', StaticFiles(directory=PUBLIC_WEB, html=True), name='web')
