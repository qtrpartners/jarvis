"""Build/install the host wheel and exercise startup outside the source checkout."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args: list[str], *, cwd: Path, env: dict[str, str], json_output: bool = False):
    result = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True, timeout=300, check=True
    )
    return json.loads(result.stdout) if json_output else result.stdout


def check_notebooks(root: Path, env: dict[str, str], python: Path, jarvis: str, ctl: str):
    """Installed headless clients use only this owned synthetic loopback fixture."""
    bearer = "synthetic-notebook-fixture"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_GET(self):
            if self.headers.get("Authorization") != "token " + bearer:
                self.send_response(403)
                self.end_headers()
                return
            if self.path == "/hub/api/workspaces?startup=1":
                value = {
                    "username": "synthetic_user",
                    "sessions": [{"id": "fixture"}],
                    "context": {
                        "schema_version": 1,
                        "project": "managed",
                        "environment": "dev",
                        "hub": "synthetic_hub",
                        "provider": "gcp",
                        "profile": "core",
                        "image": "sha256:" + "a" * 64,
                        "policy_fingerprint": "c" * 64,
                    },
                    "server": {
                        "ready": True,
                        "pending": False,
                        "url": origin + "/user/synthetic_user/",
                    },
                }
                body, kind = json.dumps(value).encode(), "application/json"
            elif self.path == "/user/synthetic_user/lab":
                body, kind = b'<script id="jupyter-config-data">{}</script>', "text/html"
            elif self.path == "/user/synthetic_user/marimo/":
                body, kind = b'<marimo-version></marimo-version><div id="root"></div>', "text/html"
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        origin = "http://127.0.0.1:" + str(server.server_address[1])
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            bundle = root / "managed-targets.json"
            bundle.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "targets": [
                            {
                                "project": "managed",
                                "environment": "dev",
                                "kind": "remote",
                                "provider": "gcp",
                                "profile": "core",
                                "image": "sha256:" + "a" * 64,
                                "origin": origin,
                                "hub": "synthetic_hub",
                            }
                        ],
                    }
                )
            )
            token = root / "synthetic-token"
            token.write_text(bearer)
            run(
                [
                    str(python),
                    "-c",
                    "from pathlib import Path; import sys; "
                    "from jobs.common.private_files import secure_file; "
                    "secure_file(Path(sys.argv[1]))",
                    str(token),
                ],
                cwd=root,
                env=env,
            )
            run(
                [ctl, "setup", "--bundle", str(bundle), "--project", "managed", "--json"],
                cwd=root,
                env=env,
            )
            run([ctl, "login", "--token-file", str(token), "--json"], cwd=root, env=env)
            for command in ([jarvis], [ctl, "start"]):
                for client, suffix in (("jupyter", "lab"), ("marimo", "marimo/")):
                    try:
                        result = run(
                            [*command, "--open", client, "--no-browser", "--json"],
                            cwd=root,
                            env=env,
                            json_output=True,
                        )
                    except subprocess.CalledProcessError as error:
                        raise AssertionError(error.stdout.replace(bearer, "[redacted]")) from None
                    assert result["ok"] and result["result"]["client"] == client
                    assert result["result"]["url"] == origin + "/hub/user/synthetic_user/" + suffix
                    assert result["result"]["browser_opened"] is False
                    assert bearer not in json.dumps(result)
        finally:
            server.shutdown()
            thread.join(timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--offline", action="store_true", help="Use already-cached build/dependency inputs."
    )
    args = parser.parse_args()
    uv = shutil.which("uv")
    if not uv:
        parser.error("uv from the reviewed toolchain is required")
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"}
    }
    env.update(
        PYTHONUTF8="1", RP_ENV="prod"
    )  # Ambient production must never choose the startup environment.
    prefix = [uv, "--offline"] if args.offline else [uv]
    with tempfile.TemporaryDirectory(prefix="jarvis-installed-") as folder:
        root = Path(folder).resolve()
        distribution = root / "dist"
        run([*prefix, "build", "--wheel", "--out-dir", str(distribution)], cwd=ROOT, env=env)
        requirements = root / "requirements.txt"
        run(
            [
                *prefix,
                "export",
                "--frozen",
                "--no-dev",
                "--no-emit-project",
                "--format",
                "requirements-txt",
                "--output-file",
                str(requirements),
            ],
            cwd=ROOT,
            env=env,
        )
        env.update(UV_TOOL_DIR=str(root / "tools"), UV_TOOL_BIN_DIR=str(root / "bin"))
        environment = root / "tools" / "research-platform"
        scripts = environment / ("Scripts" if os.name == "nt" else "bin")
        python = scripts / ("python.exe" if os.name == "nt" else "python")
        wheel = next(distribution.glob("*.whl"))
        run(
            [
                *prefix,
                "tool",
                "install",
                "--python",
                "3.12",
                "--constraints",
                str(requirements),
                str(wheel),
            ],
            cwd=root,
            env=env,
        )
        work = root / "Unrelated directory étude"
        work.mkdir()
        env["JARVIS_HOME"] = str(root / "Private settings étude")
        jarvis = str(root / "bin" / ("jarvis.exe" if os.name == "nt" else "jarvis"))
        ctl = str(root / "bin" / ("ctl.exe" if os.name == "nt" else "ctl"))
        run([jarvis, "--help"], cwd=work, env=env)
        run([ctl, "start", "--help"], cwd=work, env=env)
        version = run([jarvis, "--version", "--json"], cwd=work, env=env, json_output=True)
        assert version["startup_schema"] == 1
        source = run([str(python), "-c", "import ctl; print(ctl.__file__)"], cwd=work, env=env)
        assert str(environment) in source and str(ROOT) not in source
        run(
            [
                str(python),
                "-I",
                "-c",
                """from jobs.common.data_access.deadline import scope
