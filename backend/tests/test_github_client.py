"""Tests for the GitHub client. A fake GitHub answers, so no network is used."""

import asyncio
import base64
from datetime import UTC, datetime

import httpx2
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.github_client import (
    MAX_README_BYTES,
    GitHubClient,
    GitHubError,
    InvalidUsername,
    NotAUser,
    RateLimited,
    UserNotFound,
    parse_username,
    select_repos,
)
from app.models import GitHubSnapshot, Repo

PROFILE = {
    "login": "sam",
    "type": "User",
    "avatar_url": "https://example.com/a.png",
    "html_url": "https://github.com/sam",
    "public_repos": 1,
    "followers": 3,
    "created_at": "2020-01-01T00:00:00Z",
}


def repo_json(name: str, stars: int = 0, pushed: str = "2026-01-01", **extra) -> dict:
    return {
        "name": name,
        "html_url": f"https://github.com/sam/{name}",
        "fork": False,
        "archived": False,
        "stargazers_count": stars,
        "default_branch": "main",
        "created_at": "2024-01-01T00:00:00Z",
        "pushed_at": f"{pushed}T00:00:00Z",
    } | extra


def file(path: str, mode: str = "100644") -> dict:
    return {"path": path, "mode": mode, "type": "blob"}


class FakeGitHub:
    """Answers each path from `replies`; anything unlisted is a 404."""

    def __init__(self, repos: list[dict] | None = None):
        self.requests: list[httpx2.Request] = []
        self.replies: dict[str, httpx2.Response | Exception] = {
            "/users/sam": httpx2.Response(200, json=PROFILE),
            "/users/sam/repos": httpx2.Response(200, json=repos or []),
        }
        for repo in repos or []:
            self.set_tree(repo["name"], [file("README.md"), file("app.py")])
            base = f"/repos/sam/{repo['name']}"
            self.replies[f"{base}/languages"] = httpx2.Response(200, json={"Python": 9})
            self.replies[f"{base}/commits"] = httpx2.Response(
                200,
                json=[
                    {
                        "commit": {"author": {"date": "2025-12-01T00:00:00Z"}},
                        "author": {"login": "sam"},
                    },
                    {
                        "commit": {"author": {"date": "2025-11-01T00:00:00Z"}},
                        "author": None,
                    },
                ],
            )
            self.replies[f"/sam/{repo['name']}/main/README.md"] = httpx2.Response(
                200, text="# Hello"
            )

    def set_tree(self, repo: str, files: list[dict], truncated: bool = False) -> None:
        self.replies[f"/repos/sam/{repo}/git/trees/main"] = httpx2.Response(
            200, json={"tree": files, "truncated": truncated}
        )

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self.replies.get(request.url.path, httpx2.Response(404))
        if isinstance(reply, Exception):
            raise reply
        return reply

    def fetch(self, token: str = "") -> GitHubSnapshot:
        settings = Settings(_env_file=None, github_token=SecretStr(token))

        async def run() -> GitHubSnapshot:
            transport = httpx2.MockTransport(self)
            async with GitHubClient(settings, transport) as client:
                return await client.fetch_snapshot("sam")

        return asyncio.run(run())


# --- Reading the username ---


@pytest.mark.parametrize(
    "text",
    [
        "octocat",
        "  @octocat ",
        "https://github.com/octocat",
        "http://www.github.com/octocat/",
        "github.com/octocat/Hello-World?tab=readme",
    ],
)
def test_parse_username_accepts_names_and_urls(text):
    assert parse_username(text) == "octocat"


@pytest.mark.parametrize(
    "text",
    ["", "two words", "../../etc", "https://gitlab.com/octocat", "github.com/", "a" * 40],
)
def test_parse_username_rejects_everything_else(text):
    with pytest.raises(InvalidUsername):
        parse_username(text)


# --- Choosing repos ---


def test_select_repos_mixes_stars_and_recency_and_skips_forks():
    repos = [
        Repo.model_validate(item)
        for item in [
            repo_json("popular-fork", stars=999, fork=True),
            repo_json("Sam", stars=500),  # the profile README repo
            repo_json("old-hit", stars=50, pushed="2019-01-01"),
            repo_json("newest", pushed="2026-03-01"),
            repo_json("newer", pushed="2026-02-01"),
            repo_json("ancient", pushed="2018-01-01"),
        ]
    ]

    chosen = select_repos(repos, "sam", limit=3)

    assert [repo.name for repo in chosen] == ["old-hit", "newest", "newer"]


# --- Fetching ---


def test_fetches_repo_details():
    github = FakeGitHub([repo_json("todo")])

    item = github.fetch().analyzed[0]

    assert item.readme.text == "# Hello"
    assert item.file_paths == ["README.md", "app.py"]
    assert item.languages == {"Python": 9}
    assert item.recent_commits[0].date == datetime(2025, 12, 1, tzinfo=UTC)
    assert [commit.author_login for commit in item.recent_commits] == ["sam", None]


def test_empty_profile_is_not_an_error():
    snapshot = FakeGitHub([]).fetch()

    assert snapshot.repos == []
    assert snapshot.analyzed == []
    assert snapshot.profile_readme.status == "missing"


