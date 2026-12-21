import argparse

from dotenv import load_dotenv

load_dotenv()

from app.analysis.graph import run_analysis  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--lang", default="English")
    args = ap.parse_args()

    result = run_analysis(args.project, args.lang)
    p = result["profile"]

    print(f"\n=== {p['project_name']} ===")
    print("Objectifs :", *p["goals"], sep="\n  - ")
    print("Personas :", *[f"{x['name']} : {x['description']}" for x in p["personas"]], sep="\n  - ")
    print("Contraintes :", *p["constraints"], sep="\n  - ")
    print("Hors périmètre :", *p["out_of_scope"], sep="\n  - ")

    print(f"\nExigences ({len(p['requirements'])}) :")
    for r in p["requirements"]:
        print(f"  {r['id']} [{r['kind']}] {r['text']}  <- {r['section']}")

    print(f"\nProblèmes détectés ({len(p['issues'])}) :")
    for i in p["issues"]:
        print(f"  {i['id']} [{i['kind']}] {i['description']}  {i['related_requirements']}")

    print(f"\nQuestions de clarification ({len(p['questions'])}) :")
    for q in p["questions"]:
        print(f"  {q['id']} {q['question']}")
        print(f"      pourquoi : {q['why_it_matters']}")

    status = "APPROUVÉE" if result["approved"] else "NON APPROUVÉE (limite d'itérations)"
    print(f"\nRevue du Critic après {result['iteration']} passe(s) : {status}")
    for c in result["review"]["checks"]:
        print(f"  [{'OK' if c['passed'] else 'KO'}] {c['name']}")
        print(f"        {c['comment']}")

    print("\nGuides utilisés :", *result["guidelines_used"], sep="\n  - ")

    if result.get("__interrupt__"):
        print("\n(L'analyse attend les réponses du client : voir l'interface web.)")


if __name__ == "__main__":
    main()