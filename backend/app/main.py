import logging
from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints

from app.ai import AI, AIError, get_ai
from app.answer import AnswerOut, answer_question
from app.changes import (
    UpgradeOut,
    VersionNumbers,
    find_changes,
    package_exists,
    parse_version,
    version_exists,
)
from app.db import get_connection
from app.search import count_not_searchable, search_changes

logger = logging.getLogger(__name__)
app = FastAPI(title="Upgrade Assistant")

Connection = Annotated[psycopg.Connection, Depends(get_connection)]

# Full, stable versions only, such as 7.9.6.
VERSION_PATTERN = r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$"


class QuestionIn(BaseModel):
    from_version: str = Field(alias="from", pattern=VERSION_PATTERN)
    to_version: str = Field(alias="to", pattern=VERSION_PATTERN)
    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)
    ]


@app.exception_handler(AIError)
def ai_not_available(request: Request, error: AIError) -> JSONResponse:
    """Log the cause, but don't show it to visitors."""
    logger.error("%s: %r", error, error.__cause__)
    return JSONResponse(
        {"detail": "Questions can't be answered right now. Listing changes still works."}, 503
    )


@app.get("/health")
def health(connection: Connection) -> dict[str, str]:
    """Report ok only if the database answers too."""
    connection.execute("SELECT 1")
    return {"status": "ok"}


def check_upgrade(
    connection: psycopg.Connection, package: str, from_version: str, to_version: str
) -> tuple[VersionNumbers, VersionNumbers]:
    """Return both versions as numbers, or stop with a clear error."""
    start, end = parse_version(from_version), parse_version(to_version)
    if start >= end:
        raise HTTPException(422, "'to' must be a later version than 'from'.")

    if not package_exists(connection, package):
        raise HTTPException(404, f"No data for the package {package}.")

    # Without this check, asking for a version we never loaded would return
    # a short list that looks complete.
    for version in (from_version, to_version):
        if not version_exists(connection, package, version):
            raise HTTPException(404, f"No data for {package} {version}.")
    return start, end


@app.get("/packages/{package}/changes")
def list_changes(
    connection: Connection,
    package: str,
    from_version: Annotated[str, Query(alias="from", pattern=VERSION_PATTERN)],
    to_version: Annotated[str, Query(alias="to", pattern=VERSION_PATTERN)],
    breaking_only: bool = False,
) -> UpgradeOut:
    """List the changes after `from`, up to and including `to`."""
    start, end = check_upgrade(connection, package, from_version, to_version)
    changes = find_changes(connection, package, start, end, breaking_only)
    return UpgradeOut(
        package=package,
        from_version=from_version,
        to_version=to_version,
        total=len(changes),
        labelled_breaking=sum(change.is_breaking for change in changes),
        changes=changes,
    )


@app.post("/packages/{package}/answer")
def answer(
    connection: Connection,
    ai: Annotated[AI, Depends(get_ai)],
    package: str,
    body: QuestionIn,
) -> AnswerOut:
    """Answer a question about an upgrade, or say "I don't know"."""
    start, end = check_upgrade(connection, package, body.from_version, body.to_version)

    # Searching half of the changes would give answers that look complete.
    if missing := count_not_searchable(connection, package, start, end):
        raise AIError(f"{missing} changes have no embedding: run python -m app.embed")

    question_embedding = ai.embed_question(body.question)
    changes = search_changes(connection, package, start, end, question_embedding)
    return answer_question(
        ai, package, body.from_version, body.to_version, body.question, changes
    )
