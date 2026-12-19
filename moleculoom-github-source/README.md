# Moleculoom

Moleculoom is a responsive pharmacy-learning workspace built with React, Vite, and FastAPI.

## Features

- AI pharmacy tutor and study-note generation using supported Gemini and GPT models through the server-side Manus AI service
- PDF text extraction for study-note generation
- Quizzes, study planning, saved chats, and account-scoped workspace persistence
- FDA drug-label lookups through openFDA and compound data through PubChem
- Manus OAuth sign-in and a MySQL-compatible account/workspace database

This is an educational study aid, not a clinical decision system or medical advice.

## Requirements

- Node.js 20 or later
- Python 3.11 or later
- A MySQL-compatible database
- A Manus Webdev runtime/project configured for OAuth and the managed AI service

The app depends on Manus runtime services for sign-in/session validation and server-side AI. A plain GitHub clone does not provide those services by itself. Do not commit credentials or put server keys in frontend variables.

## Local development

Install frontend and backend dependencies:

```bash
npm ci
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
```

Configure these server-side environment variables through the runtime's secret manager (or a local, untracked `.env`):

- `DATABASE_URL` — MySQL-compatible connection URL
- `MANUS_PROJECT_ID` and `MANUS_JWT_SECRET` — project session validation
- `MANUS_OAUTH_API_URL` and `MANUS_OAUTH_PORTAL_URL` — Manus sign-in integration
- `MANUS_API_URL` and `MANUS_API_KEY` — managed AI service

`.env.example` is intentionally only a reminder; it contains no credentials. Never commit a populated `.env` file.

Apply database migrations after configuring `DATABASE_URL`:

```bash
python scripts/migrate.py
```

Start the backend and frontend in separate terminals:

```bash
uvicorn app.main:app --reload --port 8000
npm run dev
```

Vite runs on port 5173 and proxies `/api` to FastAPI on port 8000. OAuth callback configuration must match the active runtime and allowed domain.

Build and run the frontend through FastAPI:

```bash
npm run build
uvicorn app.main:app --host 0.0.0.0 --port 3000
```

Health check: `/api/health`.

## Upload this source to GitHub

Extract this ZIP, open a terminal in the extracted `moleculoom-github-source` folder, then create a repository on GitHub and run:

```bash
git init
git add .
git commit -m "Add Moleculoom source"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

Replace the remote URL with your repository URL. Alternatively, use GitHub Desktop and choose the extracted folder as an existing repository. GitHub stores the project files; it does not automatically configure Manus sign-in, the database, secrets, or the AI service.
