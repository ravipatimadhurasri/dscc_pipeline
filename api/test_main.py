import pytest
from fastapi.testclient import TestClient

from api.main import app

VALID = {"sepal_length": 5.1, "sepal_width": 3.5, "petal_length": 1.4, "petal_width": 0.2}


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_predict(client):
    response = client.post("/predict", json=VALID)
    assert response.status_code == 200
    assert response.json()["prediction"] == "setosa"
    assert 0 < response.json()["confidence"] <= 1
    assert client.get("/metrics").json()["calls"] == 1


def test_invalid_input(client):
    assert client.post("/predict", json={**VALID, "petal_width": -1}).status_code == 422


def test_missing_body(client):
    assert client.post("/predict").status_code == 422


def test_health_and_version(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/version").json()["model_version"] == "1.0.0"
