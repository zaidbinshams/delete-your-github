"""Turns fetched GitHub data into signals. Plain code: no network and no LLM.

"Now" is always the moment the data was fetched, so the same snapshot always
gives the same signals.
"""

import re
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from app.github_client import original_repos
from app.models import (
    Commit,
    GitHubSnapshot,
    ProfileSignals,
    Readme,
    RepoDetails,
    RepoSignals,
    Signals,
)

COMMITS_PER_PAGE = 100

# Copied-in code: its tests and licenses are not the author's work.
VENDORED_FOLDERS = {
    "node_modules", "vendor", "venv", ".venv", "env", "site-packages", "dist", "build",
}

CODE_FILE = re.compile(
    r"\.(py|js|jsx|ts|tsx|mjs|cjs|go|rb|java|kt|cs|c|cc|cpp|rs|php|swift|scala|dart|exs?"
    r"|sh|lua|r|jl)$",
    re.IGNORECASE,
)
TEST_FOLDERS = {"test", "tests", "__tests__", "spec", "specs", "e2e", "cypress"}
TEST_FILE = re.compile(
    r"test_.+\.py|(.+[._-])?(tests?|spec|test-d)\.\w+|.+\.cy\.\w+"
    r"|.+Tests?\.(java|kt|cs|swift|php|scala)"
)
# These languages usually keep tests inside normal source files.
INLINE_TEST_LANGUAGES = {"Rust", "Zig", "D"}

CI_FILE = re.compile(
    r"\.github/workflows/[^/]+\.ya?ml|\.circleci/config\.yml|\.gitlab-ci\.yml"
    r"|\.travis\.yml|\.drone\.yml|azure-pipelines\.yml|bitbucket-pipelines\.yml"
    r"|\.?appveyor\.yml|Jenkinsfile"
)
LICENSE_FILE = re.compile(r"(licen[sc]e|copying|unlicense)([.-].*)?", re.IGNORECASE)

IMAGE = re.compile(
    r"!\[[^\]]*\]\(\s*<?([^)\s>]+)[^)]*\)|<img\b[^>]*?\bsrc=[\"']?([^\"'\s>]+)[^>]*>",
    re.IGNORECASE,
)
# ![text][label]: the address is defined elsewhere, so we can't tell what it shows.
REFERENCE_IMAGE = re.compile(r"!\[[^\]]*\]\[")
# Small status images. They are neither screenshots nor live demos.
BADGE = re.compile(
    r"badge|shields\.io|badgen|travis-ci|codecov|coveralls|/workflows/", re.IGNORECASE
)
SETUP_HEADING = re.compile(
    r"^#{1,6}.*\b(install|installation|setup|set up|getting started|quick ?start"
    r"|usage|how to (use|run)|running)\b",
    re.IGNORECASE | re.MULTILINE,
)
CODE_BLOCK = re.compile(r"^\s*(```|~~~)", re.MULTILINE)
TEMPLATE_TEXT = (
    "This project was bootstrapped with [Create React App]",
    "This template provides a minimal setup to get React working in Vite",
    "bootstrapped with [`create-next-app`]",
    "This project was generated with [Angular CLI]",
    "This project was generated using [Angular CLI]",
    "This template should help get you started developing with Vue 3 in Vite",
)

URL = re.compile(r"https?://[^\s<>()\[\]\"'`]+")
DEMO_LINK = re.compile(
    r"\[[^\]]*\b(?:live|demo)\b[^\]]*\]\((https?://[^)\s]+)\)", re.IGNORECASE
)
APP_HOSTS = (
    ".vercel.app", ".netlify.app", ".pages.dev", ".onrender.com", ".herokuapp.com",
    ".streamlit.app", ".hf.space", ".web.app", ".firebaseapp.com", ".fly.dev",
    ".railway.app", ".surge.sh",
)

# Chinese and Japanese don't put spaces between words, so count characters there.
WORD = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]|[^\W\u3040-\u30ff\u3400-\u9fff]+")


def extract_signals(snapshot: GitHubSnapshot) -> Signals:
    now = snapshot.fetched_at
    login = snapshot.profile.login
    return Signals(
        profile=_profile_signals(snapshot),
        repos=[_repo_signals(details, login, now) for details in snapshot.analyzed],
        fetched_at=now,
    )


