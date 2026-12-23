"""Typed versions of the public GitHub data the app uses.

In these models `None` on fetched data means "we could not find out". It never
means "the repo does not have it", so nothing gets criticised on missing data.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Profile(BaseModel):
    login: str
    type: str
    name: str | None = None
    bio: str | None = None
    company: str | None = None
    location: str | None = None
    blog: str | None = None
    avatar_url: str
    html_url: str
    public_repos: int
    followers: int
    created_at: datetime


class License(BaseModel):
    name: str
    spdx_id: str | None = None


class Repo(BaseModel):
    """One entry from the repo list."""

    name: str
    html_url: str
    description: str | None = None
    homepage: str | None = None
    language: str | None = None
    topics: list[str] = []
    license: License | None = None
    fork: bool
    archived: bool
    stargazers_count: int
    default_branch: str
    created_at: datetime
    # Changes on any push, even to a side branch. Not the last commit date.
    pushed_at: datetime | None = None


class Readme(BaseModel):
    status: Literal["found", "missing", "unknown"]
    path: str | None = None
    text: str | None = None
    # True when the README was longer than the download cap.
    text_truncated: bool = False


class Commit(BaseModel):
    date: datetime
    # None when the commit's email is not linked to a GitHub account.
    author_login: str | None = None


class RepoDetails(BaseModel):
    """A repo plus the extra data fetched for analysis."""

    repo: Repo
    readme: Readme
    file_paths: list[str] | None
    # True when GitHub returned only part of a very large file list.
    file_paths_truncated: bool = False
    languages: dict[str, int] | None
    # Newest first, at most 100.
    recent_commits: list[Commit] | None


class GitHubSnapshot(BaseModel):
    """Everything fetched for one user."""

    profile: Profile
    profile_readme: Readme
    # Up to 100 most recently pushed repos, forks included.
    repos: list[Repo]
    # The few original repos chosen for a closer look.
    analyzed: list[RepoDetails]
    fetched_at: datetime
