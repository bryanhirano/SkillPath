"""Reading a resume sent with the request (skillpath/resume_input.py)."""
import base64
import io
import unittest

from docx import Document

from skillpath.resume_input import (
    MAX_FILE_BYTES,
    PASTED_NAME,
    ResumeInputError,
    display_name,
    read_resume,
)


def make_pdf(text: str) -> bytes:
    """A one-page PDF whose page shows ``text`` (enough for pypdf to read back)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
              % (len(objects) + 1, xref))
    return out.getvalue()


def make_docx(*paragraphs: str) -> bytes:
    """A Word document with the given paragraphs and a one-cell table."""
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    document.add_table(rows=1, cols=1).cell(0, 0).text = "Python, SQL"
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def as_payload(data: bytes, name: str = "cv.pdf") -> dict:
    """The request body the web app sends for an uploaded file."""
    return {"fileName": name, "file": base64.b64encode(data).decode("ascii")}


class ReadResumeTests(unittest.TestCase):
    """read_resume() returns a display name and the text, or a clear error."""

    def test_pdf_is_read(self):
        """Text comes out of a PDF, under the name the browser sent."""
        name, text = read_resume(as_payload(make_pdf("Monitored alerts in Splunk")))
        self.assertEqual(name, "cv.pdf")
        self.assertIn("Splunk", text)

    def test_docx_is_read_with_tables(self):
        """Paragraphs and table cells both come out of a Word file."""
        data = make_docx("Experience", "IT Support Specialist")
        name, text = read_resume(as_payload(data, "Resume.docx"))
        self.assertEqual(name, "Resume.docx")
        self.assertIn("IT Support Specialist", text)
        self.assertIn("Python, SQL", text)

    def test_format_comes_from_the_bytes_not_the_name(self):
        """A Word file named .pdf is still read as Word."""
        _, text = read_resume(as_payload(make_docx("Firewall rules"), "wrong.pdf"))
        self.assertIn("Firewall rules", text)

    def test_pasted_text(self):
        """Pasted text is trimmed and labelled as pasted."""
        self.assertEqual(read_resume({"text": "  Help desk, 3 years.  "}),
                         (PASTED_NAME, "Help desk, 3 years."))

    def test_bad_requests_are_refused_with_a_reason(self):
        """Missing, malformed, oversized and unsupported input all raise ResumeInputError."""
        too_big = base64.b64encode(b"%PDF-" + b"0" * MAX_FILE_BYTES).decode("ascii")
        bad = [
            None,
            "a string",
            {},
            {"text": "   "},
            {"text": "x" * 100_001},
            {"file": "not base64!!"},
            {"file": ""},
            {"file": too_big},
            as_payload(b"just some plain text", "notes.txt"),
            as_payload(b"%PDF-1.4 broken"),
        ]
        for payload in bad:
            with self.subTest(payload=str(payload)[:40]):
                with self.assertRaises(ResumeInputError):
                    read_resume(payload)

    def test_pdf_without_text_is_refused(self):
        """A PDF with no text (like a scan) gets a message suggesting pasting instead."""
        with self.assertRaisesRegex(ResumeInputError, "paste"):
            read_resume(as_payload(make_pdf("")))


class DisplayNameTests(unittest.TestCase):
    """display_name() never returns a path or control characters."""

    def test_folders_and_control_characters_are_removed(self):
        """Only the last part of a path is kept, without control characters."""
        self.assertEqual(display_name("C:\\Users\\me\\cv\x00.pdf", b""), "cv.pdf")
        self.assertEqual(display_name("../../etc/passwd", b""), "passwd")

    def test_missing_name_falls_back_to_the_format(self):
        """No name gives resume.pdf or resume.docx, from the file's bytes."""
        self.assertEqual(display_name(None, b"%PDF-1.4"), "resume.pdf")
        self.assertEqual(display_name("", b"PK\x03\x04"), "resume.docx")

    def test_long_names_are_cut(self):
        """Names are capped at 255 characters."""
        self.assertEqual(len(display_name("a" * 400 + ".pdf", b"")), 255)


if __name__ == "__main__":
    unittest.main()
