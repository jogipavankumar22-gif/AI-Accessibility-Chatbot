import time
from fastapi import APIRouter, Depends
from app.config.prompts import build_system_prompt, format_plain_response
from app.config.settings import get_settings
from app.models.schemas import (
    BKTObservationRequest,
    BKTProfileResponse,
    BKTResetRequest,
    CameraGuidanceRequest,
    CameraGuidanceResponse,
    PageOverviewRequest,
    PageOverviewResponse,
    VoiceIntentRequest,
    VoiceIntentResponse,
)
from app.services.bkt_service import bkt_service
from app.services.camera_guidance_service import analyze_camera_frame
from app.services.gemini_client import generate_gemini_text
from app.services.intent_service import intent_service
from app.utils.auth import AuthenticatedUser, get_current_user
from app.utils.metrics import (
    BKT_UPDATES_TOTAL,
    VOICE_NAV_DURATION_SECONDS,
    VOICE_NAVIGATION_TOTAL,
)

router = APIRouter(tags=["Audio Navigation & BKT"])


@router.post("/navigation/intent", response_model=VoiceIntentResponse)
async def recognize_intent(
    payload: VoiceIntentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    t0 = time.perf_counter()
    result = await intent_service.recognize(
        transcript=payload.transcript,
        current_route=payload.current_route,
        language=payload.language,
    )
    action = str(result.get("action", "unknown"))
    VOICE_NAV_DURATION_SECONDS.labels(action=action).observe(time.perf_counter() - t0)
    VOICE_NAVIGATION_TOTAL.labels(
        action=action,
        source=str(result.get("source", "deterministic")),
    ).inc()
    return VoiceIntentResponse(**result)


@router.get("/bkt/profile", response_model=BKTProfileResponse)
async def get_bkt_profile(current_user: AuthenticatedUser = Depends(get_current_user)):
    result = await bkt_service.get_profile(current_user.user_id)
    return BKTProfileResponse(**result)


@router.post("/bkt/observe", response_model=BKTProfileResponse)
async def observe_bkt_skill(
    payload: BKTObservationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = await bkt_service.observe(
        user_id=current_user.user_id,
        skill_id=payload.skill_id,
        correct=payload.correct,
        event_type=payload.event_type,
    )
    BKT_UPDATES_TOTAL.labels(
        skill_id=payload.skill_id,
        outcome="correct" if payload.correct else "incorrect",
    ).inc()
    return BKTProfileResponse(**result)


@router.post("/bkt/reset", response_model=BKTProfileResponse)
async def reset_bkt_profile(
    payload: BKTResetRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = await bkt_service.reset_profile(current_user.user_id)
    return BKTProfileResponse(**result)


@router.post("/camera/guidance", response_model=CameraGuidanceResponse)
async def camera_guidance(
    payload: CameraGuidanceRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = analyze_camera_frame(payload.image_data_url, language=payload.language)
    return CameraGuidanceResponse(**result)


@router.post("/navigation/page-overview", response_model=PageOverviewResponse)
async def generate_page_overview(
    payload: PageOverviewRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    sections_str = ", ".join(payload.sections[:8]) if payload.sections else "Main content"
    actions_str = ", ".join(payload.available_actions[:8]) if payload.available_actions else "Read the page"
    deterministic = (
        f"You are on {payload.page_name}. "
        f"{payload.purpose} "
        f"{payload.state_summary} "
        f"Available sections: {sections_str}. "
        f"Available actions: {actions_str}. "
        f"{payload.suggested_command}"
    ).strip()

    settings = get_settings()
    if not settings.gemini_configured:
        return PageOverviewResponse(overview_text=deterministic, source="deterministic")

    detailed = payload.guidance_level == "beginner"
    system_prompt = build_system_prompt(
        language=payload.language,
        detailed=detailed,
        task_context=(
            "Create a concise, voice-friendly spoken overview of the current VisionMate page "
            "using ONLY the provided structured metadata. NEVER invent buttons, features, results, "
            "or actions that are not listed. Use plain text with no asterisks."
        ),
    )
    prompt = (
        f"Page Name: {payload.page_name}\n"
        f"Purpose: {payload.purpose}\n"
        f"Current State: {payload.state_summary}\n"
        f"Sections: {sections_str}\n"
        f"Available Actions: {actions_str}\n"
        f"Suggested Next Command: {payload.suggested_command}\n"
    )
    try:
        text = await generate_gemini_text(
            contents=prompt,
            system_instruction=system_prompt,
            temperature=0.2,
            max_output_tokens=260,
            service_label="Page overview",
            timeout_seconds=12.0,
        )
        cleaned = format_plain_response(text)
        if cleaned:
            return PageOverviewResponse(overview_text=cleaned, source="gemini")
    except Exception:
        pass

    return PageOverviewResponse(overview_text=deterministic, source="deterministic")
