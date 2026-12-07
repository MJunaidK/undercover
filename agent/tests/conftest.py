from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent import api as agent_api
from agent import model
from backend.main import app


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Retry straight away, so a failing stub does not slow the tests."""
    monkeypatch.setattr(model, "RETRY_DELAY", 0)


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The backend on a temporary database, which the agent talks to."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        monkeypatch.setattr(agent_api, "backend", lambda: client)
        yield client
