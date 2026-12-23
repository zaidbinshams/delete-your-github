"""Ready-made fixes, used when too few of the LLM's own fixes pass validation."""

from app.models import Fact, Fix

# Fact kind -> title, steps, effort. The most valuable fix comes first.
FIXES: dict[str, tuple[str, str, str]] = {
    "readme": (
        "Write a proper README for your main repos",
        "Say what the project does, who it is for and how to run it. Start with "
        "the repo you are most proud of.",
        "medium",
    ),
    "description": (
        "Add a description to every repo",
        "Open the repo, click the gear next to About and write one plain sentence.",
        "quick",
    ),
    "bio": (
        "Write a bio",
        "Say what you build and which technologies you use, in one line.",
        "quick",
    ),
    "live_link": (
        "Link a live demo",
        "Deploy one project on a free host and put its address in the About box.",
        "medium",
    ),
    "tests": (
        "Add tests to your best repo",
        "Start with a few tests for the most important function, then build on them.",
        "medium",
    ),
    "readme_setup": (
        "Explain how to run your projects",
        "Add a Setup section with the exact commands, and try them on a fresh clone.",
        "quick",
    ),
    "profile_readme": (
        "Create a profile README",
        "Make a public repo with the same name as your username and introduce "
        "yourself in its README.",
        "quick",
    ),
    "readme_image": (
        "Show your projects in action",
        "Add a screenshot or short GIF near the top of the README.",
        "quick",
    ),
    "ci": (
        "Run checks automatically",
        "Add a GitHub Actions workflow that runs on every push.",
        "medium",
    ),
    "license": (
        "Add a license",
        "Use GitHub's license picker. MIT is a common choice for small projects.",
        "quick",
    ),
    "topics": (
        "Add topics to your repos",
        "Open the gear next to About and add the language, framework and purpose.",
        "quick",
    ),
}


def add_missing_fixes(fixes: list[Fix], facts: list[Fact], wanted: int) -> list[Fix]:
    """Top up `fixes` with ready-made ones for weak spots not covered yet."""
    kind_of = {fact.id: fact.kind for fact in facts}
    covered = {kind_of[fact_id] for fix in fixes for fact_id in fix.fact_ids}
    weak_spots = {
        fact.kind: fact for fact in facts if fact.repo is None and fact.tone == "bad"
    }
    result = list(fixes)
    for kind, (title, steps, effort) in FIXES.items():
        if len(result) >= wanted:
            break
        if kind in weak_spots and kind not in covered:
            fact = weak_spots[kind]
            result.append(
                Fix(
                    title=title,
                    reason=f"{fact.text}.",
                    steps=steps,
                    effort=effort,
                    repo=None,
                    fact_ids=[fact.id],
                )
            )
    return result
