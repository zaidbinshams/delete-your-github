"""Saves finished roasts, so that each one has a permanent link.

Uses a plain SQLite file while developing, and Turso (SQLite in the cloud) once
deployed. Both are used through the same commands.
"""

import asyncio
import logging
import secrets
import sqlite3
from collections.abc import Callable
from contextlib import closing

import turso_serverless

from app.config import Settings
from app.models import RoastResponse, Tone

logger = logging.getLogger(__name__)

# The Turso driver has no time limit of its own.
TIMEOUT_SECONDS = 10

SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS roasts (
    share_id   TEXT PRIMARY KEY,
    username   TEXT NOT NULL,  -- lower case
    tone       TEXT NOT NULL,
    created_at TEXT NOT NULL,  -- UTC, ISO 8601
    result     TEXT NOT NULL   -- the complete API answer as JSON
)
""",
    "CREATE INDEX IF NOT EXISTS roasts_by_user ON roasts (username, created_at)",
)


class StorageError(Exception):
    """The database could not be reached or gave an error."""


class Storage:
    def __init__(self, settings: Settings):
        self._url = settings.turso_database_url
        self._token = settings.turso_auth_token.get_secret_value()
        self._file = settings.local_database
        self._has_table = False

    async def save(self, result: RoastResponse) -> str:
        """Store a result and return its new share id."""
        share_id = secrets.token_urlsafe(8)
        row = (
            share_id,
            result.signals.profile.login.lower(),
            result.tone,
            result.created_at.isoformat(),
            result.model_copy(update={"share_id": share_id}).model_dump_json(),
        )
        await self._run(
            lambda db: db.execute("INSERT INTO roasts VALUES (?, ?, ?, ?, ?)", row)
        )
        return share_id

    async def load(self, share_id: str) -> RoastResponse | None:
        row = await self._run(
            lambda db: db.execute(
                "SELECT result FROM roasts WHERE share_id = ?", (share_id,)
            ).fetchone()
        )
        return RoastResponse.model_validate_json(row[0]) if row else None

    async def newest(
        self, username: str, tone: Tone | None = None
    ) -> RoastResponse | None:
        """The latest result about one user, in any tone or in the given one."""
        row = await self._run(
            lambda db: db.execute(
                "SELECT result FROM roasts WHERE username = ? AND (? IS NULL OR tone = ?)"
                " ORDER BY created_at DESC LIMIT 1",
                (username.lower(), tone, tone),
            ).fetchone()
        )
        return RoastResponse.model_validate_json(row[0]) if row else None

    async def delete_user(self, username: str) -> int:
        """Remove every result about one user and return how many there were."""
        cursor = await self._run(
            lambda db: db.execute(
                "DELETE FROM roasts WHERE username = ?", (username.lower(),)
            )
        )
        return cursor.rowcount

    async def _run(self, command: Callable):
        """Run a command in a thread, because both drivers block while waiting."""
        try:
            async with asyncio.timeout(TIMEOUT_SECONDS):
                return await asyncio.to_thread(self._execute, command)
        except (sqlite3.Error, turso_serverless.Error, TimeoutError) as error:
            logger.error("Database error: %r", error)
            raise StorageError("Saved results are not available right now.") from error

    def _execute(self, command: Callable):
        with closing(self._connect()) as db:
            if not self._has_table:
                for statement in SCHEMA:
                    db.execute(statement)
                self._has_table = True
            result = command(db)
            db.commit()
            return result

    def _connect(self):
        if self._url:
            return turso_serverless.connect(self._url, auth_token=self._token)
        return sqlite3.connect(self._file)
