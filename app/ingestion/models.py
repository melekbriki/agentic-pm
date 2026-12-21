from pydantic import BaseModel


class Chunk(BaseModel):
    project_id: str
    source: str
    section_path: str
    heading: str
    chunk_index: int
    text: str