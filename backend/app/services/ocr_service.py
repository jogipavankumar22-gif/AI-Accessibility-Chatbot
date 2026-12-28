import io
import json
import re
import time
from typing import Any, Dict, Optional
from fastapi import HTTPException
from google.genai import types
from pypdf import PdfReader
from app.config.prompts import build_system_prompt, format_plain_response
from app.config.settings import get_settings
from app.services.gemini_client import (
    extract_json_block,
    generate_gemini_text,
    image_data_url_to_part,
)
from app.utils.metrics import (
    AI_REQUESTS_TOTAL,
    APP_ERRORS_TOTAL,
    OCR_DURATION_SECONDS,
    OCR_REQUESTS_TOTAL,
)
from app.utils.tracing import tracing

try:
    import easyocr  # type: ignore
except ImportError:
    easyocr = None


_HIGHLIGHT_KEYWORDS = (
    "payment id",
    "transaction id",
    "reference",
    "application",
    "hall ticket",
    "total",
    "amount",
    "paid",
    "due date",
    "expiry",
    "invoice",
    "receipt",
    "order id",
)

_NOTE_PREFIXES = ("note", "important", "next step", "instruction", "warning", "attention")


def _parse_structured_document(text: str) -> Optional[Dict[str, Any]]:
    """Deterministic dynamic parser that structures raw OCR text into fields, highlights, and sections."""
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if not lines:
        return None

    title = ""
    status_badge: Optional[str] = None
    highlights: list[Dict[str, str]] = []
    fields: list[Dict[str, str]] = []
    notes: list[str] = []
    body_lines: list[str] = []

    for idx, line in enumerate(lines):
        clean_line = format_plain_response(line)
        if not clean_line:
            continue

        lower = clean_line.lower()

        # Detect Label: Value pairs
        kv_match = re.match(r"^([A-Za-z0-9 /&().'-]{2,48})\s*[:\-–]\s*(.+)$", clean_line)
        if kv_match:
            label = kv_match.group(1).strip()
            value = kv_match.group(2).strip()
            label_lower = label.lower()

            if any(prefix in label_lower for prefix in _NOTE_PREFIXES):
                notes.append(f"{label}: {value}")
            elif "status" in label_lower and status_badge is None:
                status_badge = value
                fields.append({"label": label, "value": value})
            else:
                pair = {"label": label, "value": value}
                fields.append(pair)
                if any(kw in label_lower for kw in _HIGHLIGHT_KEYWORDS):
                    highlights.append(pair)
            continue

        # Detect explicit status line without a label prefix
        if status_badge is None and any(
            kw in lower for kw in ("payment successful", "payment completed", "payment failed", "payment pending", "transaction successful")
        ):
            status_badge = clean_line
            continue

        if any(lower.startswith(p) for p in _NOTE_PREFIXES):
            notes.append(clean_line)
            continue

        if idx == 0 and len(clean_line) <= 90 and not clean_line.endswith("."):
            title = clean_line
        else:
            body_lines.append(clean_line)

    if not (title or status_badge or fields or notes or len(body_lines) >= 2):
        return None

    doc_type = "general_document"
    full_lower = text.lower()
    if any(kw in full_lower for kw in ("payment", "receipt", "transaction", "total amount", "paid")):
        doc_type = "payment_receipt"
    elif any(kw in full_lower for kw in ("application", "candidate", "hall ticket", "registration")):
        doc_type = "application_form"
    elif any(kw in full_lower for kw in ("notice", "circular", "announcement", "attention")):
        doc_type = "notice"

    sections = []
    if body_lines:
        sections.append({"heading": "Details", "content": "\n".join(body_lines)})

    unclear_notice = (
        "Some parts of this document were marked as unclear during OCR. Please verify important details."
        if "[unclear]" in full_lower or "???" in text
        else None
    )

    return {
        "document_type": doc_type,
        "title": title,
        "status_badge": status_badge,
        "highlights": highlights[:6],
        "fields": fields,
        "sections": sections,
        "notes": notes,
        "unclear_notice": unclear_notice,
    }


