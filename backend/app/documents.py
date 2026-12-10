"""Document ingestion: text extraction (TXT, PDF via PyMuPDF, images via OCR when available) and field extraction.

Everything degrades gracefully: a malformed or unreadable file yields warnings, never an exception."""
from __future__ import annotations
import io, re
from pathlib import Path

ALLOWED = {".txt", ".pdf", ".jpg", ".jpeg", ".png"}
MAX_BYTES = 10 * 1024 * 1024
KINDS = ["customer_photo", "seller_photo", "delivery_proof", "dispatch_proof", "courier_report", "bank_statement", "gateway_statement", "invoice", "policy", "unboxing_video", "other"]

try:
    import pytesseract  # type: ignore
    import shutil
    OCR_OK = bool(shutil.which("tesseract"))
except Exception:  # pragma: no cover
    pytesseract, OCR_OK = None, False


def ocr_available() -> bool:
    return OCR_OK


def extract_fields(text: str) -> dict:
    t = text or ""
    uniq = lambda xs: sorted(set(xs))
    amounts = [float(a.replace(",", "")) for a in re.findall(r"(?:₹|Rs\.?|INR)\s?([\d,]+(?:\.\d+)?)", t) if a.replace(",", "").replace(".", "").isdigit()]
    return dict(order_ids=uniq(re.findall(r"\bORD-[A-Z0-9]+\b", t)), txn_ids=uniq(re.findall(r"\b(?:TXN|UTR|PAY)-[A-Z0-9]{4,}\b", t)),
                amounts=uniq(amounts), dates=uniq(re.findall(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?\b", t))[:10],
                serials=uniq([m.upper() for m in re.findall(r"serial(?:\s*(?:number|no\.?))?\s*[:#]?\s*([A-Z0-9-]{5,})", t, re.I)]),
                keywords=[k for k in ("OTP", "signature", "damaged", "cracked", "refund", "delivered") if re.search(k, t, re.I)])


MAGIC = {".pdf": [b"%PDF-"], ".png": [b"\x89PNG\r\n\x1a\n"], ".jpg": [b"\xff\xd8\xff"], ".jpeg": [b"\xff\xd8\xff"]}
MAX_PDF_PAGES = 50


def _check_magic(ext: str, data: bytes) -> None:
    """Reject files whose content does not match their extension (e.g. an executable renamed to .pdf)."""
    sigs = MAGIC.get(ext)
    if sigs and not any(data.startswith(s) for s in sigs):
        raise ValueError(f"File content does not match its '{ext}' extension.")
    if ext == ".txt" and b"\x00" in data[:4096]:
        raise ValueError("Text file contains binary data.")


def _pdf_pages(data: bytes, warnings: list) -> list[str]:
    """PyMuPDF if installed, else pypdf. Scanned pages fall back to OCR when Tesseract is available."""
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(stream=data, filetype="pdf")
        if doc.page_count > MAX_PDF_PAGES:
            warnings.append(f"Only the first {MAX_PDF_PAGES} of {doc.page_count} pages were read.")
        pages = [doc[i].get_text() for i in range(min(doc.page_count, MAX_PDF_PAGES))]
        if sum(len(p.strip()) for p in pages) < 20:
            if OCR_OK:
                from PIL import Image
                pages = [pytesseract.image_to_string(Image.open(io.BytesIO(doc[i].get_pixmap(dpi=150).tobytes("png")))) for i in range(min(doc.page_count, 5))]
                warnings.append("PDF had no text layer; text recovered with OCR (may contain errors).")
            else:
                warnings.append("PDF has no text layer and OCR is not installed; content was not read.")
        return pages
    except ImportError:
        pass
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    n = len(reader.pages)
    if n > MAX_PDF_PAGES:
        warnings.append(f"Only the first {MAX_PDF_PAGES} of {n} pages were read.")
    pages = [(reader.pages[i].extract_text() or "") for i in range(min(n, MAX_PDF_PAGES))]
    if sum(len(p.strip()) for p in pages) < 20:
        warnings.append("PDF has no text layer; OCR of scanned PDFs needs PyMuPDF and Tesseract installed.")
    return pages


def _pdf(data: bytes, warnings: list) -> str:
    return "\f".join(_pdf_pages(data, warnings))


def _image(data: bytes, warnings: list, fields_extra: dict) -> str:
    from PIL import Image, ExifTags
    img = Image.open(io.BytesIO(data)); img.load()
    try:
        exif = img.getexif()
        tags = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
        sub = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
        sub = {ExifTags.TAGS.get(k, k): v for k, v in sub.items()}
        cap = sub.get("DateTimeOriginal") or tags.get("DateTime")
        if cap:
            fields_extra["captured_at"] = str(cap).replace(":", "-", 2).replace(" ", "T")
    except Exception:
        pass
    if OCR_OK:
        return pytesseract.image_to_string(img)
    warnings.append("OCR is not installed; the image is stored and hashed but its text was not read. Condition claims in photos are never interpreted automatically.")
    return ""


def process_upload(filename: str, data: bytes) -> dict:
    ext = Path(filename).suffix.lower()
    warnings, extra, text = [], {}, ""
    if ext not in ALLOWED:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: PDF, JPG, PNG, TXT.")
    if len(data) > MAX_BYTES:
        raise ValueError("File is larger than 10 MB.")
    if not data:
        raise ValueError("File is empty.")
    _check_magic(ext, data)
    try:
        if ext == ".txt":
            text = data.decode("utf-8", errors="replace")
        elif ext == ".pdf":
            text = _pdf(data, warnings)
        else:
            text = _image(data, warnings, extra)
    except Exception as ex:
        warnings.append(f"Could not read this file ({type(ex).__name__}); it was stored and hashed but not parsed.")
    from .evidence_intel import extract_facts, classify
    fields = extract_fields(text); fields.update(extra)
    pages = text.split("\f") if text else []
    mime = {".txt": "text/plain", ".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}[ext]
    method = "regex field extraction" + (" + OCR" if OCR_OK and ext in (".jpg", ".jpeg", ".png") else "")
    return dict(text=text.replace("\f", "\n\n"), warnings=warnings, mime=mime,
                extracted=dict(fields=fields, method=method, pages=len(pages), facts=extract_facts(pages, filename=Path(filename).name),
                               classification=classify(text, filename)))
