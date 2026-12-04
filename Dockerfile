FROM python:3.11-slim AS servicio
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --no-log-init --uid 50000 --gid 0 --create-home service \
    && install -d -m 0750 -o service -g 0 /state
WORKDIR /opt/artia
COPY requirements/api.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip check
COPY rsna_service /opt/artia/rsna_service
USER service
CMD ["uvicorn", "rsna_service.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]

FROM servicio AS validar
USER root
COPY requirements/dicom.txt /tmp/dicom.txt
RUN pip install --no-cache-dir -r /tmp/dicom.txt && pip check
USER service
ENTRYPOINT ["python", "-m", "rsna_service.validar"]
CMD ["--help"]

FROM apache/airflow:3.4.0-python3.11 AS airflow
COPY requirements/dicom.txt /tmp/dicom.txt
RUN pip install --no-cache-dir -r /tmp/dicom.txt && pip check
ENV PYTHONPATH=/opt/artia
COPY rsna_service /opt/artia/rsna_service
COPY dags /opt/artia/dags

FROM servicio AS api
