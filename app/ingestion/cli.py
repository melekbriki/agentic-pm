import argparse
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from app.ingestion.chunker import sections_to_chunks  # noqa: E402
from app.ingestion.parsers import parse_file  # noqa: E402
from app.ingestion.store import ensure_schema, index_chunks, search  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("ingest")
    a.add_argument("path")
    a.add_argument("--project", required=True)

    q = sub.add_parser("ask")
    q.add_argument("query")
    q.add_argument("--project", required=True)
    q.add_argument("-k", type=int, default=3)

    args = ap.parse_args()
    ensure_schema()

    if args.cmd == "ingest":
        chunks = sections_to_chunks(parse_file(args.path), args.project, Path(args.path).name)
        print(index_chunks(chunks), "chunks indexés")
    else:
        for path, text, score in search(args.project, args.query, args.k):
            print(f"[{score:.2f}] {path}")
            print("    ", text[:120].replace("\n", " "))


if __name__ == "__main__":
    main()