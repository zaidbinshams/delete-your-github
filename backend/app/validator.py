"""Checks every claim the LLM makes against the facts, and drops unsupported ones.

A claim survives only if:
1. it cites facts, and every cited fact exists
2. every repo it names is covered by a cited fact, and so is anything in `backticks`
3. every number and month in it appears in a cited fact
4. every topic it mentions (tests, license, stars, ...) has a cited fact on that topic
5. it doesn't contradict its own facts ("no tests" while citing test files)
6. it contains no web address that isn't in a cited fact

These are text checks, so they can't judge every nuance of wording. When in
doubt they reject: a missing joke is better than a made-up one.
"""

import re

from app.models import Fact, Rejection, Roast

MAX_FIXES = 5
MAX_TEXT_LENGTH = 500

BACKTICKED = re.compile(r"`([^`]+)`")
URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# Not after a letter, so names such as "CC0" and "HTML5" are not numbers.
NUMBER = re.compile(r"(?<![A-Za-z\d])\d[\d,]*(?:\.\d+)?")
MONTH = re.compile(
    r"\b(January|February|April|June|July|August|September|October|November|December)\b"
    # "March" and "May" are also ordinary words, so they need a date-like context.
    r"|(?:\b(?:in|since|until|of|last)\s+)(March|May)\b|\b(March|May)(?=\s+\d)"
)
# "one" is missing on purpose: it is rarely a count ("the one with...").
NUMBER_WORDS = {
    word: value
    for value, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve".split(), start=2
    )
} | {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "ninety": 90}
# Vague amounts need a cited number that is at least this large.
VAGUE_AMOUNTS = {"dozen": 12, "hundred": 100, "thousand": 1000, "million": 1_000_000}

README_KINDS = {
    "readme", "readme_setup", "readme_image", "readme_template", "profile_readme",
}
# Words that make a statement about a topic -> kinds of fact that can support it.
TOPICS = {
    r"tests?|tested|untested|testing": {"tests"},
    r"ci|ci/cd|github actions|pipelines?": {"ci"},
    r"licen[sc]e[sd]?|unlicensed": {"license"},
    r"readmes?": README_KINDS,
    r"screenshots?|images?|gifs?": {"readme_image"},
    r"stars?|stargazers?": {"stars"},
    r"bio": {"bio"},
    r"commits?|committed": {"commits"},
    r"forks?|forked": {"forks", "repos"},
    r"demos?|live (?:link|site|version)s?|deployed": {"live_link"},
    r"topics?|tags?": {"topics"},
    r"descriptions?": {"description"},
    # An account's age says nothing about activity; only commits do.
    r"(?:in)?active (?:for|since|over)": {"commits"},
    # We only know whether test files exist, so nothing can support this one.
    r"(?:code |test )?coverage": set(),
}
# "no tests", "without any tests", "doesn't have tests"
DENIES = (
    r"(?:\b(?:no|zero|without|missing|lacks?|lacking)\b|(?:n't|\bnot|\bnever)\s+have\b)"
    r"(?:\W+\w+)?\W+"
)
# "has tests", "includes a license"
ASSERTS = r"\b(?:has|includes)\b(?:\W+(?!(?:no|zero|not|0)\b)\w+)?\W+"
NEGATIVE = re.compile(r"\b(?:not|none|no|zero|0|never|neither)\b", re.IGNORECASE)
# Signs that a sentence is about the whole profile, even if it also names a repo.
WHOLE_PROFILE = re.compile(r"\b(?:of|repos|profile|across|overall)\b", re.IGNORECASE)


def validate_roast(draft: Roast, facts: list[Fact]) -> tuple[Roast, list[Rejection]]:
    """Return the roast without its unsupported parts, plus what was removed."""
    checker = _Checker(facts)
    rejections: list[Rejection] = []

    def keep(section: str, items: list, find_problem) -> list:
        kept = []
        for item in items:
            problem = find_problem(item)
            if problem is None:
                kept.append(item)
            else:
                text = item.title if section == "fixes" else item.text
                rejections.append(Rejection(section=section, text=text, reason=problem))
        return kept

    roast = Roast(
        recruiter_view=keep(
            "recruiter_view",
            draft.recruiter_view,
            lambda claim: checker.claim_problem(claim.text, claim.fact_ids),
        ),
        roast=keep(
            "roast",
            draft.roast,
            lambda claim: checker.claim_problem(claim.text, claim.fact_ids),
        ),
        fixes=keep("fixes", draft.fixes, checker.fix_problem)[:MAX_FIXES],
        repo_feedback=keep(
            "repo_feedback",
            draft.repo_feedback,
            lambda item: checker.claim_problem(item.text, item.fact_ids, item.repo),
        ),
    )
    return roast, rejections