def test_empty_repo_has_no_files_and_no_commits():
    github = FakeGitHub([repo_json("empty")])
    github.replies["/repos/sam/empty/git/trees/main"] = httpx2.Response(409)
    github.replies["/repos/sam/empty/commits"] = httpx2.Response(409)

    item = github.fetch().analyzed[0]

    assert item.file_paths == []
    assert item.recent_commits == []
    assert item.readme.status == "missing"


def test_token_raises_the_repo_cap():
    repos = [repo_json(f"repo-{number}") for number in range(20)]

    assert len(FakeGitHub(repos).fetch().analyzed) == 5
    assert len(FakeGitHub(repos).fetch(token="secret").analyzed) == 10


def test_token_is_only_sent_to_the_api():
    github = FakeGitHub([repo_json("todo")])

    github.fetch(token="secret")

    hosts_with_token = {r.url.host for r in github.requests if "authorization" in r.headers}
    all_hosts = {r.url.host for r in github.requests}
    assert hosts_with_token == {"api.github.com"}
    assert all_hosts == {"api.github.com", "raw.githubusercontent.com"}


# --- Missing versus unknown ---


def test_profile_readme_is_found_whatever_its_spelling():
    github = FakeGitHub()
    content = base64.encodebytes("# Hi, I'm Sam 👋".encode()).decode()
    github.replies["/repos/sam/sam/readme"] = httpx2.Response(
        200, json={"path": "readme.md", "content": content}
    )

    readme = github.fetch().profile_readme

    assert readme.status == "found"
    assert readme.path == "readme.md"
    assert readme.text == "# Hi, I'm Sam 👋"


def test_profile_readme_is_unknown_when_github_fails():
    github = FakeGitHub()
    github.replies["/repos/sam/sam/readme"] = httpx2.Response(500)

    assert github.fetch().profile_readme.status == "unknown"


def test_readme_missing_only_when_the_full_file_list_lacks_it():
    github = FakeGitHub([repo_json("todo")])
    github.set_tree("todo", [file("app.py")])
    assert github.fetch().analyzed[0].readme.status == "missing"

    github.set_tree("todo", [file("app.py")], truncated=True)
    assert github.fetch().analyzed[0].readme.status == "unknown"


@pytest.mark.parametrize("failure", [httpx2.Response(500), httpx2.ConnectError("down")])
def test_failed_repo_requests_mean_unknown(failure):
    github = FakeGitHub([repo_json("todo")])
    for path in ("git/trees/main", "languages", "commits"):
        github.replies[f"/repos/sam/todo/{path}"] = failure

    item = github.fetch().analyzed[0]

    assert item.file_paths is None
    assert item.languages is None
    assert item.recent_commits is None
    assert item.readme.status == "unknown"


def test_readme_that_exists_but_fails_to_download_is_still_found():
    github = FakeGitHub([repo_json("todo")])
    github.replies["/sam/todo/main/README.md"] = httpx2.Response(500)

    readme = github.fetch().analyzed[0].readme

    assert readme.status == "found"
    assert readme.text is None


def test_symlinked_readme_text_is_unknown():
    github = FakeGitHub([repo_json("todo")])
    github.set_tree("todo", [file("README.md", mode="120000")])

    readme = github.fetch().analyzed[0].readme

    assert readme.status == "found"
    assert readme.text is None


def test_long_readme_is_cut_and_flagged():
    github = FakeGitHub([repo_json("todo")])
    github.replies["/sam/todo/main/README.md"] = httpx2.Response(
        200, text="x" * (MAX_README_BYTES + 1)
    )

    readme = github.fetch().analyzed[0].readme

    assert len(readme.text) == MAX_README_BYTES
    assert readme.text_truncated


# --- Errors ---


def test_unknown_user():
    github = FakeGitHub()
    github.replies["/users/sam"] = httpx2.Response(404)

    with pytest.raises(UserNotFound):
        github.fetch()


def test_organization_is_rejected():
    github = FakeGitHub()
    github.replies["/users/sam"] = httpx2.Response(
        200, json=PROFILE | {"type": "Organization"}
    )

    with pytest.raises(NotAUser):
        github.fetch()


def test_network_failure_becomes_our_error():
    github = FakeGitHub()
    github.replies["/users/sam"] = httpx2.ConnectError("down")

    with pytest.raises(GitHubError):
        github.fetch()


def limit_headers(remaining: int) -> dict[str, str]:
    return {"x-ratelimit-remaining": str(remaining), "x-ratelimit-reset": "1800000000"}


def test_rate_limit_reports_reset_time():
    github = FakeGitHub()
    github.replies["/users/sam"] = httpx2.Response(403, headers=limit_headers(0))

    with pytest.raises(RateLimited) as error:
        github.fetch()

    assert error.value.resets_at == datetime.fromtimestamp(1800000000, UTC)


def test_rate_limit_halfway_through_stops_the_fetch():
    github = FakeGitHub([repo_json("one"), repo_json("two")])
    github.replies["/repos/sam/one/languages"] = httpx2.Response(
        429, headers={"retry-after": "60"}
    )

    with pytest.raises(RateLimited):
        github.fetch()


def test_analyzes_fewer_repos_when_few_requests_remain():
    repos = [repo_json(f"repo-{number}") for number in range(5)]
    github = FakeGitHub(repos)
    github.replies["/users/sam/repos"] = httpx2.Response(
        200, json=repos, headers=limit_headers(7)
    )

    assert len(github.fetch().analyzed) == 2
