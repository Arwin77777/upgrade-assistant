from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query

from app.changes import (
    UpgradeOut,
    find_changes,
    package_exists,
    parse_version,
    version_exists,
)
from app.db import get_connection

app = FastAPI(title="Upgrade Assistant")

Connection = Annotated[psycopg.Connection, Depends(get_connection)]

# Full, stable versions only, such as 7.9.6.
VERSION_PATTERN = r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$"


@app.get("/health")
def health(connection: Connection) -> dict[str, str]:
    """Report ok only if the database answers too."""
    connection.execute("SELECT 1")
    return {"status": "ok"}


@app.get("/packages/{package}/changes")
def list_changes(
    connection: Connection,
    package: str,
    from_version: Annotated[str, Query(alias="from", pattern=VERSION_PATTERN)],
    to_version: Annotated[str, Query(alias="to", pattern=VERSION_PATTERN)],
    breaking_only: bool = False,
) -> UpgradeOut:
    """List the changes after `from`, up to and including `to`."""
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

    changes = find_changes(connection, package, start, end, breaking_only)
    return UpgradeOut(
        package=package,
        from_version=from_version,
        to_version=to_version,
        total=len(changes),
        labelled_breaking=sum(change.is_breaking for change in changes),
        changes=changes,
    )
