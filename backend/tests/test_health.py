from fastapi.testclient import TestClient
from app import main

client = TestClient(main.app)


def test_connected_health(monkeypatch):
    monkeypatch.setattr(main, "check_database", lambda: True)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected", "simulated": True}


def test_unavailable_health(monkeypatch):
    monkeypatch.setattr(main, "check_database", lambda: False)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable", "simulated": True}


def test_no_unversioned_routes():
    assert client.get("/health").status_code == 404
