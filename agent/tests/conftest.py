import pytest
from fastapi.testclient import TestClient

from agent import api
from backend.main import app


@pytest.fixture(autouse=True)
def backend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point the agent at the test database's API in place of a running backend."""
    monkeypatch.setattr(
        api, "backend", lambda: TestClient(app, base_url="http://testserver/api/v1")
    )
