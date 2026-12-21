from uuid import UUID

from fastapi import HTTPException

from app.db import connect


def ensure_threads_table() -> None:
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS threads (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL DEFAULT 'New conversation',
                archived BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS threads_user_idx ON threads (user_id, updated_at DESC)"
        )


def _row(r) -> dict:
    return {"id": str(r[0]), "title": r[1], "archived": r[2], "created_at": r[3].isoformat()}


def create_thread(user_id: str, title: str) -> dict:
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO threads (user_id, title) VALUES (%s, %s) "
            "RETURNING id, title, archived, created_at",
            (user_id, title),
        ).fetchone()
    return _row(row)


def list_threads(user_id: str, archived: bool = False) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, title, archived, created_at FROM threads "
            "WHERE user_id = %s AND archived = %s ORDER BY updated_at DESC",
            (user_id, archived),
        ).fetchall()
    return [_row(r) for r in rows]


def get_owned_thread(thread_id: UUID, user_id: str) -> dict:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, title, archived, created_at FROM threads WHERE id = %s AND user_id = %s",
            (thread_id, user_id),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Thread not found")
    return _row(row)


def update_thread(thread_id: UUID, user_id: str, title: str | None, archived: bool | None) -> dict:
    get_owned_thread(thread_id, user_id)
    with connect() as conn:
        row = conn.execute(
            "UPDATE threads SET title = COALESCE(%s, title), archived = COALESCE(%s, archived), "
            "updated_at = now() WHERE id = %s AND user_id = %s "
            "RETURNING id, title, archived, created_at",
            (title, archived, thread_id, user_id),
        ).fetchone()
    return _row(row)


def touch_thread(thread_id: UUID) -> None:
    with connect() as conn:
        conn.execute("UPDATE threads SET updated_at = now() WHERE id = %s", (thread_id,))