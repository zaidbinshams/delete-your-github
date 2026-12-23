"""Tests for POST /api/roasts, with GitHub and Gemini replaced."""

import pytest
from builders import make_details, make_snapshot
from fastapi.testclient import TestClient
from test_roaster import FACTS, GOOD

from app.config import Settings
from app.gemini import GeminiError, GeminiQuotaReached
from app.main import app, get_gemini_client, get_github_client, get_storage
from app.storage import Storage

client = TestClient(app)


class FakeGitHub:
    async def fetch_snapshot(self, username: str):
        return make_snapshot([make_details()])


class FakeGemini:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.system_prompt = ""

    async def write_roast(self, system_prompt, prompt, first_model=None, rounds=2):
        self.system_prompt = system_prompt
        if self.error:
            raise self.error
        return GOOD.model_copy(deep=True), "test-model"


def make_storage(**settings) -> Storage:
    return Storage(Settings(_env_file=None, turso_database_url="", **settings))


@pytest.fixture
def use_gemini(tmp_path):
    storage = make_storage(local_database=tmp_path / "test.db")
    app.dependency_overrides[get_storage] = lambda: storage

    def install(gemini: FakeGemini) -> FakeGemini:
        app.dependency_overrides[get_github_client] = FakeGitHub
        app.dependency_overrides[get_gemini_client] = lambda: gemini
        return gemini

    yield install
    app.dependency_overrides.clear()


def test_returns_a_roast_with_its_evidence(use_gemini):
    use_gemini(FakeGemini())

    response = client.post("/api/roasts", json={"username": "sam"})

    assert response.status_code == 200
    body = response.json()
    assert body["model"] == "test-model"
    known_ids = {fact["id"] for fact in body["facts"]}
    assert len(known_ids) == len(FACTS)
    for line in body["roast"]["roast"]:
        assert set(line["fact_ids"]) <= known_ids


def test_default_tone_is_honest(use_gemini):
    gemini = use_gemini(FakeGemini())

    response = client.post("/api/roasts", json={"username": "sam"})

    assert response.json()["tone"] == "honest"
    assert "Direct and dry" in gemini.system_prompt


def test_tone_changes_the_prompt(use_gemini):
    gemini = use_gemini(FakeGemini())

    client.post("/api/roasts", json={"username": "sam", "tone": "savage"})

    assert "A comedy roast" in gemini.system_prompt


def test_unknown_tone_is_rejected(use_gemini):
    use_gemini(FakeGemini())

    response = client.post("/api/roasts", json={"username": "sam", "tone": "cruel"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (GeminiError("Busy"), "ai_unavailable"),
        (GeminiQuotaReached("Used up"), "ai_quota_reached"),
    ],
)
def test_ai_errors_become_clear_responses(use_gemini, error, code):
    use_gemini(FakeGemini(error))

    response = client.post("/api/roasts", json={"username": "sam"})

    assert response.status_code == 503
    assert response.json()["code"] == code


# --- Saved results ---


def test_a_roast_can_be_opened_again_through_its_share_id(use_gemini):
    use_gemini(FakeGemini())
    created = client.post("/api/roasts", json={"username": "sam"}).json()

    response = client.get(f"/api/roasts/{created['share_id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_unknown_share_id(use_gemini):
    use_gemini(FakeGemini())

    response = client.get("/api/roasts/nope")

    assert response.status_code == 404
    assert response.json()["code"] == "roast_not_found"


@pytest.fixture
def broken_storage(use_gemini, tmp_path):
    use_gemini(FakeGemini())
    # A folder can't be opened as a database file.
    app.dependency_overrides[get_storage] = lambda: make_storage(local_database=tmp_path)


def test_a_roast_survives_a_broken_database(broken_storage):
    response = client.post("/api/roasts", json={"username": "sam"})

    assert response.status_code == 200
    assert response.json()["share_id"] is None
    assert response.json()["roast"]["roast"]


def test_broken_database_is_a_clear_error_when_opening_a_link(broken_storage):
    response = client.get("/api/roasts/abc")

    assert response.status_code == 503
    assert response.json()["code"] == "storage_unavailable"