def _normalize_formatted_document(raw_doc: Any, raw_text: str) -> Optional[Dict[str, Any]]:
    """Sanitize AI-returned formatted_document and fall back to deterministic parser if empty."""
    if not isinstance(raw_doc, dict):
        return _parse_structured_document(raw_text)

    def _clean_pairs(items: Any) -> list[Dict[str, str]]:
        out: list[Dict[str, str]] = []
        if not isinstance(items, list):
            return out
        for item in items:
            if isinstance(item, dict):
                label = format_plain_response(str(item.get("label", "")))
                value = format_plain_response(str(item.get("value", "")))
                if label and value:
                    out.append({"label": label, "value": value})
        return out

    def _clean_sections(items: Any) -> list[Dict[str, str]]:
        out: list[Dict[str, str]] = []
        if not isinstance(items, list):
            return out
        for item in items:
            if isinstance(item, dict):
                heading = format_plain_response(str(item.get("heading", "")))
                content = format_plain_response(str(item.get("content", "")))
                if content:
                    out.append({"heading": heading, "content": content})
        return out

    title = format_plain_response(str(raw_doc.get("title") or ""))
    status_raw = raw_doc.get("status_badge")
    status_badge = format_plain_response(str(status_raw)) if status_raw else None
    highlights = _clean_pairs(raw_doc.get("highlights"))
    fields = _clean_pairs(raw_doc.get("fields"))
    sections = _clean_sections(raw_doc.get("sections"))
    notes = [
        format_plain_response(str(n))
        for n in (raw_doc.get("notes") or [])
        if str(n).strip()
    ]
    unclear_raw = raw_doc.get("unclear_notice")
    unclear_notice = format_plain_response(str(unclear_raw)) if unclear_raw else None
    if not unclear_notice and ("[unclear]" in raw_text.lower() or "???" in raw_text):
        unclear_notice = "Some parts of this document were marked as unclear during OCR. Please verify important details."

    if not (title or status_badge or highlights or fields or sections or notes):
        return _parse_structured_document(raw_text)

    return {
        "document_type": str(raw_doc.get("document_type") or "general_document"),
        "title": title,
        "status_badge": status_badge,
        "highlights": highlights,
        "fields": fields,
        "sections": sections,
        "notes": notes,
        "unclear_notice": unclear_notice,
    }


