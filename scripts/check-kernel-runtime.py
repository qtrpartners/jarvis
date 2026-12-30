"""Check the installed kernel floor; functional kernel checks remain separate."""

import json
from importlib.metadata import version

import ipykernel
from packaging.version import Version


def main() -> None:
    installed = version("ipykernel")
    if not Version("7.4.0") <= Version(installed) < Version("8"):
        raise RuntimeError("ipykernel runtime lacks the supported 7.4.0 shell-stream baseline")
    if Version(ipykernel.__version__) != Version(installed):
        raise RuntimeError("ipykernel module and distribution versions differ")
    print(json.dumps({"ipykernel": installed, "minimum": "7.4.0", "functional_kernel_test": False}))


if __name__ == "__main__":
    main()
