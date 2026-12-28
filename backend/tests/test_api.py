import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.config.settings import get_settings

client = TestClient(app)


def _make_test_png() -> bytes:
    img = Image.new("RGB", (64, 64), color=(15, 35, 75))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _mock_gemini_response(text: str):
    return SimpleNamespace(text=text)


def _make_mock_gemini_client(side_effect=None, return_value=None):
    mock_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(
                    side_effect=side_effect,
                    return_value=return_value,
                )
            )
        )
    )
    return mock_client


def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "gemini_configured" in data
    assert "gemini_model" in data
    assert "whisper_configured" in data
    assert "speech_to_text_available" in data
    assert "database_mode" in data
    assert "database_connected" in data
    assert "vision_model" in data
    # Never expose API keys in /health
    assert "gemini_api_key" not in data
    assert "groq_api_key" not in data


def test_metrics_endpoint():
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "visionmate_http_requests_total" in res.text


def test_upload_valid_image():
    png_bytes = _make_test_png()
    res = client.post(
        "/upload",
        files={"file": ("sample.png", png_bytes, "image/png")},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["kind"] == "image"
    assert data["filename"] == "sample.png"
    assert data["preview_data_url"].startswith("data:image/jpeg;base64,")


def test_upload_invalid_file_type():
    res = client.post(
        "/upload",
        files={"file": ("malware.exe", b"MZ...", "application/x-msdownload")},
    )
    assert res.status_code == 400
    assert "Unsupported" in res.json()["detail"]


def test_analyze_image_and_contextual_chat():
    png_bytes = _make_test_png()
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response(
                '{"description": "A wooden table with a blue water bottle on the right.", '
                '"detected_objects": [{"name": "Water bottle", "purpose": "Holds drinking water", "confidence_note": "Clear"}]}'
            ),
            _mock_gemini_response("The water bottle is on the right side of the table."),
        ]
    )

    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        res = client.post(
            "/analyze-image",
            files={"file": ("desk.png", png_bytes, "image/png")},
            data={"language": "en", "user_id": "test-user"},
        )
        assert res.status_code == 200
        analysis = res.json()
        assert "water bottle" in analysis["description"].lower()
        assert len(analysis["detected_objects"]) == 1

        # Contextual follow-up chat
        chat_res = client.post(
            "/chat",
            json={
                "message": "Where is the water bottle?",
                "conversation_id": analysis["conversation_id"],
                "image_id": analysis["image_id"],
                "user_id": "test-user",
            },
        )
        assert chat_res.status_code == 200
        assert "right side" in chat_res.json()["reply"].lower()


def test_ocr_and_document_search():
    png_bytes = _make_test_png()
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response("Paracetamol 500mg. Price Rs. 30. Expiry 12/2027."),
            _mock_gemini_response(
                '{"simple_explanation": "Pain relief medicine costing 30 rupees.", '
                '"important_information": {"prices": ["Rs. 30"], "expiry_dates": ["12/2027"], '
                '"dates": [], "product_names": ["Paracetamol 500mg"], "key_instructions": []}}'
            ),
        ]
    )

    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        res = client.post(
            "/ocr",
            files={"file": ("label.png", png_bytes, "image/png")},
            data={"language": "en", "explain": "true", "user_id": "test-user"},
        )
        assert res.status_code == 200
        data = res.json()
        assert "Paracetamol" in data["extracted_text"]
        assert "Rs. 30" in data["important_information"]["prices"]

        search_res = client.get("/documents/search?q=Paracetamol")
        assert search_res.status_code == 200
        assert len(search_res.json()["results"]) >= 1


def test_translate_and_summarize():
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response("నమస్కారం"),
            _mock_gemini_response(
                '{"summary": "Short summary.", "key_points": ["Point 1"], '
                '"simple_explanation": "Easy summary.", "important_information": {}}'
            ),
        ]
    )

    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        tr_res = client.post(
            "/translate",
            json={"text": "Hello", "target_language": "te"},
        )
        assert tr_res.status_code == 200
        assert tr_res.json()["translated_text"] == "నమస్కారం"

        sum_res = client.post(
            "/summarize",
            json={"text": "Long document content here.", "language": "en"},
        )
        assert sum_res.status_code == 200
        assert sum_res.json()["summary"] == "Short summary."


