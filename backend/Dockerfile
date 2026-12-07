# syntax=docker/dockerfile:1
# One image for the api, the simulator and the trainer (SPEC §1, §8).
# Build context is the repo root (context: ., dockerfile: backend/Dockerfile),
# so the api target can bake ml/artifacts/current into the image (ADR 0004).

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore
WORKDIR /app
COPY backend/requirements.txt backend/requirements-dev.txt ./
RUN pip install -r requirements.txt -r requirements-dev.txt

# api + simulator: code, model artifacts, entrypoint (migrations → seed → exec)
FROM base AS api
COPY backend/ /app/
COPY ml/artifacts/current/ /models/current/
# Training reports for GET /models and GET /analytics/dataset
COPY ml/reports/metrics.json ml/reports/eda.json /reports/
EXPOSE 8000
ENTRYPOINT ["sh", "/app/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# trainer: + training-only libraries; ml/ and data/ are bind-mounted into /workspace
FROM base AS trainer
COPY backend/requirements-ml.txt ./
RUN pip install -r requirements-ml.txt
COPY backend/ /app/
ENV PYTHONPATH=/app
WORKDIR /workspace
CMD ["python", "ml/src/train.py"]
