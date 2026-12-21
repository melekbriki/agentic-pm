import sys

from app.ingestion.chunker import sections_to_chunks
from app.ingestion.parsers import parse_file

path = sys.argv[1]
chunks = sections_to_chunks(parse_file(path), "demo", path)
print(len(chunks), "chunks")
for c in chunks[:10]:
    print(f"[{c.chunk_index}] {c.section_path}  ({len(c.text)} car.)")
    print("    ", c.text[:100].replace("\n", " "), "...")