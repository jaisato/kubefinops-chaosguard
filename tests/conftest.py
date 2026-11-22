import os

import pytest

from kubefinops.settings import Settings
from kubefinops.store import Store


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.getenv(
        "TEST_DATABASE_URL", "postgresql://finops:local-only-finops@localhost:45432/finops_test"
    ))
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("INFERENCE_PROVIDER", raising=False)
    return Settings.from_env()


@pytest.fixture
def store(settings):
    instance = Store(settings.dsn)
    instance.open()
    with instance.pool.connection() as conn:
        assert conn.execute("SELECT current_database() AS name").fetchone()["name"].endswith("_test")
        conn.execute("TRUNCATE inference_usage, allocations")
    try:
        yield instance
    finally:
        instance.close()
