FROM python:3.12-slim AS build
WORKDIR /app
COPY services/scouts/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY config/ ./config/
COPY data/ ./data/
COPY services/scouts/ ./services/scouts/
COPY services/tools/ ./services/tools/
COPY jobs/ingestion/ ./jobs/ingestion/
USER app
CMD ["python", "-m", "jobs.ingestion.ingest"]
