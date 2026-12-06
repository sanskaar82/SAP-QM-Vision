"""Text extraction for uploaded 8D reports (PDF, DOCX, TXT/MD)."""
import io
import re

SUPPORTED = {"pdf", "docx", "txt", "md"}


class DocumentError(Exception):
    """Raised for unsupported, unreadable or empty documents."""


def file_ext(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def extract_text(data: bytes, filename: str) -> str:
    ext = file_ext(filename)
    if ext not in SUPPORTED:
        raise DocumentError(
            f"Unsupported file format '.{ext or '?'}'. Supported formats: PDF, DOCX, TXT.")
    if not data:
        raise DocumentError("The uploaded file is empty.")
    try:
        if ext == "pdf":
            text = _pdf(data)
        elif ext == "docx":
            text = _docx(data)
        else:
            text = _txt(data)
    except DocumentError:
        raise
    except Exception as exc:  # corrupt files, encrypted PDFs, ...
        raise DocumentError(f"Could not read '{filename}': {exc}") from exc
    text = clean_text(text)
    if len(text) < 40:
        raise DocumentError(
            "No readable text was found in the document (scanned image PDFs need OCR, which is not included).")
    return text


def _pdf(data: bytes) -> str:
    try:
        import pymupdf as fitz  # PyMuPDF >= 1.24.3
    except ImportError:  # older releases
        import fitz
    with fitz.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise DocumentError("The PDF is password-protected.")
        return "\n".join(page.get_text("text") for page in doc)


def _docx(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def _txt(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    raise DocumentError("Could not decode the text file.")


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def normalize(text: str) -> str:
    """Lower-case, whitespace-collapsed form used for verbatim-quote checks and sample matching."""
    t = text.lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    t = t.replace("–", "-").replace("—", "-").replace("±", "+/-")
    return re.sub(r"\s+", " ", t).strip()


_SECTION_RE = {
    "D1": r"\bD\s?1\b", "D2": r"\bD\s?2\b", "D3": r"\bD\s?3\b", "D4": r"\bD\s?4\b",
    "D5": r"\bD\s?5\b", "D6": r"\bD\s?6\b", "D7": r"\bD\s?7\b", "D8": r"\bD\s?8\b",
}


def check_structure(text: str) -> dict:
    """Heuristic check of which D-sections are visibly present. Informational only; the LLM judges content."""
    present = {k: bool(re.search(rx, text, re.I)) for k, rx in _SECTION_RE.items()}
    return {"sections_present": present, "missing_sections": [k for k, v in present.items() if not v],
            "characters": len(text), "words": len(text.split()), "too_short": len(text) < 300}
