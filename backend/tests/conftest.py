"""Setup that every test gets automatically."""

import pytest

from app import gemini
from app.main import app, get_limiter
from app.rate_limit import RateLimiter


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(gemini, "PAUSE_SECONDS", 0)


@pytest.fixture(autouse=True)
def generous_limiter():
    """A new limiter for each test, because all tests look like one visitor."""
    limiter = RateLimiter(limit=1000)
    app.dependency_overrides[get_limiter] = lambda: limiter
    yield
    app.dependency_overrides.clear()
