from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app.auth import current_user
from app.backlog import edit, export, store
from app.backlog.chat_edit import run as run_chat_edit
from app.backlog.graph import stream_backlog
from app.sse import sse
from app.threads import get_owned_thread

router = APIRouter(prefix="/threads/{thread_id}/backlog", tags=["backlog"])

STEP_LABELS = {
    "load_guidelines": "Lecture des guides Scrum",
    "plan_epics": "Regroupement en épics",
    "generate_epics": "Rédaction des stories",
    "plan_spikes": "Planification des spikes",
    "review_and_fix": "Contrôle qualité",
    "assemble": "Assemblage du backlog",
}


class GenerateBody(BaseModel):
    language: Literal["English", "French"] = "French"


class ItemPatch(BaseModel):
    status: Literal["pending", "approved", "rejected"] | None = None
    fields: dict = Field(default_factory=dict)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


def _final_profile(request: Request, tid: str) -> dict | None:
    graph = request.app.state.analysis_graph
    snap = graph.get_state({"configurable": {"thread_id": f"analysis:{tid}"}})
    values = snap.values or {}
    profile = values.get("final_profile") or values.get("profile")
    if hasattr(profile, "model_dump"):
        profile = profile.model_dump()
    return profile


@router.get("")
def get_backlog(thread_id: UUID, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    row = store.load(str(thread_id))
    if row is None:
        return {"status": "none"}
    return {"status": "ready", "version": row["version"], "backlog": row["data"]}


@router.post("/generate")
def generate(
    thread_id: UUID, body: GenerateBody, request: Request, user: dict = Depends(current_user)
):
    get_owned_thread(thread_id, user["id"])
    tid = str(thread_id)
    profile = _final_profile(request, tid)
    if not profile:
        raise HTTPException(400, "Lance d'abord l'analyse de cette conversation.")
    uid = str(user["id"])

    def stream():
        try:
            backlog = None
            yield sse("progress", {"step": "Démarrage"})
            for node, update in stream_backlog(profile, body.language, uid, f"backlog:{tid}"):
                yield sse("progress", {"step": STEP_LABELS.get(node, node)})
                if node == "assemble":
                    backlog = update["backlog"]
            if backlog is None:
                raise RuntimeError("Le backlog n'a pas été produit.")
            version = store.save(tid, uid, profile, backlog)
            yield sse("done", {"version": version, "backlog": backlog})
        except Exception as e:  # noqa: BLE001
            yield sse("error", {"message": str(e)})

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.patch("/items/{item_id}")
def patch_item(
    thread_id: UUID, item_id: str, body: ItemPatch, user: dict = Depends(current_user)
):
    get_owned_thread(thread_id, user["id"])
    tid = str(thread_id)
    row = store.load(tid)
    if row is None:
        raise HTTPException(404, "Aucun backlog pour cette conversation.")
    data, skipped = row["data"], []
    try:
        if body.fields:
            edit.edit_item(data, row["profile"], item_id, body.fields)
        if body.status:
            changed, skipped = edit.set_status(data, item_id, body.status)
            if changed == 0 and skipped:
                raise HTTPException(
                    409, f"{', '.join(skipped)} a un problème qualité : corrige-le avant d'approuver."
                )
    except KeyError:
        raise HTTPException(404, f"Élément {item_id} introuvable.")
    except ValidationError as e:
        raise HTTPException(
            422, [{"champ": list(x["loc"]), "message": x["msg"]} for x in e.errors()]
        )
    version = store.update(tid, data)
    return {"version": version, "backlog": data, "skipped": skipped}


@router.post("/chat")
def chat_edit(thread_id: UUID, body: ChatBody, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    tid = str(thread_id)
    row = store.load(tid)
    if row is None:
        raise HTTPException(404, "Aucun backlog pour cette conversation.")
    try:
        result = run_chat_edit(
            row["data"], row["profile"], body.message, str(user["id"]), f"backlog-chat:{tid}"
        )
    except RuntimeError as e:
        raise HTTPException(502, f"Le modèle n'a pas produit de modification valide : {str(e)[:300]}")
    version = store.update(tid, result["data"]) if result["changed"] else row["version"]
    return {
        "reply": result["reply"],
        "changed": result["changed"],
        "operations": result["operations"],
        "version": version,
        "backlog": result["data"],
    }


@router.post("/undo")
def undo(thread_id: UUID, user: dict = Depends(current_user)):
    get_owned_thread(thread_id, user["id"])
    res = store.undo(str(thread_id))
    if res is None:
        raise HTTPException(409, "Rien à annuler.")
    return {"version": res["version"], "backlog": res["data"]}



@router.get("/export")
def export_backlog(
    thread_id: UUID,
    fmt: Literal["json", "csv", "markdown"] = Query("markdown", alias="format"),
    approved_only: bool = False,
    user: dict = Depends(current_user),
):
    get_owned_thread(thread_id, user["id"])
    row = store.load(str(thread_id))
    if row is None:
        raise HTTPException(404, "Aucun backlog pour cette conversation.")
    data = export.only_approved(row["data"]) if approved_only else row["data"]
    content, media_type, ext = export.render(data, fmt)
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="backlog.{ext}"'},
    )