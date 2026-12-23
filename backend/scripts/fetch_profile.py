"""Fetch one user and print the signals found, as JSON.

Run from backend/: .venv/bin/python -m scripts.fetch_profile octocat
"""

import asyncio
import sys

from app.config import settings
from app.github_client import GitHubClient, GitHubError, RateLimited, parse_username
from app.signals import extract_signals


async def main(text: str) -> None:
    async with GitHubClient(settings) as client:
        snapshot = await client.fetch_snapshot(parse_username(text))
    print(extract_signals(snapshot).model_dump_json(indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.fetch_profile <username or URL>")
    try:
        asyncio.run(main(sys.argv[1]))
    except RateLimited as error:
        sys.exit(f"{error} Resets at: {error.resets_at or 'try again in a minute'}")
    except GitHubError as error:
        sys.exit(str(error))
