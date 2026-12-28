from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from google.genai import types
from app.config.prompts import build_system_prompt, format_plain_response, wants_detailed_response
from app.config.settings import get_settings
from app.services.gemini_client import (
    build_chat_contents,
    extract_json_block,
    generate_gemini_text,
    image_data_url_to_part,
)
from app.utils.metrics import AI_REQUESTS_TOTAL
from app.utils.tracing import tracing


class VisionAIService:
    """Multimodal vision and conversational understanding powered by Google Gemini."""

    async def analyze_image(
        self,
        image_data_url: str,
        language: str = "en",
        prompt_hint: str = "",
    ) -> Dict[str, Any]:
        settings = get_settings()
        model = settings.gemini_model

        system_prompt = build_system_prompt(
            language=language,
            detailed=wants_detailed_response(prompt_hint),
            task_context=(
                "Describe the uploaded image clearly, including objects, their positions "
                "(left, right, center, foreground, background), colors, and surroundings. "
                "Return valid JSON only."
            ),
        )
        user_prompt = (
            "Analyze this image and return valid JSON with this exact structure:\n"
            "{\n"
            '  "description": "A clear, natural, voice-friendly description of the scene, objects, colors, and positions.",\n'
            '  "detected_objects": [\n'
            '    {"name": "Object name", "purpose": "What it is used for", "confidence_note": "Clear / Partially visible / Uncertain"}\n'
            "  ]\n"
            "}\n"
        )
        if prompt_hint:
            user_prompt += f"\nAdditional user focus: {prompt_hint}"

        image_part = image_data_url_to_part(image_data_url)

        with tracing.trace_llm("vision.analyze_image", {"model": model, "language": language}):
            try:
                raw_content = await generate_gemini_text(
                    contents=[types.Part.from_text(text=user_prompt), image_part],
                    system_instruction=system_prompt,
                    temperature=0.3,
                    max_output_tokens=1200,
                    service_label="Vision AI",
                    feature="ai_image_assistant",
                    model=model,
                )
                AI_REQUESTS_TOTAL.labels(service="vision", model=model, status="success").inc()
            except HTTPException:
                AI_REQUESTS_TOTAL.labels(service="vision", model=model, status="error").inc()
                raise

        parsed = extract_json_block(raw_content)
        if parsed and isinstance(parsed, dict) and "description" in parsed:
            objects = parsed.get("detected_objects", [])
            if not isinstance(objects, list):
                objects = []
            return {
                "description": format_plain_response(str(parsed["description"])),
                "detected_objects": [
                    {
                        "name": format_plain_response(str(obj.get("name", "Unknown"))),
                        "purpose": format_plain_response(str(obj.get("purpose", ""))),
                        "confidence_note": str(obj.get("confidence_note", "AI-estimated")),
                    }
                    for obj in objects
                    if isinstance(obj, dict)
                ],
                "model": model,
            }

        return {
            "description": format_plain_response(raw_content) or "Unable to generate a description for this image.",
            "detected_objects": [],
            "model": model,
        }

    async def answer_visual_question(
        self,
        image_data_url: Optional[str],
        question: str,
        history: List[Dict[str, str]],
        image_description: str = "",
        language: str = "en",
        simple_mode: bool = False,
    ) -> Dict[str, str]:
        settings = get_settings()
        model = settings.gemini_model

        detailed = wants_detailed_response(question)
        system_prompt = build_system_prompt(
            language=language,
            simple_mode=simple_mode,
            detailed=detailed,
            extra_context=image_description,
        )

        contents = build_chat_contents(
            question=question,
            history=history,
            image_data_url=image_data_url,
        )

        with tracing.trace_llm("vision.visual_qa", {"model": model, "language": language}):
            try:
                raw_reply = await generate_gemini_text(
                    contents=contents,
                    system_instruction=system_prompt,
                    temperature=0.4,
                    max_output_tokens=900,
                    service_label="AI chat",
                    feature="ai_chat",
                    model=model,
                )
                AI_REQUESTS_TOTAL.labels(service="visual_qa", model=model, status="success").inc()
            except HTTPException:
                AI_REQUESTS_TOTAL.labels(service="visual_qa", model=model, status="error").inc()
                raise

        reply = format_plain_response(raw_reply)
        return {"reply": reply, "model": model}


vision_service = VisionAIService()