class OCRService:
    """
    Extracts text from images (signboards, labels, documents, handwriting) and PDFs,
    then optionally explains contents and detects important details (prices, expiry dates, etc.).
    """

    def __init__(self) -> None:
        self._easyocr_reader = None

    def _get_easyocr_reader(self):
        if easyocr is None:
            return None
        if self._easyocr_reader is None:
            self._easyocr_reader = easyocr.Reader(["en"], gpu=False)
        return self._easyocr_reader

    def extract_text_from_pdf(self, pdf_bytes: bytes) -> str:
        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            pages = []
            for idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    pages.append(f"--- Page {idx} ---\n{txt}")
            return "\n\n".join(pages).strip()
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to read PDF document: {str(exc)}",
            ) from exc

    async def extract_text_from_image(
        self,
        image_bytes: bytes,
        image_data_url: str,
        handwriting: bool = False,
    ) -> Dict[str, str]:
        """
        Use Google Gemini multimodal OCR for high-accuracy printed and handwritten text extraction
        preserving paragraphs, or EasyOCR if explicitly available and Gemini is unconfigured.
        """
        settings = get_settings()
        if settings.gemini_configured:
            model = settings.gemini_model
            instruction = (
                "Extract ALL handwritten text from this image as accurately as possible. "
                "Preserve line breaks and paragraphs. If any word is unclear, mark it as [unclear]."
                if handwriting
                else "Extract ALL visible text from this image (signboards, labels, notices, or documents). "
                "Preserve paragraphs and reading order. Return only the extracted text."
            )
            image_part = image_data_url_to_part(image_data_url)
            with tracing.trace_llm("ocr.vision_extract", {"model": model, "handwriting": handwriting}):
                t0 = time.perf_counter()
                try:
                    text = await generate_gemini_text(
                        contents=[types.Part.from_text(text=instruction), image_part],
                        system_instruction=(
                            "You are an accurate OCR text extractor. Return only the exact visible text "
                            "from the image without adding commentary."
                        ),
                        temperature=0.1,
                        max_output_tokens=1500,
                        service_label="OCR extraction",
                        feature="handwriting_reader" if handwriting else "smart_document_reader",
                        model=model,
                    )
                    OCR_DURATION_SECONDS.labels(engine=model).observe(time.perf_counter() - t0)
                    OCR_REQUESTS_TOTAL.labels(engine=model, status="success").inc()
                    return {"text": text, "engine": model}
                except Exception as exc:
                    OCR_DURATION_SECONDS.labels(engine=model).observe(time.perf_counter() - t0)
                    OCR_REQUESTS_TOTAL.labels(engine=model, status="error").inc()
                    APP_ERRORS_TOTAL.labels(
                        feature="handwriting_reader" if handwriting else "smart_document_reader",
                        error_type="ocr_error",
                    ).inc()
                    # Fall through to EasyOCR if installed
                    if easyocr is None:
                        if isinstance(exc, HTTPException):
                            raise
                        raise HTTPException(
                            status_code=502,
                            detail="OCR extraction failed. Please try again.",
                        ) from exc

        reader = self._get_easyocr_reader()
        if reader is not None:
            try:
                results = reader.readtext(image_bytes, detail=0, paragraph=True)
                text = "\n".join(str(line) for line in results).strip()
                OCR_REQUESTS_TOTAL.labels(engine="easyocr", status="success").inc()
                return {"text": text, "engine": "easyocr"}
            except Exception as exc:
                OCR_REQUESTS_TOTAL.labels(engine="easyocr", status="error").inc()
                raise HTTPException(status_code=500, detail=f"EasyOCR failed: {str(exc)}") from exc

        raise HTTPException(
            status_code=503,
            detail=(
                "OCR requires GEMINI_API_KEY in backend/.env (or local EasyOCR installation). "
                "Please configure GEMINI_API_KEY to extract text from images."
            ),
        )

    async def analyze_extracted_text(
        self,
        text: str,
        language: str = "en",
        explain_simple: bool = True,
    ) -> Dict[str, Any]:
        """Extract important information, structured layout, and simple explanation."""
        if not text.strip():
            return {
                "simple_explanation": "No readable text was found in the uploaded file.",
                "important_information": {
                    "prices": [],
                    "expiry_dates": [],
                    "dates": [],
                    "product_names": [],
                    "key_instructions": [],
                },
                "formatted_document": None,
            }

        settings = get_settings()
        if not settings.gemini_configured:
            # Regex fallback for basic info when Gemini is not configured
            prices = re.findall(r"(?:[$₹€£]|Rs\.?|INR|USD)\s?\d+(?:[.,]\d{1,2})?", text, re.IGNORECASE)
            dates = re.findall(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", text)
            return {
                "simple_explanation": (
                    "Text extracted successfully. Configure GEMINI_API_KEY in backend/.env "
                    "for AI-powered simple explanations."
                ),
                "important_information": {
                    "prices": list(dict.fromkeys(prices))[:10],
                    "expiry_dates": [],
                    "dates": list(dict.fromkeys(dates))[:10],
                    "product_names": [],
                    "key_instructions": [],
                },
                "formatted_document": _parse_structured_document(text),
            }

        model = settings.gemini_model
        system_prompt = build_system_prompt(
            language=language,
            simple_mode=explain_simple,
            task_context=(
                "Organize and explain the extracted document text in clean plain text without asterisks or Markdown bold. "
                "Preserve all numbers, names, dates, amounts, and identifiers EXACTLY as they appear in the extracted text. "
                "Never invent or guess missing details. If any part is unclear or marked [unclear], note that it needs verification. "
                "Return valid JSON only."
            ),
        )
        prompt = (
            "Analyze the following extracted OCR text and return valid JSON with this exact schema:\n"
            "{\n"
            '  "simple_explanation": "Clear explanation of the document in simple, accessible language",\n'
            '  "important_information": {\n'
            '    "prices": ["..."],\n'
            '    "expiry_dates": ["..."],\n'
            '    "dates": ["..."],\n'
            '    "product_names": ["..."],\n'
            '    "key_instructions": ["..."]\n'
            "  },\n"
            '  "formatted_document": {\n'
            '    "document_type": "payment_receipt | application_form | notice | product_label | general_document",\n'
            '    "title": "Detected document title or heading, or empty string",\n'
            '    "status_badge": "Explicit status if present such as Payment Successful, or null",\n'
            '    "highlights": [{"label": "Key field like Payment ID or Total Amount", "value": "Exact value"}],\n'
            '    "fields": [{"label": "Field name", "value": "Exact value"}],\n'
            '    "sections": [{"heading": "Section heading", "content": "Clean paragraph text"}],\n'
            '    "notes": ["Important note or next step preserved accurately"],\n'
            '    "unclear_notice": "Note if any OCR text is unclear and needs verification, or null"\n'
            "  }\n"
            "}\n\n"
            f"Extracted Text:\n{text[:8000]}"
        )
        with tracing.trace_llm("ocr.analyze_text", {"model": model, "language": language}):
            try:
                raw = await generate_gemini_text(
                    contents=prompt,
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=1500,
                    service_label="OCR analysis",
                    feature="smart_document_reader",
                    model=model,
                )
                AI_REQUESTS_TOTAL.labels(service="ocr_analysis", model=model, status="success").inc()
            except Exception as exc:
                AI_REQUESTS_TOTAL.labels(service="ocr_analysis", model=model, status="error").inc()
                APP_ERRORS_TOTAL.labels(feature="smart_document_reader", error_type="ocr_analysis_error").inc()
                return {
                    "simple_explanation": "Text extracted, but AI explanation is temporarily unavailable.",
                    "important_information": {
                        "prices": [],
                        "expiry_dates": [],
                        "dates": [],
                        "product_names": [],
                        "key_instructions": [],
                    },
                    "formatted_document": _parse_structured_document(text),
                }

        parsed = extract_json_block(raw)
        if parsed and isinstance(parsed, dict):
            info = parsed.get("important_information", {})
            if not isinstance(info, dict):
                info = {}
            formatted_doc = _normalize_formatted_document(parsed.get("formatted_document"), text)
            return {
                "simple_explanation": format_plain_response(str(parsed.get("simple_explanation", ""))),
                "important_information": {
                    "prices": [str(x) for x in info.get("prices", []) if x],
                    "expiry_dates": [str(x) for x in info.get("expiry_dates", []) if x],
                    "dates": [str(x) for x in info.get("dates", []) if x],
                    "product_names": [str(x) for x in info.get("product_names", []) if x],
                    "key_instructions": [format_plain_response(str(x)) for x in info.get("key_instructions", []) if x],
                },
                "formatted_document": formatted_doc,
            }

        return {
            "simple_explanation": format_plain_response(raw),
            "important_information": {
                "prices": [],
                "expiry_dates": [],
                "dates": [],
                "product_names": [],
                "key_instructions": [],
            },
            "formatted_document": _parse_structured_document(text),
        }


ocr_service = OCRService()
