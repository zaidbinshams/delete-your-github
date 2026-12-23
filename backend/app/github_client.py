"""Fetches public GitHub data for one user. No LLM and no judgement here."""

import asyncio
import base64
import logging
import re
from datetime import UTC, datetime
from urllib.parse import quote, urlsplit

import httpx2

from app.config import Settings
from app.models import Commit, GitHubSnapshot, Profile, Readme, Repo, RepoDetails

logger = logging.getLogger(__name__)

API_URL = "https://api.github.com"
RAW_URL = "https://raw.githubusercontent.com"
REQUESTS_PER_REPO = 3
MAX_README_BYTES = 50_000

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,38}")
# GitHub looks for a README in these folders, in this order.
README_PATTERN = re.compile(r"(\.github/|docs/)?readme(\.[a-z]+)?", re.IGNORECASE)
README_FOLDER_ORDER = {".github": 0, "": 1, "docs": 2}
SYMLINK_MODE = "120000"


class GitHubError(Exception):
    """GitHub could not be reached or gave an unexpected answer."""


class InvalidUsername(GitHubError):
    """The input is not a GitHub username or profile URL."""


class UserNotFound(GitHubError):
    """No such public user."""


class NotAUser(GitHubError):
    """The account is an organization, not a person."""


class RateLimited(GitHubError):
    """GitHub's request limit is used up."""

    def __init__(self, resets_at: datetime | None):
        super().__init__("GitHub's request limit is used up.")
        self.resets_at = resets_at


def parse_username(text: str) -> str:
    """Accept `octocat`, `@octocat` or a github.com URL and return the username."""
    text = text.strip()
    candidate = text.removeprefix("@")
    if "/" in text:
        try:
            url = urlsplit(text if "://" in text else f"https://{text}")
            host = url.hostname
        except ValueError:
            host = None
        if host not in ("github.com", "www.github.com"):
            raise InvalidUsername("Enter a GitHub username or a github.com URL.")
        candidate = url.path.strip("/").split("/")[0]
    if not USERNAME_PATTERN.fullmatch(candidate):
        raise InvalidUsername("Enter a GitHub username or a github.com URL.")
    return candidate


def original_repos(repos: list[Repo], username: str) -> list[Repo]:
    """Drop forks and the special repo that holds the profile README."""
    return [
        repo
        for repo in repos
        if not repo.fork and repo.name.lower() != username.lower()
    ]


