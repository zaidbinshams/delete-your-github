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


class RepoSignals(BaseModel):
    """Facts about one analyzed repo, worked out by code.

    For every `bool | None`, None means "unknown", so it must not be criticised.
    """

    name: str
    html_url: str
    description: str | None
    stars: int
    archived: bool
    topics: list[str]
    languages: list[str] | None  # Most used first
    license: str | None
    has_license: bool | None
    is_empty: bool | None

    readme_status: Literal["found", "missing", "unknown"]
    readme_words: int | None
    readme_words_is_minimum: bool  # The README was cut off, so it has more words
    readme_has_image: bool | None
    readme_has_setup: bool | None
    readme_has_template_text: bool | None

    has_tests: bool | None
    test_file: str | None  # One example, as evidence
    has_ci: bool | None
    ci_file: str | None
    has_live_link: bool | None
    live_link: str | None

    # Based on the newest 100 commits, bots excluded.
    last_commit: datetime | None
    days_since_last_commit: int | None
    commit_count: int | None
    commit_count_is_minimum: bool  # There are more than the commits we fetched
    commit_days: int | None  # Different days with at least one commit


class ProfileSignals(BaseModel):
    login: str
    name: str | None
    bio: str | None
    location: str | None
    website: str | None
    followers: int
    account_age_days: int
    profile_readme_status: Literal["found", "missing", "unknown"]
    profile_readme_words: int | None

    # Counted over the repo list, which holds at most 100 repos.
    public_repos: int
    listed_repos: int
    forks: int
    originals: int
    originals_with_description: int
    originals_with_topics: int
    originals_pushed_last_90_days: int
    originals_pushed_last_year: int
    total_stars: int
    main_languages: dict[str, int]  # Language -> number of original repos

    # Counted over the analyzed repos only.
    analyzed_repos: int
    last_commit: datetime | None
    active_months_last_year: int | None  # 0 to 12
    active_months_is_minimum: bool


class Signals(BaseModel):
    profile: ProfileSignals
    repos: list[RepoSignals]
    fetched_at: datetime


class Check(BaseModel):
    """One line of the scoring rubric."""

    id: str
    label: str
    points: float | None  # None when the data is unknown; it then doesn't count
    max_points: int
    detail: str  # The evidence, such as "2 of 5 repos have tests"


class CategoryScore(BaseModel):
    id: Literal[
        "first_impression", "readme_quality", "project_depth", "consistency", "tech_signal"
    ]
    label: str
    weight: int  # Share of the overall score, in percent
    score: int | None  # 0 to 100, None if nothing in the category is known
    checks: list[Check]


class Scores(BaseModel):
    overall: int | None
    categories: list[CategoryScore]


class SignalsResponse(BaseModel):
    signals: Signals
    scores: Scores


class ErrorResponse(BaseModel):
    code: Literal[
        "forbidden",
        "invalid_username",
        "user_not_found",
        "not_a_user",
        "github_rate_limited",
        "github_unavailable",
        "ai_quota_reached",
        "ai_unavailable",
        "too_many_requests",
        "roast_not_found",
        "storage_unavailable",
    ]
    message: str
    retry_at: datetime | None = None


class Fact(BaseModel):
    """One checkable statement about the profile. The LLM may only use these."""

    id: str  # "F1", "F2", ...
    kind: str  # What it is about: "tests", "readme", "commits", ...
    repo: str | None  # None when it is about the whole profile
    tone: Literal["good", "bad", "neutral"]
    text: str


class Claim(BaseModel):
    text: str
    fact_ids: list[str]


class Fix(BaseModel):
    title: str
    reason: str  # Why it matters here. Must be backed by the cited facts.
    steps: str  # Advice on how to do it
    effort: Literal["quick", "medium", "large"]
    repo: str | None  # None when it is about the whole profile
    fact_ids: list[str]


class RepoFeedback(BaseModel):
    repo: str
    text: str
    fact_ids: list[str]


class Roast(BaseModel):
    """What the LLM writes. Also the format it is asked to answer in."""

    recruiter_view: list[Claim]  # What a recruiter notices in 30 seconds
    roast: list[Claim]
    fixes: list[Fix]  # Most important first
    repo_feedback: list[RepoFeedback]


class Rejection(BaseModel):
    """A part of the roast that was removed, and why."""

    section: Literal["recruiter_view", "roast", "fixes", "repo_feedback"]
    text: str
    reason: str


Tone = Literal["gentle", "honest", "savage", "recruiter"]


class RoastRequest(BaseModel):
    username: str  # A username or a profile URL
    tone: Tone = "honest"
    refresh: bool = False  # True to skip saved results and read the profile again


class RoastResponse(BaseModel):
    tone: Tone
    signals: Signals
    scores: Scores
    facts: list[Fact]  # So the page can show the evidence behind each claim
    roast: Roast
    model: str  # The Gemini model that wrote the roast
    created_at: datetime
    share_id: str | None = None  # None if the result could not be saved
    is_cached: bool = False  # True if this is a saved result, not a new one
