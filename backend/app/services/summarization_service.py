from typing import Any, Dict
from fastapi import HTTPException
from app.config.prompts import build_system_prompt, format_plain_response
from app.config.settings import get_settings
from app.services.gemini_client import extract_json_block, generate_gemini_text
from app.utils.metrics import AI_REQUESTS_TOTAL
from app.utils.tracing import tracing


class SummarizationService:
    """Summarizes long documents, extracts key points, dates, amounts, and simple explanations."""

    async def summarize(
        self,
        text: str,
        language: str = "en",
        simple_mode: bool = True,
    ) -> Dict[str, Any]:
        settings = get_settings()
        model = settings.gemini_model

        system_prompt = build_system_prompt(
            language=language,
            simple_mode=simple_mode,
            task_context=(
                "Summarize the document in plain, voice-friendly language. "
                "Preserve important dates, prices, names, and instructions. Return valid JSON only."
            ),
        )

        prompt = (
            "Summarize the following document and return valid JSON with this exact schema:\n"
            "{\n"
            '  "summary": "Concise overall summary in short, clear sentences",\n'
            '  "key_points": ["Key point 1", "Key point 2"],\n'
            '  "simple_explanation": "Very simple everyday explanation of what this document means",\n'
            '  "important_information": {\n'
            '    "prices": ["Any prices or amounts"],\n'
            '    "expiry_dates": ["Any expiry dates"],\n'
            '    "dates": ["Any other important dates"],\n'
            '    "product_names": ["Products or entities"],\n'
            '    "key_instructions": ["Actionable instructions or deadlines"]\n'
            "  }\n"
            "}\n\n"
            f"Document:\n{text[:15000]}"
        )

        with tracing.trace_llm("summarization.summarize", {"language": language}):
            try:
                raw = await generate_gemini_text(
                    contents=prompt,
                    system_instruction=system_prompt,
                    temperature=0.2,
                    max_output_tokens=1400,
                    service_label="Summarization",
                    feature="summarizer",
                    model=model,
                )
                AI_REQUESTS_TOTAL.labels(service="summarization", model=model, status="success").inc()
            except HTTPException:
                AI_REQUESTS_TOTAL.labels(service="summarization", model=model, status="error").inc()
                raise

        parsed = extract_json_block(raw)
        if parsed and isinstance(parsed, dict):
            info = parsed.get("important_information", {})
            if not isinstance(info, dict):
                info = {}
            return {
                "summary": format_plain_response(str(parsed.get("summary", ""))),
                "key_points": [format_plain_response(str(p)) for p in parsed.get("key_points", []) if p],
                "simple_explanation": format_plain_response(str(parsed.get("simple_explanation", ""))),
                "important_information": {
                    "prices": [str(x) for x in info.get("prices", []) if x],
                    "expiry_dates": [str(x) for x in info.get("expiry_dates", []) if x],
                    "dates": [str(x) for x in info.get("dates", []) if x],
                    "product_names": [str(x) for x in info.get("product_names", []) if x],
                    "key_instructions": [format_plain_response(str(x)) for x in info.get("key_instructions", []) if x],
                },
                "model": model,
            }

        plain_raw = format_plain_response(raw)
        return {
            "summary": plain_raw,
            "key_points": [],
            "simple_explanation": plain_raw,
            "important_information": {
                "prices": [],
                "expiry_dates": [],
                "dates": [],
                "product_names": [],
                "key_instructions": [],
            },
            "model": model,
        }


summarization_service = SummarizationService()
