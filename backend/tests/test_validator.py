"""Tests for the no-fabrication rule: made-up claims must never get through."""

import pytest
from builders import commits_ago, make_details, make_repo, make_snapshot

from app.facts import build_facts
from app.models import Claim, Fact, Fix, Readme, RepoFeedback, Roast
from app.scoring import score_signals
from app.signals import extract_signals
from app.validator import MAX_FIXES, validate_roast


def fact(id: str, kind: str, tone: str, text: str, repo: str | None = None) -> Fact:
    return Fact(id=id, kind=kind, tone=tone, text=text, repo=repo)


FACTS = [
    fact("F1", "bio", "bad", "No bio"),
    fact("F2", "tests", "bad", "1 of 4 checked repos have test files"),
    fact("F3", "tests", "bad", "todo-app has no test files", "todo-app"),
    fact("F4", "readme", "bad", "todo-app has a README with 12 words", "todo-app"),
    fact(
        "F5",
        "commits",
        "bad",
        "todo-app had its last commit in April 2024, 780 days ago, or about 2 years ago",
        "todo-app",
    ),
    fact("F6", "tests", "good", "notes has test files, such as test_notes.py", "notes"),
    fact("F7", "stars", "good", "notes has 1500 stars", "notes"),
    fact("F8", "license", "good", "notes has a license (MIT License)", "notes"),
    fact("F9", "readme", "bad", "test-repo1 has no README", "test-repo1"),
    fact("F10", "empty", "bad", "blank is an empty repo with no files", "blank"),
    fact("F11", "live_link", "good", "notes links to a live site: https://notes.dev", "notes"),
    fact("F12", "readme", "bad", "0 of 4 checked repos have a README of at least 150 words"),
    fact("F13", "readme_image", "bad", "todo-app has a README with no image", "todo-app"),
    fact("F15", "account", "neutral", "The account is 15 years old"),
    fact("F14", "score", "neutral", "README quality score: 13 out of 100"),
]


def problem(text: str, *fact_ids: str) -> str | None:
    """Validate one roast line and return why it was rejected, or None if kept."""
    draft = Roast(
        recruiter_view=[],
        roast=[Claim(text=text, fact_ids=list(fact_ids))],
        fixes=[],
        repo_feedback=[],
    )
    roast, rejections = validate_roast(draft, FACTS)
    assert len(roast.roast) + len(rejections) == 1
    return rejections[0].reason if rejections else None


def fix_problem(**changes) -> str | None:
    values = {
        "title": "Add tests to `todo-app`",
        "reason": "It has no tests at all.",
        "steps": "Install a test runner and cover 3 key functions.",
        "effort": "medium",
        "repo": "todo-app",
        "fact_ids": ["F3"],
    }
    draft = Roast(
        recruiter_view=[], roast=[], fixes=[Fix(**values | changes)], repo_feedback=[]
    )
    _, rejections = validate_roast(draft, FACTS)
    return rejections[0].reason if rejections else None


# --- Honest claims get through ---


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("Your bio is a blank page. Mysterious, but not in a good way.", ["F1"]),
        ("Only 1 of 4 repos has tests. The rest run on hope.", ["F2"]),
        ("`todo-app` has no tests, just vibes.", ["F3"]),
        ("`todo-app` has a README with 12 words. A haiku has more.", ["F4"]),
        ("`todo-app` was last touched in April, two years ago.", ["F5"]),
        ("No commits since April on `todo-app`.", ["F5"]),
        ("todo-app has been resting for 780 days.", ["F5"]),
        ("`notes` has 1,500 stars and actual tests. Respect.", ["F6", "F7"]),
        ("Over a thousand stars on `notes`. People noticed.", ["F7"]),
        ("`test-repo1` has no README and no screenshots.", ["F9"]),
        ("`blank` has no README, no tests, nothing.", ["F10"]),
        ("`notes` has a live demo at https://notes.dev.", ["F11"]),
        ("`todo-app` has a README, but no screenshots.", ["F13"]),
        ("Not one of 4 repos: no README of at least 150 words.", ["F12"]),
        ("`notes` has a license, though it is no HTML5 or CC0 poetry.", ["F8"]),
        ("Not a single thing in `todo-app` has tests.", ["F3"]),
        ("Your account is 15 years old.", ["F15"]),
        ("README quality: 13 out of 100. Ouch.", ["F14"]),
        ("This may be a cry for help: `todo-app` has no tests.", ["F3"]),
    ],
)
def test_supported_claims_are_kept(text, ids):
    assert problem(text, *ids) is None


def test_every_generated_fact_is_accepted_as_its_own_evidence():
    snapshot = make_snapshot(
        [
            make_details(recent_commits=commits_ago(400)),
            make_details(make_repo("blank"), file_paths=[]),
            make_details(
                make_repo("my-app", stargazers_count=7, homepage="https://my.app"),
                readme=Readme(status="found", path="README.md", text="Hello there"),
                file_paths=["test_app.py", "LICENSE", ".github/workflows/ci.yml"],
                recent_commits=commits_ago(*[1] * 100),
            ),
        ]
    )
    signals = extract_signals(snapshot)
    facts = build_facts(signals, score_signals(signals))
    claims = [Claim(text=fact.text, fact_ids=[fact.id]) for fact in facts]

    _, rejections = validate_roast(
        Roast(recruiter_view=[], roast=claims, fixes=[], repo_feedback=[]), facts
    )

    assert rejections == []


# --- Made-up claims do not ---


