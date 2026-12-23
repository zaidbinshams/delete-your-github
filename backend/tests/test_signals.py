"""Tests for the signals. Each one builds a small snapshot by hand."""

from datetime import UTC, datetime, timedelta

import pytest

from app.models import (
    Commit,
    GitHubSnapshot,
    License,
    Profile,
    ProfileSignals,
    Readme,
    Repo,
    RepoDetails,
    RepoSignals,
)
from app.signals import extract_signals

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


def repo_signals(repo: Repo | None = None, **changes) -> RepoSignals:
    return extract_signals(make_snapshot([make_details(repo, **changes)])).repos[0]


def profile_signals(*args, **kwargs) -> ProfileSignals:
    return extract_signals(make_snapshot(*args, **kwargs)).profile


def with_readme(text: str, truncated: bool = False) -> RepoSignals:
    readme = Readme(
        status="found", path="README.md", text=text, text_truncated=truncated
    )
    return repo_signals(readme=readme)


def commits_ago(*days: int, login: str | None = "sam") -> list[Commit]:
    return [Commit(date=NOW - timedelta(days=d), author_login=login) for d in days]


# --- Files: tests, CI, license ---


@pytest.mark.parametrize(
    "path",
    [
        "tests/helpers.py",
        "src/__tests__/App.tsx",
        "test_api.py",
        "pkg/server_test.go",
        "src/App.test.tsx",
        "test.js",
        "index.test-d.ts",
        "src/test/java/AppTest.java",
    ],
)
def test_finds_tests(path):
    signals = repo_signals(file_paths=["app.py", path])

    assert signals.has_tests is True
    assert signals.test_file == path


@pytest.mark.parametrize(
    "path", ["data/test/cat.png", "node_modules/lib/test/index.js", "src/latest.py"]
)
def test_does_not_mistake_other_files_for_tests(path):
    assert repo_signals(file_paths=[path]).has_tests is False


def test_rust_tests_are_unknown_because_they_live_in_source_files():
    signals = repo_signals(file_paths=["src/main.rs"], languages={"Rust": 5})

    assert signals.has_tests is None


def test_finds_ci():
    signals = repo_signals(file_paths=[".github/workflows/ci.yml"])

    assert signals.has_ci is True
    assert signals.ci_file == ".github/workflows/ci.yml"


def test_license_from_github_or_from_a_file():
    mit = make_repo(license=License(name="MIT License"))

    assert repo_signals(mit).license == "MIT License"
    assert repo_signals(mit).has_license is True
    assert repo_signals(file_paths=["LICENSE.txt"]).has_license is True
    assert repo_signals(file_paths=["app.py"]).has_license is False


@pytest.mark.parametrize(
    "changes", [{"file_paths": None}, {"file_paths_truncated": True}]
)
def test_incomplete_file_list_means_unknown(changes):
    signals = repo_signals(**changes)

    assert signals.has_tests is None
    assert signals.has_ci is None
    assert signals.has_license is None


# --- README ---


def test_missing_readme():
    signals = repo_signals()

    assert signals.readme_status == "missing"
    assert signals.readme_words == 0
    assert signals.readme_has_setup is False


def test_unread_readme_is_unknown():
    signals = repo_signals(readme=Readme(status="found", path="README.md"))

    assert signals.readme_words is None
    assert signals.readme_has_image is None
    assert signals.readme_has_setup is None
    assert signals.readme_has_template_text is None
    assert signals.has_live_link is None


def test_word_count_ignores_badges_html_and_urls():
    text = "![build](https://x.io/b.svg) <p align='center'>Hello world</p> https://x.io"

    assert with_readme(text).readme_words == 2


def test_word_count_handles_text_without_spaces():
    assert with_readme("你好世界").readme_words == 4


def test_readme_contents():
    signals = with_readme("# App\n![shot](a.png)\n## Getting started\nRun it.")

    assert signals.readme_has_image is True
    assert signals.readme_has_setup is True
    assert signals.readme_has_template_text is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("![shot](docs/shot.png)", True),
        ('<img width="400" src="docs/shot.png">', True),
        ("[![CI](https://img.shields.io/x.svg)](https://ci.io)", False),
        ("![CI](https://github.com/a/b/actions/workflows/ci.yml/badge.svg)", False),
        ("![shot][1]", None),
    ],
)
def test_badges_are_not_images(text, expected):
    assert with_readme(text).readme_has_image is expected


