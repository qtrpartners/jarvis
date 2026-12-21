"""Long-running database consumer with durable transactional checkpoints."""

from __future__ import annotations

import argparse
import os
import random
import signal
import threading

from jobs.common.data_access import ConnectionError, DataAccessError, DataClient, QueryTimeout
from jobs.common.data_access.incremental import (
    GapError,
    IncrementalConfig,
    IncrementalConsumer,
    StateStore,
)
from jobs.common.logging import get_logger
from jobs.common.metrics import bounded, emit

log = get_logger("jobs.feed")


def serve(consumer: IncrementalConsumer, stop: threading.Event, *, once: bool = False) -> int:
    failures = 0
    stream = bounded(
        "consumer",
        "infrastructure_fixture"
        if getattr(consumer.config, "consumer", "") == "infrastructure_fixture"
        else os.environ.get("RP_METRICS_CONSUMER", "primary"),
    )
    while not stop.is_set():
        try:
            result = consumer.poll_once()
            log.info("feed.poll_completed", extra=result)
            emit("feed_connected", 1, consumer=stream)
            emit("collector_up", 1, component="feed")
            for field, metric in {
                "checkpoint": "feed_checkpoint",
                "frontier": "feed_frontier",
                "backlog_rows": "feed_backlog_rows",
                "frontier_age_seconds": "feed_frontier_age_seconds",
                "event_lag_seconds": "feed_event_lag_seconds",
                "duration_seconds": "feed_poll_seconds",
                "publication_lag_seconds": "feed_publication_lag_seconds",
                "pending_age_seconds": "feed_pending_age_seconds",
            }.items():
                if result.get(field) is not None:
                    emit(metric, result[field], consumer=stream)
            emit(
                "feed_lag_available",
                int(result.get("publication_lag_seconds") is not None),
                consumer=stream,
            )
            failures = 0
            if once:
                return 0
            stop.wait(consumer.config.poll_seconds)
        except (ConnectionError, QueryTimeout) as error:
            emit("feed_connected", 0, consumer=stream)
            failures += 1
            delay = min(2 ** min(failures - 1, 10), consumer.config.max_backoff_seconds)
            delay *= 0.5 + 0.5 * random.random()
            log.warning(
                "feed.source_unavailable",
                extra={
                    "error_code": type(error).__name__,
                    "consecutive_failures": failures,
                    "retry_in_seconds": delay,
                },
            )
            if failures >= consumer.config.max_failures or once:
                return 1
            stop.wait(delay)
        except DataAccessError as error:
            emit("feed_connected", 0, consumer=stream)
            emit("collector_up", 0, component="feed")
            if isinstance(error, GapError):
                emit("feed_gaps", 1, consumer=stream)
            log.error(
                "feed.contract_failed",
                extra={
                    "error_code": type(error).__name__,
                    "consumer": consumer.config.consumer,
                    "gap_count": int(isinstance(error, GapError)),
                },
            )
            return 2
    log.info("feed.stopped")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Consume one bounded sealed range.")
    parser.add_argument(
        "--initialize", action="store_true", help="Explicitly bootstrap state schema."
    )
    parser.add_argument(
        "--health", action="store_true", help="Check last successful poll freshness."
    )
    args = parser.parse_args()
    store = None
    try:
        config = IncrementalConfig.from_env()
        store = StateStore(config.state)
        if args.health:
            raise SystemExit(
                0
                if store.healthy(
                    config.consumer, config.max_frontier_age_seconds + config.poll_seconds
                )
                else 1
            )
        if args.initialize:
            store.initialize()
        consumer = IncrementalConsumer(DataClient.from_env(), store, config)
        stop = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
        raise SystemExit(serve(consumer, stop, once=args.once))
    except DataAccessError as error:
        emit("collector_up", 0, component="feed")
        log.error("feed.start_failed", extra={"error_code": type(error).__name__})
        raise SystemExit(2) from None
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    main()
