"""Document import: validation, text extraction (PDF / DOCX / PNG / JPEG), classification, chunking.

Everything here is synchronous and CPU/IO bound; callers run it in a worker thread.
No text is ever invented: if a file cannot be read (for example a scanned image and no OCR
engine available) the caller is told so and the document is flagged ``needs_ocr``.
"""

from __future__ import annotations

import io
import logging
import re
import shutil
import zipfile
from collections import Counter
from dataclasses import dataclass, field

from app.config import get_settings

logger = logging.getLogger(__name__)

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".png", ".jpg", ".jpeg"}
EXTENSION_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024  # guard against zip bombs
_MIN_PAGE_TEXT_CHARS = 25


class IngestError(Exception):
    """The file is invalid, unsupported, or cannot be read."""


@dataclass
class ExtractionResult:
    pages: list[dict] = field(default_factory=list)  # [{"page": int | None, "text": str}]
    method: str = "none"
    page_count: int | None = None
    warnings: list[str] = field(default_factory=list)
    needs_ocr: bool = False

    @property
    def text(self) -> str:
        # Pages are separated by a form feed so page numbers survive storage.
        return "\f".join(p["text"] for p in self.pages)


@dataclass
class Chunk:
    page: int | None
    text: str


# --------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------

def file_extension(filename: str) -> str:
    match = re.search(r"\.[A-Za-z0-9]+$", filename or "")
    return match.group(0).lower() if match else ""


def validate_upload(filename: str, data: bytes) -> str:
    """Return the normalized extension if the file is a supported type with matching magic bytes."""
    ext = file_extension(filename)
    if ext not in SUPPORTED_EXTENSIONS:
        raise IngestError("Unsupported file type. Import PDF, DOCX, PNG or JPEG files.")
    if not data:
        raise IngestError("The file is empty.")
    max_bytes = get_settings().MAX_UPLOAD_MB * 1024 * 1024
    if len(data) > max_bytes:
        raise IngestError(f"File exceeds the {get_settings().MAX_UPLOAD_MB} MB limit.")

    head = data[:8]
    if ext == ".pdf" and not data[:1024].lstrip().startswith(b"%PDF-"):
        raise IngestError("File content is not a valid PDF.")
    if ext == ".docx":
        if not head.startswith(b"PK"):
            raise IngestError("File content is not a valid DOCX.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" not in names:
                    raise IngestError("File content is not a valid DOCX.")
                if sum(i.file_size for i in zf.infolist()) > _MAX_DOCX_UNCOMPRESSED:
                    raise IngestError("DOCX expands to an unreasonable size.")
        except zipfile.BadZipFile as exc:
            raise IngestError("File content is not a valid DOCX.") from exc
    if ext == ".png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
        raise IngestError("File content is not a valid PNG image.")
    if ext in {".jpg", ".jpeg"} and not head.startswith(b"\xff\xd8\xff"):
        raise IngestError("File content is not a valid JPEG image.")
    return ext


# --------------------------------------------------------------------------------------
# OCR
# --------------------------------------------------------------------------------------

def ocr_available() -> bool:
    if not get_settings().OCR_ENABLED:
        return False
    try:
        import pytesseract  # noqa: F401
    except ImportError:
        return False
    return shutil.which("tesseract") is not None


def _ocr_image(image) -> str:
    import pytesseract

    return pytesseract.image_to_string(image, lang=get_settings().OCR_LANG, timeout=120)


# --------------------------------------------------------------------------------------
# Extractors
# --------------------------------------------------------------------------------------

def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(data: bytes) -> ExtractionResult:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    result = ExtractionResult(method="pdf_text")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise IngestError("The PDF is password protected.")
            except Exception as exc:
                raise IngestError("The PDF is password protected.") from exc
        total = len(reader.pages)
    except IngestError:
        raise
    except (PyPdfError, ValueError, OSError) as exc:
        raise IngestError(f"The PDF could not be read: {exc}") from exc

    max_pages = get_settings().MAX_PDF_PAGES
    if total > max_pages:
        result.warnings.append(f"Only the first {max_pages} of {total} pages were analysed.")
    result.page_count = total

    scanned_pages: list[int] = []
    for index in range(min(total, max_pages)):
        try:
            text = _clean(reader.pages[index].extract_text() or "")
        except Exception as exc:  # a single bad page must not sink the document
            result.warnings.append(f"Page {index + 1} could not be parsed: {exc}")
            text = ""
        result.pages.append({"page": index + 1, "text": text})
        if len(text) < _MIN_PAGE_TEXT_CHARS:
            scanned_pages.append(index)

    if scanned_pages:
        if ocr_available():
            ocr_count = _ocr_pdf_pages(data, scanned_pages, result)
            if ocr_count:
                result.method = "pdf_text+ocr" if ocr_count < len(result.pages) else "ocr"
        else:
            readable = len(result.pages) - len(scanned_pages)
            result.warnings.append(
                f"{len(scanned_pages)} page(s) contain no extractable text (scanned images) and OCR is unavailable."
            )
            if readable == 0:
                result.needs_ocr = True
    return result


def _ocr_pdf_pages(data: bytes, page_indexes: list[int], result: ExtractionResult) -> int:
    try:
        import pypdfium2 as pdfium
    except ImportError:
        result.warnings.append("pypdfium2 is not installed; scanned PDF pages were not OCR'd.")
        return 0

    done = 0
    pdf = pdfium.PdfDocument(data)
    try:
        for index in page_indexes:
            try:
                bitmap = pdf[index].render(scale=2.0)
                text = _clean(_ocr_image(bitmap.to_pil()))
                result.pages[index]["text"] = text
                if text:
                    done += 1
            except Exception as exc:
                result.warnings.append(f"OCR failed on page {index + 1}: {exc}")
    finally:
        pdf.close()
    return done


def extract_docx(data: bytes) -> ExtractionResult:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise IngestError(f"The DOCX could not be read: {exc}") from exc

    parts: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (paragraph.style.name or "") if paragraph.style is not None else ""
        parts.append(f"{text}" if not style.lower().startswith("heading") else f"\n{text}")
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(dict.fromkeys(cells)))

    text = _clean("\n".join(parts))
    result = ExtractionResult(method="docx", pages=[{"page": None, "text": text}] if text else [])
    if not text:
        result.warnings.append("The DOCX contains no extractable text.")
    return result


