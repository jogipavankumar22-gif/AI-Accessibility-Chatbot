from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from app.database.mongodb import db_manager
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationRenameRequest,
    HistoryResponse,
    TTSRequest,
    TranslateRequest,
    TranslateResponse,
    utc_now_iso,
)
from app.services.conversation_service import conversation_service
from app.services.speech_service import speech_service
from app.services.translation_service import translation_service
from app.utils.auth import AuthenticatedUser, get_current_user
from app.utils.validators import ALLOWED_AUDIO_TYPES, validate_upload

router = APIRouter(tags=["Chat, Speech & History"])


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = await conversation_service.handle_chat(
        user_id=current_user.user_id,
        message=payload.message,
        conversation_id=payload.conversation_id,
        image_id=payload.image_id,
        document_id=payload.document_id,
        language=payload.language,
        simple_mode=payload.simple_mode,
        session_id=current_user.activity_session_id,
    )
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        conversation_id=result["conversation_id"],
        resource_id=result.get("image_id") or payload.document_id,
        feature="ai_chat",
        title=f"Chat: {payload.message[:60]}",
        input_summary=payload.message[:200],
        output_summary=result["reply"][:300],
        status="success",
    )
    return ChatResponse(**result)


@router.post("/translate", response_model=TranslateResponse)
async def translate_text(
    payload: TranslateRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = await translation_service.translate(
        text=payload.text,
        target_language=payload.target_language,
        source_language=payload.source_language,
        simplify=payload.simplify,
    )
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        feature="translator",
        title=f"Translation to {payload.target_language}",
        input_summary=payload.text[:200],
        output_summary=result.get("translated_text", "")[:300],
        status="success",
    )
    return TranslateResponse(**result)


@router.post("/speech-to-text")
async def speech_to_text(
    file: UploadFile = File(...),
    language: str = Form(default=""),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    audio_bytes = await validate_upload(file, ALLOWED_AUDIO_TYPES, kind_label="audio")
    res = await speech_service.speech_to_text(
        audio_bytes=audio_bytes,
        filename=file.filename or "recording.webm",
        language=language,
    )
    transcript = (res.get("text") or "").strip()
    if transcript:
        # Store only the sanitized transcript summary, NEVER raw audio
        await db_manager.record_activity(
            user_id=current_user.user_id,
            session_id=current_user.activity_session_id,
            feature="voice_assistant",
            title=f"Voice command: {transcript[:60]}",
            input_summary=transcript[:200],
            output_summary="Transcribed speech input",
            status="success",
        )
    return res


@router.post("/text-to-speech")
async def text_to_speech(
    payload: TTSRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    audio_bytes = speech_service.text_to_speech(
        text=payload.text,
        language=payload.language,
        slow=payload.slow,
    )
    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'inline; filename="speech.mp3"'},
    )


@router.get("/history", response_model=HistoryResponse)
async def get_history(current_user: AuthenticatedUser = Depends(get_current_user)):
    uid = current_user.user_id
    conversations = await db_manager.list_by_user("conversations", uid)
    analyzed_images = await db_manager.list_by_user("analyzed_images", uid)
    documents = await db_manager.list_by_user("documents", uid)
    activities = await db_manager.list_by_user("activity_history", uid, limit=100)

    clean_images = []
    for img in analyzed_images:
        item = dict(img)
        item.pop("image_data_url", None)
        clean_images.append(item)

    return HistoryResponse(
        conversations=conversations,
        analyzed_images=clean_images,
        documents=documents,
        activities=activities,
    )


@router.delete("/history/{item_id}")
async def delete_history_item(
    item_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    uid = current_user.user_id
    deleted_conv = await db_manager.delete_one_for_user("conversations", "conversation_id", item_id, uid)
    deleted_img = await db_manager.delete_one_for_user("analyzed_images", "image_id", item_id, uid)
    deleted_doc = await db_manager.delete_one_for_user("documents", "document_id", item_id, uid)
    deleted_act = await db_manager.delete_one_for_user("activity_history", "record_id", item_id, uid)
    if not (deleted_conv or deleted_img or deleted_doc or deleted_act):
        raise HTTPException(status_code=404, detail="History item not found.")
    return {"deleted": True, "id": item_id}


@router.delete("/history")
async def clear_personal_history(current_user: AuthenticatedUser = Depends(get_current_user)):
    uid = current_user.user_id
    deleted_counts = {
        "conversations": await db_manager.delete_many_by_user("conversations", uid),
        "analyzed_images": await db_manager.delete_many_by_user("analyzed_images", uid),
        "documents": await db_manager.delete_many_by_user("documents", uid),
        "activity_history": await db_manager.delete_many_by_user("activity_history", uid),
        "uploads": await db_manager.delete_many_by_user("uploads", uid),
    }
    return {"cleared": True, "deleted_counts": deleted_counts}


@router.get("/conversations")
async def list_conversations(current_user: AuthenticatedUser = Depends(get_current_user)):
    convs = await db_manager.list_by_user("conversations", current_user.user_id, limit=50)
    return {"conversations": convs}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    conv = await db_manager.get_one_for_user(
        "conversations", "conversation_id", conversation_id, current_user.user_id
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conv


@router.patch("/conversations/{conversation_id}")
async def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    conv = await db_manager.get_one_for_user(
        "conversations", "conversation_id", conversation_id, current_user.user_id
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv["title"] = payload.title.strip()
    conv["updated_at"] = utc_now_iso()
    await db_manager.upsert("conversations", "conversation_id", conv)
    return conv


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    deleted = await db_manager.delete_one_for_user(
        "conversations", "conversation_id", conversation_id, current_user.user_id
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "conversation_id": conversation_id}
