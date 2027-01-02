# Contributing to Jarvis

Jarvis is proprietary software. Use, modification, and distribution require
prior written permission from the copyright holder; see [LICENSE](LICENSE).
Authorized contributors should discuss substantial changes in an issue before
investing significant work so implementation and review expectations are clear.

## Development setup

```bash
git clone https://github.com/qtrpartners/jarvis.git
cd jarvis
uv sync --frozen --extra dev --extra gcp
```

Install the Python and uv versions in the generated
[supported build environment](docs/build-environment.md) before syncing.
That page also records the Docker and infrastructure toolchain baseline.
Update [config/toolchain.toml](config/toolchain.toml) and run
`python scripts/toolchain.py` to change maintained version references together.

## Quality checks

```bash
uv run ruff check .
uv run mypy jobs ctl
uv run pytest -q
python scripts/toolchain.py --check
terraform fmt -check -recursive terraform
```

Validate a changed Terraform module with:

```bash
terraform -chdir=terraform/gcp init -backend=false -input=false
terraform -chdir=terraform/gcp validate
```

Replace `gcp` as appropriate. CI validates all provider modules, the GCP
private-network module, the remote-state bootstrap root, and all three GCP live
environment roots. Terraform native tests enforce their security boundaries.
Stable validation jobs are supplied by `jarvis-automation` at the exact revision
recorded in `config/automation.toml`; review the upstream diff before updating
that pin.

## Project boundaries

- Keep computation in `jobs/` and orchestration in `dags/`.
- Do not import Airflow from `jobs/`.
- Keep provider selection in `jobs/common/cloud.py` and dispatch in
  `dags/_providers.py`.
- Preserve shared dispatch signatures and write data before success markers.
- Add tests and update user-facing documentation for behavior changes.
- Never commit credentials, environment files, Terraform state, private data,
  or sensitive notebook outputs.

Keep pull requests focused. Explain the problem, approach, operational or
security effects, migrations, compatibility implications, and verification.
Report security issues using [SECURITY.md](SECURITY.md), not a public issue.

## Release changes

Follow [the release policy](docs/release-policy.md) for monthly dependency review,
maintenance/migration windows, emergency patches, vulnerability deadlines, and
production approval. Attach a completed [release record](docs/release-record.md)
to each production change using private storage when its evidence is restricted.
