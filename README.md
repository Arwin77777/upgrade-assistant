# Upgrade Assistant

[![CI](https://github.com/Arwin77777/upgrade-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/Arwin77777/upgrade-assistant/actions/workflows/ci.yml)

Tells JavaScript developers what will break when they upgrade a package, with a link to the source for every claim. When the sources don't cover a question, it says "I don't know".

**Status:** early development. It lists changes. Answering questions is built and tested with a fake AI, but its quality is not measured yet.

So far it loads React Router's changelogs (versions 6 to 8) and its two migration guides (6 to 7, and 7 to 8) into Postgres, and an API lists the changes between two versions with a link to the source.

## Run it

You need Docker. From the project folder, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Then open http://127.0.0.1:8000/health. The API docs are at http://127.0.0.1:8000/docs.

To load the changelogs and guides, keep the app running and use a second terminal:

```powershell
docker compose exec api python -m app.loader
```

It is safe to run again: it only adds what is new and removes what has changed.

Then list what is labelled as breaking between two versions:

http://127.0.0.1:8000/packages/react-router/changes?from=7.18.0&to=8.0.0&breaking_only=true

The list covers versions after `from`, up to and including `to`. A change that is not labelled as breaking can still break your app.

## Ask a question

This part needs a Gemini API key, which you can create for free in [Google AI Studio](https://aistudio.google.com/apikey). On the free tier, Google may use your questions to improve its products, so don't include anything private. Add the key to `.env` as `GEMINI_API_KEY`, then start the app again and prepare the search:

```powershell
docker compose up -d
docker compose exec api python -m app.embed
```

Open http://127.0.0.1:8000/docs and try `POST /packages/{package}/answer`. Every claim links to its source. If the sources don't cover the question, the answer is "I don't know".

## Run the tests

You need Python 3.13, and the database running (`docker compose up -d db`).

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend
```

The tests use a fake AI, so they need no key and cost nothing. They create their own database and delete it afterwards, so your loaded data is safe. GitHub Actions runs the same tests on every pull request.
