# Contributor database example

This optional source-development example reads explicitly synthetic SQLite bars.
Complete the [contributor setup](../CONTRIBUTING.md#development-setup) first.
For the ordinary first-result path, use [Getting started](getting-started.md).
This guide requires host Python/uv, a frozen contributor environment and Docker.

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
uv run --frozen python - <<'PYTHON'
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

For this SQLite example, use the explicit Docker mounts above. The mapping in
this example names container paths; `ctl run`/`ctl shell local` instead translate
approved absolute host paths through their native runtime mapping.
For notebook/Python usage and cloud-source setup,
follow [the plugin examples](data-access.md).

Build and deploy operations reject a dirty tree by default because the Git SHA
would not uniquely describe the image.
