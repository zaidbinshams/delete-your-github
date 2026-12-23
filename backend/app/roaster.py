"""Produces the final roast: ask Gemini, validate, retry once, fill the gaps."""

import logging

from app.fallback_fixes import add_missing_fixes
from app.gemini import GeminiClient, GeminiError
from app.models import Fact, Roast, Tone
from app.prompt import build_prompt, build_retry_prompt, build_system_prompt
from app.validator import MAX_FIXES, validate_roast

logger = logging.getLogger(__name__)

# With fewer valid items than this in a section, Gemini gets a second chance.
ENOUGH = {"recruiter_view": 2, "roast": 3, "fixes": 3, "repo_feedback": 1}


async def create_roast(
    facts: list[Fact], tone: Tone, gemini: GeminiClient
) -> tuple[Roast, str]:
    """Return a roast in which every claim passed validation, and the model used."""
    system_prompt = build_system_prompt(tone, facts)
    draft, model = await gemini.write_roast(system_prompt, build_prompt(facts))
    roast, rejections = validate_roast(draft, facts)
    _log_rejections(model, rejections)

    if _needs_retry(roast, facts):
        prompt = build_retry_prompt(facts, draft.model_dump_json(), rejections)
        try:
            second_draft, second_model = await gemini.write_roast(
                system_prompt, prompt, first_model=model, rounds=1
            )
        except GeminiError:
            logger.warning("The retry failed, so the first answer is used")
        else:
            second, rejections = validate_roast(second_draft, facts)
            _log_rejections(second_model, rejections)
            roast = _best_sections(roast, second)

    if not roast.roast:
        raise GeminiError("The AI gave no usable answer. Try again in a minute.")
    roast.fixes = add_missing_fixes(roast.fixes, facts, wanted=MAX_FIXES)
    return roast, model


def _needs_retry(roast: Roast, facts: list[Fact]) -> bool:
    has_repos = any(fact.repo for fact in facts)
    return any(
        len(getattr(roast, section)) < enough
        for section, enough in ENOUGH.items()
        if section != "repo_feedback" or has_repos
    )


def _best_sections(first: Roast, second: Roast) -> Roast:
    """For each section, take the answer in which more survived validation."""
    return Roast(
        **{
            section: max(getattr(first, section), getattr(second, section), key=len)
            for section in Roast.model_fields
        }
    )


def _log_rejections(model: str, rejections: list) -> None:
    for item in rejections:
        logger.info("%s: rejected %s: %s (%s)", model, item.section, item.text, item.reason)
