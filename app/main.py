import json
import logging
import os
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

load_dotenv()

import psycopg  # noqa: E402
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from langfuse import get_client  # noqa: E402
from langfuse.langchain import CallbackHandler  # noqa: E402
from langgraph.checkpoint.postgres import PostgresSaver  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402
from psycopg_pool import ConnectionPool  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from app.analysis.graph import build_analysis_graph  # noqa: E402
from app.analysis.routes import router as analysis_router  # noqa: E402
from app.auth import (  # noqa: E402
    create_token,
    current_user,
    ensure_users_table,
    hash_password,
    verify_password,
)
from app.backlog.routes import router as backlog_router  # noqa: E402
from app.backlog.store import ensure_backlogs_table  # noqa: E402
from app.db import connect  # noqa: E402
from app.graph import build_graph  # noqa: E402
from app.ingestion.chunker import sections_to_chunks  # noqa: E402
from app.ingestion.parsers import parse_file  # noqa: E402
from app.ingestion.store import ensure_schema, index_chunks  # noqa: E402
from app.sse import sse  # noqa: E402
from app.threads import (  # noqa: E402
    create_thread,
    ensure_threads_table,
    get_owned_thread,
    list_threads,
    touch_thread,
    update_thread,
)

logger = logging.getLogger("app")

MAX_UPLOAD = 10 * 1024 * 1024
ALLOWED_EXT = {".pdf", ".docx", ".md", ".markdown", ".txt"}
STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_users_table()
    ensure_threads_table()
    ensure_schema()
    ensure_backlogs_table()
    pool = ConnectionPool(
        os.environ["DATABASE_URL"],
        max_size=10,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    pool.open()
    checkpointer = PostgresSaver(pool)
    checkpointer.setup()
    app.state.graph = build_graph(checkpointer)
    app.state.analysis_graph = build_analysis_graph(checkpointer)
    yield
    pool.close()


app = FastAPI(title="Agentic PM", lifespan=lifespan)
app.include_router(analysis_router)
app.include_router(backlog_router)


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=72)


class ThreadCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=120)


class ThreadUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    archived: bool | None = None


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/auth/register", status_code=201)
def register(c: Credentials) -> dict:
    try:
        with connect() as conn:
            row = conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s) RETURNING id",
                (c.username, hash_password(c.password)),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "Username already taken")
    return {"id": str(row[0]), "username": c.username}


@app.post("/auth/login")
def login(c: Credentials) -> dict:
    with connect() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = %s", (c.username,)
        ).fetchone()
    if not row or not verify_password(c.password, row[1]):
        raise HTTPException(401, "Invalid credentials")
    return {"access_token": create_token(str(row[0]), c.username), "token_type": "bearer"}


@app.get("/me")
def me(user: dict = Depends(current_user)) -> dict:
    return user


@app.post("/threads", status_code=201)
def new_thread(body: ThreadCreate = ThreadCreate(), user: dict = Depends(current_user)) -> dict:
    return create_thread(user["id"], body.title)


@app.get("/threads")
def threads(archived: bool = False, user: dict = Depends(current_user)) -> list[dict]:
    return list_threads(user["id"], archived)


@app.patch("/threads/{thread_id}")
def patch_thread(thread_id: UUID, body: ThreadUpdate, user: dict = Depends(current_user)) -> dict:
    return update_thread(thread_id, user["id"], body.title, body.archived)


@app.get("/threads/{thread_id}/messages")
def thread_messages(thread_id: UUID, request: Request, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    state = request.app.state.graph.get_state({"configurable": {"thread_id": str(thread_id)}})
    messages = state.values.get("messages", []) if state.values else []
    return [
        {"role": "user" if m.type == "human" else "assistant", "content": m.content}
        for m in messages
    ]


@app.post("/threads/{thread_id}/chat")
def chat(thread_id: UUID, body: ChatRequest, request: Request, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    graph = request.app.state.graph

    def event_stream():
        config = {
            "configurable": {"thread_id": str(thread_id)},
            "callbacks": [CallbackHandler()],
            "metadata": {
                "langfuse_user_id": user["id"],
                "langfuse_session_id": str(thread_id),
            },
        }
        try:
            for mode, data in graph.stream(
                {"messages": [("user", body.message)]},
                config,
                stream_mode=["messages", "updates"],
            ):
                if mode == "messages":
                    chunk, _meta = data
                    if isinstance(chunk.content, str) and chunk.content:
                        yield sse("token", {"text": chunk.content})
                elif mode == "updates":
                    for node in data:
                        yield sse("progress", {"node": node})
            touch_thread(thread_id)
            yield sse("done", {})
        except Exception:
            logger.exception("chat failed")
            yield sse("error", {"message": "Une erreur est survenue."})
        finally:
            get_client().flush()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/threads/{thread_id}/upload")
def upload_spec(
    thread_id: UUID, file: UploadFile = File(...), user: dict = Depends(current_user)
) -> dict:
    get_owned_thread(thread_id, user["id"])
    name = Path(file.filename or "document").name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(415, "Unsupported format (PDF, DOCX, Markdown or TXT)")
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "File too large (10 MB max)")
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
        tmp.write(data)
        tmp_path = tmp.name
    try:
        sections = parse_file(tmp_path)
    except Exception:
        logger.exception("parse failed")
        raise HTTPException(422, "Could not read this file")
    finally:
        os.unlink(tmp_path)
    chunks = sections_to_chunks(sections, str(thread_id), name)
    if not chunks:
        raise HTTPException(422, "No text found in this document")
    return {"source": name, "chunks": index_chunks(chunks)}


@app.get("/threads/{thread_id}/documents")
def thread_documents(thread_id: UUID, user: dict = Depends(current_user)) -> list[dict]:
    get_owned_thread(thread_id, user["id"])
    with connect() as conn:
        rows = conn.execute(
            "SELECT source, count(*) FROM spec_chunks WHERE project_id = %s "
            "GROUP BY source ORDER BY source",
            (str(thread_id),),
        ).fetchall()
    return [{"source": r[0], "chunks": r[1]} for r in rows]


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")