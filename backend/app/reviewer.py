"""Answers a request for a review: reuses saved work if it can, or does it anew."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.facts import build_facts
from app.gemini import GeminiClient
from app.github_client import GitHubClient
from app.models import RoastResponse, Tone
from app.roaster import create_roast
from app.scoring import score_signals
from app.signals import extract_signals
from app.storage import Storage, StorageError

logger = logging.getLogger(__name__)

FRESH_FOR = timedelta(hours=24)


async def review(
    username: str,
    tone: Tone,
    refresh: bool,
    github: GitHubClient,
    gemini: GeminiClient,
    storage: Storage,
    before_new_roast: Callable[[], None],
) -> RoastResponse:
    """Return a review of `username`.

    For 24 hours, the same user and tone give the saved review, and another tone
    reuses the saved GitHub data. `refresh` skips both.

    `before_new_roast` is called only if there is no saved review to return. It may
    raise an error to stop.
    """
    newest = None if refresh else await _newest_fresh(storage, username)
    if newest:
        saved = await _same_data_in_tone(storage, newest, tone)
        if saved:
            return saved.model_copy(update={"is_cached": True})

    before_new_roast()
    if newest:
        signals = newest.signals
    else:
        signals = extract_signals(await github.fetch_snapshot(username))
    scores = score_signals(signals)
    facts = build_facts(signals, scores)
    roast, model = await create_roast(facts, tone, gemini)
    result = RoastResponse(
        tone=tone,
        signals=signals,
        scores=scores,
        facts=facts,
        roast=roast,
        model=model,
        created_at=datetime.now(UTC),
    )
    try:
        result.share_id = await storage.save(result)
    except StorageError:
        pass  # Already logged. A roast without a link is better than no roast.
    return result


async def _newest_fresh(storage: Storage, username: str) -> RoastResponse | None:
    try:
        newest = await storage.newest(username)
    except StorageError:
        return None  # Already logged. Without a cache, we just do the work.
    # The age of the GitHub data counts, not of the roast that was written from it.
    if newest and datetime.now(UTC) - newest.signals.fetched_at < FRESH_FOR:
        return newest
    return None


async def _same_data_in_tone(
    storage: Storage, newest: RoastResponse, tone: Tone
) -> RoastResponse | None:
    """A review in this tone, unless the profile was read again since it was written."""
    if newest.tone == tone:
        return newest
    try:
        saved = await storage.newest(newest.signals.profile.login, tone)
    except StorageError:
        return None
    if saved and saved.signals.fetched_at == newest.signals.fetched_at:
        return saved
    return None
