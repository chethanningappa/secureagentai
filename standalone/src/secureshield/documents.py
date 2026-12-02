"""Bounded in-memory text extraction for supported document uploads."""

from __future__ import annotations

from io import BytesIO
from pathlib import PurePath


def extract_document(data: bytes, filename: str) -> str:
    extension = PurePath(filename).suffix.lower()
    if extension == ".txt":
        text = data.decode("utf-8-sig")
    elif extension == ".pdf":
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
    elif extension == ".docx":
        from docx import Document

        document = Document(BytesIO(data))
        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        for table in document.tables:
            text += "\n" + "\n".join(" | ".join(cell.text for cell in row.cells) for row in table.rows)
    else:
        raise ValueError("Only PDF, DOCX, and TXT files are supported")
    if not text.strip():
        raise ValueError("The document contains no extractable text")
    return text