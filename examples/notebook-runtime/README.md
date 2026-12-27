# Shared notebook runtime fixture

`study.py` is a native Marimo notebook; `study.ipynb` is a Jupyter notebook.
Both call the maintained `shared.summarize()` function against approved synthetic
SQLite publications. Expected metrics are `mean_close = 11.5` and
`instrument_count = 2.0`. No vendor, cloud data or production credential is used.

From the repository root, install one provider's frozen development environment
and run the qualification:

```sh
uv sync --frozen --extra dev --extra gcp --no-install-package ray
uv run --frozen python -m pytest -q tests/test_ctl/test_marimo_runtime.py
uv run --frozen marimo check --strict examples/notebook-runtime/study.py
```

Tests seed a fresh governed database fixture, validate the native format, execute
it through the public `app.run()` API in a bounded subprocess, and execute the
Jupyter example in a clean kernel. Both assert designated results. The editor
test uses a temporary private token and loopback socket, verifies HTTP/WebSocket
access and redaction, then stops the process. It does not expose a cloud service.

The `marimo` image role requires a private token mounted outside the workspace.
Enable the deployment-controlled service through `ctl deploy notebook` using the
[Marimo operating procedure](../../docs/marimo-operations.md). See
[ADR 0002](../../docs/adr/0002-marimo-runtime.md) and the
[live pilot](../../docs/notebook-pilot.md) for the remaining acceptance gates.