# --- One repo ---


def _repo_signals(details: RepoDetails, login: str, now: datetime) -> RepoSignals:
    repo = details.repo
    readme = details.readme
    languages = details.languages
    paths = _own_paths(details.file_paths)
    truncated = details.file_paths_truncated

    test_file = _first(paths, _is_test_file)
    has_tests = _found(test_file, paths, truncated)
    if has_tests is False and INLINE_TEST_LANGUAGES & set(languages or {}):
        has_tests = None

    ci_file = _first(paths, CI_FILE.fullmatch)
    license_file = _first(paths, LICENSE_FILE.fullmatch)
    live_link = _live_link(repo.homepage, readme.text, login)

    commits = _human_commits(details.recent_commits)
    last_commit = max((commit.date for commit in commits), default=None) if commits else None

    return RepoSignals(
        name=repo.name,
        html_url=repo.html_url,
        description=_clean(repo.description),
        stars=repo.stargazers_count,
        archived=repo.archived,
        topics=repo.topics,
        languages=None
        if languages is None
        else sorted(languages, key=lambda name: languages[name], reverse=True),
        license=repo.license.name if repo.license else None,
        has_license=True if repo.license else _found(license_file, paths, truncated),
        is_empty=None if details.file_paths is None else details.file_paths == [],
        readme_status=readme.status,
        readme_words=_count_words(readme),
        readme_words_is_minimum=readme.text_truncated,
        readme_has_image=_has_image(readme),
        readme_has_setup=_readme_has(readme, SETUP_HEADING, CODE_BLOCK),
        readme_has_template_text=None
        if readme.text is None
        else any(text in readme.text for text in TEMPLATE_TEXT),
        has_tests=has_tests,
        test_file=test_file,
        has_ci=_found(ci_file, paths, truncated),
        ci_file=ci_file,
        has_live_link=_has_live_link(live_link, readme),
        live_link=live_link,
        last_commit=last_commit,
        days_since_last_commit=_days_between(last_commit, now),
        commit_count=None if commits is None else len(commits),
        commit_count_is_minimum=len(details.recent_commits or []) >= COMMITS_PER_PAGE,
        commit_days=None
        if commits is None
        else len({commit.date.date() for commit in commits}),
    )


def _own_paths(paths: list[str] | None) -> list[str] | None:
    if paths is None:
        return None
    return [p for p in paths if not VENDORED_FOLDERS & set(p.split("/")[:-1])]


def _is_test_file(path: str) -> bool:
    *folders, name = path.split("/")
    if not CODE_FILE.search(name):
        return False
    in_test_folder = any(folder.lower() in TEST_FOLDERS for folder in folders)
    return in_test_folder or TEST_FILE.fullmatch(name) is not None


def _first(paths: list[str] | None, matches) -> str | None:
    return next((path for path in paths or [] if matches(path)), None)


def _found(path: str | None, paths: list[str] | None, truncated: bool) -> bool | None:
    """True if a file was found, False only if we saw the complete file list."""
    if path:
        return True
    return None if paths is None or truncated else False


def _human_commits(commits: list[Commit] | None) -> list[Commit] | None:
    if commits is None:
        return None
    humans = [c for c in commits if not (c.author_login or "").endswith("[bot]")]
    # Only bots in the newest 100: a person's commits may exist further back.
    return None if commits and not humans else humans


def _count_words(readme: Readme) -> int | None:
    if readme.text is None:
        return 0 if readme.status == "missing" else None
    text = re.sub(r"<!--.*?-->", " ", readme.text, flags=re.DOTALL)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)  # images and badges
    text = re.sub(r"<[^>]+>", " ", text)
    text = URL.sub(" ", text)
    return len(WORD.findall(text))


def _readme_has(readme: Readme, *patterns: re.Pattern) -> bool | None:
    if readme.text is None:
        return False if readme.status == "missing" else None
    if any(pattern.search(readme.text) for pattern in patterns):
        return True
    return None if readme.text_truncated else False


