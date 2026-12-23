"""Turns signals into scores with a fixed rubric. The LLM never sets a score.

Each category is a list of checks worth 100 points in total. A check whose data
is unknown is left out, and the category is scored on the remaining checks.
"""

import math
from collections.abc import Callable

from app.models import (
    CategoryScore,
    Check,
    ProfileSignals,
    RepoSignals,
    Scores,
    Signals,
)

# "Good enough" levels: reaching one earns the full points.
README_WORDS = 150
PROFILE_README_WORDS = 20
ORIGINAL_REPOS = 5
SUSTAINED_COMMIT_DAYS = 5
STARS = 100
ACTIVE_MONTHS = 8
REPOS_PUSHED_LAST_YEAR = 3
LANGUAGES = 2
# Not every repo needs tests or a demo, so half of them is enough.
HALF_OF_REPOS = 0.5

HISTORY_UNKNOWN = "Commit history could not be fully read"


def score_signals(signals: Signals) -> Scores:
    profile, repos = signals.profile, signals.repos
    categories = [
        _category(
            "first_impression", "First impression", 20, _first_impression(profile)
        ),
        _category("readme_quality", "README quality", 25, _readme_quality(repos)),
        _category("project_depth", "Project depth", 25, _project_depth(profile, repos)),
        _category("consistency", "Consistency", 15, _consistency(signals)),
        _category("tech_signal", "Tech signal", 15, _tech_signal(profile, repos)),
    ]
    known = [category for category in categories if category.score is not None]
    total_weight = sum(category.weight for category in known)
    overall = (
        _round(sum(c.score * c.weight for c in known) / total_weight) if known else None
    )
    return Scores(overall=overall, categories=categories)


# --- The rubric ---


def _first_impression(profile: ProfileSignals) -> list[Check]:
    if profile.profile_readme_status == "missing":
        readme_share, readme_detail = 0, "No profile README"
    elif profile.profile_readme_words is None:
        readme_share, readme_detail = None, "The profile README could not be read"
    else:
        words = profile.profile_readme_words
        readme_share = words / PROFILE_README_WORDS
        readme_detail = f"The profile README has {words} words"

    originals = profile.originals
    described = profile.originals_with_description
    with_topics = profile.originals_with_topics
    return [
        _yes_no("bio", "Bio", 20, profile.bio, "Has a bio", "No bio"),
        _check("profile_readme", "Profile README", 20, readme_share, readme_detail),
        _yes_no("name", "Name", 10, profile.name, "Shows a name", "No name shown"),
        _yes_no(
            "website", "Website link", 10, profile.website, "Links a website", "No website link"
        ),
        _check(
            "descriptions",
            "Repo descriptions",
            25,
            _share(described, originals),
            f"{described} of {originals} {_originals_label(profile)} have a description",
        ),
        _check(
            "topics",
            "Repo topics",
            15,
            _share(with_topics, originals) / HALF_OF_REPOS,
            f"{with_topics} of {originals} {_originals_label(profile)} have topics",
        ),
    ]


def _readme_quality(repos: list[RepoSignals]) -> list[Check]:
    def long_enough(repo: RepoSignals) -> bool | None:
        if repo.readme_words is None:
            return None
        if repo.readme_words >= README_WORDS:
            return True
        return None if repo.readme_words_is_minimum else False

    def customised(repo: RepoSignals) -> bool | None:
        if repo.readme_status == "missing":
            return False
        template = repo.readme_has_template_text
        return None if template is None else not template

    return [
        _repo_check(
            "readme_length",
            "README length",
            40,
            repos,
            long_enough,
            f"have a README of at least {README_WORDS} words",
        ),
        _repo_check(
            "readme_setup",
            "Setup steps",
            25,
            repos,
            lambda repo: repo.readme_has_setup,
            "have a README with a setup or usage section, or a code block",
        ),
        _repo_check(
            "readme_custom",
            "Written by hand",
            20,
            repos,
            customised,
            "have a README without starter-template text",
        ),
        _repo_check(
            "readme_image",
            "Screenshots",
            15,
            repos,
            lambda repo: repo.readme_has_image,
            "have a README with an image",
            enough=HALF_OF_REPOS,
        ),
    ]


def _project_depth(profile: ProfileSignals, repos: list[RepoSignals]) -> list[Check]:
    def sustained(repo: RepoSignals) -> bool | None:
        if repo.commit_days is None:
            return None
        return repo.commit_count_is_minimum or repo.commit_days >= SUSTAINED_COMMIT_DAYS

    stars = profile.total_stars
    return [
        _check(
            "original_repos",
            "Original projects",
            25,
            profile.originals / ORIGINAL_REPOS,
            f"{profile.originals} {_originals_label(profile)}, not counting forks",
        ),
        _repo_check(
            "sustained_work",
            "Sustained work",
            40,
            repos,
            sustained,
            f"have commits on {SUSTAINED_COMMIT_DAYS} or more days, or 100 or more commits",
            enough=HALF_OF_REPOS,
        ),
        _repo_check(
            "live_links",
            "Live links",
            25,
            repos,
            lambda repo: repo.has_live_link,
            "link to a live site or demo",
            enough=HALF_OF_REPOS,
        ),
        _check(
            "stars",
            "Stars",
            10,
            # Logarithmic: the first few stars say more than the hundredth.
            math.log10(1 + stars) / math.log10(1 + STARS),
            f"{stars} stars across {_originals_label(profile)}",
        ),
    ]


