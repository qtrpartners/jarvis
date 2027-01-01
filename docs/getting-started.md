# Getting started: your first synthetic result

For the installed `jarvis`/`ctl start` interface, use
[Installed terminal startup](terminal-start.md). The checkout-dependent Docker
shortcut and complete synthetic preview below remain available to contributors.

This is the implemented local development path for macOS/Linux shells and WSL
with Docker integration. Install Git and Docker in Linux-container mode, start
Docker, and clone the authorized repository:

```bash
git clone https://github.com/qtrpartners/jarvis.git
cd jarvis
```

No host Python, uv, `.env`, cloud login or production credentials are needed.
The launcher builds the core/GCP development runtime on first use and reuses it
afterward; building requires network access. Running the synthetic example in
that image uses only local synthetic inputs and does not contact a cloud service.

## Compute and save a result

From the checkout, run this complete example:

```bash
./jarvis -- python /app/examples/notebook-runtime/first_result.py --output /data/notebooks/first-result
```

The maintained [example source](../examples/notebook-runtime/first_result.py)
creates a research project and two explicitly synthetic input datasets with
publication metadata, checks those inputs through the existing research preview
API, and computes a mean price. Its JSON output includes:

```json
{"mode": "development_preview", "synthetic": true, "metrics": {"mean_close": 11.5, "instrument_count": 2.0, "seed_draw": 0.8450747927979015}}
```

The prices are 11 and 12 for two invented instruments; the mean is 11.5. A fixed
seed makes the demonstration repeatable. This development preview is not a
published run or a production analysis. It does not claim cloud/provider
qualification.

Open the saved result in a later session:

```bash
./jarvis -- cat /data/notebooks/first-result/result.json
```

The `jarvis-work` Docker volume retains the result, generated project and synthetic
database after the process exits. Repeating the example with the same `--output`
fails before changing saved work. Choose a new directory, such as
`/data/notebooks/first-result-2`, to run it again. Exit codes are preserved for
scripts. Container files persist; live interpreter memory does not.

## Open a terminal and reconnect

```bash
./jarvis
```

Files are under `/data/notebooks`. Type `exit` to end the session. After updating
the checkout or dependencies, run `./jarvis --rebuild` to refresh the image.
If an older cached image does not contain the example, use
`./jarvis --rebuild -- python /app/examples/notebook-runtime/first_result.py --output /data/notebooks/first-result`.
The launcher starts a new container process each time. It does not start a
notebook server, scheduler, or cloud workspace.

Optionally make the launcher available from any directory (existing files are
not overwritten):

```bash
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/jarvis" "$HOME/.local/bin/jarvis"
```

Ensure `$HOME/.local/bin` is on PATH and keep the checkout at its current location.
This link is a checkout-dependent convenience. The
[packaged command, environment discovery and managed startup](terminal-start-project-plan.md#required-production-release-command--added-2027-01-01)
remain planned.

## Troubleshooting and next steps

- If Docker is missing or stopped, install/start it and rerun the same command.
- If Docker reports Windows containers, switch to Linux containers.
- If a build fails, fix its reported dependency/network error and retry with
  `--rebuild`; the saved-work volume is unchanged.
- For contributor setup, host checks and an optional database-backed job, see
  [Contributing](../CONTRIBUTING.md) and the
  [local database example](local-database-example.md).
- For managed access and production operations, see
  [Operations](operations.md) and [declarative configuration](declarative-configuration.md).
- For existing controller output, failure codes and optional completion, see
  [Controller CLI behavior](controller-cli.md).