from jobs.common.data_access.opaque import call,UNRESOLVED
with scope(5) as budget:
    assert call('dns', {'host':'localhost','port':5432}, budget)
assert not UNRESOLVED
""",
            ],
            cwd=work,
            env=env,
        )
        run(
            [
                str(python),
                "-c",
                "import importlib.metadata as m; "
                "blocked={'apache-airflow','marimo','jupyterlab'}; "
                "assert not any(d.metadata['Name'].lower() in blocked "
                "for d in m.distributions())",
            ],
            cwd=work,
            env=env,
        )

        # Real installed modules produce the explicit synthetic fixture bundle;
        # only dry-run is invoked, never an image/Hub/cloud operation.
        bundle = work / "targets.json"
        program = """import json,sys
from jobs.common.profiles import POLICY,digest
inventory={name:'fixture' for name in ('numpy','polars','pyarrow')}
identity={'profile':'core','cloud':'gcp','architecture':'amd64','policy_hash':digest(POLICY),
          'lock_hash':'b'*64,'inventory':inventory,'inventory_hash':digest(inventory)}
with open(sys.argv[1],'w') as stream:
    json.dump({'schema_version':1,'targets':[{'project':'synthetic','environment':'dev',
        'kind':'local','provider':'gcp','profile':'core','image':'sha256:'+'a'*64,
        'identity':identity}]},stream)
"""
        run([str(python), "-c", program, str(bundle)], cwd=work, env=env)
        result = run(
            [ctl, "setup", "--bundle", str(bundle), "--json"], cwd=work, env=env, json_output=True
        )
        assert result["ok"] and result["result"]["default_environment"] == "dev"
        for command in ([jarvis], [ctl, "start"]):
            result = run([*command, "--dry-run", "--json"], cwd=work, env=env, json_output=True)
            assert result["ok"] and result["context"]["environment"] == "dev"
            assert result["result"]["mutation"] is False
        assert not (Path(env["JARVIS_HOME"]) / "workspaces").exists()
        check_notebooks(work, env, python, jarvis, ctl)
        assert not (Path(env["JARVIS_HOME"]) / "workspaces").exists()
    print("installed startup passed outside the checkout without host runtime extras")


if __name__ == "__main__":
    main()
