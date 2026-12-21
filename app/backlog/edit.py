from app.backlog.graph import build_statement, check_story
from app.backlog.schemas import Story, TechItem

STORY_FIELDS = {
    "title", "persona", "goal", "benefit", "acceptance_criteria", "sub_tasks",
    "story_points", "priority", "justification", "source_requirements",
}
TECH_FIELDS = {"title", "description", "story_points", "priority", "justification"}
EPIC_FIELDS = {"title", "description"}


def _flags(story: dict, profile: dict) -> list[str]:
    valid = {r["id"] for r in profile["requirements"]}
    personas = {p["name"].strip().lower() for p in profile["personas"]}
    problems, warnings = check_story(story, valid, personas)
    return [f"problem: {x}" for x in problems] + [f"warning: {x}" for x in warnings]


def set_status(data: dict, item_id: str, status: str) -> tuple[int, list[str]]:
    """Change le statut d'un item (ou de tout un épic). Une story avec un « problem »
    ne peut pas être approuvée : elle est ignorée et listée dans skipped."""
    changed, skipped = 0, []

    def apply(item: dict) -> None:
        nonlocal changed
        blocked = status == "approved" and any(
            f.startswith("problem") for f in item.get("flags", [])
        )
        if blocked:
            skipped.append(item["id"])
        else:
            item["status"] = status
            changed += 1

    for epic in data["epics"]:
        if epic["id"] == item_id:
            for item in epic["stories"] + epic["technical_items"]:
                apply(item)
            return changed, skipped
        for item in epic["stories"] + epic["technical_items"]:
            if item["id"] == item_id:
                apply(item)
                return changed, skipped
    for item in data["spikes"]:
        if item["id"] == item_id:
            apply(item)
            return changed, skipped
    raise KeyError(item_id)


def edit_item(data: dict, profile: dict, item_id: str, fields: dict) -> dict:
    """Modifie des champs d'un item. Valide avec Pydantic (ValidationError si invalide),
    reconstruit la phrase « En tant que… » et recalcule les alertes qualité."""
    for epic in data["epics"]:
        if epic["id"] == item_id:
            for k, v in fields.items():
                if k in EPIC_FIELDS:
                    epic[k] = str(v)
            return epic
        for i, item in enumerate(epic["stories"]):
            if item["id"] == item_id:
                new = {**item, **{k: v for k, v in fields.items() if k in STORY_FIELDS}}
                new["statement"] = build_statement(
                    data["language"], new["persona"], new["goal"], new["benefit"]
                )
                story = Story(**new).model_dump()
                story["flags"] = _flags(story, profile)
                epic["stories"][i] = story
                return story
        for i, item in enumerate(epic["technical_items"]):
            if item["id"] == item_id:
                new = {**item, **{k: v for k, v in fields.items() if k in TECH_FIELDS}}
                epic["technical_items"][i] = TechItem(**new).model_dump()
                return epic["technical_items"][i]
    for i, item in enumerate(data["spikes"]):
        if item["id"] == item_id:
            new = {**item, **{k: v for k, v in fields.items() if k in TECH_FIELDS}}
            data["spikes"][i] = TechItem(**new).model_dump()
            return data["spikes"][i]
    raise KeyError(item_id)