def extract_image(data: bytes) -> ExtractionResult:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise IngestError("Pillow is not installed on the server.") from exc

    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise IngestError("The image could not be decoded.") from exc

    result = ExtractionResult(method="image_ocr", page_count=1)
    if image.width * image.height > 120_000_000:
        raise IngestError("The image resolution is too large.")

    if ocr_available():
        text = _clean(_ocr_image(image.convert("RGB")))
        result.pages = [{"page": 1, "text": text}] if text else []
        if not text:
            result.warnings.append("OCR found no readable text in the image.")
    else:
        result.needs_ocr = True
        result.warnings.append("No OCR engine is available, so the image could not be read.")
    return result


async def llm_vision_text(data: bytes, content_type: str) -> str | None:
    """Optional fallback for images when Tesseract is unavailable and an LLM key is configured."""
    import base64

    settings = get_settings()
    if not settings.llm_available:
        return None
    import litellm

    b64 = base64.b64encode(data).decode()
    try:
        response = await litellm.acompletion(
            model=settings.LITELLM_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Transcribe all readable text in this image verbatim. "
                     "If it is a screenshot, also list visible settings and values. Output plain text only."},
                    {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64}"}},
                ],
            }],
            max_tokens=2000,
            timeout=90,
        )
        return _clean(response.choices[0].message.content or "") or None
    except Exception as exc:
        logger.warning("Vision transcription failed: %s", exc)
        return None


def extract_text(ext: str, data: bytes) -> ExtractionResult:
    if ext == ".pdf":
        return extract_pdf(data)
    if ext == ".docx":
        return extract_docx(data)
    if ext in {".png", ".jpg", ".jpeg"}:
        return extract_image(data)
    raise IngestError("Unsupported file type.")


# --------------------------------------------------------------------------------------
# Classification, summary, keywords, chunking
# --------------------------------------------------------------------------------------

