import argparse
import json
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app.backlog.graph import run_backlog  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("profile_json")
    ap.add_argument("--lang", default="English")
    args = ap.parse_args()

    profile = json.loads(Path(args.profile_json).read_text(encoding="utf-8-sig"))
    b = run_backlog(profile, args.lang)["backlog"]

    out = Path("data/outputs")
    out.mkdir(parents=True, exist_ok=True)
    (out / "backlog.json").write_text(json.dumps(b, ensure_ascii=False, indent=2), encoding="utf-8")

    covered: set[str] = set()
    n_stories = n_flagged = 0
    priorities: Counter = Counter()
    for epic in b["epics"]:
        print(f"\n{epic['id']} {epic['title']}  <- {epic['source_requirements']}")
        for s in epic["stories"]:
            n_stories += 1
            priorities[s["priority"]] += 1
            covered.update(s["source_requirements"])
            neg = sum(1 for c in s["acceptance_criteria"] if c["kind"] == "negative")
            print(f"  {s['id']} [{s['story_points']} pts | {s['priority']}] {s['statement']}")
            print(
                f"      critères : {len(s['acceptance_criteria'])} (négatifs : {neg})"
                f" | sources : {s['source_requirements']} | sections : {s['sections']}"
            )
            print(f"      justification : {s['justification']}")
            for flag in s["flags"]:
                print(f"      ! {flag}")
            n_flagged += 1 if any(f.startswith("problem") for f in s["flags"]) else 0
        for t in epic["technical_items"]:
            covered.update(t["source_requirements"])
            print(f"  {t['id']} [enabler | {t['story_points']} pts] {t['title']}")

    for t in b["spikes"]:
        print(f"\n{t['id']} [spike | {t['story_points']} pts] {t['title']}  <- issues {t['issue_ids']}")
        print(f"      question : {t['description']}")

    all_reqs = {r["id"] for r in profile["requirements"]}
    print(f"\nStories : {n_stories} | avec problème restant : {n_flagged}")
    print("Priorités :", dict(priorities))
    print(f"Exigences couvertes : {len(covered & all_reqs)}/{len(all_reqs)}")
    uncovered = sorted(all_reqs - covered)
    if uncovered:
        print("Exigences NON couvertes :", uncovered)
    print("\nGuides utilisés :", *b["guidelines_used"], sep="\n  - ")
    print("\nBacklog complet enregistré dans data\\outputs\\backlog.json")


if __name__ == "__main__":
    main()