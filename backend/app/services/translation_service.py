from typing import Dict, List
from fastapi import HTTPException
from app.config.prompts import LANGUAGE_NAMES, build_system_prompt, format_plain_response
from app.config.settings import get_settings
from app.services.gemini_client import generate_gemini_text
from app.utils.metrics import AI_REQUESTS_TOTAL
from app.utils.tracing import tracing

_MAX_CHUNK_CHARS = 6000


def _split_into_chunks(text: str, max_chars: int = _MAX_CHUNK_CHARS) -> List[str]:
    """Split long documents at paragraph/line boundaries so nothing is silently truncated."""
    clean = text.strip()
    if len(clean) <= max_chars:
        return [clean]

    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for para in clean.split("\n\n"):
        if len(para) > max_chars:
            if current:
                chunks.append("\n\n".join(current))
                current = []
                current_len = 0
            for i in range(0, len(para), max_chars):
                chunks.append(para[i : i + max_chars])
            continue

        added_len = len(para) + (2 if current else 0)
        if current_len + added_len > max_chars:
            chunks.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += added_len

    if current:
        chunks.append("\n\n".join(current))

    return chunks


class TranslationService:
    """Multilingual translation and simplified explanation service powered by Google Gemini."""

    async def translate(
        self,
        text: str,
        target_language: str,
        source_language: str = "auto",
        simplify: bool = False,
    ) -> Dict[str, str]:
        settings = get_settings()
        model = settings.gemini_model

        if not text or not text.strip():
            raise HTTPException(status_code=400, detail="No document text available to translate.")
        if not target_language or not target_language.strip():
            raise HTTPException(status_code=400, detail="Please select a target language.")

        target_name = LANGUAGE_NAMES.get(target_language.lower(), target_language)
        simplify_instruction = (
            "Also simplify complex jargon so it is easy to understand for someone with reading difficulties."
            if simplify
            else "Preserve the full meaning, document structure, headings, paragraphs, names, dates, prices, and numbers accurately."
        )

        system_prompt = build_system_prompt(
            language=target_language,
            simple_mode=simplify,
            detailed=True,
            task_context=(
                f"Translate the user's text into {target_name} ({target_language}). "
                f"{simplify_instruction} Return only the translated text without extra commentary."
            ),
        )

        chunks = _split_into_chunks(text)
        translated_chunks: List[str] = []

        with tracing.trace_llm("translation.translate", {"target_language": target_language, "chunks": len(chunks)}):
            try:
                for chunk in chunks:
                    prompt = (
                        f"Translate the following text into {target_name} (code: {target_language}). "
                        f"Source language: {source_language}.\n\n"
                        f"{chunk}"
                    )
                    raw_translated = await generate_gemini_text(
                        contents=prompt,
                        system_instruction=system_prompt,
                        temperature=0.2,
                        max_output_tokens=4096,
                        service_label="Translation",
                        feature="translator",
                        model=model,
                    )
                    translated_chunks.append(format_plain_response(raw_translated))
                AI_REQUESTS_TOTAL.labels(service="translation", model=model, status="success").inc()
            except HTTPException:
                AI_REQUESTS_TOTAL.labels(service="translation", model=model, status="error").inc()
                raise

        translated = "\n\n".join(part for part in translated_chunks if part).strip()
        return {
            "original_text": text,
            "translated_text": translated,
            "target_language": target_language,
            "model": model,
        }


translation_service = TranslationService()
