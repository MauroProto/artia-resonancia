FROM python:3.11-slim
ENV DBT_PROFILES_DIR=/analytics \
    DBT_SEND_ANONYMOUS_USAGE_STATS=false \
    PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip check \
    && useradd --no-log-init --uid 50000 --create-home analitica \
    && install -d -o analitica -g analitica /analytics
WORKDIR /analytics
COPY --chown=analitica:analitica dbt_project.yml profiles.yml ./
COPY --chown=analitica:analitica models ./models
COPY --chown=analitica:analitica tests ./tests
USER analitica
ENTRYPOINT ["dbt"]
CMD ["build"]