@pytest.mark.parametrize(
    ("text", "ids", "reason"),
    [
        # Evidence that is absent or invented
        ("Your code is a mess.", [], "cites no facts"),
        ("Your bio is empty.", ["F99"], "don't exist: F99"),
        # Repos
        ("`crypto-bot` is abandoned.", ["F5"], "`crypto-bot`"),
        ("`notes` is abandoned.", ["F5"], "`notes`"),
        ("todo-app is a ghost town.", ["F1"], "todo-app"),
        # Numbers and dates
        ("`todo-app` was last touched 5 years ago.", ["F5"], "number 5"),
        ("`todo-app` was last touched five years ago.", ["F5"], '"five"'),
        ("`notes` has 200k stars.", ["F7"], "number 200"),
        ("`notes` has millions of stars.", ["F7"], '"millions"'),
        ("Hundreds of days? Try thousands since the `todo-app` commit.", ["F5"], '"thousands"'),
        ("`todo-app` died in March 2024.", ["F5"], "month March"),
        ("`todo-app` died in December.", ["F5"], "month December"),
        # Topics with no evidence behind them
        ("`todo-app` has no license.", ["F3"], '"license"'),
        ("`todo-app` has no screenshots.", ["F4"], '"screenshots"'),
        ("`todo-app` has no commits worth reading.", ["F4"], '"commits"'),
        ("`notes` has great test coverage.", ["F6"], '"test coverage"'),
        ("You have been active for 15 years.", ["F15"], '"active for"'),
        ("You stayed inactive for 15 years.", ["F15"], '"inactive for"'),
        # The opposite of what the facts say
        ("`notes` has no tests.", ["F6"], "say there is"),
        ("`notes` doesn't have a license.", ["F8"], "say there is"),
        ("`todo-app` has no README.", ["F4"], "say there is"),
        ("`todo-app` has no README.", ["F13"], "say there is"),
        ("None of it matters with no README anywhere.", ["F12"], "say there is"),
        ("`todo-app` has tests, nice.", ["F3"], "say there is not"),
        # Evidence about something else
        ("`notes` has no README.", ["F7", "F9"], '"README"'),
        # Links
        ("See https://evil.example for tips on your bio.", ["F1"], "web address"),
        # Unusable text
        ("  ", ["F1"], "empty"),
        ("bio " * 200, ["F1"], "longer"),
    ],
)
def test_unsupported_claims_are_rejected(text, ids, reason):
    assert reason in (problem(text, *ids) or "KEPT")


def test_backticks_cannot_smuggle_part_of_a_number():
    # "5" is inside "1500", but it is not a value in the facts.
    assert problem("`notes` has `5` stars.", "F7") is not None


def test_good_parts_survive_next_to_bad_ones():
    draft = Roast(
        recruiter_view=[Claim(text="There is no bio.", fact_ids=["F1"])],
        roast=[
            Claim(text="`todo-app` has no tests.", fact_ids=["F3"]),
            Claim(text="`todo-app` has 9 bugs.", fact_ids=["F3"]),
        ],
        fixes=[],
        repo_feedback=[],
    )

    roast, rejections = validate_roast(draft, FACTS)

    assert len(roast.recruiter_view) == 1
    assert [claim.text for claim in roast.roast] == ["`todo-app` has no tests."]
    assert [(r.section, r.text) for r in rejections] == [("roast", "`todo-app` has 9 bugs.")]


# --- Fixes ---


def test_supported_fix_is_kept_and_its_steps_may_contain_numbers():
    assert fix_problem() is None


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"repo": "crypto-bot"}, "not one of the analyzed repos"),
        ({"repo": "notes"}, "cites no fact about it"),
        ({"fact_ids": ["F3", "F9"]}, "another repo"),
        ({"reason": "It has 40 open bugs."}, "number 40"),
        ({"steps": "Copy the setup from test-repo1."}, "test-repo1"),
        ({"steps": "Follow https://evil.example/guide"}, "web address"),
        (
            {
                "title": "Add tests to `notes`",
                "reason": "Confidence.",
                "repo": "notes",
                "fact_ids": ["F6"],
            },
            "already good",
        ),
    ],
)
def test_unsupported_fixes_are_rejected(changes, reason):
    assert reason in (fix_problem(**changes) or "KEPT")


def test_at_most_five_fixes_are_kept():
    fix = Fix(
        title="Write a bio",
        reason="There is no bio.",
        steps="Say what you build.",
        effort="quick",
        repo=None,
        fact_ids=["F1"],
    )
    draft = Roast(recruiter_view=[], roast=[], fixes=[fix] * 8, repo_feedback=[])

    assert len(validate_roast(draft, FACTS)[0].fixes) == MAX_FIXES


# --- Repo feedback ---


@pytest.mark.parametrize(
    ("repo", "text", "ids", "reason"),
    [
        ("notes", "Well tested, with a license.", ["F6", "F8"], None),
        ("crypto-bot", "Lovely.", ["F6"], "not one of the analyzed repos"),
        ("notes", "Has no tests.", ["F3"], "cites no fact about it"),
        # The profile-wide count says nothing about this repo in particular.
        ("notes", "Has no tests.", ["F7", "F2"], '"tests"'),
    ],
)
def test_repo_feedback_must_be_about_that_repo(repo, text, ids, reason):
    draft = Roast(
        recruiter_view=[],
        roast=[],
        fixes=[],
        repo_feedback=[RepoFeedback(repo=repo, text=text, fact_ids=ids)],
    )

    _, rejections = validate_roast(draft, FACTS)

    if reason is None:
        assert rejections == []
    else:
        assert reason in rejections[0].reason
