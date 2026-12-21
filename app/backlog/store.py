from psycopg.types.json import Jsonb

from app.db import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS backlogs (
    thread_id  TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,
    profile    JSONB NOT NULL,
    data       JSONB NOT NULL,
    version    INTEGER NOT NULL DEFAULT 1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def ensure_backlogs_table() -> None:
    with connect() as conn:
        conn.execute(SCHEMA)


def load(thread_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT profile, data, version FROM backlogs WHERE thread_id = %s", (thread_id,)
        ).fetchone()
    if row is None:
        return None
    return {"profile": row[0], "data": row[1], "version": row[2]}


def save(thread_id: str, user_id: str, profile: dict, data: dict) -> int:
    """Crée ou remplace le backlog d'une conversation. Retourne la version."""
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO backlogs (thread_id, user_id, profile, data)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (thread_id) DO UPDATE
               SET profile = EXCLUDED.profile, data = EXCLUDED.data,
                   version = backlogs.version + 1, updated_at = now()
            RETURNING version
            """,
            (thread_id, user_id, Jsonb(profile), Jsonb(data)),
        ).fetchone()
    return row[0]


def update(thread_id: str, data: dict) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            UPDATE backlogs SET data = %s, version = version + 1, updated_at = now()
            WHERE thread_id = %s RETURNING version
            """,
            (Jsonb(data), thread_id),
        ).fetchone()
    return row[0]