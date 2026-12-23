"""Tests for saving results, using a temporary SQLite file."""

import asyncio
import time
from datetime import UTC, datetime

import pytest
from test_roaster import FACTS, GOOD, SIGNALS

from app import storage as storage_module
from app.config import Settings
from app.models import RoastResponse
from app.scoring import score_signals
from app.storage import Storage, StorageError

RESULT = RoastResponse(
    tone="honest",
    signals=SIGNALS,
    scores=score_signals(SIGNALS),
    facts=FACTS,
    roast=GOOD,
    model="test-model",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)


@pytest.fixture
def make_storage(tmp_path):
    settings = Settings(
        _env_file=None, turso_database_url="", local_database=tmp_path / "test.db"
    )
    return lambda: Storage(settings)


def test_saved_result_comes_back_unchanged(make_storage):
    storage = make_storage()
    share_id = asyncio.run(storage.save(RESULT))

    loaded = asyncio.run(storage.load(share_id))

    assert loaded == RESULT.model_copy(update={"share_id": share_id})


def test_results_survive_a_restart(make_storage):
    share_id = asyncio.run(make_storage().save(RESULT))

    assert asyncio.run(make_storage().load(share_id)) is not None


def test_every_result_gets_its_own_unguessable_id(make_storage):
    storage = make_storage()

    ids = {asyncio.run(storage.save(RESULT)) for _ in range(5)}

    assert len(ids) == 5
    assert all(len(share_id) == 11 for share_id in ids)


@pytest.mark.parametrize("share_id", ["missing", "' OR 1=1 --", ""])
def test_unknown_ids_find_nothing(make_storage, share_id):
    storage = make_storage()
    asyncio.run(storage.save(RESULT))

    assert asyncio.run(storage.load(share_id)) is None


def test_delete_user_ignores_case_and_leaves_others(make_storage):
    storage = make_storage()
    share_id = asyncio.run(storage.save(RESULT))

    assert asyncio.run(storage.delete_user("someone-else")) == 0
    assert asyncio.run(storage.load(share_id)) is not None
    assert asyncio.run(storage.delete_user("SAM")) == 1
    assert asyncio.run(storage.load(share_id)) is None


def test_slow_database_gives_up(make_storage, monkeypatch):
    storage = make_storage()
    monkeypatch.setattr(storage_module, "TIMEOUT_SECONDS", 0.05)
    monkeypatch.setattr(storage, "_connect", lambda: time.sleep(0.2))

    with pytest.raises(StorageError):
        asyncio.run(storage.load("abc"))
