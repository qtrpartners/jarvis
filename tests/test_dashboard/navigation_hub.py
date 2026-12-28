"""Test-only Hub entrypoint: observe POST boundaries and call original handlers."""

import inspect
from functools import wraps
from urllib.parse import urlsplit

from tests.test_dashboard.navigation_probe import route_kind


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
                location = getattr(handler, "_headers", {}).get("Location")
                if stage == "post" and handler.get_status() in {302, 303} and location:
                    try:
                        destination = urlsplit(location)
                        incoming = urlsplit(handler.request.protocol + "://" + handler.request.host)
                        scheme = (
                            destination.scheme
                            if destination.scheme in {"http", "https"}
                            else "other"
                        )
                        kind = route_kind(location)
                        kind = kind if kind in {"dashboard", "oauth"} else "other"
                        same_port = int(destination.port == incoming.port)
                        print(
                            f"dash_redirect:route={kind} scheme={scheme} same_port={same_port}",
                            flush=True,
                        )
                    except ValueError:
                        print("dash_redirect:invalid", flush=True)

    return call


def main():
    from jobs.common.dashboard.hub import DashboardPage
    from jobs.common.workspaces.hub import main as run

    DashboardPage.prepare = observed(DashboardPage.prepare, "prepare")
    DashboardPage.post = observed(DashboardPage.post, "post")
    run()


if __name__ == "__main__":
    main()