def test_detects_untouched_template():
    text = "This project was bootstrapped with [Create React App](https://x.io)."

    assert with_readme(text).readme_has_template_text is True


def test_cut_readme_never_counts_as_lacking_something():
    signals = with_readme("Just text", truncated=True)

    assert signals.readme_words_is_minimum
    assert signals.readme_has_image is None
    assert signals.readme_has_setup is None
    assert signals.has_live_link is None


# --- Live link ---


@pytest.mark.parametrize(
    ("homepage", "expected"),
    [
        ("https://todo.dev", "https://todo.dev"),
        ("todo.dev", "https://todo.dev"),
        ("https://github.com/sam/todo", None),
        ("javascript://alert(1)", None),
        ("  ", None),
    ],
)
def test_live_link_from_homepage(homepage, expected):
    assert repo_signals(make_repo(homepage=homepage)).live_link == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Try the [live demo](https://todo.dev/app).", "https://todo.dev/app"),
        ("Hosted at https://todo.vercel.app.", "https://todo.vercel.app"),
        ("See https://sam.github.io/todo", "https://sam.github.io/todo"),
        ("Docs: https://someone.github.io/lib", None),
        ("[![](https://meritbadge.herokuapp.com/x)](https://crates.io/x)", None),
        ("[badge]: https://meritbadge.herokuapp.com/x", None),
    ],
)
def test_live_link_from_readme(text, expected):
    signals = with_readme(text)

    assert signals.live_link == expected
    assert signals.has_live_link is (expected is not None)


# --- Commits ---


def test_commit_signals():
    signals = repo_signals(recent_commits=commits_ago(10, 10, 40))

    assert signals.days_since_last_commit == 10
    assert signals.commit_count == 3
    assert signals.commit_days == 2
    assert not signals.commit_count_is_minimum


def test_full_page_of_commits_is_a_minimum():
    assert repo_signals(recent_commits=commits_ago(*range(100))).commit_count_is_minimum


def test_bot_commits_do_not_count_as_activity():
    bot = commits_ago(1, login="dependabot[bot]")

    assert repo_signals(recent_commits=bot + commits_ago(300)).days_since_last_commit == 300
    assert repo_signals(recent_commits=bot).commit_count is None


def test_unknown_commits():
    signals = repo_signals(recent_commits=None)

    assert signals.commit_count is None
    assert signals.last_commit is None
    assert signals.days_since_last_commit is None


def test_empty_repo():
    assert repo_signals(file_paths=[]).is_empty is True
    assert repo_signals(file_paths=None).is_empty is None


# --- Profile ---


def test_profile_counts_originals_only():
    repos = [
        make_repo("a", description="Good", topics=["api"], stargazers_count=2, language="Go"),
        make_repo("b", description=" ", language="Go", pushed_at=NOW - timedelta(days=200)),
        make_repo("c", stargazers_count=99, fork=True, language="C"),
        make_repo("sam", stargazers_count=50),  # the profile README repo
    ]

    profile = profile_signals([], repos=repos, bio="  ")

    assert profile.bio is None
    assert (profile.listed_repos, profile.forks, profile.originals) == (4, 1, 2)
    assert profile.originals_with_description == 1
    assert profile.originals_with_topics == 1
    assert profile.originals_pushed_last_90_days == 1
    assert profile.originals_pushed_last_year == 2
    assert profile.total_stars == 2
    assert profile.main_languages == {"Go": 2}


def test_active_months_across_repos():
    first = make_details(make_repo("a"), recent_commits=commits_ago(1, 2, 45))
    second = make_details(make_repo("b"), recent_commits=commits_ago(3, 100, 900))

    profile = profile_signals([first, second])

    assert profile.active_months_last_year == 3
    assert not profile.active_months_is_minimum


@pytest.mark.parametrize("commits", [None, commits_ago(*range(100))])
def test_active_months_is_a_minimum_when_commits_may_be_missing(commits):
    known = make_details(make_repo("a"), recent_commits=commits_ago(5))
    partial = make_details(make_repo("b"), recent_commits=commits)

    assert profile_signals([known, partial]).active_months_is_minimum


def test_active_months_is_unknown_when_no_commits_could_be_read():
    assert profile_signals([make_details(recent_commits=None)]).active_months_last_year is None


def test_empty_profile():
    profile = profile_signals([], public_repos=0)

    assert profile.originals == 0
    assert profile.active_months_last_year == 0
    assert profile.last_commit is None
