"""Plain text out of the routine or diet document the trainer uploads.

Only the words reach the model: the file itself never leaves the server.
"""

import io
import zipfile

from docx import Document
from fastapi import HTTPException, UploadFile, status

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
# Far beyond any real routine or diet (the longest sample is ~4,500 chars), and
# well under what the model accepts in one request.
MAX_TEXT_CHARS = 20_000

DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)


def _unprocessable(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail
    )


def _docx_text(contents: bytes) -> str:
    try:
        document = Document(io.BytesIO(contents))
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise _unprocessable("El documento Word no se puede abrir") from error

    lines = [p.text.strip() for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells: list[str] = []
            for cell in row.cells:
                text = cell.text.strip()
                # Merged cells repeat their text once per grid column.
                if text and (not cells or cells[-1] != text):
                    cells.append(text)
            if cells:
                lines.append(" | ".join(cells))
    return "\n".join(lines)


def _plain_text(contents: bytes) -> str:
    try:
        return contents.decode("utf-8")
    except UnicodeDecodeError:
        return contents.decode("latin-1")


async def extract_text(upload: UploadFile) -> str:
    contents = await upload.read()
    if len(contents) > MAX_DOCUMENT_BYTES:
        raise _unprocessable("El documento supera los 10 MB")

    name = (upload.filename or "").lower()
    if name.endswith(".docx") or upload.content_type == DOCX_CONTENT_TYPE:
        text = _docx_text(contents)
    elif name.endswith((".txt", ".md")):
        text = _plain_text(contents)
    else:
        raise _unprocessable("Sube un documento Word (.docx) o de texto (.txt)")

    text = text.strip()
    if not text:
        raise _unprocessable("El documento está vacío")
    if len(text) > MAX_TEXT_CHARS:
        raise _unprocessable("El documento es demasiado largo para leerlo de una vez")
    return text
