# Upgrade Assistant

Tells JavaScript developers what will break when they upgrade a package, with a link to the source for every claim. When the sources don't cover a question, it says "I don't know".

**Status:** early development. It does not answer questions yet.

So far it loads React Router's changelogs (versions 6 to 8) into Postgres. Next is an API that lists the changes between two versions.

## Run it

You need Docker. From the project folder, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Then open http://localhost:8000/health. The API docs are at http://localhost:8000/docs.

To load the changelogs, keep the app running and use a second terminal:

```powershell
docker compose exec api python -m app.loader
```

It is safe to run again: it only adds what is new and removes what has changed.
