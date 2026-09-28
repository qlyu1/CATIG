FROM python:3.12-slim AS native-build
ARG CRISPRITZ_SOURCE_DIR=raw-data/crispritz/2.6.6/tool
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY backend/app/design/native ./app/design/native
COPY ${CRISPRITZ_SOURCE_DIR}/sourceCode/CRISPRofiler ./source
COPY ${CRISPRITZ_SOURCE_DIR}/LICENSE ./LICENSE
RUN python -m app.design.native.build --source /build/source --cache /compiled

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /opt/vivo-sgrna/backend
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml ./
COPY backend/requirements-docker.lock ./
RUN pip install -r requirements-docker.lock
COPY backend/app ./app
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY --from=native-build /compiled /usr/local/lib/vivo-sgrna/native
COPY --from=native-build /build/source /usr/local/share/vivo-sgrna/crispritz-source
COPY --from=native-build /build/LICENSE /usr/local/share/vivo-sgrna/crispritz-source/LICENSE
RUN pip install --no-deps . && pip check

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
