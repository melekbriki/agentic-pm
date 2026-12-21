from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from app.auth import current_user
from app.backlog import edit, store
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


# --- À ADAPTER : copie exactement les appels de app/analysis/routes.py ---
def _owned(thread_id: str, user) -> None:
    """Lève 404 si la conversation n'appartient pas à l'utilisateur."""
    get_owned_thread(thread_id, user["id"])


def _uid(user) -> str:
    return str(user["id"])
# -------------------------------------------------------------------------


class GenerateBody(BaseModel):
    language: Literal["English", "French"] = "French"


class ItemPatch(BaseModel):
    status: Literal["pending", "approved", "rejected"] | None = None
    fields: dict = Field(default_factory=dict)


def _final_profile(request: Request, thread_id: str) -> dict | None:
    graph = request.app.state.analysis_graph
    snap = graph.get_state({"configurable": {"thread_id": f"analysis:{thread_id}"}})
    values = snap.values or {}
    profile = values.get("final_profile") or values.get("profile")
    if hasattr(profile, "model_dump"):
        profile = profile.model_dump()
    return profile


@router.get("")
def get_backlog(thread_id: str, user=Depends(current_user)):
    _owned(thread_id, user)
    row = store.load(thread_id)
    if row is None:
        return {"status": "none"}
    return {"status": "ready", "version": row["version"], "backlog": row["data"]}


@router.post("/generate")
def generate(thread_id: str, body: GenerateBody, request: Request, user=Depends(current_user)):
    _owned(thread_id, user)
    profile = _final_profile(request, thread_id)
    if not profile:
        raise HTTPException(400, "Lance d'abord l'analyse de cette conversation.")
    uid = _uid(user)

    def stream():
        try:
            backlog = None
            yield sse("progress", {"step": "Démarrage"})
            for node, update in stream_backlog(profile, body.language, uid, f"backlog:{thread_id}"):
                yield sse("progress", {"step": STEP_LABELS.get(node, node)})
                if node == "assemble":
                    backlog = update["backlog"]
            if backlog is None:
                raise RuntimeError("Le backlog n'a pas été produit.")
            version = store.save(thread_id, uid, profile, backlog)
            yield sse("done", {"version": version, "backlog": backlog})
        except Exception as e:  # noqa: BLE001
            yield sse("error", {"message": str(e)})

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.patch("/items/{item_id}")
def patch_item(thread_id: str, item_id: str, body: ItemPatch, user=Depends(current_user)):
    _owned(thread_id, user)
    row = store.load(thread_id)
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
    version = store.update(thread_id, data)
    return {"version": version, "backlog": data, "skipped": skipped}