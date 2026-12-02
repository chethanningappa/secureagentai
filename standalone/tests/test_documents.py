from io import BytesIO

import pytest
from docx import Document

from secureshield.documents import extract_document


def test_extracts_utf8_text_in_memory() -> None:
    assert extract_document(b"Policy POL-1", "sample.txt") == "Policy POL-1"


def test_rejects_unsupported_document_type() -> None:
    with pytest.raises(ValueError, match="Only PDF, DOCX, and TXT"):
        extract_document(b"data", "sample.csv")


def test_rejects_empty_text_document() -> None:
    with pytest.raises(ValueError, match="no extractable text"):
        extract_document(b"  ", "sample.txt")


def test_extracts_docx_paragraphs_and_tables() -> None:
    document = Document()
    document.add_paragraph("Policy POL-1")
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Account 1234"
    output = BytesIO()
    document.save(output)

    text = extract_document(output.getvalue(), "sample.docx")

    assert "Policy POL-1" in text
    assert "Account 1234" in text


def test_extracts_pdf_text() -> None:
    content = b"BT /F1 12 Tf 72 720 Td (Policy POL-1) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref_offset = len(pdf)
    pdf.extend(b"xref\n0 6\n0000000000 65535 f \n")
    pdf.extend(b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:]))
    pdf.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF".encode())

    assert "Policy POL-1" in extract_document(bytes(pdf), "sample.pdf")