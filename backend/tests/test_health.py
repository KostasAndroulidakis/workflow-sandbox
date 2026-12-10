from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from reading_list.health import probe_database
from reading_list.main import app


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_reports_database_reachable(client: TestClient) -> None:
    app.dependency_overrides[probe_database] = lambda: True

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"database": "reachable"}


def test_health_reports_database_unreachable(client: TestClient) -> None:
    app.dependency_overrides[probe_database] = lambda: False

    response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json() == {"database": "unreachable"}
