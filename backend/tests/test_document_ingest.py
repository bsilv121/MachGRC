import io

import pytest

from app.services import document_ingest as ing


def make_pdf(pages: list[str]) -> bytes:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    for text in pages:
        y = 740
        for line in text.split("\n"):
            c.drawString(72, y, line)
            y -= 16
        c.showPage()
    c.save()
    return buf.getvalue()


def make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    import docx

    d = docx.Document()
    d.add_heading("Access Control Policy", level=1)
    for p in paragraphs:
        d.add_paragraph(p)
    if table:
        t = d.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, val in enumerate(row):
                t.cell(r, c).text = val
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_png(text: str, size=(900, 200)) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", size, "white")
    ImageDraw.Draw(img).text((20, 60), text, fill="black", font=ImageFont.load_default(size=44))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def make_jpeg(text: str) -> bytes:
    from PIL import Image

    img = Image.open(io.BytesIO(make_png(text))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue()


# ---- validation -----------------------------------------------------------------------------

def test_validate_accepts_supported_types():
    assert ing.validate_upload("a.pdf", make_pdf(["hello world"])) == ".pdf"
    assert ing.validate_upload("a.DOCX", make_docx(["x"])) == ".docx"
    assert ing.validate_upload("a.png", make_png("hi")) == ".png"
    assert ing.validate_upload("a.jpeg", make_jpeg("hi")) == ".jpeg"
    assert ing.validate_upload("a.jpg", make_jpeg("hi")) == ".jpg"


@pytest.mark.parametrize("name", ["a.exe", "a.txt", "a.svg", "a.doc", "noext", "a.pdf.exe"])
def test_validate_rejects_unsupported_extensions(name):
    with pytest.raises(ing.IngestError):
        ing.validate_upload(name, b"data")


def test_validate_rejects_mismatched_content():
    with pytest.raises(ing.IngestError):
        ing.validate_upload("evil.pdf", b"MZ\x90\x00 not a pdf")
    with pytest.raises(ing.IngestError):
        ing.validate_upload("evil.png", make_jpeg("x"))
    with pytest.raises(ing.IngestError):
        ing.validate_upload("evil.docx", b"PK\x03\x04 but not a docx")
    with pytest.raises(ing.IngestError):
        ing.validate_upload("empty.pdf", b"")


def test_validate_rejects_oversize(monkeypatch):
    monkeypatch.setattr(ing.get_settings(), "MAX_UPLOAD_MB", 1)
    with pytest.raises(ing.IngestError, match="limit"):
        ing.validate_upload("big.pdf", b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024))


# ---- extraction -----------------------------------------------------------------------------

def test_extract_pdf_text_and_pages():
    data = make_pdf(["Access Control Policy\nUsers must use MFA.", "Second page about backups."])
    result = ing.extract_pdf(data)
    assert result.method == "pdf_text" and result.page_count == 2
    assert "MFA" in result.pages[0]["text"] and result.pages[1]["page"] == 2
    assert "\f" in result.text and not result.needs_ocr


def test_extract_docx_includes_tables():
    data = make_docx(["Users must be authenticated."], [["Role", "Access"], ["Admin", "Full"]])
    result = ing.extract_docx(data)
    assert result.method == "docx"
    assert "authenticated" in result.text and "Admin | Full" in result.text


def test_encrypted_pdf_is_reported_not_crashed():
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(make_pdf(["secret"]))).pages:
        writer.add_page(page)
    writer.encrypt("hunter2")
    buf = io.BytesIO()
    writer.write(buf)
    with pytest.raises(ing.IngestError, match="password"):
        ing.extract_pdf(buf.getvalue())


def test_corrupt_pdf_raises_ingest_error():
    with pytest.raises(ing.IngestError):
        ing.extract_pdf(b"%PDF-1.4\nthis is not really a pdf")


def test_image_without_ocr_is_flagged_never_invented(monkeypatch):
    monkeypatch.setattr(ing, "ocr_available", lambda: False)
    result = ing.extract_image(make_png("Firewall rules export"))
    assert result.needs_ocr and result.text == ""


def test_scanned_pdf_without_ocr_is_flagged(monkeypatch):
    from PIL import Image

    img = Image.open(io.BytesIO(make_png("Scanned policy page"))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PDF")
    monkeypatch.setattr(ing, "ocr_available", lambda: False)
    result = ing.extract_pdf(buf.getvalue())
    assert result.needs_ocr and any("OCR is unavailable" in w for w in result.warnings)


@pytest.mark.skipif(not ing.ocr_available(), reason="Tesseract not installed")
def test_ocr_reads_png_and_jpeg():
    for data in (make_png("Firewall rules export"), make_jpeg("Firewall rules export")):
        text = ing.extract_image(data).text.lower()
        assert "firewall" in text and "export" in text


@pytest.mark.skipif(not ing.ocr_available(), reason="Tesseract not installed")
def test_ocr_reads_scanned_pdf():
    from PIL import Image

    img = Image.open(io.BytesIO(make_png("Visitor access log"))).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PDF")
    result = ing.extract_pdf(buf.getvalue())
    assert "visitor" in result.text.lower() and result.method in ("ocr", "pdf_text+ocr")


# ---- classification, chunking -------------------------------------------------------------

def test_classification():
    policy = "Purpose. This policy applies to all staff. Users must comply. Scope and enforcement are defined below."
    procedure = "Procedure: Step 1 open the console. Step 2 create the user. Instructions for the workflow follow."
    assert ing.classify_document("Access_Control_Policy.docx", policy, ".docx") == "policy"
    assert ing.classify_document("onboarding-sop.docx", procedure, ".docx") == "procedure"
    assert ing.classify_document("firewall-screenshot.png", "", ".png") == "evidence"
    assert ing.classify_document("misc.pdf", "lorem ipsum dolor", ".pdf") == "other"


def test_chunking_keeps_pages_and_overlaps():
    long_text = " ".join(f"word{i}" for i in range(600))
    chunks = ing.chunk_pages([{"page": 1, "text": long_text}, {"page": 2, "text": "Short page with enough words here."}])
    assert len(chunks) >= 4
    assert {c.page for c in chunks} == {1, 2}
    assert all(len(c.text.split()) <= 230 for c in chunks)


def test_title_summary_keywords():
    text = "Access Control Policy\n\nThis policy establishes how access to systems is granted and reviewed every quarter."
    assert ing.guess_title("x.pdf", text) == "Access Control Policy"
    assert "access" in ing.summarize(text).lower()
    assert "access" in ing.extract_keywords(text)
