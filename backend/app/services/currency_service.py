from typing import Dict
from fastapi import HTTPException
from google.genai import types
from app.config.prompts import build_system_prompt, format_plain_response
from app.config.settings import get_settings
from app.services.gemini_client import extract_json_block, generate_gemini_text, image_data_url_to_part
from app.utils.metrics import AI_REQUESTS_TOTAL
from app.utils.tracing import tracing


class CurrencyReaderService:
    """Identifies banknotes and currency denominations using Google Gemini multimodal vision."""

    async def identify_currency(
        self,
        image_data_url: str,
        language: str = "en",
    ) -> Dict[str, str]:
        settings = get_settings()
        model = settings.gemini_model

        system_prompt = build_system_prompt(
            language=language,
            task_context=(
                "Identify any currency note or coin visible in the image. "
                "If unclear or not visible, state that honestly. Return valid JSON only."
            ),
        )
        prompt = (
            "Identify any currency note or coin visible in this image. "
            "Return valid JSON with this exact schema:\n"
            "{\n"
            '  "currency_detected": "e.g., Indian Rupee (INR) or US Dollar (USD) or None detected",\n'
            '  "denomination": "e.g., 500 Rupees or 20 Dollars or Unknown",\n'
            '  "confidence_note": "Clear / Partially visible / Uncertain",\n'
            '  "announcement_text": "A short, clear sentence to read aloud to a user"\n'
            "}\n"
            "If no currency is visible or the denomination is unclear, state that honestly."
        )

        image_part = image_data_url_to_part(image_data_url)

        with tracing.trace_llm("currency.identify", {"model": model, "language": language}):
            try:
                raw = await generate_gemini_text(
                    contents=[types.Part.from_text(text=prompt), image_part],
                    system_instruction=system_prompt,
                    temperature=0.1,
                    max_output_tokens=500,
                    service_label="Currency recognition",
                    feature="currency_reader",
                    model=model,
                )
                AI_REQUESTS_TOTAL.labels(service="currency", model=model, status="success").inc()
            except HTTPException:
                AI_REQUESTS_TOTAL.labels(service="currency", model=model, status="error").inc()
                raise

        parsed = extract_json_block(raw)
        if parsed and isinstance(parsed, dict):
            return {
                "currency_detected": str(parsed.get("currency_detected", "Unknown")),
                "denomination": str(parsed.get("denomination", "Unknown")),
                "confidence_note": str(parsed.get("confidence_note", "Uncertain")),
                "announcement_text": format_plain_response(
                    str(
                        parsed.get(
                            "announcement_text",
                            f"Detected {parsed.get('denomination', 'unknown currency')}.",
                        )
                    )
                ),
                "model": model,
            }

        return {
            "currency_detected": "Unknown",
            "denomination": "Uncertain",
            "confidence_note": "Uncertain",
            "announcement_text": format_plain_response(raw) or "Could not clearly identify the currency note.",
            "model": model,
        }


currency_service = CurrencyReaderService()
