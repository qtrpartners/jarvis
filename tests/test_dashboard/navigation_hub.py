"""Test-only Hub entrypoint: observe POST boundaries and call original handlers."""

import inspect
from collections import Counter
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
    from jobs.common.workspaces import execution, work_limits
    from jobs.common.workspaces.hub import main as run

    original = execution.Workers.run
    counts = Counter()

    @wraps(original)
    async def authority(pool, *args, **kwargs):
        try:
            return await original(pool, *args, **kwargs)
        except (work_limits.Limited, execution.Busy, execution.Unavailable) as error:
            # Test-only bounded aggregates, without identities/inputs/error text.
            lane = pool.executor._thread_name_prefix
            key = lane, type(error).__name__
            counts[key] += 1
            if counts[key] <= 2:
                state = " ".join(f"{k}={v}" for k, v in pool.snapshot().items())
                cause = {
                    "authority concurrency limit exceeded": "concurrency",
                    "authority request rate exceeded": "rate",
                    "authority identity budget exhausted": "identity",
                }.get(str(error), "capacity_or_deadline")
                identity = kwargs.get("identity")
                with pool.lock:
                    scoped = (
                        [pool.quotas.active.get(k, 0) for k in pool.quotas.keys(identity)]
                        if pool.quotas and identity
                        else []
                    )
                print(
                    f"WARNING authority_admission lane={lane} kind={key[1]} cause={cause} "
                    f"scoped_counts={scoped} {state}",
                    flush=True,
                )
            raise

    execution.Workers.run = authority
    DashboardPage.prepare = observed(DashboardPage.prepare, "prepare")
    DashboardPage.post = observed(DashboardPage.post, "post")
    run()


if __name__ == "__main__":
    main()
