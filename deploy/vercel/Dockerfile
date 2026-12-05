FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
WORKDIR /opt/artia
RUN useradd --no-log-init --uid 50000 --create-home artia \
    && pip install --no-cache-dir torch==2.9.1+cpu torchvision==0.24.1+cpu --index-url https://download.pytorch.org/whl/cpu
COPY requirements/ requirements/
RUN pip install --no-cache-dir -r requirements/api.txt -r requirements/colab.txt vercel-blob==0.6.2 && pip check
COPY rsna_service/ rsna_service/
COPY app.py blob_state.py estudio-tcia.zip ./
USER artia
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header"]
