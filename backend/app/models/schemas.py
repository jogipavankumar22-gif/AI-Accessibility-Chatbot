from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class DetectedObject(BaseModel):
    name: str
    purpose: str = ""
    confidence_note: str = "AI-estimated"


class ImageAnalysisResponse(BaseModel):
    image_id: str
    conversation_id: str
    filename: str
    description: str
    detected_objects: List[DetectedObject] = Field(default_factory=list)
    uncertainty_notice: str = (
        "AI-generated visual descriptions may be imprecise. Do not rely on this "
        "as a replacement for mobility aids or safety-critical verification."
    )
    model: str
    timestamp: str = Field(default_factory=utc_now_iso)


class ImportantInfo(BaseModel):
    prices: List[str] = Field(default_factory=list)
    expiry_dates: List[str] = Field(default_factory=list)
    dates: List[str] = Field(default_factory=list)
    product_names: List[str] = Field(default_factory=list)
    key_instructions: List[str] = Field(default_factory=list)


class LabelValuePair(BaseModel):
    label: str
    value: str


class DocumentSection(BaseModel):
    heading: str = ""
    content: str


class FormattedDocument(BaseModel):
    document_type: str = "general_document"
    title: str = ""
    status_badge: Optional[str] = None
    highlights: List[LabelValuePair] = Field(default_factory=list)
    fields: List[LabelValuePair] = Field(default_factory=list)
    sections: List[DocumentSection] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    unclear_notice: Optional[str] = None


class OCRResponse(BaseModel):
    document_id: str
    filename: str
    extracted_text: str
    simple_explanation: Optional[str] = None
    important_information: ImportantInfo = Field(default_factory=ImportantInfo)
    formatted_document: Optional[FormattedDocument] = None
    engine: str
    uncertainty_notice: str = (
        "OCR and AI explanations may contain errors. Verify critical dates, prices, "
        "and medical or legal details independently."
    )
    timestamp: str = Field(default_factory=utc_now_iso)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    image_id: Optional[str] = None
    document_id: Optional[str] = None
    language: str = "en"
    simple_mode: bool = False
    user_id: str = "default-user"


class ChatMessage(BaseModel):
    role: str
    content: str
    timestamp: str = Field(default_factory=utc_now_iso)


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    language: str
    image_id: Optional[str] = None
    model: str
    messages: List[ChatMessage] = Field(default_factory=list)


class TranslateRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=100000)
    target_language: str = Field(..., min_length=2, max_length=40)
    source_language: str = "auto"
    simplify: bool = False


class TranslateResponse(BaseModel):
    original_text: str
    translated_text: str
    target_language: str
    model: str


class SummarizeRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=25000)
    language: str = "en"
    simple_mode: bool = True


class SummarizeResponse(BaseModel):
    summary: str
    key_points: List[str] = Field(default_factory=list)
    important_information: ImportantInfo = Field(default_factory=ImportantInfo)
    simple_explanation: str = ""
    model: str


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=1)
    confirm_password: str = Field(..., min_length=1)


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=1)



class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    language: str = "en"
    slow: bool = False


class CurrencyResponse(BaseModel):
    currency_detected: str
    denomination: str
    confidence_note: str
    announcement_text: str
    uncertainty_notice: str = (
        "Currency recognition is AI-assisted and not guaranteed. Verify banknotes "
        "through tactile features or trusted assistance for financial transactions."
    )
    model: str


class HandwritingResponse(BaseModel):
    document_id: str
    filename: str
    extracted_text: str
    explanation: str
    engine: str
    uncertainty_notice: str = (
        "Handwriting recognition may misread unclear strokes. Verify critical details."
    )


