"""Print a summary of what the GitHub client fetches for one user.

Run from backend/: .venv/bin/python -m scripts.fetch_profile octocat
"""

import asyncio
import sys

from app.config import settings
from app.github_client import GitHubClient, GitHubError, RateLimited, parse_username


def count(items: list | dict | None) -> str:
    return "unknown" if items is None else str(len(items))


async def main(text: str) -> None:
    async with GitHubClient(settings) as client:
        snapshot = await client.fetch_snapshot(parse_username(text))

    profile = snapshot.profile
    forks = sum(repo.fork for repo in snapshot.repos)
    print(f"{profile.login}: {profile.public_repos} public repos, bio: {profile.bio!r}")
    print(f"Profile README: {snapshot.profile_readme.status}")
    print(f"Listed {len(snapshot.repos)} repos ({forks} forks)")
    print(f"Analyzed {len(snapshot.analyzed)}:")
    for item in snapshot.analyzed:
        commits = item.recent_commits
        last = commits[0].date.date() if commits else "none or unknown"
        print(
            f"  {item.repo.name}: {item.repo.stargazers_count} stars, "
            f"README {item.readme.status}, {count(item.file_paths)} files, "
            f"{count(item.languages)} languages, {count(commits)} recent commits, "
            f"last commit {last}"
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.fetch_profile <username or URL>")
    try:
        asyncio.run(main(sys.argv[1]))
    except RateLimited as error:
        sys.exit(f"{error} Resets at: {error.resets_at or 'try again in a minute'}")
    except GitHubError as error:
        sys.exit(str(error))
