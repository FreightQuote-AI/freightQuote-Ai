"""Document-category extraction; extracted values remain unverified evidence."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any


DOCUMENT_FIELDS: dict[str, dict[str, str]] = {
    "Commercial Invoice": {
        "invoice_number": r"(?:invoice\s*(?:no\.?|number|#))\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{1,})",
        "invoice_date": r"(?:invoice\s+date|date)\s*[:#-]?\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}|[0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4})",
        "total_value": r"(?:invoice\s+total|total\s+(?:value|amount))\s*[:#-]?\s*([A-Z]{3}\s*)?([$€£]?\s*[0-9][0-9,]*(?:\.\d{1,2})?)",
        "exporter": r"(?:exporter|seller)\s*[:#-]?\s*([^\r\n]{2,120})",
        "importer": r"(?:importer|buyer)\s*[:#-]?\s*([^\r\n]{2,120})",
        "goods_description": r"(?:goods description|description of goods|commodity)\s*[:#-]?\s*([^\r\n]{2,180})",
        "country_of_origin": r"(?:country of origin|origin country)\s*[:#-]?\s*([A-Z][A-Za-z .'-]{1,50})",
        "quantity": r"(?:quantity|qty|packages|package count)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)",
        "weight_kg": r"(?:gross\s+weight|net\s+weight|weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
    },
    "Bill of Lading": {
        "bl_number": r"(?:B/L\s*(?:no\.?|number|#)?|bill of lading\s*(?:no\.?|number|#))\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{2,})",
        "shipper": r"(?:shipper|exporter)\s*[:#-]?\s*([^\r\n]{2,120})",
        "consignee": r"(?:consignee|importer)\s*[:#-]?\s*([^\r\n]{2,120})",
        "vessel": r"(?:vessel|ship name)\s*[:#-]?\s*([^\r\n]{2,100})",
        "port_of_loading": r"(?:port of loading|loading port)\s*[:#-]?\s*([^\r\n]{2,100})",
        "port_of_discharge": r"(?:port of discharge|discharge port)\s*[:#-]?\s*([^\r\n]{2,100})",
        "package_count": r"(?:number of packages|package count|packages|packages\s*/\s*quantity)\s*[:#-]?\s*([0-9][0-9,]*)",
        "gross_weight_kg": r"(?:gross\s+weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
        "quantity": r"(?:number of packages|package count|packages|quantity|qty)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)",
        "weight_kg": r"(?:gross\s+weight|net\s+weight|weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
    },
    "Certificate of Origin": {
        "certificate_number": r"(?:certificate\s*(?:no\.?|number|#))\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{1,})",
        "country_of_origin": r"(?:country of origin|origin country|goods originating in)\s*[:#-]?\s*([A-Z][A-Za-z .'-]{1,50})",
        "exporter": r"(?:exporter|consignor)\s*[:#-]?\s*([^\r\n]{2,120})",
        "importer": r"(?:importer|consignee)\s*[:#-]?\s*([^\r\n]{2,120})",
        "goods_description": r"(?:goods description|description of goods|commodity)\s*[:#-]?\s*([^\r\n]{2,180})",
    },
    "Packing List": {
        "packing_list_number": r"(?:packing\s+list\s*(?:no\.?|number|#))\s*[:#-]?\s*([A-Z0-9][A-Z0-9/-]{1,})",
        "package_count": r"(?:number of packages|package count|packages|quantity|qty)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)",
        "gross_weight_kg": r"(?:gross\s+weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
        "net_weight_kg": r"(?:net\s+weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
        "quantity": r"(?:number of packages|package count|packages|quantity|qty)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)",
        "weight_kg": r"(?:gross\s+weight|net\s+weight|weight)\s*[:#-]?\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:kg|kgs|kilograms?)?",
        "goods_description": r"(?:goods description|description of goods|commodity|description)\s*[:#-]?\s*([^\r\n]{2,180})",
        "shipper": r"(?:shipper|exporter)\s*[:#-]?\s*([^\r\n]{2,120})",
        "consignee": r"(?:consignee|importer)\s*[:#-]?\s*([^\r\n]{2,120})",
    },
}


def extract_document(path: Path, document_type: str, content_type: str) -> dict[str, Any]:
    text = ""
    engine = None
    warnings: list[str] = []
    if content_type == "application/pdf":
        try:
            import fitz
            with fitz.open(path) as pdf:
                text = "\n".join(page.get_text("text") for page in pdf)
            engine = "PyMuPDF text layer"
            if not text.strip():
                text, engine, warning = _ocr_pdf(path, fitz)
                if warning:
                    warnings.append(warning)
        except ImportError:
            try:
                from pypdf import PdfReader
                with path.open("rb") as source:
                    reader = PdfReader(source)
                    text = "\n".join(page.extract_text() or "" for page in reader.pages)
                engine = "pypdf text layer"
                if not text.strip():
                    warnings.append("The PDF has no readable text layer. Scanned PDF OCR needs PyMuPDF, pytesseract, Pillow, and the Tesseract executable.")
            except ImportError:
                warnings.append("PDF text extraction is unavailable: install PyMuPDF or pypdf. Scanned PDFs also need pytesseract, Pillow, and the Tesseract executable.")
            except Exception:
                warnings.append("The PDF could not be read. It remains pending manual review.")
        except Exception:
            warnings.append("The PDF could not be read. It remains pending manual review.")
    elif content_type.startswith("image/"):
        try:
            import pytesseract
            from PIL import Image
            text = pytesseract.image_to_string(Image.open(path))
            engine = f"Tesseract {pytesseract.get_tesseract_version()}"
        except ImportError:
            warnings.append("Image OCR is unavailable: install pytesseract, Pillow, and the Tesseract executable.")
        except Exception:
            warnings.append("The image OCR engine is installed but failed to process this file. It remains pending manual review.")
    elif content_type == "text/plain":
        text = path.read_text(encoding="utf-8", errors="replace")
        engine = "UTF-8 text extraction"

    fields = extract_fields(text, document_type)
    field_results = {name: {"value": value, "source_document": path.name,
        "extraction_status": "EXTRACTED", "confidence": None,
        "validation_result": {"status": "NOT_VALIDATED", "message": "Requires document review."},
        "review_status": "PENDING"} for name, value in fields.items()}
    return {"engine": engine, "text": text, "fields": fields, "field_results": field_results,
        "confidence": None, "warnings": warnings, "status": "EXTRACTED" if text.strip() else "EXTRACTION_UNAVAILABLE"}


def _ocr_pdf(path: Path, fitz_module: Any) -> tuple[str, str | None, str | None]:
    try:
        import pytesseract
        from PIL import Image
        from io import BytesIO
    except ImportError:
        return "", None, "Scanned PDF has no text layer. OCR is unavailable because pytesseract and/or Pillow is not installed. Manual review is required."
    try:
        version = pytesseract.get_tesseract_version()
        with fitz_module.open(path) as pdf:
            pages = [pytesseract.image_to_string(Image.open(BytesIO(page.get_pixmap(matrix=fitz_module.Matrix(2, 2), alpha=False).tobytes("png")))) for page in pdf]
        return "\n".join(pages), f"Tesseract {version} via PyMuPDF rasterization", None
    except Exception:
        return "", None, "Tesseract/PDF rasterization is installed but failed to process this scanned PDF. It remains pending manual review."


def extract_fields(text: str, document_type: str) -> dict[str, str]:
    """Extract labelled values supported by the document category; never infer."""
    patterns = DOCUMENT_FIELDS.get(document_type, {})
    found: dict[str, str] = {}
    for field, pattern in patterns.items():
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            captures = [part.strip(" \t,;") for part in match.groups() if part is not None and part.strip(" \t,;")]
            found[field] = " ".join(captures) if captures else match.group(0).strip(" \t,;")
    return found
