"""Tests for building facts from signals."""

from datetime import timedelta

from builders import commits_ago, make_details, make_repo, make_snapshot

from app.facts import CHECK_KINDS, build_facts
from app.models import Fact, GitHubSnapshot, Readme
from app.scoring import score_signals
from app.signals import extract_signals


def facts_for(snapshot: GitHubSnapshot) -> list[Fact]:
    signals = extract_signals(snapshot)
    return build_facts(signals, score_signals(signals))


def repo_facts(repo=None, **details) -> dict[str, list[Fact]]:
    """The facts about one repo, grouped by kind."""
    grouped: dict[str, list[Fact]] = {}
    for fact in facts_for(make_snapshot([make_details(repo, **details)])):
        if fact.repo:
            grouped.setdefault(fact.kind, []).append(fact)
    return grouped


def test_ids_are_unique_and_in_order():
    facts = facts_for(make_snapshot([make_details()]))

    assert [fact.id for fact in facts] == [f"F{n}" for n in range(1, len(facts) + 1)]


def test_missing_things_are_stated():
    facts = repo_facts()

    assert facts["readme"][0].text == "todo has no README"
    assert facts["tests"][0].text == "todo has no test files"
    assert facts["tests"][0].tone == "bad"


def test_present_things_carry_their_evidence():
    facts = repo_facts(file_paths=["tests/test_app.py"])

    assert facts["tests"][0].text == "todo has test files, such as tests/test_app.py"
    assert facts["tests"][0].tone == "good"


def test_unknown_things_produce_no_fact():
    facts = repo_facts(
        readme=Readme(status="unknown"), file_paths=None, recent_commits=None
    )

    assert not facts.keys() & {"readme", "tests", "ci", "license", "live_link", "commits"}


def test_empty_repo_gets_one_fact_instead_of_a_list_of_failures():
    facts = repo_facts(file_paths=[])

    assert facts["empty"][0].text == "todo is an empty repo with no files"
    assert not facts.keys() & {"readme", "tests", "ci", "license"}


def test_dates_are_written_out():
    text = repo_facts(recent_commits=commits_ago(731))["commits"][0].text

    assert text == (
        "todo had its last commit in May 2024, 731 days ago, or about 2 years ago"
    )


def test_partly_read_history_says_at_least():
    text = repo_facts(recent_commits=commits_ago(*[1] * 100))["commits"][1].text

    assert text == "todo has at least 100 commits on at least 1 different day"


def test_commits_on_a_single_day_read_naturally():
    def commit_text(*days: int) -> str:
        return repo_facts(recent_commits=commits_ago(*days))["commits"][1].text

    assert commit_text(1) == "todo has 1 commit"
    assert commit_text(1, 1) == "todo has 2 commits, all on the same day"
    assert commit_text(1, 2) == "todo has 2 commits on 2 different days"


def test_emails_in_user_text_are_hidden():
    text = repo_facts(make_repo(description="Mail me: sam@example.com"))["description"][0].text

    assert "sam@example.com" not in text
    assert "[email]" in text


def test_text_written_by_the_user_is_shortened_to_one_line():
    repo = make_repo(description='Say "hi"\n\n' + "x" * 500)

    text = repo_facts(repo)["description"][0].text

    assert "\n" not in text
    assert "Say 'hi'" in text
    assert len(text) < 250


def test_every_scoring_check_has_a_kind():
    signals = extract_signals(make_snapshot([make_details()]))
    checks = {
        check.id
        for category in score_signals(signals).categories
        for check in category.checks
    }

    assert checks == set(CHECK_KINDS)


def test_young_account_age_is_in_days():
    snapshot = make_snapshot([])
    snapshot.profile.created_at = snapshot.fetched_at - timedelta(days=20)

    assert "The account is 20 days old" in [fact.text for fact in facts_for(snapshot)]
