"""Tests for GET /api/signals/{username}, with the GitHub client replaced."""

from datetime import UTC, datetime, timedelta

import pytest
from builders import make_details, make_snapshot
from fastapi.testclient import TestClient

from app.github_client import (
    GitHubError,
    InvalidUsername,
    NotAUser,
    RateLimited,
    UserNotFound,
)
from app.main import GITHUB_ERRORS, app, get_github_client

client = TestClient(app)


class FakeClient:
    def __init__(self, result):
        self.result = result

    async def fetch_snapshot(self, username: str):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def github_returns():
    def set_result(result) -> None:
        app.dependency_overrides[get_github_client] = lambda: FakeClient(result)

    yield set_result
    app.dependency_overrides.clear()


def test_returns_signals_and_scores(github_returns):
    github_returns(make_snapshot([make_details()]))

    response = client.get("/api/signals/sam")

    assert response.status_code == 200
    body = response.json()
    assert body["signals"]["profile"]["login"] == "sam"
    assert body["signals"]["repos"][0]["name"] == "todo"
    assert len(body["scores"]["categories"]) == 5


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (UserNotFound("No user"), 404, "user_not_found"),
        (NotAUser("An organization"), 422, "not_a_user"),
        (RateLimited(None), 503, "github_rate_limited"),
        (GitHubError("Down"), 502, "github_unavailable"),
    ],
)
def test_github_errors_become_clear_responses(github_returns, error, status, code):
    github_returns(error)

    response = client.get("/api/signals/sam")

    assert response.status_code == status
    assert response.json() == {"code": code, "message": str(error), "retry_at": None}


def test_invalid_username(github_returns):
    github_returns(AssertionError("GitHub must not be called"))

    response = client.get("/api/signals/not a name")

    assert response.status_code == 400
    assert response.json()["code"] == "invalid_username"


def test_rate_limit_says_when_to_retry(github_returns):
    resets_at = datetime.now(UTC) + timedelta(minutes=10)
    github_returns(RateLimited(resets_at))

    response = client.get("/api/signals/sam")

    assert 590 <= int(response.headers["retry-after"]) <= 600
    assert datetime.fromisoformat(response.json()["retry_at"]) == resets_at


def test_every_github_error_has_a_response():
    errors = {GitHubError, InvalidUsername, *GitHubError.__subclasses__()}

    assert errors == set(GITHUB_ERRORS)
