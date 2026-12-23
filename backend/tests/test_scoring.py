"""Tests for the scoring rubric."""

from datetime import timedelta

import pytest
from builders import NOW, commits_ago, make_details, make_repo, make_snapshot

from app.models import Check, GitHubSnapshot, License, Readme, Scores
from app.scoring import score_signals
from app.signals import extract_signals

GOOD_README = Readme(
    status="found",
    path="README.md",
    text="# App\n![shot](shot.png)\n## Setup\n" + "word " * 200,
)
UNREADABLE = Readme(status="unknown")


def score(snapshot: GitHubSnapshot) -> Scores:
    return score_signals(extract_signals(snapshot))


def category_scores(scores: Scores) -> dict[str, int | None]:
    return {category.id: category.score for category in scores.categories}


def find_check(scores: Scores, check_id: str) -> Check:
    checks = [check for category in scores.categories for check in category.checks]
    return next(check for check in checks if check.id == check_id)


def strong_snapshot() -> GitHubSnapshot:
    details = [
        make_details(
            make_repo(
                f"app-{number}",
                description="Does things",
                topics=["api"],
                homepage="https://app.dev",
                license=License(name="MIT License"),
                stargazers_count=50,
                language=["Python", "TypeScript"][number % 2],
            ),
            readme=GOOD_README,
            file_paths=["tests/test_app.py", ".github/workflows/ci.yml"],
            recent_commits=commits_ago(*range(1, 360, 20)),
        )
        for number in range(5)
    ]
    snapshot = make_snapshot(details, name="Sam", bio="Builds things", blog="sam.dev")
    snapshot.profile_readme = GOOD_README
    return snapshot


def test_rubric_adds_up():
    scores = score(strong_snapshot())

    assert sum(category.weight for category in scores.categories) == 100
    for category in scores.categories:
        assert sum(check.max_points for check in category.checks) == 100


def test_strong_profile_gets_full_marks():
    scores = score(strong_snapshot())

    assert scores.overall == 100
    assert set(category_scores(scores).values()) == {100}


def test_empty_profile_gets_zero():
    scores = score(make_snapshot([]))

    assert scores.overall == 0
    assert set(category_scores(scores).values()) == {0}


def test_same_data_always_gives_the_same_score():
    assert score(strong_snapshot()) == score(strong_snapshot())


def test_overall_can_be_recalculated_from_the_checks():
    scores = score(make_snapshot([make_details(readme=GOOD_README)], bio="Hi"))

    # README quality is perfect (weight 25). The rest is worked out by hand:
    # first impression: bio 20; depth: 1 of 5 repos = 5; consistency: 1 of 3 = 6.7
    assert category_scores(scores) == {
        "first_impression": 20,
        "readme_quality": 100,
        "project_depth": 5,
        "consistency": 7,
        "tech_signal": 0,
    }
    # 0.20*20 + 0.25*100 + 0.25*5 + 0.15*7 + 0.15*0 = 31.3
    assert scores.overall == 31


def test_check_explains_itself():
    with_tests = make_details(make_repo("a"), file_paths=["test_app.py"])
    without = [make_details(make_repo(name)) for name in "bcd"]

    check = find_check(score(make_snapshot([with_tests, *without])), "tests")

    assert check.detail == "1 of 4 checked repos have test files"
    assert check.points == 20  # a quarter of repos, where half earns all 40


# --- Unknown data must not cost points ---


def test_unknown_repos_are_left_out():
    good = make_details(make_repo("a"), readme=GOOD_README)
    unreadable = make_details(make_repo("b"), readme=UNREADABLE)

    scores = score(make_snapshot([good, unreadable]))

    assert category_scores(scores)["readme_quality"] == 100
    assert find_check(scores, "readme_length").detail.startswith("1 of 1 ")


def test_unknown_category_is_left_out_of_the_overall_score():
    snapshot = strong_snapshot()
    for item in snapshot.analyzed:
        item.readme = UNREADABLE

    scores = score(snapshot)

    assert category_scores(scores)["readme_quality"] is None
    assert scores.overall == 100


@pytest.mark.parametrize("commits", [None, commits_ago(*[1] * 100)])
def test_incomplete_history_does_not_cost_consistency_points(commits):
    scores = score(make_snapshot([make_details(recent_commits=commits)]))

    assert find_check(scores, "active_months").points is None


def test_cut_readme_is_not_called_short():
    cut = Readme(status="found", path="README.md", text="short", text_truncated=True)

    scores = score(make_snapshot([make_details(readme=cut)]))

    assert find_check(scores, "readme_length").points is None


def test_partly_listed_accounts_are_not_described_as_complete():
    small = score(make_snapshot([make_details()], public_repos=1))
    large = score(make_snapshot([make_details()], public_repos=500))

    assert find_check(small, "stars").detail == "0 stars across original repos"
    assert find_check(large, "stars").detail == "0 stars across recent original repos"


# --- Single rules ---


def test_missing_readme_earns_nothing_for_being_custom():
    assert find_check(score(make_snapshot([make_details()])), "readme_custom").points == 0


@pytest.mark.parametrize(
    ("days", "points"), [(30, 40), (31, 28), (180, 16), (365, 8), (366, 0)]
)
def test_recency_steps(days, points):
    snapshot = make_snapshot([make_details(recent_commits=commits_ago(days))])

    assert find_check(score(snapshot), "recency").points == points


def test_a_full_page_of_commits_counts_as_sustained():
    # 100 commits in one day, and older ones we did not fetch.
    details = make_details(recent_commits=commits_ago(*[1] * 100))

    assert find_check(score(make_snapshot([details])), "sustained_work").points == 40


def test_old_repo_is_not_active():
    repo = make_repo(pushed_at=NOW - timedelta(days=500))

    assert find_check(score(make_snapshot([make_details(repo)])), "active_repos").points == 0
