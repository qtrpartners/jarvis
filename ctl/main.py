"""ctl -- deploy and operate the research platform.

Infrastructure provisioning belongs in Terraform. This CLI contains only image,
release, and day-two workload operations.
"""

from __future__ import annotations

import typer
from typer.completion import completion_init

from ctl.collaboration import app as collaboration_app
from ctl.commands import (
    azure,
    build,
    completion,
    configuration,
    deploy,
    logs,
    migrate,
    release,
    run,
    shell,
)
from ctl.dashboard import app as dashboard_app
from ctl.notebook_deploy import deployment_status
from ctl.projects import app as projects_app
from ctl.research.cli import app as research_app
from ctl.startup import cli as startup
from ctl.workspace import app as workspace_app

# Register the protocol for explicit completion scripts while keeping the legacy
# --install-completion/--show-completion flags disabled.
completion_init()

app = typer.Typer(
    name="ctl",
    help="Build, deploy and operate the research platform.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)

app.command("build")(build.build)
app.command("push")(build.push)
app.command("deploy")(deploy.deploy)
app.command("deploy-status")(deployment_status)
app.command("migrate")(migrate.migrate)
app.command("plan")(release.plan)
app.command("status")(release.status)
app.command("doctor")(release.doctor)
app.command("rollback")(release.rollback)
app.add_typer(configuration.app, name="config")
app.command("logs")(logs.logs)
app.command("shell")(shell.shell)
app.command("completion")(completion.completion)
app.command("start")(startup.start)
app.command("setup")(startup.setup)
app.command("login")(startup.login)
app.command("stop")(startup.stop)
app.command("run")(run.run)
app.add_typer(research_app, name="research")
app.add_typer(workspace_app, name="workspace")
app.add_typer(projects_app, name="projects")
app.add_typer(collaboration_app, name="collaboration")
app.add_typer(dashboard_app, name="dashboard")
app.add_typer(azure.app, name="azure")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
