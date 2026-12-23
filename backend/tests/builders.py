"""Helpers that build sample data. Tests only spell out the values they care about."""

from datetime import UTC, datetime, timedelta

from app.models import Commit, GitHubSnapshot, Profile, Readme, Repo, RepoDetails

NOW = datetime(2026, 6, 1, tzinfo=UTC)
NO_README = Readme(status="missing")


def make_repo(name: str = "todo", **changes) -> Repo:
    values = {
        "name": name,
        "html_url": f"https://github.com/sam/{name}",
        "fork": False,
        "archived": False,
        "stargazers_count": 0,
        "default_branch": "main",
        "created_at": NOW - timedelta(days=400),
        "pushed_at": NOW,
    }
    return Repo(**values | changes)


def make_details(repo: Repo | None = None, **changes) -> RepoDetails:
    values = {
        "repo": repo or make_repo(),
        "readme": NO_README,
        "file_paths": ["app.py"],
        "languages": {"Python": 100},
        "recent_commits": [],
    }
    return RepoDetails(**values | changes)


def make_snapshot(
    analyzed: list[RepoDetails], repos: list[Repo] | None = None, **profile
) -> GitHubSnapshot:
    values = {
        "login": "sam",
        "type": "User",
        "avatar_url": "https://example.com/a.png",
        "html_url": "https://github.com/sam",
        "public_repos": 1,
        "followers": 0,
        "created_at": NOW - timedelta(days=1000),
    }
    return GitHubSnapshot(
        profile=Profile(**values | profile),
        profile_readme=NO_README,
        repos=[item.repo for item in analyzed] if repos is None else repos,
        analyzed=analyzed,
        fetched_at=NOW,
    )


def commits_ago(*days: int, login: str | None = "sam") -> list[Commit]:
    return [Commit(date=NOW - timedelta(days=d), author_login=login) for d in days]
