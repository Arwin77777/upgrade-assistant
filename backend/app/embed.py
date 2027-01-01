"""Creates the embeddings that search needs. Run: python -m app.embed

Only changes without an embedding are sent, so it is safe to stop and run again.
"""

import os
import time

import psycopg

from app.ai import AI, AIBusy, get_ai

BATCH_SIZE = 50
MAX_WAITS = 5  # in a row, one minute each


def embed_missing(connection: psycopg.Connection, ai: AI) -> int:
    """Embed every change that has no embedding. Returns how many were done."""
    done = 0
    while True:
        rows = connection.execute(
            """
            SELECT c.id, p.name, v.version, c.section, c.text
            FROM changes c
            JOIN versions v ON v.id = c.version_id
            JOIN packages p ON p.id = v.package_id
            WHERE c.embedding IS NULL
            ORDER BY c.id
            LIMIT %s
            """,
            (BATCH_SIZE,),
        ).fetchall()
        if not rows:
            return done

        # The section often names the feature, so it is part of what we search.
        embeddings = embed_patiently(
            ai,
            [(f"{name} {version}: {section}", text) for _, name, version, section, text in rows],
        )
        for row, embedding in zip(rows, embeddings, strict=True):
            connection.execute(
                "UPDATE changes SET embedding = %s::vector WHERE id = %s",
                (str(embedding), row[0]),
            )
        done += len(rows)
        print(f"{done} changes embedded")


def embed_patiently(ai: AI, changes: list[tuple[str, str]]) -> list[list[float]]:
    """Free accounts have a limit per minute, so wait and try again."""
    for _ in range(MAX_WAITS):
        try:
            return ai.embed_changes(changes)
        except AIBusy:
            print("Limit reached, waiting one minute")
            time.sleep(60)
    return ai.embed_changes(changes)


def main() -> None:
    # Each statement is saved at once, so a failure keeps the batches already done.
    with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as connection:
        total = embed_missing(connection, get_ai())
    print(f"Finished: {total} new embeddings")


if __name__ == "__main__":
    main()
