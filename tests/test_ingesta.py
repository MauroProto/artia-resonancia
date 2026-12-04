import hashlib
import io
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
from zipfile import ZipFile

import httpx
import pytest

ZIP_HEADERS = {"Content-Type": "application/zip"}


@pytest.fixture(scope="session")
def client():
    url = os.getenv("ARTIA_TEST_URL", "http://127.0.0.1:8088")
    with httpx.Client(base_url=url, timeout=15, trust_env=False) as http:
        yield http


@pytest.fixture
def archive():
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as zipped:
        zipped.writestr("prueba.txt", f"Prueba de recepción {uuid4()}")
    return buffer.getvalue()


def test_recepcion_y_reenvio(client, archive):
    assert client.get("/api/health").json() == {"status": "ready"}
    response = client.post("/api/studies", headers=ZIP_HEADERS, content=archive)
    assert response.status_code == 202
    study = response.json()
    assert study["duplicate"] is False
    assert study["raw_sha256"] == hashlib.sha256(archive).hexdigest()
    assert study["raw_bytes"] == len(archive)
    url = f"/api/studies/{UUID(study['id'])}"
    assert response.headers["Location"] == url

    repeat = client.post("/api/studies", headers=ZIP_HEADERS, content=archive)
    assert repeat.status_code == 200
    assert repeat.json()["id"] == study["id"]
    assert repeat.json()["duplicate"] is True
    receipt = client.get(url)
    assert receipt.status_code == 200
    assert study["stage"] == "queued"
    stages = [event["stage"] for event in receipt.json()["events"]]
    assert stages in (["queued"], ["queued", "rejected"])
    assert study["id"] in {row["id"] for row in client.get("/api/studies").json()}


def test_interfaz_empaquetada(client):
    portada = client.get("/")
    assert portada.status_code == 200
    assert 'href="/servicio.html"' in portada.text
    assert 'id="file"' in portada.text
    assert client.get("/servicio.html").status_code == 200
    for path in ("/app.js", "/style.css"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.content


def test_reenvios_simultaneos(client, archive):
    def send(_):
        return client.post("/api/studies", headers=ZIP_HEADERS, content=archive)

    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(send, range(4)))
    assert sorted(response.status_code for response in responses) == [200, 200, 200, 202]
    assert len({response.json()["id"] for response in responses}) == 1
    receipt = client.get(responses[0].headers["Location"]).json()
    assert [event["stage"] for event in receipt["events"]].count("queued") == 1


@pytest.mark.parametrize("mixed", [False, True])
def test_procesamiento_automatico(client, zip_study, mixed):
    body = zip_study(mixed_study=mixed)
    first = client.post("/api/studies", headers=ZIP_HEADERS, content=body)
    assert first.status_code == 202
    location = first.headers["Location"]
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        receipt = client.get(location).json()
        if receipt["stage"] != "queued":
            break
        time.sleep(0.1)
    expected = "rejected" if mixed else "validated"
    assert receipt["stage"] == expected
    assert [(e["stage"], e["attempt"]) for e in receipt["events"]] == [("queued", 1), (expected, 1)]
    if mixed:
        assert receipt["error_code"] == "multiple_studies"
        assert receipt["quality"] is None
    else:
        assert receipt["error_code"] is None
        assert receipt["quality"] == {
            "dicom_count": 15, "series_count": 3, "planes": ["Sagittal", "Coronal", "Axial"],
            "series_source": "dicom",
        }
    assert client.post(location + "/retry").status_code == 409
    assert client.post("/api/studies", headers=ZIP_HEADERS, content=body).json()["duplicate"] is True
    assert client.get(location).json() == receipt


@pytest.mark.parametrize(("content_type", "body", "status", "reason"), [
    ("text/plain", b"prueba", 415, "zip_required"),
    ("application/zip", b"", 400, "empty_archive"),
    ("application/zip", b"prueba", 422, "invalid_zip"),
])
def test_recepcion_invalida(client, content_type, body, status, reason):
    response = client.post("/api/studies", headers={"Content-Type": content_type}, content=body)
    assert response.status_code == status
    assert response.json()["detail"] == reason


def test_consulta_inexistente(client):
    assert client.get(f"/api/studies/{uuid4()}").status_code == 404


def test_actividad_cuenta_un_estudio_por_zip(client, archive):
    today = datetime.now(timezone.utc).date()
    before = {
        day.isoformat(): client.get("/api/metrics/daily", params={"day": day.isoformat()}).json()
        for day in (today, today + timedelta(days=1))
    }
    first = client.post("/api/studies", headers=ZIP_HEADERS, content=archive)
    assert first.status_code == 202
    day = datetime.fromisoformat(first.json()["created_at"]).astimezone(timezone.utc).date().isoformat()
    assert client.post("/api/studies", headers=ZIP_HEADERS, content=archive).status_code == 200
    result = client.get("/api/metrics/daily", params={"day": day}).json()
    assert result["day"] == day
    assert result["studies"] == sum(result["by_stage"].values()) == before[day]["studies"] + 1
    assert result["raw_bytes"] == before[day]["raw_bytes"] + len(archive)


def test_actividad_sin_cargas_y_fecha_invalida(client):
    day = "1900-01-01"
    assert client.get("/api/metrics/daily", params={"day": day}).json() == {
        "day": day, "studies": 0, "raw_bytes": 0, "by_stage": {},
    }
    assert client.get("/api/metrics/daily", params={"day": "ayer"}).status_code == 422