def test_currency_and_handwriting_readers():
    png_bytes = _make_test_png()
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response(
                '{"currency_detected": "Indian Rupee (INR)", "denomination": "500 Rupees", '
                '"confidence_note": "Clear", "announcement_text": "This appears to be a 500 Rupee note."}'
            ),
            _mock_gemini_response("Buy milk and bread"),
            _mock_gemini_response(
                '{"simple_explanation": "A shopping reminder.", "important_information": {}}'
            ),
        ]
    )

    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        curr_res = client.post(
            "/currency-reader",
            files={"file": ("note.png", png_bytes, "image/png")},
        )
        assert curr_res.status_code == 200
        assert curr_res.json()["denomination"] == "500 Rupees"

        hw_res = client.post(
            "/handwriting-reader",
            files={"file": ("note.png", png_bytes, "image/png")},
        )
        assert hw_res.status_code == 200
        assert "Buy milk" in hw_res.json()["extracted_text"]


def test_preferences_roundtrip():
    res = client.get("/preferences?user_id=test-user")
    assert res.status_code == 200
    prefs = res.json()["accessibility_preferences"]
    prefs["high_contrast"] = True
    prefs["text_size"] = "large"
    put_res = client.put(
        "/preferences",
        json={"user_id": "test-user", "preferences": prefs},
    )
    assert put_res.status_code == 200
    assert put_res.json()["accessibility_preferences"]["high_contrast"] is True


def test_history_and_delete():
    res = client.get("/history?user_id=test-user")
    assert res.status_code == 200
    data = res.json()
    assert len(data["conversations"]) >= 1
    conv_id = data["conversations"][0]["conversation_id"]

    del_ok = client.delete(f"/history/{conv_id}")
    assert del_ok.status_code == 200
    assert del_ok.json()["deleted"] is True

    del_res = client.delete("/history/nonexistent-id")
    assert del_res.status_code == 404


