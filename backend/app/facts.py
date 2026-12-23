"""Turns signals and scores into numbered facts, the only evidence the LLM gets.

Unknown signals produce no fact at all, so the LLM can't comment on them.
"""

import re
from datetime import datetime

from app.models import Check, Fact, RepoSignals, Scores, Signals

MAX_QUOTE_LENGTH = 200
EMAIL = re.compile(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+")

# Which kind of fact each scoring check becomes.
CHECK_KINDS = {
    "bio": "bio",
    "profile_readme": "profile_readme",
    "name": "name",
    "website": "website",
    "descriptions": "description",
    "topics": "topics",
    "readme_length": "readme",
    "readme_setup": "readme_setup",
    "readme_custom": "readme_template",
    "readme_image": "readme_image",
    "original_repos": "repos",
    "sustained_work": "commits",
    "live_links": "live_link",
    "stars": "stars",
    "recency": "commits",
    "active_months": "commits",
    "active_repos": "commits",
    "tests": "tests",
    "ci": "ci",
    "license": "license",
    "languages": "languages",
}


class _FactList:
    """Collects facts and numbers them in order."""

    def __init__(self) -> None:
        self.facts: list[Fact] = []

    def add(self, kind: str, tone: str, text: str, repo: str | None = None) -> None:
        fact_id = f"F{len(self.facts) + 1}"
        self.facts.append(Fact(id=fact_id, kind=kind, repo=repo, tone=tone, text=text))


def build_facts(signals: Signals, scores: Scores) -> list[Fact]:
    facts = _FactList()
    _add_profile_facts(facts, signals, scores)
    for repo in signals.repos:
        _add_repo_facts(facts, repo, signals.fetched_at)
    return facts.facts


def _add_profile_facts(facts: _FactList, signals: Signals, scores: Scores) -> None:
    profile = signals.profile
    if scores.overall is not None:
        facts.add("score", "neutral", f"Overall score: {scores.overall} out of 100")
    for category in scores.categories:
        if category.score is not None:
            facts.add(
                "score", "neutral", f"{category.label} score: {category.score} out of 100"
            )

    # The scoring checks already explain themselves, so reuse their evidence.
    for category in scores.categories:
        for check in category.checks:
            if check.points is not None:
                facts.add(CHECK_KINDS[check.id], _check_tone(check), check.detail)

    if profile.bio:
        facts.add("bio", "neutral", f'The bio says: "{_quote(profile.bio)}"')
    if profile.forks:
        facts.add(
            "forks",
            "neutral",
            f"{profile.forks} of the {profile.listed_repos} listed repos are forks",
        )
    if profile.main_languages:
        top = list(profile.main_languages)[:5]
        facts.add("languages", "neutral", f"Most used main languages: {', '.join(top)}")
    years = profile.account_age_days // 365
    age = _plural(years, "year") if years else _plural(profile.account_age_days, "day")
    facts.add("account", "neutral", f"The account is {age} old")


def _check_tone(check: Check) -> str:
    share = check.points / check.max_points
    if share >= 0.8:
        return "good"
    return "bad" if share <= 0.4 else "neutral"


def _add_repo_facts(facts: _FactList, repo: RepoSignals, now: datetime) -> None:
    name = repo.name

    def add(kind: str, tone: str, text: str) -> None:
        facts.add(kind, tone, text, repo=name)

    def yes_no(kind: str, value: bool | None, yes: str, no: str) -> None:
        if value is not None:
            add(kind, "good" if value else "bad", f"{name} {yes if value else no}")

    if repo.archived:
        add("archived", "neutral", f"{name} is archived")
    if repo.description:
        add("description", "good", f'{name} is described as: "{_quote(repo.description)}"')
    else:
        add("description", "bad", f"{name} has no description")
    if repo.is_empty:
        # Saying it also lacks tests, a README and so on would only repeat this.
        add("empty", "bad", f"{name} is an empty repo with no files")
        return

    if repo.stars:
        add("stars", "good", f"{name} has {_plural(repo.stars, 'star')}")
    if repo.topics:
        add("topics", "good", f"{name} has topics: {', '.join(repo.topics[:8])}")
    else:
        add("topics", "bad", f"{name} has no topics")
    if repo.languages:
        add("languages", "neutral", f"{name} is written in {', '.join(repo.languages[:4])}")

    _add_readme_facts(add, yes_no, repo)

    yes_no(
        "tests",
        repo.has_tests,
        f"has test files, such as {repo.test_file}",
        "has no test files",
    )
    yes_no("ci", repo.has_ci, f"has a CI setup in {repo.ci_file}", "has no CI setup")
    license_name = f" ({repo.license})" if repo.license else ""
    yes_no("license", repo.has_license, f"has a license{license_name}", "has no license")
    yes_no(
        "live_link",
        repo.has_live_link,
        f"links to a live site: {repo.live_link}",
        "has no link to a live site or demo",
    )
    _add_commit_facts(add, repo, now)


def _add_readme_facts(add, yes_no, repo: RepoSignals) -> None:
    if repo.readme_status == "missing":
        add("readme", "bad", f"{repo.name} has no README")
        return
    if repo.readme_words is not None:
        at_least = "at least " if repo.readme_words_is_minimum else ""
        # A README cut off by the download cap is long, whatever we counted.
        is_short = repo.readme_words < 50 and not repo.readme_words_is_minimum
        words = _plural(repo.readme_words, "word")
        add(
            "readme",
            "bad" if is_short else "good" if repo.readme_words >= 150 else "neutral",
            f"{repo.name} has a README with {at_least}{words}",
        )
    yes_no(
        "readme_setup",
        repo.readme_has_setup,
        "has a README with a setup or usage section, or a code block",
        "has a README with no setup or usage section and no code block",
    )
    yes_no(
        "readme_image",
        repo.readme_has_image,
        "shows an image in its README",
        "has a README with no image",
    )
    if repo.readme_has_template_text:
        add(
            "readme_template",
            "bad",
            f"{repo.name} has a README that still contains starter-template text",
        )


def _add_commit_facts(add, repo: RepoSignals, now: datetime) -> None:
    if repo.last_commit is not None:
        days = repo.days_since_last_commit
        ago = f"{_plural(days, 'day')} ago"
        if days >= 365:
            ago += f", or about {_plural(round(days / 365), 'year')} ago"
        add(
            "commits",
            "good" if days <= 90 else "bad" if days > 365 else "neutral",
            f"{repo.name} had its last commit in {repo.last_commit:%B %Y}, {ago}",
        )
    if repo.commit_count:
        at_least = "at least " if repo.commit_count_is_minimum else ""
        commits = f"{repo.name} has {at_least}{_plural(repo.commit_count, 'commit')}"
        if repo.commit_days == 1 and not at_least:
            commits += ", all on the same day" if repo.commit_count > 1 else ""
        else:
            commits += f" on {at_least}{_plural(repo.commit_days, 'different day')}"
        add("commits", "neutral", commits)


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _quote(text: str) -> str:
    """Shorten text written by the user, keep it on one line and hide emails."""
    text = EMAIL.sub("[email]", " ".join(text.split())).replace('"', "'")
    return text if len(text) <= MAX_QUOTE_LENGTH else text[:MAX_QUOTE_LENGTH] + "..."
