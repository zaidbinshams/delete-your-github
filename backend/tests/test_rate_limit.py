"""Tests for the limit per visitor. A fake clock replaces waiting."""

from datetime import UTC, datetime, timedelta

import pytest

from app.rate_limit import RateLimiter, TooManyRequests


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def limiter(clock):
    return RateLimiter(limit=2, clock=clock)


def is_allowed(limiter: RateLimiter, address: str) -> bool:
    try:
        limiter.add(address)
    except TooManyRequests:
        return False
    return True


def test_stops_at_the_limit_for_each_visitor(limiter):
    assert [is_allowed(limiter, "1.1.1.1") for _ in range(3)] == [True, True, False]
    assert is_allowed(limiter, "2.2.2.2")


def test_each_request_is_forgotten_after_an_hour(limiter, clock):
    limiter.add("1.1.1.1")
    clock.now += 1800
    limiter.add("1.1.1.1")
    assert not is_allowed(limiter, "1.1.1.1")

    clock.now += 1801  # Only the first request is now more than an hour old
    assert is_allowed(limiter, "1.1.1.1")
    assert not is_allowed(limiter, "1.1.1.1")


def test_says_when_to_come_back(limiter, clock):
    limiter.add("1.1.1.1")
    clock.now += 600
    limiter.add("1.1.1.1")

    with pytest.raises(TooManyRequests) as error:
        limiter.add("1.1.1.1")

    expected = datetime.now(UTC) + timedelta(seconds=3000)
    assert abs(error.value.retry_at - expected) < timedelta(seconds=5)


def test_undo_gives_a_request_back(limiter):
    limiter.add("1.1.1.1")
    limiter.add("1.1.1.1")
    limiter.undo("1.1.1.1")

    assert is_allowed(limiter, "1.1.1.1")
    limiter.undo("never-seen")  # Must not fail


def test_ipv6_addresses_of_one_home_count_together(limiter):
    assert is_allowed(limiter, "2001:db8:1:1::1")
    assert is_allowed(limiter, "2001:db8:1:1::2")
    assert not is_allowed(limiter, "2001:db8:1:1:ffff::3")
    assert is_allowed(limiter, "2001:db8:1:2::1")


def test_old_visitors_do_not_pile_up_in_memory(limiter, clock):
    for number in range(50):
        limiter.add(f"10.0.0.{number}")
    clock.now += 3601
    limiter.add("1.1.1.1")

    assert len(limiter._requests) == 1
