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

The defaults work without any `.env` file. To change them, copy `.env.example` to `.env` in the relevant folder.

## Tests

```bash
cd backend
.venv/bin/pytest
```

```bash
cd frontend
npm test
```