_POLICY_CUES = ["policy", "shall", "must", "purpose", "scope", "applies to", "enforcement", "compliance with this", "policy statement"]
_PROCEDURE_CUES = ["procedure", "step 1", "step 2", "instructions", "how to", "workflow", "runbook", "playbook", "process", "sop", "checklist"]
_EVIDENCE_CUES = ["screenshot", "log", "report", "export", "scan results", "attestation", "certificate", "inventory", "roster", "minutes", "ticket", "configuration", "audit trail", "generated on", "as of "]

_STOPWORDS = set(
    "a an and are as at be been by can do does for from has have if in into is it its may must no not of on or "
    "such than that the their then there these they this to was were will with within without shall should also "
    "any all each other which who whom what when where how both either neither per via using use used".split()
)


def classify_document(filename: str, text: str, ext: str) -> str:
    name = (filename or "").lower()
    sample = (text or "")[:6000].lower()
    scores = {"policy": 0.0, "procedure": 0.0, "evidence": 0.0}

    for cue in _POLICY_CUES:
        scores["policy"] += sample.count(cue) * 0.5
    for cue in _PROCEDURE_CUES:
        scores["procedure"] += sample.count(cue) * 0.6
    for cue in _EVIDENCE_CUES:
        scores["evidence"] += sample.count(cue) * 0.5

    if "policy" in name or "policies" in name:
        scores["policy"] += 6
    if any(k in name for k in ("procedure", "sop", "runbook", "playbook", "process", "checklist")):
        scores["procedure"] += 6
    if any(k in name for k in ("screenshot", "evidence", "log", "report", "export", "scan", "config", "snapshot")):
        scores["evidence"] += 6
    if ext in {".png", ".jpg", ".jpeg"}:
        scores["evidence"] += 5

    best, value = max(scores.items(), key=lambda kv: kv[1])
    return best if value >= 2.0 else ("evidence" if ext in {".png", ".jpg", ".jpeg"} else "other")


def tokenize_words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z0-9\-]{2,}", text.lower()) if w not in _STOPWORDS]


def extract_keywords(text: str, limit: int = 12) -> list[str]:
    counts = Counter(tokenize_words(text))
    return [w for w, _ in counts.most_common(limit * 3) if len(w) > 3][:limit]


def summarize(text: str, max_chars: int = 420) -> str:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    out = ""
    for sentence in sentences:
        if len(sentence) < 25:
            continue
        if len(out) + len(sentence) > max_chars:
            break
        out += sentence + " "
        if len(out) > max_chars * 0.6:
            break
    return (out.strip() or cleaned[:max_chars]).strip()


def guess_title(filename: str, text: str) -> str:
    for line in (text or "").splitlines()[:8]:
        line = line.strip()
        if 6 <= len(line) <= 120 and not line.endswith((".", ",")) and not re.fullmatch(r"[\d\W]+", line):
            return line
    base = re.sub(r"\.[A-Za-z0-9]+$", "", filename or "Document")
    return re.sub(r"[_\-]+", " ", base).strip().title() or "Document"


def chunk_pages(pages: list[dict], target_words: int = 140, overlap_words: int = 30) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page in pages:
        text = page["text"].strip()
        if not text:
            continue
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n|\n(?=[A-Z0-9][^\n]{0,80}\n)", text) if p.strip()]
        buffer: list[str] = []
        count = 0
        for paragraph in paragraphs:
            words = paragraph.split()
            if count + len(words) > target_words and buffer:
                chunks.append(Chunk(page["page"], " ".join(buffer)))
                tail = " ".join(buffer).split()[-overlap_words:]
                buffer, count = [" ".join(tail)], len(tail)
            if len(words) > target_words * 2:
                for i in range(0, len(words), target_words):
                    chunks.append(Chunk(page["page"], " ".join(words[i:i + target_words + overlap_words])))
                buffer, count = [], 0
                continue
            buffer.append(paragraph)
            count += len(words)
        if buffer:
            chunks.append(Chunk(page["page"], " ".join(buffer)))
    return [c for c in chunks if len(c.text.split()) >= 4]
