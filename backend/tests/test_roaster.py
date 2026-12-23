"""Tests for the roast pipeline. A fake Gemini answers, so no quota is used."""

import asyncio

import pytest
from builders import make_details, make_snapshot
from pydantic import SecretStr

from app import gemini
from app.config import Settings
from app.facts import build_facts
from app.fallback_fixes import FIXES, add_missing_fixes
from app.gemini import GeminiClient, GeminiError, GeminiQuotaReached, ModelUnavailable
from app.models import Claim, Fact, RepoFeedback, Roast
from app.prompt import TONES, build_system_prompt
from app.roaster import create_roast
from app.scoring import score_signals
from app.signals import extract_signals
from app.validator import validate_roast

SIGNALS = extract_signals(make_snapshot([make_details()]))
FACTS = build_facts(SIGNALS, score_signals(SIGNALS))


def fact_id(text: str) -> str:
    return next(fact.id for fact in FACTS if fact.text == text)


NO_BIO = Claim(text="There is no bio.", fact_ids=[fact_id("No bio")])
NO_TESTS = Claim(
    text="`todo` has no tests.", fact_ids=[fact_id("todo has no test files")]
)
MADE_UP = Claim(text="`todo` has 40 open bugs.", fact_ids=NO_TESTS.fact_ids)


def make_roast(*lines: Claim) -> Roast:
    return Roast(
        recruiter_view=[NO_BIO, NO_TESTS],
        roast=list(lines),
        fixes=add_missing_fixes([], FACTS, wanted=3),
        repo_feedback=[RepoFeedback(repo="todo", **NO_TESTS.model_dump())],
    )


GOOD = make_roast(NO_BIO, NO_TESTS, NO_BIO)


class FakeGemini:
    """Gives the prepared answers in order and remembers what it was asked."""

    def __init__(self, *answers: Roast | str | Exception):
        self.answers = list(answers)
        self.calls: list[tuple[str, str]] = []

    async def __call__(self, model: str, system_prompt: str, prompt: str) -> str:
        self.calls.append((model, prompt))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer if isinstance(answer, str) else answer.model_dump_json()

    @property
    def models(self) -> list[str]:
        return [model for model, _ in self.calls]


def run(fake: FakeGemini) -> tuple[Roast, str]:
    settings = Settings(_env_file=None, gemini_models=["main", "backup"])
    return asyncio.run(create_roast(FACTS, "honest", GeminiClient(settings, fake)))


# --- Choosing the model ---


def test_good_answer_needs_one_request():
    fake = FakeGemini(GOOD)

    roast, model = run(fake)

    assert model == "main"
    assert len(roast.roast) == 3
    assert fake.models == ["main"]


@pytest.mark.parametrize(
    "failure",
    [
        ModelUnavailable(503),
        ModelUnavailable(429),
        ModelUnavailable(None),
        "not json",
        '{"roast": []}',
    ],
)
def test_falls_back_to_the_next_model(failure):
    fake = FakeGemini(failure, GOOD)

    assert run(fake)[1] == "backup"
    assert fake.models == ["main", "backup"]


def test_busy_models_get_a_second_try():
    busy = ModelUnavailable(503)
    fake = FakeGemini(busy, busy, GOOD)

    assert run(fake)[1] == "main"
    assert fake.models == ["main", "backup", "main"]


def test_models_without_quota_are_not_asked_again():
    fake = FakeGemini(ModelUnavailable(429), ModelUnavailable(503), GOOD)

    assert run(fake)[1] == "backup"
    assert fake.models == ["main", "backup", "backup"]


def test_no_second_try_after_a_long_wait(monkeypatch):
    monkeypatch.setattr(gemini, "NO_SECOND_TRY_AFTER", -1)
    fake = FakeGemini(ModelUnavailable(503), ModelUnavailable(503))

    with pytest.raises(GeminiError):
        run(fake)
    assert len(fake.calls) == 2


def test_quota_error_only_when_every_model_is_out_of_quota():
    with pytest.raises(GeminiQuotaReached):
        run(FakeGemini(ModelUnavailable(429), ModelUnavailable(429)))

    with pytest.raises(GeminiError) as error:
        busy = ModelUnavailable(503)
        run(FakeGemini(ModelUnavailable(429), busy, busy))
    assert not isinstance(error.value, GeminiQuotaReached)


def test_missing_key_is_a_clear_error():
    settings = Settings(_env_file=None, gemini_api_key=SecretStr(""))

    with pytest.raises(GeminiError, match="not set up"):
        asyncio.run(create_roast(FACTS, "honest", GeminiClient(settings)))


# --- Validating and retrying ---


def test_retries_once_when_too_little_survives():
    fake = FakeGemini(make_roast(MADE_UP, MADE_UP, NO_BIO), GOOD)

    roast, _ = run(fake)

    assert roast.roast == GOOD.roast
    retry_prompt = fake.calls[1][1]
    assert "40 open bugs" in retry_prompt
    assert "The number 40 is not in the cited facts." in retry_prompt


def test_made_up_claims_never_come_back_even_if_the_retry_repeats_them():
    bad = make_roast(MADE_UP, MADE_UP, NO_BIO)
    fake = FakeGemini(bad, bad)

    roast, _ = run(fake)

    assert roast.roast == [NO_BIO]
    assert len(fake.calls) == 2


def test_a_failed_retry_keeps_the_first_answer():
    unavailable = ModelUnavailable(503)
    fake = FakeGemini(make_roast(NO_BIO), unavailable, unavailable)

    assert run(fake)[0].roast == [NO_BIO]


def test_retry_starts_with_the_model_that_worked():
    fake = FakeGemini(ModelUnavailable(503), make_roast(NO_BIO), GOOD)

    run(fake)

    assert fake.models == ["main", "backup", "backup"]


def test_no_usable_roast_is_an_error():
    with pytest.raises(GeminiError):
        run(FakeGemini(make_roast(MADE_UP), make_roast(MADE_UP)))


# --- Ready-made fixes ---


def test_fixes_are_topped_up_to_five():
    roast, _ = run(FakeGemini(GOOD))

    assert len(roast.fixes) == 5
    assert len({fix.title for fix in roast.fixes}) == 5


def test_every_ready_made_fix_passes_validation():
    fixes = add_missing_fixes([], FACTS, wanted=len(FIXES))
    assert len(fixes) == len(FIXES)

    for fix in fixes:
        draft = Roast(recruiter_view=[], roast=[], fixes=[fix], repo_feedback=[])
        assert validate_roast(draft, FACTS)[1] == []


def test_ready_made_fixes_skip_what_is_already_good():
    good = [Fact(id="F1", kind="bio", repo=None, tone="good", text="Has a bio")]

    assert add_missing_fixes([], good, wanted=5) == []


# --- Prompt ---


@pytest.mark.parametrize("tone", TONES)
def test_every_tone_builds_a_prompt(tone):
    prompt = build_system_prompt(tone, FACTS)

    assert TONES[tone] in prompt
    assert "{" not in prompt
