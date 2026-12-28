from fastapi import APIRouter, Depends, Response
from app.config.settings import get_settings
from app.database.mongodb import db_manager
from app.models.schemas import UserPreferencesUpdate
from app.utils.auth import AuthenticatedUser, get_current_user
from app.utils.metrics import metrics_response, refresh_system_metrics

router = APIRouter(tags=["System"])


@router.get("/health")
async def health_check():
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "gemini_configured": settings.gemini_configured,
        "gemini_model": settings.gemini_model,
        "whisper_configured": settings.groq_configured,
        "speech_to_text_available": settings.groq_configured,
        "whisper_model": settings.groq_whisper_model,
        "database_mode": db_manager.mode,
        "database_connected": db_manager.is_mongodb_connected,
        "database_error": db_manager.last_error,
        "mongodb_uri_configured": settings.mongodb_uri_configured,
        "auth_secret_configured": settings.auth_secret_configured,
        "vision_model": settings.gemini_model,
        "text_model": settings.gemini_model,
    }


@router.get("/metrics")
async def get_metrics():
    settings = get_settings()
    refresh_system_metrics(
        mongodb_connected=db_manager.is_mongodb_connected,
        pricing_configured=(settings.gemini_billing_tier != "unavailable"),
    )
    data, content_type = metrics_response()
    return Response(content=data, media_type=content_type)


@router.get("/preferences")
async def get_preferences(current_user: AuthenticatedUser = Depends(get_current_user)):
    return await db_manager.get_user_preferences(current_user.user_id)


@router.put("/preferences")
async def update_preferences(
    payload: UserPreferencesUpdate,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return await db_manager.save_user_preferences(
        user_id=current_user.user_id,
        preferences=payload.preferences,
        name=current_user.name,
        email=current_user.email,
    )
