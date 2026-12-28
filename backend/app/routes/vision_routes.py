import uuid
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from app.database.mongodb import db_manager
from app.models.schemas import CurrencyResponse, ImageAnalysisResponse, UploadResponse, utc_now_iso
from app.services.conversation_service import conversation_service
from app.services.currency_service import currency_service
from app.services.image_service import image_service
from app.services.ocr_service import ocr_service
from app.services.vision_service import vision_service
from app.utils.auth import AuthenticatedUser, get_current_user
from app.utils.validators import ALLOWED_DOCUMENT_TYPES, ALLOWED_IMAGE_TYPES, validate_upload

router = APIRouter(tags=["Vision & Upload"])


@router.post("/upload", response_model=UploadResponse)
async def upload_file(
    file: UploadFile = File(...),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_bytes = await validate_upload(file, ALLOWED_DOCUMENT_TYPES, kind_label="file")
    filename = file.filename or "uploaded_file"
    content_type = (file.content_type or "application/octet-stream").lower()
    file_id = str(uuid.uuid4())

    is_pdf = content_type == "application/pdf" or filename.lower().endswith(".pdf")
    preview_data_url: Optional[str] = None
    extracted_text: Optional[str] = None

    if is_pdf:
        kind = "pdf"
        extracted_text = ocr_service.extract_text_from_pdf(raw_bytes)
    else:
        kind = "image"
        _, preview_data_url, _ = image_service.process_image(raw_bytes)

    record = {
        "file_id": file_id,
        "user_id": current_user.user_id,
        "session_id": current_user.activity_session_id,
        "filename": filename,
        "content_type": content_type,
        "size_bytes": len(raw_bytes),
        "kind": kind,
        "timestamp": utc_now_iso(),
    }
    await db_manager.upsert("uploads", "file_id", record)

    return UploadResponse(
        file_id=file_id,
        filename=filename,
        content_type=content_type,
        size_bytes=len(raw_bytes),
        kind=kind,
        preview_data_url=preview_data_url,
        extracted_text=extracted_text,
    )


@router.post("/analyze-image", response_model=ImageAnalysisResponse)
async def analyze_image(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    prompt_hint: str = Form(default=""),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_bytes = await validate_upload(file, ALLOWED_IMAGE_TYPES, kind_label="image")
    filename = file.filename or "camera_capture.jpg"
    _, data_url, thumb_url = image_service.process_image(raw_bytes)

    analysis = await vision_service.analyze_image(
        image_data_url=data_url,
        language=language,
        prompt_hint=prompt_hint,
    )

    image_id = str(uuid.uuid4())
    now = utc_now_iso()

    conversation_id = await conversation_service.start_image_conversation(
        user_id=current_user.user_id,
        image_id=image_id,
        filename=filename,
        description=analysis["description"],
        session_id=current_user.activity_session_id,
    )

    image_doc = {
        "image_id": image_id,
        "user_id": current_user.user_id,
        "session_id": current_user.activity_session_id,
        "filename": filename,
        "image_reference": thumb_url,
        "image_data_url": data_url,
        "ai_description": analysis["description"],
        "detected_objects": analysis["detected_objects"],
        "conversation_id": conversation_id,
        "timestamp": now,
    }
    await db_manager.upsert("analyzed_images", "image_id", image_doc)
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        conversation_id=conversation_id,
        resource_id=image_id,
        feature="ai_image_assistant",
        title=f"Image Analysis: {filename}",
        input_summary=prompt_hint or filename,
        output_summary=analysis["description"][:300],
        status="success",
    )

    return ImageAnalysisResponse(
        image_id=image_id,
        conversation_id=conversation_id,
        filename=filename,
        description=analysis["description"],
        detected_objects=analysis["detected_objects"],
        model=analysis["model"],
        timestamp=now,
    )


@router.get("/images/{image_id}")
async def get_analyzed_image(
    image_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    img = await db_manager.get_one_for_user(
        "analyzed_images", "image_id", image_id, current_user.user_id
    )
    if not img:
        raise HTTPException(status_code=404, detail="Image record not found.")
    return img


@router.post("/currency-reader", response_model=CurrencyResponse)
async def read_currency(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_bytes = await validate_upload(file, ALLOWED_IMAGE_TYPES, kind_label="image")
    _, data_url, _ = image_service.process_image(raw_bytes)
    result = await currency_service.identify_currency(image_data_url=data_url, language=language)
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        feature="currency_reader",
        title=f"Currency: {result.get('denomination', 'Detected note')}",
        input_summary=file.filename or "currency_image",
        output_summary=result.get("announcement_text", "")[:300],
        status="success",
    )
    return CurrencyResponse(**result)
