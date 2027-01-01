"""Finds the changes closest in meaning to a question, inside the version range."""

import psycopg

from app.changes import (
    CHANGE_COLUMNS,
    FROM_CHANGES,
    ChangeOut,
    VersionNumbers,
    range_values,
    to_change,
)


def search_changes(
    connection: psycopg.Connection,
    package: str,
    from_version: VersionNumbers,
    to_version: VersionNumbers,
    question_embedding: list[float],
    limit: int = 20,
) -> list[ChangeOut]:
    # <=> is the cosine distance from pgvector: 0 means the same meaning.
    rows = connection.execute(
        f"""
        SELECT {CHANGE_COLUMNS}
        {FROM_CHANGES}
        ORDER BY c.embedding <=> %(question)s::vector, c.id
        LIMIT %(limit)s
        """,
        {
            **range_values(package, from_version, to_version),
            "question": str(question_embedding),
            "limit": limit,
        },
    )
    return [to_change(row) for row in rows]


def count_not_searchable(
    connection: psycopg.Connection,
    package: str,
    from_version: VersionNumbers,
    to_version: VersionNumbers,
) -> int:
    """Changes in the range that app.embed has not processed yet."""
    row = connection.execute(
        f"SELECT count(*) AS missing {FROM_CHANGES} AND c.embedding IS NULL",
        range_values(package, from_version, to_version),
    ).fetchone()
    return row["missing"]
