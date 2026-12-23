# Delete Your GitHub

Or fix it. Enter a GitHub username and get the profile reviewed the way a recruiter would: a roast where every line is backed by evidence, a score you can trace, and the fixes that matter most.

**[Try it live](https://deleteyourgithub.pages.dev)** or [see an example review](https://deleteyourgithub.pages.dev/r/7pookqmOhZs).

![Typing octocat, choosing Savage, and getting a score of 23, a roast with its evidence, a fixes checklist and a share link](docs/demo.gif)

*Recorded on the live site with a saved review. A new one usually takes 10 to 30 seconds.*

## What it does

- Reads a public profile and its most notable repos. No sign-in, no access to anything private.
- Scores five areas: first impression, README quality, project depth, consistency and tech signal.
- Writes the review in one of four tones: gentle, honest, savage or recruiter.
- Lists up to five fixes with the effort each one takes, plus feedback per repo.
- Gives every review a permanent link to share.

## How it avoids making things up

Language models invent details, and a roast built on invented details is just an insult. So the model never sees raw GitHub data, never sets a score, and never gets the last word.

```mermaid
flowchart LR
    A[GitHub API] --> B[Signals]
    B --> C[Scores]
    B --> D[Numbered facts]
    C --> D
    D --> E[Gemini writes,<br>citing fact numbers]
    E --> F{Validator}
    F -->|supported| G[Review]
    F -->|unsupported| H[Removed]
    H -.->|too little left:<br>one retry| E
```

1. **Code collects the facts.** Plain Python works out signals such as "has tests" or "last commit", and writes them as numbered facts: `F38: Spoon-Knife has no test files`.
2. **Unknown is not the same as missing.** If GitHub returns incomplete data, no fact is written, so nobody is criticised for something we failed to read.
3. **Code sets the scores** with a fixed rubric. The same data always gives the same score, in every tone, and each point can be traced on the page.
4. **Gemini must cite fact numbers** for every joke, fix and comment.
5. **A validator checks each claim** and removes it if:
   - it cites no facts, or facts that don't exist
   - it names a repo, number, month or link that isn't in the cited facts
   - it mentions a topic, such as tests or a license, without a fact about that topic
   - it contradicts its own evidence, such as "no tests" while citing a test file
6. **Too little left?** Gemini gets one retry with the reasons for each rejection. After that, ready-made fixes based on the facts fill the gaps.
7. **You can check it yourself.** Every claim on the page has an "Evidence" toggle.

**What this can't do:** the validator checks text, not meaning. It catches a wrong number or an invented repo, but a subtle exaggeration can still slip through. When it is unsure it rejects, so some fair jokes are lost too. The rules live in [`validator.py`](backend/app/validator.py), and [`test_validator.py`](backend/tests/test_validator.py) is full of lies it has to catch.

## How it's built

| Part | Technology |
| --- | --- |
| Website | React, TypeScript, Vite, React Router, on Cloudflare Pages |
| API | Python, FastAPI, Pydantic, in Docker on Render |
| AI | Gemini with structured output, and two fallback models |
| Database | SQLite locally, Turso (SQLite in the cloud) once deployed |
| Tests | pytest and Vitest, run by GitHub Actions on every push |

```
visitor → Cloudflare Pages ─ website
              └─ functions/api ─ region check, adds a secret
                     → Render ─ FastAPI → GitHub, Gemini, Turso
```

Some details worth a look:

- **Busy AI models:** free models are often overloaded, so requests move on to the next model and then try them all once more ([`gemini.py`](backend/app/gemini.py)).
- **Few GitHub requests:** three per repo, and fewer repos when the limit is close ([`github_client.py`](backend/app/github_client.py)).
- **Caching:** reviews are reused for 24 hours, and another tone reuses the GitHub data ([`reviewer.py`](backend/app/reviewer.py)).
- **Limits per visitor:** 10 new reviews per hour, with addresses kept in memory only ([`rate_limit.py`](backend/app/rate_limit.py)).

## Run it locally

You need Python 3.14, Node 24 and a free [Gemini API key](https://aistudio.google.com/apikey).

Start the backend (http://localhost:8000, with API docs at `/docs`):

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env    # then add your GEMINI_API_KEY
.venv/bin/uvicorn app.main:app --reload
```

Start the website (http://localhost:5173) in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

A `GITHUB_TOKEN` in `.env` is optional. It raises GitHub's limit from 60 to 5,000 requests per hour, and the number of repos analyzed from 5 to 10. [`.env.example`](backend/.env.example) explains every setting.

## Tests

No keys or network needed: GitHub and Gemini are replaced by fakes.

```bash
cd backend && .venv/bin/pytest
```

```bash
cd frontend && npm test
```

## Deploy

[docs/deploy.md](docs/deploy.md) walks through the free setup on Render, Cloudflare Pages and Turso.

## Limits and privacy

- **Regions:** the live demo uses Gemini's free tier, which [Google's terms](https://ai.google.dev/gemini-api/terms) don't allow for visitors in the EEA, Switzerland or the UK, so they are turned away. To serve them, use a Gemini project with billing enabled and empty the list in `frontend/functions`.
- **Large accounts:** only the 100 most recently pushed repos are considered, so an older hit can be missed.
- **Detection by file name:** an unusual project layout can be misread.
- **What is sent to Google:** the facts, including the bio and repo descriptions. Names, locations, websites and email addresses are left out.
- **What is saved:** each review with its public profile data. To have reviews about you removed, [open an issue](https://github.com/zaidbinshams/delete-your-github/issues).

## License

[MIT](LICENSE). Not affiliated with GitHub.
