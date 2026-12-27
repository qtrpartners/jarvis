FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e AS builder
WORKDIR /app
COPY services/lineage/pyproject.toml services/lineage/uv.lock ./
RUN python -m pip install --no-cache-dir uv==0.13.4 && uv sync --frozen --no-dev --no-install-project
FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
ARG SOURCE_SHA
LABEL org.opencontainers.image.revision=$SOURCE_SHA
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY services/lineage/server.py /app/server.py
COPY jobs/common/lineage.py /app/lineage_core.py
USER 50000:50000
ENTRYPOINT ["python", "/app/server.py"]
