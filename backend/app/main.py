from typing import Annotated

import psycopg
from fastapi import Depends, FastAPI

from app.db import get_connection

app = FastAPI(title="Upgrade Assistant")

Connection = Annotated[psycopg.Connection, Depends(get_connection)]


@app.get("/health")
def health(connection: Connection) -> dict[str, str]:
    """Report ok only if the database answers too."""
    connection.execute("SELECT 1")
    return {"status": "ok"}
