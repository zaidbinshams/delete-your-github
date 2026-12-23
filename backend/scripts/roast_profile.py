"""Roast one user in the terminal. Uses one or two Gemini requests.

Run from backend/: .venv/bin/python -m scripts.roast_profile octocat savage
"""

import asyncio
import logging
import sys
from typing import get_args

from app.config import settings
from app.facts import build_facts
from app.gemini import GeminiClient, GeminiError
from app.github_client import GitHubClient, GitHubError, parse_username
from app.models import Tone
from app.roaster import create_roast
from app.scoring import score_signals
from app.signals import extract_signals


async def main(text: str, tone: Tone) -> None:
    async with GitHubClient(settings) as github:
        signals = extract_signals(await github.fetch_snapshot(parse_username(text)))
    scores = score_signals(signals)
    facts = build_facts(signals, scores)
    async with GeminiClient(settings) as gemini:
        roast, model = await create_roast(facts, tone, gemini)

    print(f"\n{signals.profile.login}: {scores.overall}/100 ({tone}, by {model})")
    print("\nWHAT A RECRUITER NOTICES")
    for claim in roast.recruiter_view:
        print(f"- {claim.text} {claim.fact_ids}")
    print("\nTHE ROAST")
    for claim in roast.roast:
        print(f"- {claim.text} {claim.fact_ids}")
    print("\nFIXES")
    for number, fix in enumerate(roast.fixes, start=1):
        print(f"{number}. {fix.title} [{fix.effort}] {fix.fact_ids}")
        print(f"   Why: {fix.reason}\n   How: {fix.steps}")
    print("\nREPOS")
    for item in roast.repo_feedback:
        print(f"- {item.repo}: {item.text} {item.fact_ids}")


if __name__ == "__main__":
    tones = get_args(Tone)
    tone = sys.argv[2] if len(sys.argv) > 2 else "honest"
    if len(sys.argv) < 2 or tone not in tones:
        sys.exit(f"Usage: python -m scripts.roast_profile <username> [{'|'.join(tones)}]")
    # Show rejected claims and failed models, but not every HTTP request.
    logging.basicConfig(format="[%(name)s] %(message)s")
    logging.getLogger("app").setLevel(logging.INFO)
    try:
        asyncio.run(main(sys.argv[1], tone))
    except (GitHubError, GeminiError) as error:
        sys.exit(str(error))
