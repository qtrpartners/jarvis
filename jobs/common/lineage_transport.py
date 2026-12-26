"""Maintained Airflow/OpenLineage provider transport with durable delivery."""

from __future__ import annotations

from openlineage.client.serde import Serde
from openlineage.client.transport.transport import Config, Transport

from jobs.common.lineage import Outbox, Policy


class DurableTransport(Transport):
    kind = "jarvis-durable"
    config_class = Config

    def __init__(self, config: Config):
        self.policy = Policy.from_env()
        self.journal = Outbox(self.policy)

    def emit(self, event):
        return self.journal.enqueue(Serde.to_dict(event))