def test_centralized_prompt_general_multilingual_and_document_followup():
    from app.config.prompts import VISIONMATE_SYSTEM_PROMPT, clean_for_tts

    # Verify clean_for_tts strips markdown artifacts
    assert clean_for_tts("## Heading\n**Hello** `code`") == "Heading\nHello code"

    mock_client = _make_mock_gemini_client(
        side_effect=[
            # 1. General question (concise, English)
            _mock_gemini_response("The sky looks blue because sunlight scatters in the air."),
            # 2. Detailed Telugu follow-up
            _mock_gemini_response("ఆకాశం నీలంగా కనిపించడానికి కారణం సూర్యకాంతి గాలిలో చెదరడం."),
            # 3. Hindi translation
            _mock_gemini_response("नमस्ते, आप कैसे हैं?"),
            # 4. OCR extraction + explanation
            _mock_gemini_response("Electricity Bill. Due date 15/01/2027. Amount Rs. 850."),
            _mock_gemini_response(
                '{"simple_explanation": "Your electricity bill is 850 rupees due on January 15, 2027.", '
                '"important_information": {"prices": ["Rs. 850"], "expiry_dates": [], '
                '"dates": ["15/01/2027"], "product_names": ["Electricity Bill"], "key_instructions": []}}'
            ),
            # 5. Follow-up question on uploaded document
            _mock_gemini_response("You need to pay 850 rupees by January 15, 2027."),
        ]
    )

    png_bytes = _make_test_png()
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        # 1. General question
        gen_res = client.post(
            "/chat",
            json={"message": "Why is the sky blue?", "language": "en", "user_id": "test-user"},
        )
        assert gen_res.status_code == 200
        conv_id = gen_res.json()["conversation_id"]

        # Verify centralized system prompt was sent in Gemini config
        first_call_kwargs = mock_client.aio.models.generate_content.call_args_list[0].kwargs
        first_sys = first_call_kwargs["config"].system_instruction
        assert VISIONMATE_SYSTEM_PROMPT in first_sys
        assert "concise by default" in first_sys.lower()

        # 2. Detailed Telugu follow-up in same conversation
        te_res = client.post(
            "/chat",
            json={
                "message": "Explain in detail",
                "conversation_id": conv_id,
                "language": "te",
                "user_id": "test-user",
            },
        )
        assert te_res.status_code == 200
        second_call_kwargs = mock_client.aio.models.generate_content.call_args_list[1].kwargs
        second_sys = second_call_kwargs["config"].system_instruction
        second_contents = second_call_kwargs["contents"]
        assert "Telugu (te)" in second_sys
        assert "detailed explanation" in second_sys.lower()
        assert any(
            any(getattr(p, "text", "") == "Why is the sky blue?" for p in c.parts)
            for c in second_contents
        )

        # 3. Hindi translation
        hi_tr = client.post(
            "/translate",
            json={"text": "Hello, how are you?", "target_language": "hi"},
        )
        assert hi_tr.status_code == 200
        assert hi_tr.json()["translated_text"] == "नमस्ते, आप कैसे हैं?"
        tr_sys = mock_client.aio.models.generate_content.call_args_list[2].kwargs["config"].system_instruction
        assert VISIONMATE_SYSTEM_PROMPT in tr_sys

        # 4. OCR + 5. Document follow-up
        ocr_res = client.post(
            "/ocr",
            files={"file": ("bill.png", png_bytes, "image/png")},
            data={"language": "en", "explain": "true", "user_id": "test-user"},
        )
        assert ocr_res.status_code == 200
        doc_id = ocr_res.json()["document_id"]

        doc_chat = client.post(
            "/chat",
            json={
                "message": "How much do I need to pay?",
                "document_id": doc_id,
                "language": "en",
                "user_id": "test-user",
            },
        )
        assert doc_chat.status_code == 200
        assert "850" in doc_chat.json()["reply"]
        doc_sys = mock_client.aio.models.generate_content.call_args_list[5].kwargs["config"].system_instruction
        assert "Electricity Bill" in doc_sys


def test_plain_text_formatting_strips_markdown_stars_and_headings():
    from app.config.prompts import format_plain_response

    raw = (
        "## Popular Spots\n\n"
        "Vijayawada has several popular spots you can explore.\n\n"
        "1. **Prakasam Barrage** – A *long* bridge over the Krishna River.\n\n"
        "2. **Kanaka Durga Temple** – A hilltop temple.\n\n"
        "* Extra bullet note"
    )
    formatted = format_plain_response(raw)
    assert "*" not in formatted
    assert "##" not in formatted
    assert "1. Prakasam Barrage – A long bridge over the Krishna River." in formatted
    assert "2. Kanaka Durga Temple – A hilltop temple." in formatted
    assert "Extra bullet note" in formatted

    mock_client = _make_mock_gemini_client(
        return_value=_mock_gemini_response("Here is **important** info:\n\n1. *First* item")
    )
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        res = client.post(
            "/chat",
            json={"message": "Tell me about Vijayawada", "language": "en", "user_id": "test-user"},
        )
        assert res.status_code == 200
        reply = res.json()["reply"]
        assert "*" not in reply
        assert "Here is important info:" in reply
        assert "1. First item" in reply


