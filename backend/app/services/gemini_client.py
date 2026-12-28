import asyncio
import base64
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Union
from fastapi import HTTPException
from google import genai
from google.genai import errors, types
from app.config.settings import get_settings
from app.utils.metrics import (
    APP_ERRORS_TOTAL,
    GEMINI_DURATION_SECONDS,
    GEMINI_ESTIMATED_COST_USD_TOTAL,
    GEMINI_RATE_LIMIT_ERRORS_TOTAL,
    GEMINI_TOKENS_TOTAL,
    GEMINI_USAGE_MISSING_TOTAL,
)

logger = logging.getLogger("visionmate.gemini")
FALLBACK_GEMINI_MODEL = "gemini-3.5-flash-lite"


def get_gemini_client() -> genai.Client:
    """Create a centralized Google Gen AI client using backend environment configuration."""
    settings = get_settings()
    if not settings.gemini_configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "Gemini API key is not configured. Please set GEMINI_API_KEY in "
                "backend/.env to enable AI vision, chat, and document features."
            ),
        )
    return genai.Client(api_key=settings.gemini_api_key)


def extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    """Extract JSON object from LLM output, handling markdown code fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    try:
        return json.loads(cleaned)
    except Exception:
        return None


def image_data_url_to_part(image_data_url: str) -> types.Part:
    """Convert a base64 data URL (e.g. data:image/jpeg;base64,...) into a Gemini Part."""
    match = re.match(r"^data:([^;]+);base64,(.+)$", (image_data_url or "").strip(), re.DOTALL)
    if not match:
        raise HTTPException(status_code=400, detail="Invalid image data format.")
    mime_type = match.group(1).strip() or "image/jpeg"
    try:
        raw_bytes = base64.b64decode(match.group(2))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Could not decode image data.") from exc
    return types.Part.from_bytes(data=raw_bytes, mime_type=mime_type)


def build_chat_contents(
    question: str,
    history: List[Dict[str, str]],
    image_data_url: Optional[str] = None,
) -> List[types.Content]:
    """Convert VisionMate conversation history and current turn into Gemini Content objects."""
    contents: List[types.Content] = []
    for msg in history[-12:]:
        role = msg.get("role", "user")
        text = (msg.get("content") or "").strip()
        if not text:
            continue
        gemini_role = "model" if role == "assistant" else "user"
        contents.append(
            types.Content(
                role=gemini_role,
                parts=[types.Part.from_text(text=text)],
            )
        )

    user_parts: List[types.Part] = [types.Part.from_text(text=question)]
    if image_data_url:
        user_parts.append(image_data_url_to_part(image_data_url))

    contents.append(types.Content(role="user", parts=user_parts))
    return contents


def _map_gemini_error(exc: Exception, service_label: str) -> HTTPException:
    """Map Gemini SDK/network errors to safe HTTPExceptions without exposing sensitive details."""
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None)
        msg = (getattr(exc, "message", "") or "").lower()
        if code in (401, 403) or "api key not valid" in msg or "api_key_invalid" in msg:
            return HTTPException(
                status_code=503,
                detail="Invalid Gemini API credentials. Please verify GEMINI_API_KEY in backend/.env.",
            )
        if code == 404 or "not found" in msg or "not supported" in msg:
            return HTTPException(
                status_code=502,
                detail="The configured Gemini model is unavailable. Please check GEMINI_MODEL in backend/.env.",
            )
        if code == 429 or "quota" in msg or "resource_exhausted" in msg:
            return HTTPException(
                status_code=429,
                detail="Gemini API quota or rate limit exceeded. Please try again shortly.",
            )
        if code == 400:
            return HTTPException(
                status_code=400,
                detail=f"{service_label} request could not be processed by Gemini.",
            )
        return HTTPException(
            status_code=502,
            detail=f"{service_label} service is temporarily unavailable. Please try again.",
        )
    return HTTPException(
        status_code=502,
        detail=f"{service_label} failed due to a network or AI service error. Please try again.",
    )


def _record_gemini_usage(response: Any, feature: str, model: str, settings: Any) -> None:
    """Record actual provider-reported token counts and estimated cost from Gemini usage_metadata."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        GEMINI_USAGE_MISSING_TOTAL.labels(feature=feature, model=model).inc()
        return

    prompt_tokens = getattr(usage, "prompt_token_count", None)
    output_tokens = getattr(usage, "candidates_token_count", None)
    total_tokens = getattr(usage, "total_token_count", None)
    cached_tokens = getattr(usage, "cached_content_token_count", None)
    thoughts_tokens = getattr(usage, "thoughts_token_count", None)

    recorded_any = False
    if prompt_tokens is not None:
        GEMINI_TOKENS_TOTAL.labels(feature=feature, model=model, token_type="input").inc(int(prompt_tokens))
        recorded_any = True
    if output_tokens is not None:
        GEMINI_TOKENS_TOTAL.labels(feature=feature, model=model, token_type="output").inc(int(output_tokens))
        recorded_any = True
    if total_tokens is not None:
        GEMINI_TOKENS_TOTAL.labels(feature=feature, model=model, token_type="total").inc(int(total_tokens))
        recorded_any = True
    if cached_tokens is not None and int(cached_tokens) > 0:
        GEMINI_TOKENS_TOTAL.labels(feature=feature, model=model, token_type="cached").inc(int(cached_tokens))
    if thoughts_tokens is not None and int(thoughts_tokens) > 0:
        GEMINI_TOKENS_TOTAL.labels(feature=feature, model=model, token_type="thoughts").inc(int(thoughts_tokens))

    if not recorded_any:
        GEMINI_USAGE_MISSING_TOTAL.labels(feature=feature, model=model).inc()
        return

    if getattr(settings, "gemini_billing_tier", "free_tier") != "unavailable":
        in_price = max(0.0, float(getattr(settings, "gemini_input_price_per_1m_usd", 0.0)))
        out_price = max(0.0, float(getattr(settings, "gemini_output_price_per_1m_usd", 0.0)))
        cost = ((prompt_tokens or 0) / 1_000_000.0) * in_price + ((output_tokens or 0) / 1_000_000.0) * out_price
        GEMINI_ESTIMATED_COST_USD_TOTAL.labels(feature=feature, model=model).inc(cost)


