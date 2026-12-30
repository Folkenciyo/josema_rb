import asyncio
import io

import pytest
from fastapi import HTTPException, UploadFile
from pypdf import PdfWriter

from app.services import document_text


def _read(contents: bytes, filename: str = "rutina.pdf") -> str:
    upload = UploadFile(io.BytesIO(contents), filename=filename)
    return asyncio.run(document_text.extract_text(upload))


def _pdf(html: str) -> bytes:
    try:
        from weasyprint import HTML

        return HTML(string=html).write_pdf()
    except OSError:
        pytest.skip("WeasyPrint needs the Pango native libraries")


def _writer_bytes(writer: PdfWriter) -> bytes:
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def test_a_pdf_table_keeps_each_row_on_its_own_line() -> None:
    pdf = _pdf("""
        <h1>Lunes</h1>
        <table style="width: 100%">
          <tr><th>Ejercicio</th><th>Series</th><th>Repeticiones</th></tr>
          <tr><td>Press banca</td><td>4</td><td>8-10</td></tr>
          <tr><td>Sentadilla</td><td>5</td><td>6</td></tr>
        </table>
        """)

    lines = _read(pdf).splitlines()

    assert "Lunes" in lines
    assert "Press banca | 4 | 8-10" in lines
    assert "Sentadilla | 5 | 6" in lines


def test_every_page_is_read() -> None:
    pdf = _pdf("<p>Primera</p><p style='page-break-before: always'>Segunda</p>")

    assert _read(pdf).splitlines() == ["Primera", "Segunda"]


@pytest.mark.parametrize(
    ("contents", "detail"),
    [
        (b"not a pdf at all", "no se puede abrir"),
        (b"%PDF-1.7 truncated", "no se puede abrir"),
    ],
)
def test_a_broken_pdf_is_refused(contents: bytes, detail: str) -> None:
    with pytest.raises(HTTPException) as error:
        _read(contents)

    assert error.value.status_code == 422
    assert detail in error.value.detail


def test_a_scanned_pdf_says_it_has_no_text() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)

    with pytest.raises(HTTPException) as error:
        _read(_writer_bytes(writer))

    assert "escaneado" in error.value.detail


def test_a_password_protected_pdf_is_refused() -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=595, height=842)
    writer.encrypt("secret")

    with pytest.raises(HTTPException) as error:
        _read(_writer_bytes(writer))

    assert "contraseña" in error.value.detail


def test_a_pdf_with_too_many_pages_is_refused() -> None:
    writer = PdfWriter()
    for _ in range(document_text.MAX_PDF_PAGES + 1):
        writer.add_blank_page(width=595, height=842)

    with pytest.raises(HTTPException) as error:
        _read(_writer_bytes(writer))

    assert "páginas" in error.value.detail