def _has_image(readme: Readme) -> bool | None:
    """Whether the README shows a picture, not counting status badges."""
    found = _readme_has(readme, IMAGE, REFERENCE_IMAGE)
    if not found:
        return found
    addresses = [match[1] or match[2] for match in IMAGE.finditer(readme.text)]
    if any(not BADGE.search(address) for address in addresses):
        return True
    unsure = readme.text_truncated or REFERENCE_IMAGE.search(readme.text)
    return None if unsure else False


def _live_link(homepage: str | None, readme_text: str | None, login: str) -> str | None:
    homepage = _clean(homepage)
    if homepage:
        url = homepage if "://" in homepage else f"https://{homepage}"
        if url.startswith(("https://", "http://")) and _host(url) not in ("", "github.com"):
            return url

    text = IMAGE.sub(" ", readme_text or "")
    if match := DEMO_LINK.search(text):
        return match[1]
    own_hosts = (*APP_HOSTS, f"{login.lower()}.github.io")
    for match in URL.findall(text):
        url = match.rstrip(".,;:!*")  # punctuation from the sentence around it
        if _host(url).endswith(own_hosts) and not BADGE.search(url):
            return url
    return None


def _has_live_link(link: str | None, readme: Readme) -> bool | None:
    if link:
        return True
    text_is_complete = readme.text is not None and not readme.text_truncated
    return False if readme.status == "missing" or text_is_complete else None


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


# --- The whole profile ---


def _profile_signals(snapshot: GitHubSnapshot) -> ProfileSignals:
    now = snapshot.fetched_at
    profile = snapshot.profile
    originals = original_repos(snapshot.repos, profile.login)
    all_commits = [_human_commits(item.recent_commits) for item in snapshot.analyzed]
    dates = [commit.date for commits in all_commits for commit in commits or []]
    year_ago = now - timedelta(days=365)

    def pushed_within(days: int) -> int:
        cutoff = now - timedelta(days=days)
        return sum(r.pushed_at is not None and r.pushed_at >= cutoff for r in originals)

    return ProfileSignals(
        login=profile.login,
        name=_clean(profile.name),
        bio=_clean(profile.bio),
        location=_clean(profile.location),
        website=_clean(profile.blog),
        followers=profile.followers,
        account_age_days=(now - profile.created_at).days,
        profile_readme_status=snapshot.profile_readme.status,
        profile_readme_words=_count_words(snapshot.profile_readme),
        public_repos=profile.public_repos,
        listed_repos=len(snapshot.repos),
        forks=sum(repo.fork for repo in snapshot.repos),
        originals=len(originals),
        originals_with_description=sum(bool(_clean(r.description)) for r in originals),
        originals_with_topics=sum(bool(r.topics) for r in originals),
        originals_pushed_last_90_days=pushed_within(90),
        originals_pushed_last_year=pushed_within(365),
        total_stars=sum(repo.stargazers_count for repo in originals),
        main_languages=dict(
            Counter(r.language for r in originals if r.language).most_common()
        ),
        analyzed_repos=len(snapshot.analyzed),
        last_commit=max(dates, default=None),
        active_months_last_year=None
        if snapshot.analyzed and all(commits is None for commits in all_commits)
        else _active_months(dates, now),
        active_months_is_minimum=any(
            _may_miss_commits_since(year_ago, item) for item in snapshot.analyzed
        ),
    )


def _active_months(dates: list[datetime], now: datetime) -> int:
    """How many of the last twelve 30-day blocks contain a commit."""
    blocks = {max((now - date).days, 0) // 30 for date in dates}
    return len({block for block in blocks if block < 12})


def _may_miss_commits_since(start: datetime, item: RepoDetails) -> bool:
    """True if this repo may have commits after `start` that we did not fetch."""
    commits = item.recent_commits
    if commits is None:
        return True
    is_full_page = len(commits) >= COMMITS_PER_PAGE
    return is_full_page and min(commit.date for commit in commits) > start


# --- Small helpers ---


def _clean(text: str | None) -> str | None:
    """Treat blank text the same as no text."""
    return (text or "").strip() or None


def _days_between(date: datetime | None, now: datetime) -> int | None:
    # max() because a wrong computer clock can date a commit in the future.
    return None if date is None else max((now - date).days, 0)
