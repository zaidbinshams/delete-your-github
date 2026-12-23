"""Once a proxy secret is set, only our own website may use the API."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import settings
from app.main import app

client = TestClient(app)
# An invalid name, so an accepted request ends with 400 before calling GitHub.
URL = "/api/signals/not a name"


@pytest.fixture
def with_secret(monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr("right"))


def test_open_while_developing(monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr(""))

    assert client.get(URL).status_code == 400


@pytest.mark.parametrize("headers", [{}, {"X-Proxy-Secret": "wrong"}])
def test_rejects_requests_without_the_secret(with_secret, headers):
    response = client.get(URL, headers=headers)

    assert response.status_code == 403
    assert response.json()["code"] == "forbidden"


def test_roasts_are_protected_too(with_secret):
    assert client.post("/api/roasts", json={"username": "sam"}).status_code == 403


def test_accepts_the_right_secret(with_secret):
    assert client.get(URL, headers={"X-Proxy-Secret": "right"}).status_code == 400


def test_health_check_and_docs_stay_open(with_secret):
    assert client.get("/api/health").status_code == 200
    assert client.get("/docs").status_code == 200
