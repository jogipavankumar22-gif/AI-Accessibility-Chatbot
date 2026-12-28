import re
from typing import Any, Dict, Optional
from app.config.prompts import build_system_prompt
from app.config.settings import get_settings
from app.services.gemini_client import extract_json_block, generate_gemini_text

# Centralized, validated Action Registry
ACTION_REGISTRY: Dict[str, Dict[str, Any]] = {
    "navigate": {
        "target_feature": "navigation",
        "skill_id": "basic_navigation",
        "requires_confirmation": False,
        "allowed_routes": [
            "/",
            "/dashboard",
            "/vision",
            "/reader",
            "/voice",
            "/history",
            "/settings",
            "/tools",
        ],
    },
    "scroll": {
        "target_feature": "navigation",
        "skill_id": "basic_navigation",
        "requires_confirmation": False,
        "allowed_directions": ["down", "up", "top", "bottom"],
    },
    "open_camera": {
        "target_feature": "vision",
        "skill_id": "camera_operation",
        "requires_confirmation": False,
        "route_requirement": "/vision",
    },
    "capture_photo": {
        "target_feature": "vision",
        "skill_id": "image_capture",
        "requires_confirmation": False,
        "route_requirement": "/vision",
    },
    "close_camera": {
        "target_feature": "vision",
        "skill_id": "camera_operation",
        "requires_confirmation": False,
        "route_requirement": "/vision",
    },
    "analyze_image": {
        "target_feature": "vision",
        "skill_id": "image_capture",
        "requires_confirmation": False,
        "route_requirement": "/vision",
    },
    "select_file": {
        "target_feature": "document_reader",
        "skill_id": "document_reading",
        "requires_confirmation": False,
    },
    "switch_view": {
        "target_feature": "document_reader",
        "skill_id": "document_reading",
        "requires_confirmation": False,
        "route_requirement": "/reader",
        "allowed_views": ["formatted", "raw"],
    },
    "copy_text": {
        "target_feature": "document_reader",
        "skill_id": "document_reading",
        "requires_confirmation": False,
        "route_requirement": "/reader",
    },
    "summarize_document": {
        "target_feature": "summarization",
        "skill_id": "summarization",
        "requires_confirmation": False,
    },
    "translate_text": {
        "target_feature": "translation",
        "skill_id": "translation",
        "requires_confirmation": False,
        "allowed_languages": ["en", "te", "hi", "ta", "kn", "ml"],
    },
    "read_aloud": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "pause_speech": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "resume_speech": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "stop_speech": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "set_speech_speed": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "update_accessibility": {
        "target_feature": "settings",
        "skill_id": "accessibility_settings",
        "requires_confirmation": False,
    },
    "repeat_announcement": {
        "target_feature": "audio_navigation",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "help_commands": {
        "target_feature": "audio_navigation",
        "skill_id": "basic_navigation",
        "requires_confirmation": False,
    },
    "cancel_action": {
        "target_feature": "audio_navigation",
        "skill_id": "basic_navigation",
        "requires_confirmation": False,
    },
    "confirm_action": {
        "target_feature": "audio_navigation",
        "skill_id": "basic_navigation",
        "requires_confirmation": False,
    },
    "trigger_sos": {
        "target_feature": "emergency_sos",
        "skill_id": "basic_navigation",
        "requires_confirmation": True,
        "route_requirement": "/tools",
    },
    "delete_history": {
        "target_feature": "history",
        "skill_id": "history_navigation",
        "requires_confirmation": True,
        "route_requirement": "/history",
    },
    "ask_question": {
        "target_feature": "voice_assistant",
        "skill_id": "voice_questions",
        "requires_confirmation": False,
    },
    "read_results": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
    "read_error": {
        "target_feature": "speech",
        "skill_id": "speech_controls",
        "requires_confirmation": False,
    },
}

_ROUTE_PATTERNS = [
    (re.compile(r"(\b(?:home|landing|main page)\b|హోమ్|होम|मुख्य पृष्ठ)", re.I), "/", "Home"),
    (re.compile(r"(\bdashboard\b|డాష్‌బోర్డ్|డ్యాష్‌బోర్డ్|डैशबोर्ड)", re.I), "/dashboard", "Dashboard"),
    (re.compile(r"(\b(?:ai image assistant|image assistant|ai vision|vision|describe image)\b|చిత్రం|तस्वीर)", re.I), "/vision", "AI Image Assistant"),
    (re.compile(r"(\b(?:smart document reader|document reader|doc reader|reader|ocr|read document)\b|డాక్యుమెంట్|दस्तावेज़)", re.I), "/reader", "Smart Document Reader"),
    (re.compile(r"(\b(?:voice assistant|voice page)\b|వాయిస్|वॉइस)", re.I), "/voice", "Voice Assistant"),
    (re.compile(r"(\b(?:conversation history|previous conversations|saved items|history)\b|చరిత్ర|इतिहास)", re.I), "/history", "History"),
    (re.compile(r"(\b(?:accessibility settings|settings|preferences)\b|సెట్టింగ్స్|सेटिंग्स)", re.I), "/settings", "Settings"),
    (re.compile(r"(\b(?:smart currency reader|currency reader|handwriting reader|document summarizer|summarizer|extra tools|tools|currency|handwriting|sos)\b|టూల్స్|उपकरण)", re.I), "/tools", "Extra Tools"),
    (re.compile(r"(\b(?:quick multilingual translator|multilingual translator|translator)\b)", re.I), "/dashboard", "Dashboard"),
]

_LANG_MAP = {
    "english": "en",
    "ఇంగ్లీష్": "en",
    "अंग्रेज़ी": "en",
    "telugu": "te",
    "తెలుగు": "te",
    "तेलुगु": "te",
    "hindi": "hi",
    "హిందీ": "hi",
    "हिंदी": "hi",
    "tamil": "ta",
    "kannada": "kn",
    "malayalam": "ml",
}


def _match_deterministic(transcript: str, current_route: str) -> Optional[Dict[str, Any]]:
    text = transcript.strip()
    lower = text.lower()

    # Confirmation / Cancellation
    if re.fullmatch(r"(yes|confirm|proceed|ok|okay|అవును|నిర్ధారించు|हाँ|पुष्टि करें)", lower):
        return _build_intent("confirm_action", "confirm_action", {})
    if re.fullmatch(r"(no|cancel|never mind|abort|వద్దు|రద్దు|नहीं|रद्द करें)", lower):
        return _build_intent("cancel_action", "cancel_action", {})

    # Help & Repeat
    if re.search(r"\b(help|what can i say|available commands|list available commands|commands)\b|సహాయం|मदद", lower):
        return _build_intent("help_commands", "help_commands", {})
    if re.search(r"\b(repeat the last announcement|repeat last announcement|say that again|repeat)\b|మళ్ళీ చెప్పు|दोहराएं", lower):
        return _build_intent("repeat_announcement", "repeat_announcement", {})

    # Feature-specific result & error reading
    if re.search(r"\b(read the results|read results|read output|read response)\b|ఫలితాలు|परिणाम", lower):
        return _build_intent("read_results", "read_results", {})
    if re.search(r"\b(read the error message|read error|what is the error)\b|లోపం|त्रुटि", lower):
        return _build_intent("read_error", "read_error", {})

    # Go back
    if re.search(r"\b(go back|previous page|back)\b|వెనక్కి|पीछे जाओ", lower):
        return _build_intent("navigate", "navigate", {"route": "__back__", "label": "previous page"})

    # Speech controls
    if re.search(r"\b(stop speaking|stop reading|be quiet|shut up|mute|ఆపు|बंद करो)\b", lower):
        return _build_intent("stop_speech", "stop_speech", {})
    if re.search(r"\b(pause speech|pause reading|pause|ఆపండి|रोको)\b", lower):
        return _build_intent("pause_speech", "pause_speech", {})
    if re.search(r"\b(resume speech|resume reading|continue reading|resume|కొనసాగించు|फिर से शुरू)\b", lower):
        return _build_intent("resume_speech", "resume_speech", {})
    if re.search(r"\b(read aloud|read this|speak|చదువు|पढ़कर सुनाओ)\b", lower):
        return _build_intent("read_aloud", "read_aloud", {})
    if re.search(r"\b(speak faster|faster|speed up)\b", lower):
        return _build_intent("set_speech_speed", "set_speech_speed", {"delta": 0.25})
    if re.search(r"\b(speak slower|slower|slow down)\b", lower):
        return _build_intent("set_speech_speed", "set_speech_speed", {"delta": -0.25})

    # Scrolling
    if re.search(r"\b(scroll down|page down|కిందికి|नीचे स्क्रॉल)\b", lower):
        return _build_intent("scroll", "scroll", {"direction": "down"})
    if re.search(r"\b(scroll up|page up|పైకి|ऊपर स्क्रॉल)\b", lower):
        return _build_intent("scroll", "scroll", {"direction": "up"})
    if re.search(r"\b(scroll to top|go to top|back to top)\b", lower):
        return _build_intent("scroll", "scroll", {"direction": "top"})
    if re.search(r"\b(scroll to bottom|go to bottom)\b", lower):
        return _build_intent("scroll", "scroll", {"direction": "bottom"})

    # Camera & Image capture
    if re.search(r"\b(open camera|start camera|turn on camera|కెమెరా తెరువు|कैमरा खोलो)\b", lower):
        return _build_intent("open_camera", "open_camera", {})
    if re.search(r"\b(capture|take photo|take picture|snap|ఫోటో తీయి|फोटो लो)\b", lower):
        return _build_intent("capture_photo", "capture_photo", {})
    if re.search(r"\b(close camera|stop camera|turn off camera)\b", lower):
        return _build_intent("close_camera", "close_camera", {})
    if re.search(r"\b(analyze image|describe image|what is in this image)\b", lower):
        return _build_intent("analyze_image", "analyze_image", {})

    # Document Reader controls
    if re.search(r"\b(formatted view|show formatted)\b", lower):
        return _build_intent("switch_view", "switch_view", {"view": "formatted"})
    if re.search(r"\b(original ocr|original text|raw text|raw view)\b", lower):
        return _build_intent("switch_view", "switch_view", {"view": "raw"})
    if re.search(r"\b(copy text|copy document|copy translation)\b", lower):
        return _build_intent("copy_text", "copy_text", {})
    if re.search(r"\b(summarize|summary|సారాంశం|सारांश)\b", lower):
        return _build_intent("summarize_document", "summarize_document", {})

    # Translation
    tr_match = re.search(r"\btranslate\b.*?\b(?:to|into)\s+([a-zA-Z\u0C00-\u0C7F\u0900-\u097F]+)", lower)
    if tr_match or any(w in lower for w in ("అనువదించు", "अनुवाद")):
        lang_token = tr_match.group(1) if tr_match else ""
        lang_code = _LANG_MAP.get(lang_token, "te" if "తెలుగు" in lower else "hi" if "हिंदी" in lower else "en")
        return _build_intent("translate_text", "translate_text", {"target_language": lang_code})

    # Accessibility settings
    if re.search(r"\b(high contrast|dark mode)\b", lower):
        return _build_intent("update_accessibility", "update_accessibility", {"setting": "high_contrast", "toggle": True})

    # Account & security settings navigation (navigation only; never captures or speaks secrets)
    if re.search(
        r"\b(?:change (?:my |the )?password|account settings|security settings|account and security)\b",
        lower,
    ):
        return _build_intent(
            "navigate",
            "navigate",
            {"route": "/settings", "label": "Settings", "section": "security"},
        )

    # Sensitive actions (always require confirmation)
    if re.search(r"\b(emergency|sos|send sos|అత్యవసర|आपातकालीन)\b", lower):
        return _build_intent("trigger_sos", "trigger_sos", {})
    if re.search(r"\b(delete history|clear history|delete item)\b", lower) and current_route == "/history":
        return _build_intent("delete_history", "delete_history", {})

    # Navigation (supports open, go to, move to, navigate to, show, take me to, switch to, or bare page names)
    nav_verb = re.search(
        r"(\b(?:open|go to|go|move to|navigate to|navigate|show|switch to|take me to|visit|view)\b|తెరువు|వెళ్ళు|చూపించు|చూపు|खोलो|जाओ|दिखाओ)",
        lower,
    )
    if nav_verb:
        for pattern, route, label in _ROUTE_PATTERNS:
            if pattern.search(text):
                return _build_intent("navigate", "navigate", {"route": route, "label": label})

    # Bare single-phrase page requests (e.g. "Settings", "History", "Dashboard")
    stripped_clean = re.sub(r"[.!?,]+$", "", lower).strip()
    if stripped_clean in (
        "home", "dashboard", "settings", "accessibility settings", "account settings",
        "security settings", "change password", "history",
        "conversation history", "previous conversations", "ai vision", "vision",
        "document reader", "smart document reader", "voice assistant", "tools",
        "extra tools", "translator", "currency reader", "handwriting reader", "summarizer",
    ):
        for pattern, route, label in _ROUTE_PATTERNS:
            if pattern.search(stripped_clean):
                return _build_intent("navigate", "navigate", {"route": route, "label": label})

    return None


def _build_intent(intent_id: str, action: str, parameters: Dict[str, Any]) -> Dict[str, Any]:
    spec = ACTION_REGISTRY[action]
    return {
        "intent_id": intent_id,
        "target_feature": spec["target_feature"],
        "action": action,
        "parameters": parameters,
        "requires_confirmation": bool(spec.get("requires_confirmation", False)),
        "ambiguous": False,
        "clarification_prompt": None,
        "skill_id": spec.get("skill_id"),
        "source": "deterministic",
    }


def _validate_intent(raw_intent: Dict[str, Any], original_transcript: str) -> Dict[str, Any]:
    """Validate an intent against ACTION_REGISTRY; never allow unvalidated actions."""
    action = str(raw_intent.get("action") or "").strip()
    if action not in ACTION_REGISTRY:
        return {
            "intent_id": "ambiguous",
            "target_feature": "audio_navigation",
            "action": "ask_question",
            "parameters": {"question": original_transcript},
            "requires_confirmation": False,
            "ambiguous": True,
            "clarification_prompt": (
                "I did not catch a specific command. Would you like me to answer this as a question, "
                "or say Help to hear available commands?"
            ),
            "skill_id": "voice_questions",
            "source": "fallback",
        }

    spec = ACTION_REGISTRY[action]
    params = raw_intent.get("parameters") or {}
    if not isinstance(params, dict):
        params = {}

    if action == "navigate":
        route = params.get("route")
        if route != "__back__" and route not in spec["allowed_routes"]:
            return {
                "intent_id": "ambiguous_navigation",
                "target_feature": "navigation",
                "action": "navigate",
                "parameters": {},
                "requires_confirmation": False,
                "ambiguous": True,
                "clarification_prompt": "Which page would you like to open? For example, Dashboard, AI Vision, Document Reader, or Settings.",
                "skill_id": "basic_navigation",
                "source": "fallback",
            }

    if action == "scroll":
        direction = params.get("direction", "down")
        if direction not in spec["allowed_directions"]:
            params["direction"] = "down"

    if action == "switch_view":
        view = params.get("view", "formatted")
        if view not in spec["allowed_views"]:
            params["view"] = "formatted"

    if action == "translate_text":
        lang = params.get("target_language", "te")
        if lang not in spec["allowed_languages"]:
            params["target_language"] = "te"

    return {
        "intent_id": str(raw_intent.get("intent_id") or action),
        "target_feature": spec["target_feature"],
        "action": action,
        "parameters": params,
        "requires_confirmation": bool(spec.get("requires_confirmation", False)),
        "ambiguous": bool(raw_intent.get("ambiguous", False)),
        "clarification_prompt": raw_intent.get("clarification_prompt"),
        "skill_id": spec.get("skill_id"),
        "source": str(raw_intent.get("source") or "gemini"),
    }


class IntentService:
    """Recognizes deterministic and Gemini-assisted voice navigation intents."""

    async def recognize(
        self,
        transcript: str,
        current_route: str = "/",
        language: str = "en",
    ) -> Dict[str, Any]:
        deterministic = _match_deterministic(transcript, current_route)
        if deterministic:
            return deterministic

        settings = get_settings()
        if not settings.gemini_configured:
            return _build_intent("ask_question", "ask_question", {"question": transcript})

        allowed_actions = ", ".join(ACTION_REGISTRY.keys())
        system_prompt = build_system_prompt(
            language=language,
            task_context=(
                "You are an intent classifier for VisionMate voice navigation. "
                f"Map the user's utterance to ONE action from this exact list: [{allowed_actions}]. "
                "If the user is asking a general/image/document question, use action 'ask_question' with parameter {'question': '...'}. "
                "If unclear or ambiguous, set ambiguous=true and provide a short spoken clarification_prompt. "
                "Return valid JSON only."
            ),
        )
        prompt = (
            f"Current route: {current_route}\n"
            f"User utterance: {transcript}\n\n"
            "Return JSON:\n"
            "{\n"
            '  "intent_id": "string",\n'
            '  "action": "one allowed action",\n'
            '  "parameters": {},\n'
            '  "ambiguous": false,\n'
            '  "clarification_prompt": null\n'
            "}"
        )

        try:
            raw = await generate_gemini_text(
                contents=prompt,
                system_instruction=system_prompt,
                temperature=0.1,
                max_output_tokens=300,
                service_label="Intent recognition",
                feature="audio_navigator",
                timeout_seconds=15.0,
            )
            parsed = extract_json_block(raw)
            if parsed and isinstance(parsed, dict):
                parsed["source"] = "gemini"
                return _validate_intent(parsed, transcript)
        except Exception:
            pass

        return _build_intent("ask_question", "ask_question", {"question": transcript})


intent_service = IntentService()
