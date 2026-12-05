import json
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from uuid import UUID

from vercel.blob.sync import (
    BlobError, BlobNotFoundError, delete_blob, get_blob, head_blob, put_blob, query_blobs, stream_blob,
)

from rsna_service.verificar_modelo import MANIFEST, verify_checkpoint

_CHECKPOINT_KEY = 'train004/best.pt'
_checkpoint_lock = Lock()


def get(path: str):
    try:
        return get_blob(path, access='private').body
    except BlobNotFoundError:
        return None


def put_once(path: str, data: bytes, content_type: str = 'application/octet-stream'):
    try:
        put_blob(path, data, access='private', content_type=content_type, allow_overwrite=False)
        return True
    except BlobError:
        if get(path) is None:
            raise
        return False


def delete(paths):
    if paths:
        delete_blob(paths)


def archive_path(session: str, study: UUID):
    return f'artia/archives/{session}/{study}.zip'


def record_prefix(session: str, study: UUID | None = None):
    root = f'artia/studies/{session}/'
    return f'{root}{study}/' if study is not None else root


def find(session: str, study: UUID):
    paths = query_blobs(prefix=record_prefix(session, study), page_size=25)
    latest = max((entry.pathname for entry in paths), default=None)
    return json.loads(get(latest)) if latest else None


def recent(session: str):
    runs = defaultdict(list)
    for item in query_blobs(prefix=record_prefix(session), page_size=50):
        runs[item.pathname.rsplit('/', 1)[0]].append(item.pathname)
    entries = [json.loads(get(max(paths)))['study'] for paths in runs.values()]
    return sorted(entries, key=lambda study: study['created_at'], reverse=True)


def publish(session: str, study_id: UUID, study: dict, report: dict | None):
    dest = f'{record_prefix(session, study_id)}{study["attempt"]:04d}.json'
    result = {'study': study, 'report': report}
    saved = put_once(dest, json.dumps(result, ensure_ascii=False, allow_nan=False).encode(), 'application/json')
    if not saved:
        result = json.loads(get(dest))
    return result, saved


def model_ready():
    if head_blob(_CHECKPOINT_KEY).size != json.loads(MANIFEST.read_text())['checkpoint_bytes']:
        raise BlobError('El tamaño del checkpoint difiere del manifiesto')


def model_path(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / 'best.pt'
    with _checkpoint_lock:
        if dest.is_file():
            return dest
        with NamedTemporaryFile(dir=directory) as temp:
            with stream_blob(_CHECKPOINT_KEY, access='private') as download:
                for chunk in download:
                    temp.write(chunk)
            temp.flush()
            temporary = Path(temp.name)
            verify_checkpoint(temporary, json.loads(MANIFEST.read_text()))
            # Publish only after verifying the whole file. The lock covers threads in this process.
            dest.hardlink_to(temporary)
    return dest
