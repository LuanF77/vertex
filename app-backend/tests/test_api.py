from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "app-backend"}


def test_documentation_exposes_health():
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    assert "/health" in schema.json()["paths"]
    assert client.get("/docs").status_code == 200


def test_unknown_route_and_unsupported_method():
    assert client.get("/missing").status_code == 404
    assert client.post("/health").status_code == 405
