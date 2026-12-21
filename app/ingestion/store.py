import os
from functools import lru_cache

import psycopg
from langchain_huggingface import HuggingFaceEmbeddings

from .models import Chunk

SCHEMA = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    """
    CREATE TABLE IF NOT EXISTS spec_chunks (
        id BIGSERIAL PRIMARY KEY,
        project_id TEXT NOT NULL,
        source TEXT NOT NULL,
        section_path TEXT NOT NULL,
        heading TEXT NOT NULL,
        chunk_index INT NOT NULL,
        text TEXT NOT NULL,
        embedding vector(384) NOT NULL,
        tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED
    )
    """,
    "CREATE INDEX IF NOT EXISTS spec_chunks_project_idx ON spec_chunks (project_id)",
    "CREATE INDEX IF NOT EXISTS spec_chunks_tsv_idx ON spec_chunks USING gin (tsv)",
]


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"])


@lru_cache(maxsize=1)
def embedder() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(model_name=os.environ["EMBEDDING_MODEL"])


def ensure_schema() -> None:
    with connect() as conn:
        for statement in SCHEMA:
            conn.execute(statement)


def index_chunks(chunks: list[Chunk]) -> int:
    if not chunks:
        return 0
    project_id, source = chunks[0].project_id, chunks[0].source
    vectors = embedder().embed_documents([f"{c.section_path}\n{c.text}" for c in chunks])
    rows = [
        (c.project_id, c.source, c.section_path, c.heading, c.chunk_index, c.text, str(v))
        for c, v in zip(chunks, vectors)
    ]
    with connect() as conn:
        conn.execute(
            "DELETE FROM spec_chunks WHERE project_id = %s AND source = %s",
            (project_id, source),
        )
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO spec_chunks "
                "(project_id, source, section_path, heading, chunk_index, text, embedding) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                rows,
            )
    return len(rows)


def search(project_id: str, query: str, k: int = 3) -> list[tuple[str, str, float]]:
    qv = str(embedder().embed_query(query))
    with connect() as conn:
        return conn.execute(
            "SELECT section_path, text, 1 - (embedding <=> %s::vector) AS score "
            "FROM spec_chunks WHERE project_id = %s "
            "ORDER BY embedding <=> %s::vector LIMIT %s",
            (qv, project_id, qv, k),
        ).fetchall()