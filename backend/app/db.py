import os
from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row


def get_connection() -> Iterator[psycopg.Connection]:
    """Give one request its own connection, and close it afterwards."""
    with psycopg.connect(
        os.environ["DATABASE_URL"], row_factory=dict_row, connect_timeout=5
    ) as connection:
        yield connection
