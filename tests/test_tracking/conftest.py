"""The independent tracking service does not initialize the job runtime."""
import pytest


@pytest.fixture(autouse=True)
def local_storage():
    yield