class AccessibilityPreferences(BaseModel):
    text_size: str = "medium"  # small, medium, large, xlarge
    text_spacing: str = "normal"  # normal, wide
    high_contrast: bool = False
    speech_speed: float = 1.0
    speech_volume: float = 1.0
    preferred_language: str = "en"
    preferred_voice: str = ""
    simplified_reading_mode: bool = False
    emergency_contact_name: str = ""
    emergency_contact_phone: str = ""
    # Audio Navigation & Adaptive BKT Guidance
    audio_navigation_enabled: bool = True
    adaptive_bkt_enabled: bool = True
    guidance_mode: str = "adaptive"  # adaptive, detailed, concise
    auto_announcements: bool = True
    continuous_listening: bool = False
    voice_command_language: str = "en"
    auto_page_overview: bool = False


class UserPreferencesUpdate(BaseModel):
    user_id: str = "default-user"
    name: Optional[str] = None
    email: Optional[str] = None
    preferences: AccessibilityPreferences


class UploadResponse(BaseModel):
    file_id: str
    filename: str
    content_type: str
    size_bytes: int
    kind: str
    preview_data_url: Optional[str] = None
    extracted_text: Optional[str] = None
    timestamp: str = Field(default_factory=utc_now_iso)


class HistoryResponse(BaseModel):
    conversations: List[Dict[str, Any]] = Field(default_factory=list)
    analyzed_images: List[Dict[str, Any]] = Field(default_factory=list)
    documents: List[Dict[str, Any]] = Field(default_factory=list)
    activities: List[Dict[str, Any]] = Field(default_factory=list)


class ConversationRenameRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class VoiceIntentRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=1000)
    current_route: str = "/"
    language: str = "en"
    user_id: str = "default-user"


class VoiceIntentResponse(BaseModel):
    intent_id: str
    target_feature: str
    action: str
    parameters: Dict[str, Any] = Field(default_factory=dict)
    requires_confirmation: bool = False
    ambiguous: bool = False
    clarification_prompt: Optional[str] = None
    skill_id: Optional[str] = None
    source: str = "deterministic"  # deterministic | gemini | fallback


class BKTObservationRequest(BaseModel):
    user_id: str = "default-user"
    skill_id: str
    correct: bool
    event_type: str = "task_execution"  # excluded error types never update mastery


class BKTResetRequest(BaseModel):
    user_id: str = "default-user"


class SkillMasteryOut(BaseModel):
    skill_id: str
    label: str
    mastery: float
    opportunities: int
    assistance_level: str  # beginner | intermediate | advanced
    last_updated: str


class BKTProfileResponse(BaseModel):
    user_id: str
    parameters: Dict[str, float]
    guidance_preference: str
    skills: Dict[str, SkillMasteryOut]


class CameraGuidanceRequest(BaseModel):
    image_data_url: str = Field(..., min_length=20)
    language: str = "en"


class CameraGuidanceResponse(BaseModel):
    is_blurry: bool
    blur_score: float
    lighting_status: str  # too_dark | too_bright | good
    brightness_score: float
    framing_status: str  # edge_clipped | centered | low_contrast
    ready_for_capture: bool
    guidance_text: str


class PageOverviewRequest(BaseModel):
    page_name: str
    route: str
    purpose: str = ""
    state_summary: str = ""
    sections: List[str] = Field(default_factory=list)
    available_actions: List[str] = Field(default_factory=list)
    suggested_command: str = ""
    language: str = "en"
    guidance_level: str = "intermediate"


class PageOverviewResponse(BaseModel):
    overview_text: str
    source: str = "deterministic"  # deterministic | gemini


class AuthRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class AuthResponse(BaseModel):
    token: str
    user_id: str
    email: str
    name: str
    session_id: str = ""
    activity_session_id: str = ""
    expires_at: str = ""
    auth_providers: List[str] = Field(default_factory=list)
    has_password: bool = True


class SessionInfoResponse(BaseModel):
    user_id: str
    email: str
    name: str
    session_id: str
    activity_session_id: str
    expires_at: str
    auth_providers: List[str] = Field(default_factory=list)
    has_password: bool = True