def test_ocr_structured_document_receipt_form_notice_and_unclear():
    from app.services.ocr_service import _parse_structured_document

    receipt_text = (
        "Online Fee Payment Receipt\n"
        "Payment Status: Payment Successful\n"
        "Payment ID: PAY987654321\n"
        "Candidate Name: Ravi Kumar\n"
        "Qualifying Examination Hall Ticket Number: HT20261122\n"
        "Payment Reference Number: REF55443322\n"
        "Mobile Number: 9876543210\n"
        "Total Amount: Rs. 1500.00\n"
        "Important Note: Keep this receipt for counseling verification.\n"
        "Next Step: Download your application form from the portal."
    )
    receipt = _parse_structured_document(receipt_text)
    assert receipt is not None
    assert receipt["document_type"] == "payment_receipt"
    assert receipt["status_badge"] == "Payment Successful"
    assert any(h["value"] == "PAY987654321" for h in receipt["highlights"])
    assert any(f["value"] == "HT20261122" for f in receipt["fields"])
    assert any("counseling verification" in n for n in receipt["notes"])

    notice_text = (
        "Public Notice\n"
        "Date: 24/12/2026\n"
        "The office will remain closed on Friday.\n"
        "Please contact [unclear] for urgent help."
    )
    notice = _parse_structured_document(notice_text)
    assert notice is not None
    assert notice["document_type"] == "notice"
    assert notice["unclear_notice"] is not None

    form_text = (
        "Scholarship Application Form\n"
        "Application Number: APP-2026-0091\n"
        "Applicant Name: Sita Devi\n"
        "Submission Date: 30/12/2026"
    )
    form_doc = _parse_structured_document(form_text)
    assert form_doc is not None
    assert form_doc["document_type"] == "application_form"
    assert any(f["value"] == "APP-2026-0091" for f in form_doc["fields"])

    assert _parse_structured_document("") is None


def test_gemini_error_handling_and_whisper_stt_preserved():
    from google.genai import errors

    # 1. Quota error (429) should return clean 429 without leaking API keys
    quota_err = errors.APIError(429, {"error": {"message": "Quota exceeded"}}, None)
    mock_client = _make_mock_gemini_client(side_effect=quota_err)
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaSecretKeyShouldNotLeak"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        res = client.post("/chat", json={"message": "Hello", "language": "en"})
        assert res.status_code == 429
        assert "AIzaSecretKeyShouldNotLeak" not in res.text
        assert "quota" in res.json()["detail"].lower()

    # 2. Whisper STT remains operational via Groq
    mock_whisper_client = AsyncMock()
    mock_whisper_client.audio.transcriptions.create = AsyncMock(
        return_value=SimpleNamespace(text="Describe this image")
    )
    with patch("app.services.speech_service.get_whisper_groq_client", return_value=mock_whisper_client):
        stt_res = client.post(
            "/speech-to-text",
            files={"file": ("voice.webm", b"fake-audio-bytes", "audio/webm")},
            data={"language": "en"},
        )
        assert stt_res.status_code == 200
        assert stt_res.json()["text"] == "Describe this image"


def test_long_document_translation_chunks_without_truncation():
    long_text = ("Paragraph about VisionMate accessibility. " * 250).strip()  # > 10,000 chars
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response("Chunk 1 translated."),
            _mock_gemini_response("Chunk 2 translated."),
        ]
    )
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        res = client.post(
            "/translate",
            json={"text": long_text, "target_language": "te"},
        )
        assert res.status_code == 200
        assert "Chunk 1 translated." in res.json()["translated_text"]
        assert "Chunk 2 translated." in res.json()["translated_text"]
        assert mock_client.aio.models.generate_content.call_count == 2


