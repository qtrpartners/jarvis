"""Generate documented versions and executable uv pins from the reviewed baseline."""

from __future__ import annotations

import argparse
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "<!-- toolchain:start -->"
END = "<!-- toolchain:end -->"


def references(root: Path) -> dict[Path, str]:
    baseline = tomllib.loads((root / "config/toolchain.toml").read_text())
    if baseline["schema_version"] != 1:
        raise ValueError("unsupported toolchain schema")
    tools, images = baseline["tools"], baseline["images"]
    for image in images.values():
        if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", image):
            raise ValueError("toolchain images must include an immutable digest")
    if not images["uv"].startswith(f"ghcr.io/astral-sh/uv:{tools['uv']}@"):
        raise ValueError("uv image and tool versions differ")
    if not images["runtime"].startswith(f"python:{tools['python']}-slim@"):
        raise ValueError("runtime image and Python versions differ")

    rows = [
        ("Python", tools["python"] + " only"),
        ("uv", tools["uv"]),
        ("Terraform CLI", tools["terraform"]),
        ("Packer CLI", tools["packer"]),
        ("Packer Google Compute plugin", tools["packer_googlecompute"]),
        ("Docker Engine", tools["docker"]),
        ("Docker Buildx", tools["buildx"]),
        ("Docker Compose", tools["compose"]),
        ("Runtime base", "`" + images["runtime"] + "`"),
        ("uv build image", "`" + images["uv"] + "`"),
        ("Failure-drill PostgreSQL", "`" + images["postgres"] + "`"),
    ]
    table = "| Tool or input | Supported release baseline |\n|---|---|\n"
    table += "".join(f"| {name} | {value} |\n" for name, value in rows)
    path = root / "docs/build-environment.md"
    source = path.read_text()
    if source.count(START) != 1 or source.count(END) != 1:
        raise ValueError("build-environment toolchain markers are missing or duplicated")
    before, remainder = source.split(START)
    _, after = remainder.split(END)
    result = {path: before + START + "\n" + table + END + after}

    path = root / "docker/Dockerfile"
    source = path.read_text()
    source, uv_images = re.subn(r"ghcr.io/astral-sh/uv:[^\s]+", images["uv"], source)
    source, runtime_images = re.subn(
        r"python:[^\s]+@sha256:[0-9a-f]{64}", images["runtime"], source
    )
    if uv_images != 1 or runtime_images != 2:
        raise ValueError("expected one uv image and two runtime stages in Dockerfile")
    runtime_name, runtime_digest = images["runtime"].split("@")
    source = re.sub(
        r'(org.opencontainers.image.base.name=")[^"]+',
        r"\g<1>docker.io/library/" + runtime_name,
        source,
    )
    source = re.sub(
        r'(org.opencontainers.image.base.digest=")[^"]+', r"\g<1>" + runtime_digest, source
    )
    result[path] = source

    path = root / "scripts/exercise_failure_drills.py"
    source, count = re.subn(
        r'^POSTGRES = "[^"]+"',
        'POSTGRES = "' + images["postgres"] + '"',
        path.read_text(),
        flags=re.MULTILINE,
    )
    if count != 1:
        raise ValueError("expected one failure-drill PostgreSQL image")
    result[path] = source

    for path in sorted((root / ".github/workflows").glob("*.yml")):
        lines = path.read_text().splitlines(keepends=True)
        step_indent: int | None = None
        pins = 0
        for index, line in enumerate(lines):
            line = re.sub(
                r"(python-version:\s*)(['\"]?)[\d.]+\2",
                lambda match: match[1] + match[2] + tools["python"] + match[2],
                line,
            )
            line = re.sub(
                r"(terraform_version:\s*)(['\"]?)[\d.]+\2",
                lambda match: match[1] + match[2] + tools["terraform"] + match[2],
                line,
            )
            lines[index] = line
            indent = len(line) - len(line.lstrip())
            if step_indent is not None and line.strip() and indent <= step_indent:
                if pins != 1:
                    raise ValueError(f"expected one explicit setup-uv version in {path.name}")
                step_indent = None
            if re.search(r"uses:\s*astral-sh/setup-uv@", line):
                step_indent, pins = indent, 0
            elif step_indent is not None:
                line, found = re.subn(
                    r"(?<![\w-])(version:\s*)(['\"]?)[\d.]+\2",
                    lambda match: match[1] + match[2] + tools["uv"] + match[2],
                    line,
                )
                pins += found
                lines[index] = line
        if step_indent is not None and pins != 1:
            raise ValueError(f"expected one explicit setup-uv version in {path.name}")
        result[path] = "".join(lines)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on drift without writing files.")
    args = parser.parse_args()
    changed = []
    for path, expected in references(ROOT).items():
        if path.read_text() != expected:
            changed.append(path.relative_to(ROOT))
            if not args.check:
                path.write_text(expected)
    if changed:
        print("toolchain references: " + ", ".join(map(str, changed)))
        if args.check:
            parser.exit(1, "run python scripts/toolchain.py and review the generated diff\n")


if __name__ == "__main__":
    main()
