# Upgrade Assistant

Tells JavaScript developers what will break when they upgrade a package, with a link to the source for every claim. When the sources don't cover a question, it says "I don't know".

**Status:** early development. It does not answer questions yet.

The first goal is to load React Router's changelog into Postgres and list the changes between two versions through an API.

## Run it

You need Docker. From the project folder, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Then open http://localhost:8000/health. The API docs are at http://localhost:8000/docs.
