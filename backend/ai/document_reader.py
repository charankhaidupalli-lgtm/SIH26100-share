"""
Document Reader — Extracts text from PDF and plain-text files.

Used to preprocess uploaded tender and bidder documents before
feeding them into the AI extraction / verification pipeline.
"""

import io
import os
import re

from PyPDF2 import PdfReader


def read_pdf(file_content: bytes) -> str:
    """
    Extract text from raw PDF bytes.

    Returns the concatenated text of all pages, with page markers
    like [PAGE 1], [PAGE 2] etc. so the AI can trace requirements
    back to specific pages.
    """

    reader = PdfReader(io.BytesIO(file_content))
    pages = []

    for page_index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = text.strip()

        if text:
            pages.append(
                f"[PAGE {page_index}]\n{text}"
            )

    return "\n\n".join(pages)


def read_text(file_content: bytes) -> str:
    """Decode raw bytes as UTF-8 text."""

    try:
        return file_content.decode("utf-8")
    except UnicodeDecodeError:
        return file_content.decode("latin-1")


def read_document(filename: str, file_content: bytes) -> str:
    """
    Detect file type and extract text.

    Supports:
      - .pdf  → PyPDF2 extraction
      - .txt  → plain text decode
      - .md   → plain text decode

    Returns the extracted text string.
    Raises ValueError for unsupported file types.
    """

    _, ext = os.path.splitext(filename)
    ext = ext.lower()

    if ext == ".pdf":
        text = read_pdf(file_content)
    elif ext in (".txt", ".md"):
        text = read_text(file_content)
    else:
        raise ValueError(
            f"Unsupported file type: '{ext}'. "
            f"Supported types: .pdf, .txt, .md"
        )

    # Basic cleanup
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)

    return text.strip()
