import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from app.database.mongodb import db_manager
from app.models.schemas import (
    HandwritingResponse,
    ImportantInfo,
    OCRResponse,
    SummarizeRequest,
    SummarizeResponse,
    utc_now_iso,
)
from app.services.image_service import image_service
from app.services.ocr_service import ocr_service
from app.services.summarization_service import summarization_service
from app.services.vector_service import vector_service
from app.utils.auth import AuthenticatedUser, get_current_user
from app.utils.validators import ALLOWED_DOCUMENT_TYPES, ALLOWED_IMAGE_TYPES, validate_upload

router = APIRouter(tags=["OCR & Documents"])


@router.post("/ocr", response_model=OCRResponse)
async def extract_ocr(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    explain: bool = Form(default=True),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_bytes = await validate_upload(file, ALLOWED_DOCUMENT_TYPES, kind_label="document")
    filename = file.filename or "document"
    content_type = (file.content_type or "").lower()
    is_pdf = content_type == "application/pdf" or filename.lower().endswith(".pdf")

    if is_pdf:
        extracted_text = ocr_service.extract_text_from_pdf(raw_bytes)
        engine = "pypdf"
    else:
        processed_bytes, data_url, _ = image_service.process_image(raw_bytes)
        ocr_res = await ocr_service.extract_text_from_image(
            image_bytes=processed_bytes,
            image_data_url=data_url,
            handwriting=False,
        )
        extracted_text = ocr_res["text"]
        engine = ocr_res["engine"]

    analysis = (
        await ocr_service.analyze_extracted_text(extracted_text, language=language)
        if explain
        else {"simple_explanation": None, "important_information": {}}
    )

    document_id = str(uuid.uuid4())
    now = utc_now_iso()
    important_info = ImportantInfo(**(analysis.get("important_information") or {}))

    doc_record = {
        "document_id": document_id,
        "user_id": current_user.user_id,
        "session_id": current_user.activity_session_id,
        "filename": filename,
        "extracted_text": extracted_text,
        "summary": analysis.get("simple_explanation") or "",
        "important_information": important_info.model_dump(),
        "formatted_document": analysis.get("formatted_document"),
        "timestamp": now,
    }
    await db_manager.upsert("documents", "document_id", doc_record)
    vector_service.index_document(document_id, filename, extracted_text, user_id=current_user.user_id)
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        resource_id=document_id,
        feature="smart_document_reader",
        title=f"Document OCR: {filename}",
        input_summary=filename,
        output_summary=(analysis.get("simple_explanation") or extracted_text)[:300],
        status="success",
    )

    return OCRResponse(
        document_id=document_id,
        filename=filename,
        extracted_text=extracted_text,
        simple_explanation=analysis.get("simple_explanation"),
        important_information=important_info,
        formatted_document=analysis.get("formatted_document"),
        engine=engine,
        timestamp=now,
    )


@router.get("/documents/search")
async def search_documents(
    q: str = Query(..., min_length=1),
    top_k: int = Query(default=3, le=10),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    hits = vector_service.search(q, top_k=top_k, user_id=current_user.user_id)
    return {"query": q, "results": [{"document": d, "score": s} for d, s in hits]}


@router.get("/documents/{document_id}")
async def get_document(
    document_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    doc = await db_manager.get_one_for_user(
        "documents", "document_id", document_id, current_user.user_id
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return doc


@router.post("/summarize", response_model=SummarizeResponse)
async def summarize_document(
    payload: SummarizeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    result = await summarization_service.summarize(
        text=payload.text,
        language=payload.language,
        simple_mode=payload.simple_mode,
    )
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        feature="summarizer",
        title="Document Summary",
        input_summary=payload.text[:200],
        output_summary=result.get("summary", "")[:300],
        status="success",
    )
    return SummarizeResponse(**result)


@router.post("/handwriting-reader", response_model=HandwritingResponse)
async def read_handwriting(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    raw_bytes = await validate_upload(file, ALLOWED_IMAGE_TYPES, kind_label="image")
    filename = file.filename or "handwriting.jpg"
    processed_bytes, data_url, _ = image_service.process_image(raw_bytes)

    ocr_res = await ocr_service.extract_text_from_image(
        image_bytes=processed_bytes,
        image_data_url=data_url,
        handwriting=True,
    )
    extracted_text = ocr_res["text"]
    analysis = await ocr_service.analyze_extracted_text(extracted_text, language=language)

    document_id = str(uuid.uuid4())
    await db_manager.upsert(
        "documents",
        "document_id",
        {
            "document_id": document_id,
            "user_id": current_user.user_id,
            "session_id": current_user.activity_session_id,
            "filename": f"Handwriting: {filename}",
            "extracted_text": extracted_text,
            "summary": analysis.get("simple_explanation") or "",
            "important_information": analysis.get("important_information") or {},
            "timestamp": utc_now_iso(),
        },
    )
    await db_manager.record_activity(
        user_id=current_user.user_id,
        session_id=current_user.activity_session_id,
        resource_id=document_id,
        feature="handwriting_reader",
        title=f"Handwriting: {filename}",
        input_summary=filename,
        output_summary=extracted_text[:300],
        status="success",
    )

    return HandwritingResponse(
        document_id=document_id,
        filename=filename,
        extracted_text=extracted_text,
        explanation=analysis.get("simple_explanation") or "",
        engine=ocr_res["engine"],
    )