def _consistency(signals: Signals) -> list[Check]:
    profile = signals.profile
    may_miss_commits = (
        profile.active_months_is_minimum or profile.active_months_last_year is None
    )

    if profile.last_commit is None:
        recency = None if may_miss_commits else 0
        recency_detail = (
            HISTORY_UNKNOWN
            if may_miss_commits
            else "No commits found in the analyzed repos"
        )
    else:
        days = max((signals.fetched_at - profile.last_commit).days, 0)
        recency = _recency_share(days)
        recency_detail = f"Last commit was {days} days ago"
        if recency < 1 and may_miss_commits:
            recency = None

    months = profile.active_months_last_year
    months_share = None if months is None else months / ACTIVE_MONTHS
    if months_share is not None and months_share < 1 and may_miss_commits:
        months_share = None

    pushed = profile.originals_pushed_last_year
    return [
        _check("recency", "Recent activity", 40, recency, recency_detail),
        _check(
            "active_months",
            "Steady activity",
            40,
            months_share,
            HISTORY_UNKNOWN
            if months_share is None
            else f"Commits in {months} of the last 12 months, in the analyzed repos",
        ),
        _check(
            "active_repos",
            "Active projects",
            20,
            pushed / REPOS_PUSHED_LAST_YEAR,
            f"{pushed} {_originals_label(profile)} were pushed to in the last year",
        ),
    ]


def _recency_share(days: int) -> float:
    for limit, share in ((30, 1), (90, 0.7), (180, 0.4), (365, 0.2)):
        if days <= limit:
            return share
    return 0


def _tech_signal(profile: ProfileSignals, repos: list[RepoSignals]) -> list[Check]:
    languages = len(profile.main_languages)
    return [
        _repo_check(
            "tests",
            "Tests",
            40,
            repos,
            lambda repo: repo.has_tests,
            "have test files",
            enough=HALF_OF_REPOS,
        ),
        _repo_check(
            "ci",
            "Automation (CI)",
            25,
            repos,
            lambda repo: repo.has_ci,
            "have a CI setup",
            enough=HALF_OF_REPOS,
        ),
        _repo_check(
            "license",
            "Licenses",
            20,
            repos,
            lambda repo: repo.has_license,
            "have a license",
            enough=HALF_OF_REPOS,
        ),
        _check(
            "languages",
            "Languages",
            15,
            languages / LANGUAGES,
            f"{languages} main languages across {_originals_label(profile)}",
        ),
    ]


# --- Helpers ---


def _originals_label(profile: ProfileSignals) -> str:
    """Very large accounts are only partly listed, so don't claim a full count."""
    is_complete = profile.listed_repos >= profile.public_repos
    return "original repos" if is_complete else "recent original repos"


def _category(id: str, label: str, weight: int, checks: list[Check]) -> CategoryScore:
    known = [check for check in checks if check.points is not None]
    available = sum(check.max_points for check in known)
    score = _round(100 * sum(c.points for c in known) / available) if known else None
    return CategoryScore(id=id, label=label, weight=weight, score=score, checks=checks)


def _check(
    id: str, label: str, max_points: int, share: float | None, detail: str
) -> Check:
    """`share` is the part of the points earned. Above 1 still means full points."""
    points = None if share is None else round(min(share, 1) * max_points, 1)
    return Check(id=id, label=label, points=points, max_points=max_points, detail=detail)


def _yes_no(
    id: str, label: str, max_points: int, value: str | None, yes: str, no: str
) -> Check:
    return _check(id, label, max_points, 1 if value else 0, yes if value else no)


def _repo_check(
    id: str,
    label: str,
    max_points: int,
    repos: list[RepoSignals],
    passes: Callable[[RepoSignals], bool | None],
    description: str,
    enough: float = 1,
) -> Check:
    """Score how many analyzed repos pass, skipping those where we can't tell."""
    results = [result for repo in repos if (result := passes(repo)) is not None]
    if repos and not results:
        return _check(id, label, max_points, None, "Could not be checked")
    passed = sum(results)
    detail = f"{passed} of {len(results)} checked repos {description}"
    return _check(id, label, max_points, _share(passed, len(results)) / enough, detail)


def _share(part: int, whole: int) -> float:
    return part / whole if whole else 0


def _round(value: float) -> int:
    """Round halves up. Python's round() turns 62.5 into 62."""
    return math.floor(value + 0.5)
