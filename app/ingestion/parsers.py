import re
from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

NUMBERED_HEADING = re.compile(r"^(\d+(?:\.\d+)*)[.)]?\s+([A-ZÀ-ÖØ-Þ][^\n]{2,80})$")


class _Builder:
    """Accumule les sections : [{"level", "heading", "lines"}]."""

    def __init__(self) -> None:
        self.sections = [{"level": 0, "heading": "Introduction", "lines": []}]

    def heading(self, level: int, title: str) -> None:
        self.sections.append({"level": level, "heading": title.strip(), "lines": []})

    def line(self, text: str) -> None:
        if text.strip():
            self.sections[-1]["lines"].append(text.strip())

    def result(self) -> list[dict]:
        return self.sections


def parse_markdown(text: str) -> list[dict]:
    b = _Builder()
    in_code = False
    for raw in text.splitlines():
        if raw.strip().startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{1,6})\s+(.*)$", raw)
        if m:
            b.heading(len(m.group(1)), m.group(2))
        else:
            b.line(raw)
    return b.result()


def parse_docx(path: str) -> list[dict]:
    doc = Document(path)
    b = _Builder()
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            p = Paragraph(child, doc)
            style = p.style.name if p.style is not None else ""
            m = re.match(r"Heading (\d)", style or "")
            if m:
                b.heading(int(m.group(1)), p.text)
            else:
                b.line(("- " if "List" in (style or "") else "") + p.text)
        elif child.tag.endswith("}tbl"):
            table = Table(child, doc)
            for row in table.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                b.line(" | ".join(cells))
    return b.result()


def parse_pdf(path: str) -> list[dict]:
    """Un PDF n'a pas de vraie structure : on détecte les titres numérotés (1., 4.2...)."""
    reader = PdfReader(path)
    b = _Builder()
    for page in reader.pages:
        for line in (page.extract_text() or "").splitlines():
            m = NUMBERED_HEADING.match(line.strip())
            if m:
                b.heading(m.group(1).count(".") + 1, line)
            else:
                b.line(line)
    return b.result()


def parse_file(path: str) -> list[dict]:
    ext = Path(path).suffix.lower()
    if ext == ".docx":
        return parse_docx(path)
    if ext in (".md", ".markdown", ".txt"):
        return parse_markdown(Path(path).read_text(encoding="utf-8"))
    if ext == ".pdf":
        return parse_pdf(path)
    raise ValueError(f"Format non supporté : {ext}")