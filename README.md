# Delete Your GitHub

Enter a GitHub username, get a recruiter-style review of the profile: a funny but useful roast plus concrete fixes.

**Status:** in development.

## Run it locally

Backend (http://localhost:8000, API docs at `/docs`):

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --reload
```

Frontend (http://localhost:5173), in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Roasts need a Gemini key: copy `backend/.env.example` to `backend/.env` and add yours. Everything else in that file is optional. Results are saved in `backend/local.db`.

## Tests

```bash
cd backend
.venv/bin/pytest
```

```bash
cd frontend
npm test
```

GitHub runs both on every push, along with a build of the Docker image.

## Deploy

See [docs/deploy.md](docs/deploy.md): the website on Cloudflare Pages and the backend on Render, both free.

## Availability

The demo uses Gemini's free tier. [Google's terms](https://ai.google.dev/gemini-api/terms) don't allow that to be offered in the EEA, Switzerland or the UK, so `frontend/functions` turns away visitors from there. To serve them, use a Gemini project with billing enabled and empty the list in that file.
