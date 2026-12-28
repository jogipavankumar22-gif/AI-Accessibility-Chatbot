import uuid
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from app.database.mongodb import db_manager
from app.models.schemas import utc_now_iso
from app.services.vision_service import vision_service


class ConversationService:
    """Manages contextual conversations, image/document links, and history persistence."""

    async def start_image_conversation(
        self,
        user_id: str,
        image_id: str,
        filename: str,
        description: str,
        session_id: str = "",
    ) -> str:
        conversation_id = str(uuid.uuid4())
        now = utc_now_iso()
        doc = {
            "conversation_id": conversation_id,
            "user_id": user_id,
            "session_id": session_id,
            "title": f"Image: {filename}",
            "image_id": image_id,
            "messages": [
                {
                    "role": "assistant",
                    "content": description,
                    "timestamp": now,
                }
            ],
            "timestamp": now,
            "updated_at": now,
        }
        await db_manager.upsert("conversations", "conversation_id", doc)
        return conversation_id

    async def handle_chat(
        self,
        user_id: str,
        message: str,
        conversation_id: Optional[str] = None,
        image_id: Optional[str] = None,
        document_id: Optional[str] = None,
        language: str = "en",
        simple_mode: bool = False,
        session_id: str = "",
    ) -> Dict[str, Any]:
        conv: Optional[Dict[str, Any]] = None
        if conversation_id:
            conv = await db_manager.get_one("conversations", "conversation_id", conversation_id)
            if conv is not None and conv.get("user_id") != user_id:
                raise HTTPException(
                    status_code=403,
                    detail="You do not have permission to access this conversation.",
                )

        if conv is None:
            conversation_id = conversation_id or str(uuid.uuid4())
            conv = {
                "conversation_id": conversation_id,
                "user_id": user_id,
                "session_id": session_id,
                "title": message[:60],
                "image_id": image_id,
                "document_id": document_id,
                "messages": [],
                "timestamp": utc_now_iso(),
                "updated_at": utc_now_iso(),
            }

        effective_image_id = image_id or conv.get("image_id")
        effective_doc_id = document_id or conv.get("document_id")

        image_data_url: Optional[str] = None
        context_text = ""

        if effective_image_id:
            img_record = await db_manager.get_one("analyzed_images", "image_id", effective_image_id)
            if img_record:
                if img_record.get("user_id") != user_id:
                    raise HTTPException(
                        status_code=403,
                        detail="You do not have permission to access this image.",
                    )
                image_data_url = img_record.get("image_data_url") or img_record.get("image_reference")
                context_text += f"Analyzed image ({img_record.get('filename', 'image')}):\n{img_record.get('ai_description', '')}\n"
                detected = img_record.get("detected_objects") or []
                if detected:
                    obj_names = ", ".join(str(o.get("name", "")) for o in detected if isinstance(o, dict) and o.get("name"))
                    if obj_names:
                        context_text += f"Detected objects: {obj_names}\n"

        if effective_doc_id:
            doc_record = await db_manager.get_one("documents", "document_id", effective_doc_id)
            if doc_record:
                if doc_record.get("user_id") != user_id:
                    raise HTTPException(
                        status_code=403,
                        detail="You do not have permission to access this document.",
                    )
                doc_name = doc_record.get("filename", "document")
                doc_summary = doc_record.get("summary", "")
                context_text += f"\nUploaded document ({doc_name}):\n"
                if doc_summary:
                    context_text += f"Summary: {doc_summary}\n"
                context_text += f"Extracted text:\n{doc_record.get('extracted_text', '')[:4000]}\n"

        history: List[Dict[str, str]] = conv.get("messages", [])
        result = await vision_service.answer_visual_question(
            image_data_url=image_data_url,
            question=message,
            history=history,
            image_description=context_text,
            language=language,
            simple_mode=simple_mode,
        )

        now = utc_now_iso()
        history.append({"role": "user", "content": message, "timestamp": now})
        history.append({"role": "assistant", "content": result["reply"], "timestamp": now})

        conv["messages"] = history
        conv["image_id"] = effective_image_id
        conv["document_id"] = effective_doc_id
        conv["updated_at"] = now
        await db_manager.upsert("conversations", "conversation_id", conv)

        return {
            "conversation_id": conversation_id,
            "reply": result["reply"],
            "language": language,
            "image_id": effective_image_id,
            "model": result["model"],
            "messages": history,
        }


conversation_service = ConversationService()