def test_bkt_math_independent_skills_exclusions_and_reset():
    from app.services.bkt_service import BKT_PARAMS, compute_bkt_next_mastery, get_assistance_level

    # Verify exact BKT equations with P(L0)=0.20, P(T)=0.15, P(G)=0.20, P(S)=0.10
    p1_correct = compute_bkt_next_mastery(0.20, correct=True)
    # posterior = (0.2*0.9) / (0.2*0.9 + 0.8*0.2) = 0.18 / 0.34 = 0.52941...
    # next = 0.52941 + 0.47059 * 0.15 = 0.6000
    assert p1_correct == 0.6

    p1_wrong = compute_bkt_next_mastery(0.20, correct=False)
    # posterior = (0.2*0.1) / (0.2*0.1 + 0.8*0.8) = 0.02 / 0.66 = 0.03030...
    # next = 0.03030 + 0.96970 * 0.15 = 0.1758
    assert p1_wrong == 0.1758

    assert get_assistance_level(0.20, "adaptive") == "beginner"
    assert get_assistance_level(0.60, "adaptive") == "intermediate"
    assert get_assistance_level(0.90, "adaptive") == "advanced"
    assert get_assistance_level(0.90, "detailed") == "beginner"
    assert get_assistance_level(0.20, "concise") == "advanced"

    # API roundtrip: reset -> observe one skill -> verify others unchanged -> exclude errors
    reset_res = client.post("/bkt/reset", json={"user_id": "bkt-user"})
    assert reset_res.status_code == 200
    skills = reset_res.json()["skills"]
    assert skills["basic_navigation"]["mastery"] == BKT_PARAMS["p_l0"]
    assert skills["translation"]["mastery"] == BKT_PARAMS["p_l0"]

    obs_res = client.post(
        "/bkt/observe",
        json={"user_id": "bkt-user", "skill_id": "basic_navigation", "correct": True},
    )
    assert obs_res.status_code == 200
    assert obs_res.json()["skills"]["basic_navigation"]["mastery"] == 0.6
    assert obs_res.json()["skills"]["basic_navigation"]["opportunities"] == 1
    assert obs_res.json()["skills"]["translation"]["mastery"] == BKT_PARAMS["p_l0"]

    # Excluded error event must NOT change mastery
    err_res = client.post(
        "/bkt/observe",
        json={
            "user_id": "bkt-user",
            "skill_id": "basic_navigation",
            "correct": False,
            "event_type": "microphone_error",
        },
    )
    assert err_res.status_code == 200
    assert err_res.json()["skills"]["basic_navigation"]["mastery"] == 0.6
    assert err_res.json()["skills"]["basic_navigation"]["opportunities"] == 1


def test_intent_recognition_multilingual_validation_and_camera_guidance():
    import base64

    # Deterministic English, Telugu, Hindi, and confirmation-required SOS
    r_en = client.post("/navigation/intent", json={"transcript": "Open Document Reader", "current_route": "/"})
    assert r_en.status_code == 200
    assert r_en.json()["action"] == "navigate"
    assert r_en.json()["parameters"]["route"] == "/reader"

    r_te = client.post("/navigation/intent", json={"transcript": "సెట్టింగ్స్ తెరువు", "current_route": "/"})
    assert r_te.status_code == 200
    assert r_te.json()["action"] == "navigate"
    assert r_te.json()["parameters"]["route"] == "/settings"

    r_hi = client.post("/navigation/intent", json={"transcript": "डैशबोर्ड खोलो", "current_route": "/"})
    assert r_hi.status_code == 200
    assert r_hi.json()["action"] == "navigate"
    assert r_hi.json()["parameters"]["route"] == "/dashboard"

    r_sos = client.post("/navigation/intent", json={"transcript": "Send emergency SOS", "current_route": "/tools"})
    assert r_sos.status_code == 200
    assert r_sos.json()["action"] == "trigger_sos"
    assert r_sos.json()["requires_confirmation"] is True

    # Unvalidated Gemini action must be rejected safely
    mock_client = _make_mock_gemini_client(
        return_value=_mock_gemini_response('{"intent_id": "bad", "action": "eval_js", "parameters": {}}')
    )
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        r_bad = client.post("/navigation/intent", json={"transcript": "run arbitrary code", "current_route": "/"})
        assert r_bad.status_code == 200
        assert r_bad.json()["ambiguous"] is True
        assert r_bad.json()["action"] == "ask_question"

    # Camera guidance on dark uniform frame
    dark_img = Image.new("RGB", (120, 120), color=(10, 10, 10))
    buf = io.BytesIO()
    dark_img.save(buf, format="JPEG")
    dark_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    cam_res = client.post("/camera/guidance", json={"image_data_url": dark_url, "language": "en"})
    assert cam_res.status_code == 200
    cam_data = cam_res.json()
    assert cam_data["lighting_status"] == "too_dark"
    assert cam_data["ready_for_capture"] is False
    assert "dark" in cam_data["guidance_text"].lower()


