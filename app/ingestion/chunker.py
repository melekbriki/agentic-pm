from langchain_text_splitters import RecursiveCharacterTextSplitter

from .models import Chunk

splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)


def sections_to_chunks(sections: list[dict], project_id: str, source: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    stack: list[tuple[int, str]] = []
    idx = 0
    for s in sections:
        level = s["level"]
        if level > 0:
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, s["heading"]))
        path = " > ".join(h for _, h in stack) or s["heading"]
        text = "\n".join(s["lines"]).strip()
        if not text:
            continue
        for part in splitter.split_text(text):
            chunks.append(
                Chunk(
                    project_id=project_id,
                    source=source,
                    section_path=path,
                    heading=s["heading"],
                    chunk_index=idx,
                    text=part,
                )
            )
            idx += 1
    return chunks