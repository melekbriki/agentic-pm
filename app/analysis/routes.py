import logging
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from langfuse import get_client
from langfuse.langchain import CallbackHandler
from langgraph.types import Command
from pydantic import BaseModel, Field

from app.auth import current_user
from app.db import connect
from app.sse import sse
from app.threads import get_owned_thread

logger = logging.getLogger("app.analysis")
router = APIRouter(prefix="/threads/{thread_id}/analysis", tags=["analysis"])


class StartRequest(BaseModel):
    language: Literal["English", "French"] = "English"


class Answer(BaseModel):
    question_id: str
    answer: str = Field(max_length=2000)


class AnswersRequest(BaseModel):
    answers: list[Answer]


def _tid(thread_id: UUID) -> str:
    return f"analysis:{thread_id}"


def _config(thread_id: UUID, user_id: str) -> dict:
    return {
        "configurable": {"thread_id": _tid(thread_id)},
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_user_id": user_id, "langfuse_session_id": str(thread_id)},
    }


def _pending_questions(snapshot) -> list | None:
    for task in snapshot.tasks:
        for it in task.interrupts:
            return it.value.get("questions", [])
    return None


def _stream(graph, graph_input, config):
    try:
        for chunk in graph.stream(graph_input, config, stream_mode="updates"):
            for node in chunk:
                if node != "__interrupt__":
                    yield sse("progress", {"node": node})
        snap = graph.get_state({"configurable": config["configurable"]})
        questions = _pending_questions(snap)
        if questions is not None:
            yield sse("questions", {"questions": questions})
        else:
            yield sse("profile", {"profile": snap.values.get("final_profile")})
        yield sse("done", {})
    except Exception:
        logger.exception("analysis failed")
        yield sse("error", {"message": "Une erreur est survenue pendant l'analyse."})
    finally:
        get_client().flush()


@router.get("")
def analysis_status(thread_id: UUID, request: Request, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    snap = request.app.state.analysis_graph.get_state({"configurable": {"thread_id": _tid(thread_id)}})
    if not snap.values:
        return {"status": "none"}
    questions = _pending_questions(snap)
    if questions is not None:
        return {"status": "waiting_for_answers", "questions": questions}
    if snap.next or not snap.values.get("final_profile"):
        return {"status": "incomplete"}
    return {
        "status": "done",
        "profile": snap.values["final_profile"],
        "answers": snap.values.get("answers", []),
    }


@router.post("/start")
def start_analysis(
    thread_id: UUID,
    request: Request,
    body: StartRequest = StartRequest(),
    user: dict = Depends(current_user),
):
    get_owned_thread(thread_id, user["id"])
    with connect() as conn:
        count = conn.execute(
            "SELECT count(*) FROM spec_chunks WHERE project_id = %s", (str(thread_id),)
        ).fetchone()[0]
    if count == 0:
        raise HTTPException(400, "Import a specification first")
    graph = request.app.state.analysis_graph
    graph_input = {"project_id": str(thread_id), "language": body.language}
    return StreamingResponse(
        _stream(graph, graph_input, _config(thread_id, user["id"])),
        media_type="text/event-stream",
    )


@router.post("/answer")
def answer_questions(
    thread_id: UUID, body: AnswersRequest, request: Request, user: dict = Depends(current_user)
):
    get_owned_thread(thread_id, user["id"])
    graph = request.app.state.analysis_graph
    snap = graph.get_state({"configurable": {"thread_id": _tid(thread_id)}})
    if _pending_questions(snap) is None:
        raise HTTPException(409, "No analysis is waiting for answers")
    resume = Command(resume=[a.model_dump() for a in body.answers])
    return StreamingResponse(
        _stream(graph, resume, _config(thread_id, user["id"])),
        media_type="text/event-stream",
    )