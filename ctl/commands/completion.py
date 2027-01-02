"""Print opt-in completion scripts without changing the user's shell files."""

from typing import Literal

import typer
from typer.completion import get_completion_script


def completion(
    shell: Literal["bash", "zsh", "fish", "powershell", "pwsh"] = typer.Argument(...),
) -> None:
    """Print a completion script; save and source it explicitly in your shell."""
    typer.echo(get_completion_script(prog_name="ctl", complete_var="_CTL_COMPLETE", shell=shell))
