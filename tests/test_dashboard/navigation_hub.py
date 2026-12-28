"""Test-only Hub entrypoint: observe POST boundaries and call original handlers."""

import inspect
from functools import wraps


def observed(original, stage):
    @wraps(original)
    async def call(handler, *args, **kwargs):
        active = handler.request.method == "POST" and handler.request.path.startswith(
            "/hub/dashboards/"
        )
        if active:
            print(f"dash_nav:{stage}_enter status={handler.get_status()}", flush=True)
        try:
            result = original(handler, *args, **kwargs)
            return await result if inspect.isawaitable(result) else result
        finally:
            if active:
                print(f"dash_nav:{stage}_exit status={handler.get_status()}", flush=True)

    return call


def main():
    from jobs.common.dashboard.hub import DashboardPage
    from jobs.common.workspaces.hub import main as run

    DashboardPage.prepare = observed(DashboardPage.prepare, "prepare")
    DashboardPage.post = observed(DashboardPage.post, "post")
    run()


if __name__ == "__main__":
    main()
