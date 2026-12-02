"""Read a resume sent with the analysis request, without storing it.

The web app sends the resume inside the request to ``get_resume_dashboard``:
either ``{"fileName": "cv.pdf", "file": "<base64>"}`` for an uploaded file or
``{"text": "..."}`` for a pasted one. Everything here works on bytes in
memory; nothing is written to Storage or the database, so the resume is gone
when the request ends. Only the results of the analysis are saved.
"""
from __future__ import annotations

import base64
import binascii
import io
import re
import zipfile

MAX_FILE_BYTES = 5 * 1024 * 1024  # same 5 MB limit the upload page shows
MAX_TEXT_CHARS = 100_000
MAX_PDF_PAGES = 50
MAX_NAME_CHARS = 255
PASTED_NAME = "Pasted resume"

# Base64 turns every 3 bytes into 4 characters; anything longer than this
# can't decode to an allowed file, so it is refused before decoding.
_MAX_BASE64_CHARS = (MAX_FILE_BYTES + 2) // 3 * 4


class ResumeInputError(ValueError):
    """The request didn't contain a resume we can read. The message is shown to the user."""


def read_resume(payload: object) -> tuple[str, str]:
    """Return ``(display name, text)`` for the resume in ``payload``.

    Raises:
        ResumeInputError: if the payload is missing, malformed, too big, not
            a PDF or Word file, or has no text.
    """
    if not isinstance(payload, dict):
        raise ResumeInputError("Send a resume file or paste your resume.")

    if "text" in payload:
        return PASTED_NAME, _pasted_text(payload["text"])

    data = _decode_file(payload.get("file"))
    text = document_text(data)
    if not text:
        raise ResumeInputError(
            "We couldn't find any text in that file. If it's a scan, paste your resume instead."
        )
    return display_name(payload.get("fileName"), data), text


def _pasted_text(value: object) -> str:
    """Check a pasted resume and return it trimmed."""
    if not isinstance(value, str) or not value.strip():
        raise ResumeInputError("Paste your resume text.")
    text = value.strip()
    if len(text) > MAX_TEXT_CHARS:
        raise ResumeInputError("Resume text must be 100,000 characters or fewer.")
    return text


def _decode_file(value: object) -> bytes:
    """Decode the base64 file from the request, enforcing the size limit."""
    if not isinstance(value, str) or not value:
        raise ResumeInputError("Send a resume file or paste your resume.")
    if len(value) > _MAX_BASE64_CHARS:
        raise ResumeInputError("Resumes must be smaller than 5 MB.")
    try:
        data = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ResumeInputError("The file didn't arrive intact. Try uploading it again.") from error
    if not data:
        raise ResumeInputError("That file is empty.")
    if len(data) >= MAX_FILE_BYTES:
        raise ResumeInputError("Resumes must be smaller than 5 MB.")
    return data


def display_name(value: object, data: bytes) -> str:
    """A safe name to show for the file: no folders or control characters, at most 255 characters.

    Falls back to ``resume.pdf`` / ``resume.docx`` when the browser sent no name.
    """
    name = value if isinstance(value, str) else ""
    name = re.split(r"[\\/]", name)[-1]           # drop any folder part
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()[:MAX_NAME_CHARS]
    if name:
        return name
    return "resume.pdf" if data.startswith(b"%PDF-") else "resume.docx"


def document_text(data: bytes) -> str:
    """Detect PDF or Word from the file's own bytes and return its trimmed text.

    The browser's file name and type can be wrong, so the format is read from
    the file signature instead.

    Raises:
        ResumeInputError: if the file isn't a readable PDF or .docx, or its
            text is over the length limit.
    """
    if data.startswith(b"%PDF-"):
        text = _pdf_text(data)
    elif is_docx(data):
        text = _docx_text(data)
    else:
        raise ResumeInputError("Upload a PDF or Word (.docx) file.")

    text = text.strip()
    if len(text) > MAX_TEXT_CHARS:
        raise ResumeInputError("That file has more than 100,000 characters of text.")
    return text


def is_docx(data: bytes) -> bool:
    """Whether the bytes are a ZIP archive that contains a Word document."""
    if not data.startswith(b"PK"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except zipfile.BadZipFile:
        return False


def _pdf_text(data: bytes) -> str:
    """Text of every non-empty page, for PDFs of up to 50 pages."""
    # Imported here so the rest of the module (and its tests) don't need pypdf.
    from pypdf import PdfReader  # pylint: disable=import-outside-toplevel

    try:
        reader = PdfReader(io.BytesIO(data))
        pages = reader.pages
        page_count = len(pages)
    # pypdf raises many different error types for broken files.
    except Exception as error:  # pylint: disable=broad-exception-caught
        raise ResumeInputError("That PDF couldn't be read.") from error
    if page_count > MAX_PDF_PAGES:
        raise ResumeInputError("That PDF has more than 50 pages.")
    texts = (page.extract_text() or "" for page in pages)
    return "\n".join(text for text in texts if text.strip())


def _docx_text(data: bytes) -> str:
    """Text of a Word document's paragraphs, then each non-empty table cell."""
    from docx import Document  # pylint: disable=import-outside-toplevel

    try:
        document = Document(io.BytesIO(data))
    # python-docx also raises many different error types.
    except Exception as error:  # pylint: disable=broad-exception-caught
        raise ResumeInputError("That Word file couldn't be read.") from error
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells if cell.text.strip())
    return "\n".join(parts)
