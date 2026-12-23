"""Tests for reusing saved results, and for the limits around new ones."""

from datetime import UTC, datetime, timedelta

import pytest
from builders import make_details, make_snapshot
from fastapi.testclient import TestClient
from pydantic import SecretStr
from test_roaster import GOOD

from app.config import Settings, settings
from app.gemini import GeminiError
from app.main import (
    app,
    get_gemini_client,
    get_github_client,
    get_limiter,
    get_storage,
)
from app.rate_limit import RateLimiter
from app.storage import Storage

client = TestClient(app)


class World:
    """Fake GitHub and Gemini that count how often they are used."""

    def __init__(self):
        self.github_calls = 0
        self.gemini_calls = 0
        self.gemini_error: Exception | None = None
        self.data_age = timedelta()

    async def fetch_snapshot(self, username: str):
        self.github_calls += 1
        snapshot = make_snapshot([make_details()])
        # A slightly different time each call, as in reality.
        age = self.data_age - timedelta(milliseconds=self.github_calls)
        snapshot.fetched_at = datetime.now(UTC) - age
        return snapshot

    async def write_roast(self, *args, **kwargs):
        self.gemini_calls += 1
        if self.gemini_error:
            raise self.gemini_error
        return GOOD.model_copy(deep=True), "test-model"

    @property
    def calls(self) -> tuple[int, int]:
        return self.github_calls, self.gemini_calls


@pytest.fixture
def world(tmp_path):
    world = World()
    storage = Storage(
        Settings(_env_file=None, turso_database_url="", local_database=tmp_path / "t.db")
    )
    app.dependency_overrides[get_github_client] = lambda: world
    app.dependency_overrides[get_gemini_client] = lambda: world
    app.dependency_overrides[get_storage] = lambda: storage
    return world


def roast(tone: str = "honest", username: str = "sam", refresh=False, headers=None):
    body = {"username": username, "tone": tone, "refresh": refresh}
    return client.post("/api/roasts", json=body, headers=headers)


# --- Reusing results ---


def test_same_request_returns_the_saved_result(world):
    first = roast().json()
    second = roast(username="https://github.com/SAM").json()

    assert world.calls == (1, 1)
    assert second["share_id"] == first["share_id"]
    assert (first["is_cached"], second["is_cached"]) == (False, True)


def test_another_tone_reuses_the_github_data_only(world):
    first = roast("honest").json()
    second = roast("savage").json()

    assert world.calls == (1, 2)
    assert second["tone"] == "savage"
    assert second["is_cached"] is False
    assert second["share_id"] != first["share_id"]
    assert second["scores"] == first["scores"]


def test_going_back_to_an_earlier_tone_uses_the_saved_one(world):
    first = roast("honest").json()
    roast("savage")

    assert roast("honest").json()["share_id"] == first["share_id"]
    assert world.calls == (1, 2)


def test_refresh_does_everything_again(world):
    first = roast().json()
    second = roast(refresh=True).json()

    assert world.calls == (2, 2)
    assert second["share_id"] != first["share_id"]
    assert client.get(f"/api/roasts/{first['share_id']}").status_code == 200


def test_after_a_refresh_older_tones_are_not_reused(world):
    # Someone fixes their profile and re-roasts. The savage review from before the
    # fix would now be wrong.
    roast("savage")
    roast("honest", refresh=True)

    assert roast("savage").json()["is_cached"] is False
    assert world.calls == (2, 3)


def test_results_from_old_data_are_not_reused(world):
    world.data_age = timedelta(hours=25)
    roast()

    assert roast().json()["is_cached"] is False
    assert world.calls == (2, 2)


def test_works_without_a_database(world, tmp_path):
    broken = Settings(_env_file=None, turso_database_url="", local_database=tmp_path)
    app.dependency_overrides[get_storage] = lambda: Storage(broken)

    assert roast().status_code == 200
    assert roast().json()["share_id"] is None
    assert world.calls == (2, 2)


# --- Limits ---


@pytest.fixture
def limit_of_two(world):
    limiter = RateLimiter(limit=2)
    app.dependency_overrides[get_limiter] = lambda: limiter


def test_too_many_new_roasts(limit_of_two, world):
    roast(refresh=True)
    roast(refresh=True)

    response = roast(refresh=True)

    assert response.status_code == 429
    assert response.json()["code"] == "too_many_requests"
    assert 3590 <= int(response.headers["retry-after"]) <= 3600
    assert world.calls == (2, 2)


def test_saved_results_stay_available_at_the_limit(limit_of_two, world):
    first = roast().json()
    roast(refresh=True)

    assert roast().status_code == 200
    assert client.get(f"/api/roasts/{first['share_id']}").status_code == 200


def test_a_busy_ai_does_not_use_up_the_limit(limit_of_two, world):
    world.gemini_error = GeminiError("Busy")
    assert [roast().status_code for _ in range(4)] == [503] * 4

    world.gemini_error = None
    assert roast().status_code == 200


def test_signals_endpoint_is_limited_too(limit_of_two, world):
    codes = [client.get("/api/signals/sam").status_code for _ in range(3)]

    assert codes == [200, 200, 429]


def test_visitors_behind_the_proxy_are_told_apart(limit_of_two, world, monkeypatch):
    monkeypatch.setattr(settings, "proxy_secret", SecretStr("right"))

    def visit(address: str) -> int:
        headers = {"X-Proxy-Secret": "right", "X-Visitor-IP": address}
        return roast(refresh=True, headers=headers).status_code

    assert [visit("1.1.1.1") for _ in range(3)] == [200, 200, 429]
    assert visit("2.2.2.2") == 200


def test_visitor_header_is_ignored_without_the_proxy(limit_of_two, world):
    codes = [
        roast(refresh=True, headers={"X-Visitor-IP": f"1.1.1.{n}"}).status_code
        for n in range(3)
    ]

    assert codes == [200, 200, 429]