class _Checker:
    """Each `..._problem` method returns why the text is rejected, or None if it's fine."""

    def __init__(self, facts: list[Fact]):
        self._facts = {fact.id: fact for fact in facts}
        self._repos = {fact.repo for fact in facts if fact.repo}

    def claim_problem(
        self, text: str, fact_ids: list[str], repo: str | None = None
    ) -> str | None:
        """Check a claim. `repo` is set when the claim must be about that repo."""
        if not text.strip():
            return "The text is empty."
        if len(text) > MAX_TEXT_LENGTH:
            return f"The text is longer than {MAX_TEXT_LENGTH} characters."
        if not fact_ids:
            return "It cites no facts."
        unknown = [fact_id for fact_id in fact_ids if fact_id not in self._facts]
        if unknown:
            return f"It cites facts that don't exist: {', '.join(unknown)}."
        cited = [self._facts[fact_id] for fact_id in fact_ids]

        if repo is not None:
            problem = self._repo_problem(repo, cited)
            if problem:
                return problem
        return (
            self._name_problem(text, cited)
            or _url_problem(text, cited)
            or _number_problem(text, cited)
            or _month_problem(text, cited)
            or _topic_problem(text, cited, repo)
        )

    def fix_problem(self, fix) -> str | None:
        # The title and reason are claims about the profile, so they get every check.
        problem = self.claim_problem(f"{fix.title}. {fix.reason}", fix.fact_ids, fix.repo)
        if problem:
            return problem
        cited = [self._facts[fact_id] for fact_id in fix.fact_ids]
        if all(fact.tone == "good" for fact in cited):
            return "It fixes something the facts say is already good."
        title = _without_names(fix.title, cited)
        for words, kinds in TOPICS.items():
            relevant = [fact for fact in cited if fact.kind in kinds]
            if _mentions(words, title) and relevant and _all_good(relevant):
                return "It fixes something the facts say is already good."
        # Steps are advice, so numbers are fine, but they must stay on this repo.
        if len(fix.steps) > MAX_TEXT_LENGTH:
            return f"The steps are longer than {MAX_TEXT_LENGTH} characters."
        return _url_problem(fix.steps, cited) or self._plain_name_problem(fix.steps, cited)

    def _repo_problem(self, repo: str, cited: list[Fact]) -> str | None:
        if repo not in self._repos:
            return f"{repo} is not one of the analyzed repos."
        if not any(fact.repo == repo for fact in cited):
            return f"It is about {repo} but cites no fact about it."
        if any(fact.repo not in (repo, None) for fact in cited):
            return f"It is about {repo} but cites facts about another repo."
        return None

    def _name_problem(self, text: str, cited: list[Fact]) -> str | None:
        evidence = " ".join(fact.text for fact in cited).lower()
        cited_repos = {fact.repo.lower() for fact in cited if fact.repo}
        repos = {repo.lower() for repo in self._repos}
        for name in BACKTICKED.findall(text):
            name = name.strip().lower()
            is_known = (
                name in cited_repos if name in repos else _contains_name(name, evidence)
            )
            if not is_known:
                return f"It names `{name}`, which is not in the cited facts."
        return self._plain_name_problem(text, cited)

    def _plain_name_problem(self, text: str, cited: list[Fact]) -> str | None:
        """Catch repo names written without backticks, if they are distinctive."""
        cited_repos = {fact.repo for fact in cited}
        for repo in self._repos - cited_repos:
            if repo and _is_distinctive(repo) and _contains_name(repo, text):
                return f"It mentions {repo} but cites no fact about it."
        return None


def _url_problem(text: str, cited: list[Fact]) -> str | None:
    evidence = " ".join(fact.text for fact in cited)
    for url in URL.findall(text):
        if url.rstrip(".,;:!?)`") not in evidence:
            return "It contains a web address that is not in the cited facts."
    return None


def _number_problem(text: str, cited: list[Fact]) -> str | None:
    known = {_to_number(n) for fact in cited for n in NUMBER.findall(fact.text)}
    evidence_words = {w for f in cited for w in re.findall(r"[a-z]+", f.text.lower())}
    # A year is not an amount: "March 2024" must not support "a thousand commits".
    amounts = [
        _to_number(n)
        for fact in cited
        for n in NUMBER.findall(re.sub(r"\b[A-Z][a-z]+ \d{4}\b", "", fact.text))
    ]
    text = _without_names(text, cited)
    for number in NUMBER.findall(text):
        if _to_number(number) not in known:
            return f"The number {number} is not in the cited facts."
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in evidence_words:
            continue
        if word in NUMBER_WORDS and NUMBER_WORDS[word] not in known:
            return f'The number "{word}" is not in the cited facts.'
        minimum = VAGUE_AMOUNTS.get(word.removesuffix("s"))
        if minimum and max(amounts, default=0) < minimum:
            return f'The amount "{word}" is not supported by the cited facts.'
    return None