def test_voice_navigation_intents_and_bkt_skills():
    # Navigation, go back, and feature-specific result/error reading intents
    for transcript, expected_action in [
        ("Open Dashboard", "navigate"),
        ("Go back", "navigate"),
        ("Read the results", "read_results"),
        ("Read the error message", "read_error"),
        ("Stop speaking", "stop_speech"),
        ("డ్యాష్‌బోర్డ్ తెరువు", "navigate"),
        ("डैशबोर्ड खोलो", "navigate"),
    ]:
        res = client.post("/navigation/intent", json={"transcript": transcript, "current_route": "/reader"})
        assert res.status_code == 200
        assert res.json()["action"] == expected_action

    # Generic Read the Page is removed from ACTION_REGISTRY
    from app.services.intent_service import ACTION_REGISTRY
    assert "read_page" not in ACTION_REGISTRY
    assert "next_section" not in ACTION_REGISTRY

    # Settings and History variations (English, Telugu, Hindi) must resolve deterministically
    for settings_cmd in [
        "Open Settings",
        "Go to Settings",
        "Move to Settings",
        "Navigate to Settings",
        "Show Settings",
        "Open Accessibility Settings",
        "Take me to Settings",
        "Settings",
        "సెట్టింగ్స్ తెరువు",
        "सेटिंग्स खोलो",
    ]:
        r = client.post("/navigation/intent", json={"transcript": settings_cmd, "current_route": "/dashboard"})
        assert r.status_code == 200
        assert r.json()["action"] == "navigate"
        assert r.json()["parameters"]["route"] == "/settings"
        assert r.json()["source"] == "deterministic"

    for history_cmd in [
        "Open History",
        "Go to History",
        "Move to History",
        "Navigate to History",
        "Show History",
        "Open Conversation History",
        "Show my previous conversations",
        "Take me to History",
        "History",
        "చరిత్ర చూపించు",
        "इतिहास खोलो",
    ]:
        r = client.post("/navigation/intent", json={"transcript": history_cmd, "current_route": "/dashboard"})
        assert r.status_code == 200
        assert r.json()["action"] == "navigate"
        assert r.json()["parameters"]["route"] == "/history"
        assert r.json()["source"] == "deterministic"

    # BKT retains core 12 skills independently
    bkt_res = client.post(
        "/bkt/observe",
        json={"user_id": "nav-user", "skill_id": "document_reading", "correct": True},
    )
    assert bkt_res.status_code == 200
    assert bkt_res.json()["skills"]["document_reading"]["mastery"] == 0.6
    assert bkt_res.json()["skills"]["basic_navigation"]["mastery"] == 0.2


def test_auth_signup_and_login():
    # Short password rejected
    bad_pw = client.post("/auth/signup", json={"email": "student@example.com", "password": "123"})
    assert bad_pw.status_code == 400
    assert "8 characters" in bad_pw.json()["detail"]

    # Valid signup
    su_res = client.post("/auth/signup", json={"email": "student@example.com", "password": "password123"})
    assert su_res.status_code == 200
    assert su_res.json()["email"] == "student@example.com"
    assert su_res.json()["token"]

    # Duplicate signup rejected
    dup_res = client.post("/auth/signup", json={"email": "student@example.com", "password": "password123"})
    assert dup_res.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/auth/login", json={"email": "student@example.com", "password": "wrongpassword"})
    assert bad_login.status_code == 401

    # Valid login
    ok_login = client.post("/auth/login", json={"email": "student@example.com", "password": "password123"})
    assert ok_login.status_code == 200
    assert ok_login.json()["user_id"] == su_res.json()["user_id"]
