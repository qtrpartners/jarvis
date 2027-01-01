# Getting started

This guide runs Jarvis locally without provisioning cloud infrastructure.

For a terminal session, run `./jarvis` from the checkout with Docker running in
Linux-container mode. It builds the development image if missing, then opens a
shell with persistent files under `/data/notebooks`. Subsequent starts reuse the
image. Type `exit` to end the session; use `./jarvis --rebuild` to refresh the image.
No `.env` or host Python installation is needed for this launcher. It does not
configure cloud data access or start the notebook/web/scheduler services.

To make it available as `jarvis` from any directory on macOS/Linux/WSL, optionally
install a user-local link from the checkout (existing files are not overwritten):

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/jarvis" "$HOME/.local/bin/jarvis"
```

Ensure `$HOME/.local/bin` is on your shell's PATH. Keep the checkout at its current
location while using this link. This is a local development convenience; the
[production release](terminal-start-project-plan.md#required-production-release-command--added-2027-01-01)
must provide a packaged command independent of the source checkout.

The steps below configure the full contributor environment and database examples.

## 1. Install and verify

Install Python 3.12, uv, Git, and Docker with Compose v2, then run:

```bash
git clone https://github.com/qtrpartners/jarvis.git
cd jarvis
uv sync --frozen --extra dev --extra gcp
uv run ruff check .
uv run mypy jobs ctl
uv run pytest -q
```

The provider extra imports the GCP Airflow operator during DAG tests. It does
not authenticate to or create resources in GCP.

## 2. Configure local storage

```bash
cp .env.example .env
chmod 600 .env
```

Set these development values in `.env`:

```dotenv
RP_ENV=dev
RP_LOCAL_ROOT=.local-data
RP_STORAGE_URI=gs://unused-in-local-mode
RP_SCRATCH_URI=gs://unused-scratch-in-local-mode
IMAGE=research-platform
IMAGE_TAG=dev
```

`RP_LOCAL_ROOT` routes runtime storage calls to the local filesystem.
`RP_STORAGE_URI` remains present because configuration and image-provider
selection expect a provider-shaped URI.

## 3. Configure database inputs

Choose an approved database and configure the logical `ohlcv_hourly` dataset
using [the data-access guide](data-access.md). For a disposable local example,
create a SQLite database with synthetic bars:

```bash
mkdir -p .local-data
uv run --frozen python -m jobs.common.data_access.demo .local-data/market.sqlite \
  --contract config/data-contracts/ohlcv_hourly.v1.json \
  --date 2026-08-11 --connection-path /data/market.sqlite \
  --config .local-data/access.json
python - <<'PYTHON'
import json
with open(".local-data/access.json") as stream:
    config = json.load(stream)
quarantine = {"state": {"plugin": "sqlite", "path": "/data/artifacts/quarantine.sqlite"},
              "initialize": True}
with open(".env", "a") as stream:
    stream.write("\nRP_DATA_ACCESS_CONFIG=" + json.dumps(config) + "\n")
    stream.write("RP_DATA_QUARANTINE_CONFIG=" + json.dumps(quarantine) + "\n")
PYTHON
```

The demo refuses to overwrite an existing database/config. Append each environment
setting only once. It creates explicitly synthetic bars, timestamp metadata and a
checksummed publication, rather than filling missing metadata on real inputs.
The source mapping uses `/data/market.sqlite` inside the container. Real producers
must publish approved raw/derived contracts and manifests upstream; Jarvis does
not contact a vendor or automatically load its output artifacts back into tables.

## 4. Build and run

```bash
docker build -f docker/Dockerfile --build-arg CLOUD=gcp \
  -t research-platform:dev .
docker run --rm --env-file .env --user "$(id -u):$(id -g)" \
  --mount type=bind,source="$PWD/.local-data/market.sqlite",target=/data/market.sqlite,readonly \
  --mount type=bind,source="$PWD/.local-data",target=/data/artifacts \
  --env RP_LOCAL_ROOT=/data/artifacts research-platform:dev \
  job pull_ohlcv --date 2026-08-11
```

Every job follows `job <module> --date YYYY-MM-DD`. This example reads a SQLite
connection with synthetic records and verifies its publication before writing a
success marker. The explicit non-root user matches host file ownership for the
private bind mounts. Normal deployed images use UID 50000 and approved mounts.

Jarvis builds a separate image per provider SDK stack. Use `aws` or `azure`
when testing those environments.

## 5. Use the CLI

```bash
uv run ctl --help
uv run ctl build --allow-dirty
```

For SQLite, use the explicit Docker mounts above; `ctl run` does not mount local
database files automatically. For notebook/Python usage and cloud-source setup,
follow [the plugin examples](data-access.md).

Build and deploy operations reject a dirty tree by default because the Git SHA
would not uniquely describe the image.

## Next steps

- Read [Notebook workflows](notebooks.md) before storing research work.
- Read [Architecture](architecture.md) before adding a job or provider.
- Read [Operations](operations.md) and the [Terraform guide](../terraform/README.md)
  before deploying.