def _month_problem(text: str, cited: list[Fact]) -> str | None:
    evidence = " ".join(fact.text for fact in cited)
    for groups in MONTH.findall(text):
        month = "".join(groups)
        if month not in evidence:
            return f"The month {month} is not in the cited facts."
    return None


def _topic_problem(text: str, cited: list[Fact], repo: str | None) -> str | None:
    if repo is None and not WHOLE_PROFILE.search(text):
        named = {f.repo for f in cited if f.repo and _contains_name(f.repo, text)}
    else:
        named = {repo} if repo else set()

    text = _without_names(text, cited)
    # "No commits since March" doesn't say there are no commits.
    text = re.sub(r"\bno (?=(?:new )?commits? (?:since|after|in)\b)", "", text, flags=re.I)
    if any(fact.kind == "score" for fact in cited):
        # The name of a score category, not a statement about a README.
        text = re.sub("README quality", " ", text, flags=re.IGNORECASE)
    for words, kinds in TOPICS.items():
        match = _mentions(words, text)
        if not match:
            continue
        relevant = [
            fact
            for fact in cited
            if _supports(fact, kinds) and (not named or fact.repo in named)
        ]
        if not relevant:
            return f'It mentions "{match[0]}" but cites no fact about that.'
        denies = _mentions(words, text, before=DENIES)
        if denies and kinds == README_KINDS:
            # "No README with screenshots" doesn't say there is no README.
            denies = not re.match(r"( files?)? (of|with|over)\b", text[denies.end() :])
        if denies and all(_says_present(fact, kinds) for fact in relevant):
            return f'It says there is no "{match[0]}", but the cited facts say there is.'
        asserts = _mentions(words, text, before=ASSERTS)
        if asserts and NEGATIVE.search(text[: asserts.start()]):
            asserts = None  # "not a single one has tests"
        if asserts and not denies and all(_says_absent(fact, kinds) for fact in relevant):
            return f'It says there is "{match[0]}", but the cited facts say there is not.'
    return None


def _supports(fact: Fact, kinds: set[str]) -> bool:
    if fact.kind in kinds or fact.kind == "empty":
        return True
    # Without a README there are no screenshots in it either.
    return "readme_image" in kinds and _says_absent(fact, README_KINDS)


def _says_absent(fact: Fact, kinds: set[str]) -> bool:
    """Facts such as "No bio", "todo has no tests" or "0 of 5 checked repos ..."."""
    if fact.kind == "empty":
        return True
    if kinds == README_KINDS:
        # "has a README with no image" and "0 of 5 have a README of at least 150
        # words" are about what is in the README. Only this says there is none:
        return re.search(r"\bno (profile )?README\b", fact.text, re.I) is not None
    return fact.tone == "bad" and re.search(r"\bno\b|^0 ", fact.text, re.I) is not None


def _says_present(fact: Fact, kinds: set[str]) -> bool:
    if kinds == README_KINDS:
        return not _says_absent(fact, kinds)
    # Counts such as "1 of 4 repos have tests" support both sides.
    is_partial_count = fact.repo is None and fact.tone != "good"
    return not _says_absent(fact, kinds) and not is_partial_count


# --- Helpers ---


def _mentions(words: str, text: str, before: str = "") -> re.Match | None:
    return re.search(rf"{before}\b(?:{words})\b", text, re.IGNORECASE)


def _is_distinctive(name: str) -> bool:
    """A repo called "notes" or "test" would match ordinary words, "todo-app" won't."""
    return re.search(r"[-_.\d]|[a-z][A-Z]", name) is not None


def _all_good(facts: list[Fact]) -> bool:
    return all(fact.tone == "good" for fact in facts)


def _contains_name(name: str, text: str) -> bool:
    pattern = rf"(?<![\w-]){re.escape(name)}(?![\w-])"
    return re.search(pattern, text, re.IGNORECASE) is not None


def _without_names(text: str, cited: list[Fact]) -> str:
    """Remove checked names, so `test-repo1` isn't read as a test or the number 1."""
    text = BACKTICKED.sub(" ", text)
    for repo in {f.repo for f in cited if f.repo and _is_distinctive(f.repo)}:
        text = re.sub(
            rf"(?<![\w-]){re.escape(repo)}(?![\w-])", " ", text, flags=re.IGNORECASE
        )
    return text


def _to_number(text: str) -> float:
    return float(text.replace(",", ""))
