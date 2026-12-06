FROM python:3.12-slim AS build
WORKDIR /app
COPY services/verdict/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt numpy==2.2.1

FROM python:3.12-slim
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY shared/ ./shared/
COPY config/ ./config/
COPY rubrics/ ./rubrics/
COPY data/ ./data/
COPY services/kb/ ./services/kb/
COPY services/analyst/ ./services/analyst/
COPY services/scorer/ ./services/scorer/
COPY services/validators/ ./services/validators/
COPY services/verdict/ ./services/verdict/
COPY eval/ ./eval/
COPY jobs/evaluation/ ./jobs/evaluation/
RUN chown -R app:app /app/eval
USER app
CMD ["python", "-m", "jobs.evaluation.run_eval"]
