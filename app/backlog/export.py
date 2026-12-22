import copy
import csv
import io
import json

LABELS = {
    "French": {
        "title": "Backlog produit", "reqs": "Exigences", "sections": "Sections",
        "criteria": "Critères d'acceptation", "given": "Étant donné", "when": "quand",
        "then": "alors", "negative": "Cas négatif", "tasks": "Sous-tâches",
        "justification": "Justification", "spikes": "Spikes", "tech": "Éléments techniques",
        "pts": "pts",
        "status": {"pending": "à valider", "approved": "approuvé", "rejected": "rejeté"},
    },
    "English": {
        "title": "Product backlog", "reqs": "Requirements", "sections": "Sections",
        "criteria": "Acceptance criteria", "given": "Given", "when": "when",
        "then": "then", "negative": "Negative case", "tasks": "Sub-tasks",
        "justification": "Justification", "spikes": "Spikes", "tech": "Technical items",
        "pts": "pts",
        "status": {"pending": "pending", "approved": "approved", "rejected": "rejected"},
    },
}


def _t(x) -> str:
    """Texte sur une seule ligne."""
    return " ".join(str(x).split())


def only_approved(data: dict) -> dict:
    d = copy.deepcopy(data)
    for e in d["epics"]:
        e["stories"] = [s for s in e["stories"] if s["status"] == "approved"]
        e["technical_items"] = [t for t in e["technical_items"] if t["status"] == "approved"]
    d["epics"] = [e for e in d["epics"] if e["stories"] or e["technical_items"]]
    d["spikes"] = [s for s in d["spikes"] if s["status"] == "approved"]
    return d


def _criteria_lines(story: dict, L: dict) -> list[str]:
    lines = []
    for c in story["acceptance_criteria"]:
        tag = f"{L['negative']} — " if c["kind"] == "negative" else ""
        lines.append(
            f"{tag}{L['given']} {_t(c['given'])}, {L['when']} {_t(c['when'])}, {L['then']} {_t(c['then'])}"
        )
    return lines


def to_markdown(data: dict) -> str:
    L = LABELS.get(data["language"], LABELS["English"])
    st = L["status"]
    out = [f"# {L['title']} — {data['project_name']}", ""]
    for e in data["epics"]:
        out += [f"## {e['id']} — {_t(e['title'])}", ""]
        if e["description"]:
            out += [_t(e["description"]), ""]
        out += [f"*{L['reqs']} : {', '.join(e['source_requirements'])}*", ""]
        for s in e["stories"]:
            out += [
                f"### {s['id']} — {_t(s['title'])}",
                f"`{s['story_points']} {L['pts']}` · `{s['priority']}` · `{st[s['status']]}`",
                "",
                f"> {_t(s['statement'])}",
                "",
                f"**{L['criteria']}**",
                "",
            ]
            out += [f"- {line}" for line in _criteria_lines(s, L)]
            if s["sub_tasks"]:
                out += ["", f"**{L['tasks']}**", ""]
                out += [f"- {_t(t)}" for t in s["sub_tasks"]]
            out += [
                "",
                f"*{L['reqs']} : {', '.join(s['source_requirements'])} · "
                f"{L['sections']} : {' ; '.join(s['sections'])}*",
                f"*{L['justification']} : {_t(s['justification'])}*",
                "",
            ]
        if e["technical_items"]:
            out += [f"#### {L['tech']}", ""]
            for t in e["technical_items"]:
                out.append(
                    f"- **{t['id']}** — {_t(t['title'])} "
                    f"(`{t['story_points']} {L['pts']}` · `{t['priority']}` · `{st[t['status']]}`)"
                )
            out.append("")
    if data["spikes"]:
        out += [f"## {L['spikes']}", ""]
        for t in data["spikes"]:
            out += [
                f"### {t['id']} — {_t(t['title'])}",
                f"`{t['story_points']} {L['pts']}` · `{st[t['status']]}`",
                "",
                _t(t["description"]),
                "",
            ]
    return "\n".join(out)


def to_csv(data: dict) -> bytes:
    L = LABELS.get(data["language"], LABELS["English"])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "id", "type", "epic", "title", "statement", "persona", "goal", "benefit",
        "story_points", "priority", "status", "acceptance_criteria", "sub_tasks",
        "source_requirements", "sections", "justification", "flags",
    ])
    for e in data["epics"]:
        for s in e["stories"]:
            w.writerow([
                s["id"], "story", e["id"], s["title"], s["statement"], s["persona"], s["goal"],
                s["benefit"], s["story_points"], s["priority"], s["status"],
                " | ".join(_criteria_lines(s, L)), " | ".join(s["sub_tasks"]),
                ", ".join(s["source_requirements"]), " ; ".join(s["sections"]),
                s["justification"], " | ".join(s.get("flags", [])),
            ])
        for t in e["technical_items"]:
            w.writerow([
                t["id"], "enabler", e["id"], t["title"], "", "", "", "", t["story_points"],
                t["priority"], t["status"], "", "", ", ".join(t["source_requirements"]),
                " ; ".join(t["sections"]), t["justification"], "",
            ])
    for t in data["spikes"]:
        w.writerow([
            t["id"], "spike", "", t["title"], t["description"], "", "", "", t["story_points"],
            t["priority"], t["status"], "", "", ", ".join(t["source_requirements"]),
            " ; ".join(t["sections"]), "", "",
        ])
    return buf.getvalue().encode("utf-8-sig")  # BOM : Excel lit bien les accents


def render(data: dict, fmt: str) -> tuple[bytes, str, str]:
    """Retourne (contenu, type MIME, extension)."""
    if fmt == "json":
        return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8"), "application/json", "json"
    if fmt == "csv":
        return to_csv(data), "text/csv; charset=utf-8", "csv"
    return to_markdown(data).encode("utf-8"), "text/markdown; charset=utf-8", "md"