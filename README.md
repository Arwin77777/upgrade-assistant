# Upgrade Assistant

Tells JavaScript developers what will break when they upgrade a package, with a link to the source for every claim. When the sources don't cover a question, it says "I don't know".

**Status:** early development. It lists changes, but does not answer questions yet.

So far it loads React Router's changelogs (versions 6 to 8) into Postgres, and an API lists the changes between two versions with a link to the source.

## Run it

You need Docker. From the project folder, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Then open http://127.0.0.1:8000/health. The API docs are at http://127.0.0.1:8000/docs.

To load the changelogs, keep the app running and use a second terminal:

```powershell
docker compose exec api python -m app.loader
```

It is safe to run again: it only adds what is new and removes what has changed.

Then list what is labelled as breaking between two versions:

http://127.0.0.1:8000/packages/react-router/changes?from=7.18.0&to=8.0.0&breaking_only=true

The list covers versions after `from`, up to and including `to`. A change that is not labelled as breaking can still break your app.