def select_repos(repos: list[Repo], username: str, limit: int) -> list[Repo]:
    """Choose which repos to analyze: up to half by stars, the rest by recency."""
    originals = original_repos(repos, username)
    starred = [repo for repo in originals if repo.stargazers_count > 0]
    starred.sort(key=lambda repo: repo.stargazers_count, reverse=True)
    chosen = starred[: limit // 2]

    oldest = datetime.min.replace(tzinfo=UTC)
    by_recency = sorted(
        originals, key=lambda repo: repo.pushed_at or oldest, reverse=True
    )
    chosen += [repo for repo in by_recency if repo not in chosen]
    return chosen[:limit]


def _readme_from_bytes(path: str, content: bytes) -> Readme:
    return Readme(
        status="found",
        path=path,
        text=content[:MAX_README_BYTES].decode("utf-8", errors="replace"),
        text_truncated=len(content) > MAX_README_BYTES,
    )


def _retrying_transport() -> httpx2.AsyncBaseTransport:
    """Try once more if the connection itself fails, such as on a slow DNS lookup."""
    return httpx2.AsyncHTTPTransport(retries=1)


class GitHubClient:
    """Use as `async with GitHubClient(settings) as client`."""

    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ):
        token = settings.github_token.get_secret_value()
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._max_repos = (
            settings.max_repos_with_token if token else settings.max_repos_without_token
        )
        self._remaining: int | None = None
        self._resets_at: datetime | None = None
        # Two clients, so the token is only ever sent to the API host.
        self._api = httpx2.AsyncClient(
            base_url=API_URL,
            headers=headers,
            timeout=10,
            transport=transport or _retrying_transport(),
        )
        self._raw = httpx2.AsyncClient(
            base_url=RAW_URL, timeout=10, transport=transport or _retrying_transport()
        )

    async def __aenter__(self) -> "GitHubClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._api.aclose()
        await self._raw.aclose()

    async def fetch_snapshot(self, username: str) -> GitHubSnapshot:
        """Fetch everything needed to review one user."""
        profile = await self._fetch_profile(username)
        repos = await self._fetch_repos(profile.login)
        selected = select_repos(repos, profile.login, self._max_repos)
        selected = self._fit_to_remaining_requests(selected)

        try:
            async with asyncio.TaskGroup() as group:
                readme_task = group.create_task(
                    self._fetch_profile_readme(profile.login)
                )
                detail_tasks = [
                    group.create_task(self._fetch_details(profile.login, repo))
                    for repo in selected
                ]
        except ExceptionGroup as errors:
            # TaskGroup bundles errors together; callers only need the first.
            raise errors.exceptions[0] from None

        return GitHubSnapshot(
            profile=profile,
            profile_readme=readme_task.result(),
            repos=repos,
            analyzed=[task.result() for task in detail_tasks],
            fetched_at=datetime.now(UTC),
        )

    def _fit_to_remaining_requests(self, selected: list[Repo]) -> list[Repo]:
        """Analyze fewer repos rather than hit the limit halfway through."""
        if self._remaining is None or not selected:
            return selected
        # One request is set aside for the profile README.
        affordable = (self._remaining - 1) // REQUESTS_PER_REPO
        if affordable <= 0:
            raise RateLimited(self._resets_at)
        return selected[:affordable]

    async def _get(self, path: str, params: dict | None = None) -> httpx2.Response:
        """Call the GitHub API and turn rate limits and network errors into ours."""
        try:
            response = await self._api.get(path, params=params)
        except httpx2.HTTPError as error:
            raise GitHubError("Could not reach GitHub.") from error

        headers = response.headers
        if "x-ratelimit-remaining" in headers:
            self._remaining = int(headers["x-ratelimit-remaining"])
        reset = headers.get("x-ratelimit-reset")
        self._resets_at = datetime.fromtimestamp(int(reset), UTC) if reset else None

        if response.status_code in (403, 429):
            if self._remaining == 0:
                raise RateLimited(self._resets_at)
            # Short-term limit for sending too many requests at once.
            if response.status_code == 429 or "retry-after" in headers:
                raise RateLimited(None)
        if response.status_code == 401:
            logger.error("GitHub rejected GITHUB_TOKEN. Replace it or remove it.")
        return response

    async def _get_or_none(self, path: str, params: dict | None = None):
        """Like `_get`, but a failure means "unknown" instead of stopping."""
        try:
            response = await self._get(path, params)
        except RateLimited:
            raise
        except GitHubError:
            return None
        if response.status_code == 409:  # GitHub's answer for an empty repo
            return []
        return response.json() if response.is_success else None

    async def _fetch_profile(self, username: str) -> Profile:
        response = await self._get(f"/users/{username}")
        if response.status_code == 404:
            raise UserNotFound(f"There is no GitHub user called {username}.")
        if not response.is_success:
            raise GitHubError(f"GitHub answered with status {response.status_code}.")
        profile = Profile.model_validate(response.json())
        if profile.type != "User":
            raise NotAUser(f"{profile.login} is not a personal account.")
        return profile

    async def _fetch_repos(self, username: str) -> list[Repo]:
        response = await self._get(
            f"/users/{username}/repos",
            {"type": "owner", "sort": "pushed", "per_page": 100},
        )
        if not response.is_success:
            raise GitHubError(f"GitHub answered with status {response.status_code}.")
        return [Repo.model_validate(item) for item in response.json()]

    async def _fetch_profile_readme(self, username: str) -> Readme:
        """The README shown on the profile page, from the repo named after the user.

        We have no file list for this repo, so GitHub finds the README for us,
        whatever its exact spelling (README.md, readme.md, ...).
        """
        try:
            response = await self._get(f"/repos/{username}/{username}/readme")
        except RateLimited:
            raise
        except GitHubError:
            return Readme(status="unknown")
        if response.status_code == 404:
            return Readme(status="missing")
        if not response.is_success:
            return Readme(status="unknown")
        file = response.json()
        return _readme_from_bytes(file["path"], base64.b64decode(file["content"]))

    async def _fetch_details(self, owner: str, repo: Repo) -> RepoDetails:
        base = f"/repos/{owner}/{repo.name}"
        branch = quote(repo.default_branch, safe="")
        tree = await self._get_or_none(
            f"{base}/git/trees/{branch}", {"recursive": "1"}
        )
        languages = await self._get_or_none(f"{base}/languages")
        commits = await self._get_or_none(f"{base}/commits", {"per_page": 100})

        if tree == []:
            tree = {"tree": [], "truncated": False}
        files = (
            None if tree is None else [f for f in tree["tree"] if f["type"] == "blob"]
        )
        truncated = tree is not None and tree["truncated"]
        return RepoDetails(
            repo=repo,
            readme=await self._find_readme(owner, repo, files, truncated),
            file_paths=None if files is None else [f["path"] for f in files],
            file_paths_truncated=truncated,
            languages=languages,
            recent_commits=None
            if commits is None
            else [
                Commit(
                    date=item["commit"]["author"]["date"],
                    author_login=(item["author"] or {}).get("login"),
                )
                for item in commits
                if item["commit"]["author"]
            ],
        )

    async def _find_readme(
        self, owner: str, repo: Repo, files: list[dict] | None, truncated: bool
    ) -> Readme:
        if files is None:
            return Readme(status="unknown")
        matches = [f for f in files if README_PATTERN.fullmatch(f["path"])]
        if not matches:
            return Readme(status="unknown" if truncated else "missing")

        def folder_rank(file: dict) -> int:
            folder = file["path"].rpartition("/")[0].lower()
            return README_FOLDER_ORDER[folder]

        best = min(matches, key=folder_rank)
        if best["mode"] == SYMLINK_MODE:
            # The raw file would be the link's target path, not the real text.
            return Readme(status="found", path=best["path"])
        readme = await self._fetch_readme(
            owner, repo.name, repo.default_branch, best["path"]
        )
        if readme.status != "found":
            # The file list proves it exists; only the download failed.
            return Readme(status="found", path=best["path"])
        return readme

    async def _fetch_readme(
        self, owner: str, repo: str, ref: str, path: str
    ) -> Readme:
        """Download a README from the raw host, which doesn't use up API requests."""
        url = f"/{owner}/{repo}/{quote(ref)}/{quote(path)}"
        content = b""
        try:
            async with self._raw.stream("GET", url) as response:
                if response.status_code == 404:
                    return Readme(status="missing")
                if not response.is_success:
                    return Readme(status="unknown")
                async for chunk in response.aiter_bytes():
                    content += chunk
                    if len(content) > MAX_README_BYTES:
                        break
        except httpx2.HTTPError:
            return Readme(status="unknown")
        return _readme_from_bytes(path, content)
