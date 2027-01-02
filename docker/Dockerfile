# One controlled recipe; provider/profile/architecture identify each release digest.
FROM python:3.12-slim@sha256:78387bc3881b8273120a12ebe6c1ab22b018ccc2c9adf565ae1ac9b536e184ea AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libpq-dev git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.4@sha256:9f130421e930bfbdc563c00740466603f8723158e90297d07957c2294640262b /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
ARG CLOUD=gcp
ARG PROFILE=core
# Ray is an unused optional Vertex dependency; retain the existing exclusion.
RUN --mount=type=cache,target=/root/.cache/uv case "$PROFILE" in core) PROFILE_EXTRA="" ;; quant|ml|gpu) PROFILE_EXTRA="--extra $PROFILE" ;; *) exit 2 ;; esac \
    && uv sync --frozen --no-install-project --no-install-package ray --extra "$CLOUD" $PROFILE_EXTRA
COPY jobs/ /app/jobs/
COPY ctl/ /app/ctl/
COPY dags/ /opt/airflow/dags/
COPY examples/notebook-runtime/ /app/examples/notebook-runtime/
RUN --mount=type=cache,target=/root/.cache/uv case "$PROFILE" in core) PROFILE_EXTRA="" ;; quant|ml|gpu) PROFILE_EXTRA="--extra $PROFILE" ;; *) exit 2 ;; esac \
    && uv sync --frozen --no-install-package ray --extra "$CLOUD" $PROFILE_EXTRA \
    && python -m jobs.common.profiles bake --profile "$PROFILE" --cloud "$CLOUD"

FROM python:3.12-slim@sha256:78387bc3881b8273120a12ebe6c1ab22b018ccc2c9adf565ae1ac9b536e184ea AS runtime
RUN apt-get update && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libpq5 curl git ca-certificates tini \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 50000 app
ARG CLOUD=gcp
ARG PROFILE=core
ARG VCS_REF=unknown
ARG RELEASE_VARIANT=standard
LABEL org.qtrpartners.release-variant="${RELEASE_VARIANT}" \
      org.qtrpartners.runtime-profile="${PROFILE}" \
      org.opencontainers.image.source="https://github.com/qtrpartners/jarvis" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.base.name="docker.io/library/python:3.12-slim" \
      org.opencontainers.image.base.digest="sha256:78387bc3881b8273120a12ebe6c1ab22b018ccc2c9adf565ae1ac9b536e184ea"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 AIRFLOW_HOME=/opt/airflow \
    UV_PROJECT_ENVIRONMENT=/opt/venv PATH=/opt/venv/bin:$PATH \
    RP_IMAGE_CLOUD=${CLOUD} RP_IMAGE_PROFILE=${PROFILE} RP_SOURCE_SHA=${VCS_REF} \
    AIRFLOW__OPENLINEAGE__DISABLED=true
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /app /app
COPY --from=builder /opt/airflow/dags /opt/airflow/dags
COPY docker/jupyter/jupyter_server_config.py /etc/jupyter/jupyter_server_config.py
COPY docker/workspace/jupyter_server_config.py /etc/jarvis/workspace_jupyter.py
COPY docker/workspace/collaboration_jupyter.py /etc/jarvis/collaboration_jupyter.py
COPY docker/workspace/dashboard_jupyter.py /etc/jarvis/dashboard_jupyter.py
COPY --chmod=0555 jobs/common/agents/kernel_worker.py /usr/local/libexec/jarvis-agent-kernel.py
COPY docker/workspace/collaboration-settings/ /etc/jarvis/collaboration-settings/
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY config/trust/ /etc/jarvis/trust/
RUN chmod +x /usr/local/bin/entrypoint.sh \
    && mkdir -p /opt/airflow/logs /opt/airflow/plugins /data/notebooks /data/feed-state /data/feed-fixture \
    && chown -R app:app /opt/airflow /data \
    && python -m jobs.common.profiles verify >/dev/null
# Source, profile identity and dependencies remain root-owned at runtime.
USER app
WORKDIR /app
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]
CMD ["bash"]
