"""Ordinary production environment variables never establish projection authority."""

import pytest

from jobs.common.data_access.adapters import _credentials
from jobs.common.data_access.models import ConfigurationError, Source


def test_plain_production_environment_stays_denied_without_native_provenance():
    source = Source(
        plugin="postgresql",
        host="db.example.test",
        database="research",
        user="reader",
        credential_env="RP_DB_READER",
    )
    with pytest.raises(ConfigurationError, match="production credentials"):
        _credentials(
            source,
            {
                "RP_ENV": "prod",
                "RP_DB_READER": '{"password":"synthetic"}',
                "RP_WORKSPACE_PROJECTED": "true",
                "RP_COST_OWNER": "alice",
            },
        )