async def generate_gemini_text(
    *,
    contents: Union[str, List[Any]],
    system_instruction: str,
    temperature: float = 0.3,
    max_output_tokens: int = 1200,
    service_label: str = "AI service",
    feature: str = "general",
    model: Optional[str] = None,
    timeout_seconds: float = 45.0,
) -> str:
    """Execute an async Gemini generate_content request with timeout, token tracking, and fallback."""
    settings = get_settings()
    client = get_gemini_client()
    target_model = model or settings.gemini_model

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
    )

    t0 = time.perf_counter()
    try:
        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=target_model,
                contents=contents,
                config=config,
            ),
            timeout=timeout_seconds,
        )
        GEMINI_DURATION_SECONDS.labels(feature=feature, model=target_model).observe(time.perf_counter() - t0)
        _record_gemini_usage(response, feature, target_model, settings)
        return (response.text or "").strip()
    except asyncio.TimeoutError as exc:
        GEMINI_DURATION_SECONDS.labels(feature=feature, model=target_model).observe(time.perf_counter() - t0)
        APP_ERRORS_TOTAL.labels(feature=feature, error_type="gemini_timeout").inc()
        logger.warning("%s timed out on model %s after %.0fs", service_label, target_model, timeout_seconds)
        raise HTTPException(
            status_code=504,
            detail=f"{service_label} timed out. Please try again.",
        ) from exc
    except errors.APIError as exc:
        code = getattr(exc, "code", None)
        logger.warning("%s Gemini APIError (code=%s, model=%s)", service_label, code, target_model)
        if code == 429:
            GEMINI_RATE_LIMIT_ERRORS_TOTAL.labels(feature=feature, model=target_model).inc()
        if code == 404 and target_model != FALLBACK_GEMINI_MODEL:
            try:
                t_fb = time.perf_counter()
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=FALLBACK_GEMINI_MODEL,
                        contents=contents,
                        config=config,
                    ),
                    timeout=timeout_seconds,
                )
                GEMINI_DURATION_SECONDS.labels(feature=feature, model=FALLBACK_GEMINI_MODEL).observe(time.perf_counter() - t_fb)
                _record_gemini_usage(response, feature, FALLBACK_GEMINI_MODEL, settings)
                return (response.text or "").strip()
            except Exception as fallback_exc:
                APP_ERRORS_TOTAL.labels(feature=feature, error_type="gemini_error").inc()
                raise _map_gemini_error(fallback_exc, service_label) from fallback_exc
        APP_ERRORS_TOTAL.labels(feature=feature, error_type="gemini_error").inc()
        raise _map_gemini_error(exc, service_label) from exc
    except Exception as exc:
        APP_ERRORS_TOTAL.labels(feature=feature, error_type="gemini_error").inc()
        logger.warning("%s unexpected error (%s)", service_label, type(exc).__name__)
        raise _map_gemini_error(exc, service_label) from exc
