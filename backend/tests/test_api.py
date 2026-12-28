import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from PIL import Image
from fastapi.testclient import TestClient
from app.main import app
from app.config.settings import get_settings

client = TestClient(app)
_CACHED_AUTH_HEADERS = None


def _login_user(email: str, password: str = "StrongPass123!") -> tuple[dict, dict]:
    client.post("/auth/signup", json={"email": email, "password": password})
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    data = res.json()
    return {"Authorization": f"Bearer {data['token']}"}, data


def _get_auth_headers() -> dict:
    global _CACHED_AUTH_HEADERS
    if _CACHED_AUTH_HEADERS is None:
        _CACHED_AUTH_HEADERS, _ = _login_user("suite-default@example.com")
    return _CACHED_AUTH_HEADERS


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
        headers=_get_auth_headers(),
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
        headers=_get_auth_headers(),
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
            data={"language": "en"},
            headers=_get_auth_headers(),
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
            },
            headers=_get_auth_headers(),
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
            data={"language": "en", "explain": "true"},
            headers=_get_auth_headers(),
        )
        assert res.status_code == 200
        data = res.json()
        assert "Paracetamol" in data["extracted_text"]
        assert "Rs. 30" in data["important_information"]["prices"]

        search_res = client.get("/documents/search?q=Paracetamol", headers=_get_auth_headers())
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
            headers=_get_auth_headers(),
        )
        assert tr_res.status_code == 200
        assert tr_res.json()["translated_text"] == "నమస్కారం"

        sum_res = client.post(
            "/summarize",
            json={"text": "Long document content here.", "language": "en"},
            headers=_get_auth_headers(),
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
            headers=_get_auth_headers(),
        )
        assert curr_res.status_code == 200
        assert curr_res.json()["denomination"] == "500 Rupees"

        hw_res = client.post(
            "/handwriting-reader",
            files={"file": ("note.png", png_bytes, "image/png")},
            headers=_get_auth_headers(),
        )
        assert hw_res.status_code == 200
        assert "Buy milk" in hw_res.json()["extracted_text"]


def test_preferences_roundtrip():
    res = client.get("/preferences", headers=_get_auth_headers())
    assert res.status_code == 200
    prefs = res.json()["accessibility_preferences"]
    prefs["high_contrast"] = True
    prefs["text_size"] = "large"
    put_res = client.put(
        "/preferences",
        json={"preferences": prefs},
        headers=_get_auth_headers(),
    )
    assert put_res.status_code == 200
    assert put_res.json()["accessibility_preferences"]["high_contrast"] is True

def test_change_password_and_google_auth_mock():
    # 1. Signup normal user
    signup_res = client.post("/auth/signup", json={"email": "pwduser@example.com", "password": "password123"})
    assert signup_res.status_code == 200

    # 2. Login
    login_res = client.post("/auth/login", json={"email": "pwduser@example.com", "password": "password123"})
    assert login_res.status_code == 200
    token = login_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 3. Change password with incorrect current password
    bad_cp = client.patch(
        "/auth/change-password",
        json={"current_password": "wrongpassword", "new_password": "newpassword123", "confirm_password": "newpassword123"},
        headers=headers,
    )
    assert bad_cp.status_code == 401

    # 4. Change password successfully
    good_cp = client.patch(
        "/auth/change-password",
        json={"current_password": "password123", "new_password": "newpassword123", "confirm_password": "newpassword123"},
        headers=headers,
    )
    assert good_cp.status_code == 200
    assert "success" in good_cp.json()

    # 5. Old password login should fail
    old_login = client.post("/auth/login", json={"email": "pwduser@example.com", "password": "password123"})
    assert old_login.status_code == 401

    # 6. New password login should succeed
    new_login = client.post("/auth/login", json={"email": "pwduser@example.com", "password": "newpassword123"})
    assert new_login.status_code == 200



def test_history_and_delete():
    res = client.get("/history", headers=_get_auth_headers())
    assert res.status_code == 200
    data = res.json()
    assert len(data["conversations"]) >= 1
    conv_id = data["conversations"][0]["conversation_id"]

    del_ok = client.delete(f"/history/{conv_id}", headers=_get_auth_headers())
    assert del_ok.status_code == 200
    assert del_ok.json()["deleted"] is True

    del_res = client.delete("/history/nonexistent-id", headers=_get_auth_headers())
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
            json={"message": "Why is the sky blue?", "language": "en"},
            headers=_get_auth_headers(),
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
            },
            headers=_get_auth_headers(),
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
            headers=_get_auth_headers(),
        )
        assert hi_tr.status_code == 200
        assert hi_tr.json()["translated_text"] == "नमस्ते, आप कैसे हैं?"
        tr_sys = mock_client.aio.models.generate_content.call_args_list[2].kwargs["config"].system_instruction
        assert VISIONMATE_SYSTEM_PROMPT in tr_sys

        # 4. OCR + 5. Document follow-up
        ocr_res = client.post(
            "/ocr",
            files={"file": ("bill.png", png_bytes, "image/png")},
            data={"language": "en", "explain": "true"},
            headers=_get_auth_headers(),
        )
        assert ocr_res.status_code == 200
        doc_id = ocr_res.json()["document_id"]

        doc_chat = client.post(
            "/chat",
            json={
                "message": "How much do I need to pay?",
                "document_id": doc_id,
                "language": "en",
            },
            headers=_get_auth_headers(),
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
            json={"message": "Tell me about Vijayawada", "language": "en"},
            headers=_get_auth_headers(),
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
        res = client.post("/chat", json={"message": "Hello", "language": "en"}, headers=_get_auth_headers())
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
            headers=_get_auth_headers(),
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
            headers=_get_auth_headers(),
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
    bkt_headers, _ = _login_user("bkt-user@example.com")
    reset_res = client.post("/bkt/reset", json={}, headers=bkt_headers)
    assert reset_res.status_code == 200
    skills = reset_res.json()["skills"]
    assert skills["basic_navigation"]["mastery"] == BKT_PARAMS["p_l0"]
    assert skills["translation"]["mastery"] == BKT_PARAMS["p_l0"]

    obs_res = client.post(
        "/bkt/observe",
        json={"skill_id": "basic_navigation", "correct": True},
        headers=bkt_headers,
    )
    assert obs_res.status_code == 200
    assert obs_res.json()["skills"]["basic_navigation"]["mastery"] == 0.6
    assert obs_res.json()["skills"]["basic_navigation"]["opportunities"] == 1
    assert obs_res.json()["skills"]["translation"]["mastery"] == BKT_PARAMS["p_l0"]

    # Excluded error event must NOT change mastery
    err_res = client.post(
        "/bkt/observe",
        json={
            "skill_id": "basic_navigation",
            "correct": False,
            "event_type": "microphone_error",
        },
        headers=bkt_headers,
    )
    assert err_res.status_code == 200
    assert err_res.json()["skills"]["basic_navigation"]["mastery"] == 0.6
    assert err_res.json()["skills"]["basic_navigation"]["opportunities"] == 1


def test_intent_recognition_multilingual_validation_and_camera_guidance():
    import base64

    # Deterministic English, Telugu, Hindi, and confirmation-required SOS
    r_en = client.post("/navigation/intent", json={"transcript": "Open Document Reader", "current_route": "/"}, headers=_get_auth_headers())
    assert r_en.status_code == 200
    assert r_en.json()["action"] == "navigate"
    assert r_en.json()["parameters"]["route"] == "/reader"

    r_te = client.post("/navigation/intent", json={"transcript": "సెట్టింగ్స్ తెరువు", "current_route": "/"}, headers=_get_auth_headers())
    assert r_te.status_code == 200
    assert r_te.json()["action"] == "navigate"
    assert r_te.json()["parameters"]["route"] == "/settings"

    r_hi = client.post("/navigation/intent", json={"transcript": "डैशबोर्ड खोलो", "current_route": "/"}, headers=_get_auth_headers())
    assert r_hi.status_code == 200
    assert r_hi.json()["action"] == "navigate"
    assert r_hi.json()["parameters"]["route"] == "/dashboard"

    r_sos = client.post("/navigation/intent", json={"transcript": "Send emergency SOS", "current_route": "/tools"}, headers=_get_auth_headers())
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
        r_bad = client.post("/navigation/intent", json={"transcript": "run arbitrary code", "current_route": "/"}, headers=_get_auth_headers())
        assert r_bad.status_code == 200
        assert r_bad.json()["ambiguous"] is True
        assert r_bad.json()["action"] == "ask_question"

    # Camera guidance on dark uniform frame
    dark_img = Image.new("RGB", (120, 120), color=(10, 10, 10))
    buf = io.BytesIO()
    dark_img.save(buf, format="JPEG")
    dark_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    cam_res = client.post("/camera/guidance", json={"image_data_url": dark_url, "language": "en"}, headers=_get_auth_headers())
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
        res = client.post("/navigation/intent", json={"transcript": transcript, "current_route": "/reader"}, headers=_get_auth_headers())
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
        r = client.post("/navigation/intent", json={"transcript": settings_cmd, "current_route": "/dashboard"}, headers=_get_auth_headers())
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
        r = client.post("/navigation/intent", json={"transcript": history_cmd, "current_route": "/dashboard"}, headers=_get_auth_headers())
        assert r.status_code == 200
        assert r.json()["action"] == "navigate"
        assert r.json()["parameters"]["route"] == "/history"
        assert r.json()["source"] == "deterministic"

    # BKT retains core 12 skills independently
    nav_headers, _ = _login_user("nav-user@example.com")
    bkt_res = client.post(
        "/bkt/observe",
        json={"skill_id": "document_reading", "correct": True},
        headers=nav_headers,
    )
    assert bkt_res.status_code == 200
    assert bkt_res.json()["skills"]["document_reading"]["mastery"] == 0.6
    assert bkt_res.json()["skills"]["basic_navigation"]["mastery"] == 0.2


def test_auth_signup_and_login():
    # Short password rejected
    bad_pw = client.post("/auth/signup", json={"email": "student@example.com", "password": "123"})
    assert bad_pw.status_code == 400
    assert "8 characters" in bad_pw.json()["detail"]

    # Valid signup (does not issue an active session token; user signs in separately)
    su_res = client.post("/auth/signup", json={"email": "student@example.com", "password": "password123"})
    assert su_res.status_code == 200
    assert su_res.json()["email"] == "student@example.com"
    assert su_res.json()["token"] == ""

    # Duplicate signup rejected
    dup_res = client.post("/auth/signup", json={"email": "student@example.com", "password": "password123"})
    assert dup_res.status_code == 409

    # Wrong password rejected
    bad_login = client.post("/auth/login", json={"email": "student@example.com", "password": "wrongpassword"})
    assert bad_login.status_code == 401

    # Valid login issues real session token
    ok_login = client.post("/auth/login", json={"email": "student@example.com", "password": "password123"})
    assert ok_login.status_code == 200
    assert ok_login.json()["user_id"] == su_res.json()["user_id"]
    assert ok_login.json()["token"]
    assert ok_login.json()["session_id"]


def test_unauthenticated_access_rejected():
    # Ensure cookies from any prior requests are not used
    anon = TestClient(app)
    for method, path in [
        ("GET", "/history"),
        ("DELETE", "/history"),
        ("GET", "/preferences"),
        ("GET", "/bkt/profile"),
        ("GET", "/conversations"),
        ("GET", "/auth/me"),
    ]:
        res = anon.request(method, path)
        assert res.status_code == 401, f"{method} {path} should require auth"

    chat_res = anon.post("/chat", json={"message": "Hello"})
    assert chat_res.status_code == 401


def test_user_a_and_user_b_full_isolation_and_persistence():
    headers_a, login_a = _login_user("user-a-iso@example.com", "UserAPass123!")
    headers_b, login_b = _login_user("user-b-iso@example.com", "UserBPass123!")
    assert login_a["user_id"] != login_b["user_id"]

    png_bytes = _make_test_png()
    mock_client = _make_mock_gemini_client(
        side_effect=[
            _mock_gemini_response(
                '{"description": "User A private desk photo.", "detected_objects": []}'
            ),
            _mock_gemini_response("User A private chat reply."),
            _mock_gemini_response("User A private doc text."),
            _mock_gemini_response('{"simple_explanation": "User A bill.", "important_information": {}}'),
            _mock_gemini_response("User B private chat reply."),
        ]
    )
    settings = get_settings()
    with (
        patch.object(settings, "gemini_api_key", "AIzaTestKey123"),
        patch("app.services.gemini_client.get_gemini_client", return_value=mock_client),
    ):
        # User A generates image analysis, chat, and OCR
        img_a = client.post(
            "/analyze-image",
            files={"file": ("a_desk.png", png_bytes, "image/png")},
            data={"language": "en"},
            headers=headers_a,
        )
        assert img_a.status_code == 200
        img_a_data = img_a.json()

        chat_a = client.post(
            "/chat",
            json={"message": "User A secret question", "conversation_id": img_a_data["conversation_id"]},
            headers=headers_a,
        )
        assert chat_a.status_code == 200

        ocr_a = client.post(
            "/ocr",
            files={"file": ("a_bill.png", png_bytes, "image/png")},
            data={"language": "en", "explain": "true"},
            headers=headers_a,
        )
        assert ocr_a.status_code == 200
        doc_a_id = ocr_a.json()["document_id"]

        # User A updates settings & BKT
        prefs_a = client.get("/preferences", headers=headers_a).json()["accessibility_preferences"]
        prefs_a["high_contrast"] = True
        prefs_a["preferred_language"] = "te"
        prefs_a["emergency_contact_name"] = "User A Contact"
        assert client.put("/preferences", json={"preferences": prefs_a}, headers=headers_a).status_code == 200

        bkt_a = client.post(
            "/bkt/observe",
            json={"skill_id": "translation", "correct": True},
            headers=headers_a,
        )
        assert bkt_a.status_code == 200
        assert bkt_a.json()["skills"]["translation"]["mastery"] == 0.6

        # User A sees own history
        hist_a = client.get("/history", headers=headers_a).json()
        assert len(hist_a["conversations"]) == 1
        assert len(hist_a["analyzed_images"]) == 1
        assert len(hist_a["documents"]) == 1
        assert len(hist_a["activities"]) >= 3

        # User B logs in: must see empty history, default settings, default BKT
        hist_b = client.get("/history", headers=headers_b).json()
        assert hist_b["conversations"] == []
        assert hist_b["analyzed_images"] == []
        assert hist_b["documents"] == []
        assert hist_b["activities"] == []

        prefs_b = client.get("/preferences", headers=headers_b).json()["accessibility_preferences"]
        assert prefs_b["high_contrast"] is False
        assert prefs_b["preferred_language"] == "en"
        assert prefs_b["emergency_contact_name"] == ""

        bkt_b = client.get("/bkt/profile", headers=headers_b).json()
        assert bkt_b["skills"]["translation"]["mastery"] == 0.2

        # IDOR protection: User B cannot view, chat in, rename, or delete User A's records
        assert client.get(f"/conversations/{img_a_data['conversation_id']}", headers=headers_b).status_code == 404
        assert client.get(f"/images/{img_a_data['image_id']}", headers=headers_b).status_code == 404
        assert client.get(f"/documents/{doc_a_id}", headers=headers_b).status_code == 404
        assert (
            client.patch(
                f"/conversations/{img_a_data['conversation_id']}",
                json={"title": "Hacked"},
                headers=headers_b,
            ).status_code
            == 404
        )
        assert client.delete(f"/history/{img_a_data['conversation_id']}", headers=headers_b).status_code == 404
        assert (
            client.post(
                "/chat",
                json={"message": "Steal context", "conversation_id": img_a_data["conversation_id"]},
                headers=headers_b,
            ).status_code
            == 403
        )

        # User B creates own chat; User A logs out & logs back in -> User A data persists
        chat_b = client.post("/chat", json={"message": "User B own chat"}, headers=headers_b)
        assert chat_b.status_code == 200

        logout_a = client.post("/auth/logout", headers=headers_a)
        assert logout_a.status_code == 200
        # Revoked token must be rejected
        assert client.get("/history", headers=headers_a).status_code == 401

        # Re-login as User A
        headers_a2, _ = _login_user("user-a-iso@example.com", "UserAPass123!")
        hist_a2 = client.get("/history", headers=headers_a2).json()
        assert len(hist_a2["conversations"]) == 1
        assert hist_a2["conversations"][0]["conversation_id"] == img_a_data["conversation_id"]
        assert client.get("/preferences", headers=headers_a2).json()["accessibility_preferences"]["preferred_language"] == "te"
        assert client.get("/bkt/profile", headers=headers_a2).json()["skills"]["translation"]["mastery"] == 0.6

        # User A clears personal history -> User B's history remains intact
        assert client.delete("/history", headers=headers_a2).status_code == 200
        assert client.get("/history", headers=headers_a2).json()["conversations"] == []
        assert len(client.get("/history", headers=headers_b).json()["conversations"]) == 1


def test_expired_session_and_legacy_quarantine():
    import asyncio
    from datetime import datetime, timedelta, timezone
    from app.database.mongodb import db_manager
    from app.utils.auth import create_jwt_token

    headers_u, login_u = _login_user("expiry-test@example.com", "ExpirePass123!")
    expired_token = create_jwt_token(
        {
            "sub": login_u["user_id"],
            "email": login_u["email"],
            "name": login_u["name"],
            "sid": login_u["session_id"],
            "asid": login_u["activity_session_id"],
            "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        }
    )
    assert client.get("/history", headers={"Authorization": f"Bearer {expired_token}"}).status_code == 401

    # Legacy unowned record with user_id="default-user" must be quarantined and never shown
    asyncio.run(
        db_manager.upsert(
            "documents",
            "document_id",
            {
                "document_id": "legacy-doc-1",
                "user_id": "default-user",
                "filename": "legacy.pdf",
                "extracted_text": "Old shared record",
                "timestamp": "2025-01-01T00:00:00Z",
            },
        )
    )
    counts = asyncio.run(db_manager.quarantine_legacy_records())
    assert counts["documents"] >= 1
    hist_u = client.get("/history", headers=headers_u).json()
    assert all(d["document_id"] != "legacy-doc-1" for d in hist_u["documents"])

    # Prometheus metrics remain functional with aggregate auth/session metrics and no PII
    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    assert "visionmate_auth_events_total" in metrics_res.text
    assert "visionmate_sessions_total" in metrics_res.text
    assert "expiry-test@example.com" not in metrics_res.text


def test_persistent_auth_requires_db_and_stable_secret():
    from app.database.mongodb import db_manager
    from app.utils.auth import create_jwt_token, verify_jwt_token
    from datetime import datetime, timedelta, timezone

    # 1. When MongoDB is unavailable outside test fallback, signup/login must return 503 and NOT create temporary accounts
    with patch.object(db_manager, "_is_test_fallback_allowed", return_value=False):
        signup_503 = client.post(
            "/auth/signup",
            json={"email": "temp-fail@example.com", "password": "Password123!"},
        )
        assert signup_503.status_code == 503
        assert "database" in signup_503.json()["detail"].lower()

        login_503 = client.post(
            "/auth/login",
            json={"email": "temp-fail@example.com", "password": "Password123!"},
        )
        assert login_503.status_code == 503

    # Confirm no temporary account was created
    import asyncio
    assert asyncio.run(db_manager.get_one("auth_accounts", "email", "temp-fail@example.com")) is None

    # 2. Stable AUTH_SECRET_KEY verifies tokens across simulated restarts
    settings = get_settings()
    with patch.object(settings, "auth_secret_key", "stable-test-secret-key-0123456789abcdef"):
        tok = create_jwt_token(
            {
                "sub": "u-123",
                "sid": "s-123",
                "exp": int((datetime.now(timezone.utc) + timedelta(hours=1)).timestamp()),
            }
        )
        decoded = verify_jwt_token(tok)
        assert decoded["sub"] == "u-123"
        assert settings.auth_secret_configured is True


_TEST_GOOGLE_CLIENT_ID = "visionmate-test-client.apps.googleusercontent.com"


def _google_claims(**overrides):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": _TEST_GOOGLE_CLIENT_ID,
        "sub": "google-sub-default",
        "email": "google-default@example.com",
        "email_verified": True,
        "name": "Google User",
        "picture": "https://lh3.googleusercontent.com/a/test",
        "exp": 4102444800,
        "iat": 1700000000,
    }
    claims.update(overrides)
    return claims


def _google_login(claims, credential="fake-google-id-token"):
    with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
        return client.post("/auth/google", json={"credential": credential})


def test_change_password_full_security_scenarios():
    import asyncio
    from app.database.mongodb import db_manager

    email = "pwd-full@example.com"
    signup = client.post("/auth/signup", json={"email": email, "password": "OldPass123!"})
    assert signup.status_code == 200
    assert signup.json()["auth_providers"] == ["email"]
    assert signup.json()["has_password"] is True

    login = client.post("/auth/login", json={"email": email, "password": "OldPass123!"})
    assert login.status_code == 200
    token = login.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    before = asyncio.run(db_manager.get_one("auth_accounts", "email", email))
    assert before.get("password_updated_at") is None

    bad = client.patch(
        "/auth/change-password",
        json={"current_password": "WrongPass123!", "new_password": "NewPass123!", "confirm_password": "NewPass123!"},
        headers=headers,
    )
    assert bad.status_code == 401
    assert "incorrect" in bad.json()["detail"].lower()

    mismatch = client.patch(
        "/auth/change-password",
        json={"current_password": "OldPass123!", "new_password": "NewPass123!", "confirm_password": "Different123!"},
        headers=headers,
    )
    assert mismatch.status_code == 400

    short = client.patch(
        "/auth/change-password",
        json={"current_password": "OldPass123!", "new_password": "short", "confirm_password": "short"},
        headers=headers,
    )
    assert short.status_code == 400

    reuse = client.patch(
        "/auth/change-password",
        json={"current_password": "OldPass123!", "new_password": "OldPass123!", "confirm_password": "OldPass123!"},
        headers=headers,
    )
    assert reuse.status_code == 400
    assert "different" in reuse.json()["detail"].lower()

    ok = client.patch(
        "/auth/change-password",
        json={"current_password": "OldPass123!", "new_password": "NewPass123!", "confirm_password": "NewPass123!"},
        headers=headers,
    )
    assert ok.status_code == 200
    assert ok.json()["success"] is True
    assert ok.json()["message"] == (
        "Your password has been changed successfully. Please sign in again using your new password."
    )

    after = asyncio.run(db_manager.get_one("auth_accounts", "email", email))
    assert after["password_updated_at"]
    assert after["password_hash"] != before["password_hash"]
    assert after["salt"] != before["salt"]

    # The existing session is revoked and cannot be used again.
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 401

    # Old password no longer works; new password does.
    old_login = client.post("/auth/login", json={"email": email, "password": "OldPass123!"})
    assert old_login.status_code == 401
    new_login = client.post("/auth/login", json={"email": email, "password": "NewPass123!"})
    assert new_login.status_code == 200
    new_headers = {"Authorization": f"Bearer {new_login.json()['token']}"}
    assert client.get("/auth/me", headers=new_headers).status_code == 200


def test_change_password_rate_limit_blocks_guessing():
    email = "pwd-limit@example.com"
    client.post("/auth/signup", json={"email": email, "password": "LimitPass123!"})
    login = client.post("/auth/login", json={"email": email, "password": "LimitPass123!"})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}

    for _ in range(5):
        res = client.patch(
            "/auth/change-password",
            json={"current_password": "WrongLimit123!", "new_password": "FreshPass123!", "confirm_password": "FreshPass123!"},
            headers=headers,
        )
        assert res.status_code == 401

    blocked = client.patch(
        "/auth/change-password",
        json={"current_password": "LimitPass123!", "new_password": "FreshPass123!", "confirm_password": "FreshPass123!"},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_google_auth_creates_persistent_account_and_preserves_data():
    import asyncio
    from app.database.mongodb import db_manager

    settings = get_settings()
    email = "google-new@example.com"
    claims = _google_claims(sub="sub-google-new-1", email=email, name="New Google User")

    with patch.object(settings, "google_client_id", _TEST_GOOGLE_CLIENT_ID):
        first = _google_login(claims)
        assert first.status_code == 200
        data = first.json()
        assert data["email"] == email
        assert data["auth_providers"] == ["google"]
        assert data["has_password"] is False
        assert data["token"]
        user_id = data["user_id"]

        account = asyncio.run(db_manager.get_one("auth_accounts", "email", email))
        assert account["google_sub"] == "sub-google-new-1"
        assert account["email_verified"] is True
        assert "password_hash" not in account
        assert "salt" not in account
        assert "credential" not in account

        headers = {"Authorization": f"Bearer {data['token']}"}
        prefs = client.get("/preferences", headers=headers)
        assert prefs.status_code == 200
        payload = prefs.json()["accessibility_preferences"]
        payload["high_contrast"] = True
        saved = client.put("/preferences", json={"preferences": payload}, headers=headers)
        assert saved.status_code == 200

        # Google-only account cannot use the password-change form.
        gpwd = client.patch(
            "/auth/change-password",
            json={"current_password": "anything", "new_password": "NewPass123!", "confirm_password": "NewPass123!"},
            headers=headers,
        )
        assert gpwd.status_code == 400
        assert "google" in gpwd.json()["detail"].lower()

        # Signing in again with the same Google sub keeps the same user and settings.
        second = _google_login(claims)
        assert second.status_code == 200
        assert second.json()["user_id"] == user_id
        headers2 = {"Authorization": f"Bearer {second.json()['token']}"}
        prefs2 = client.get("/preferences", headers=headers2)
        assert prefs2.status_code == 200
        assert prefs2.json()["accessibility_preferences"]["high_contrast"] is True
        assert asyncio.run(db_manager.get_one("users", "user_id", user_id)) is not None


def test_google_auth_negative_and_collision_cases():
    settings = get_settings()
    with patch.object(settings, "google_client_id", _TEST_GOOGLE_CLIENT_ID):
        # Invalid token: sanitized error, no verifier details leaked.
        with patch(
            "google.oauth2.id_token.verify_oauth2_token",
            side_effect=ValueError("secret-verifier-detail audience mismatch"),
        ):
            bad = client.post("/auth/google", json={"credential": "bad-token"})
        assert bad.status_code == 401
        assert "secret-verifier-detail" not in bad.text

        unverified = _google_login(
            _google_claims(sub="sub-unverified", email="unverified@example.com", email_verified=False)
        )
        assert unverified.status_code == 401
        assert "verified" in unverified.json()["detail"].lower()

        bad_issuer = _google_login(
            _google_claims(sub="sub-bad-issuer", email="badissuer@example.com", iss="https://evil.example")
        )
        assert bad_issuer.status_code == 401

        no_sub = _google_login(_google_claims(sub="", email="nosub@example.com"))
        assert no_sub.status_code == 401

        # Existing password account with the same email is never silently merged.
        email = "collision@example.com"
        client.post("/auth/signup", json={"email": email, "password": "Collision123!"})
        collision = _google_login(_google_claims(sub="sub-collision", email=email))
        assert collision.status_code == 409
        assert "already exists" in collision.json()["detail"].lower()

        import asyncio
        from app.database.mongodb import db_manager
        account = asyncio.run(db_manager.get_one("auth_accounts", "email", email))
        assert "google_sub" not in account
        login = client.post("/auth/login", json={"email": email, "password": "Collision123!"})
        assert login.status_code == 200

    with patch.object(settings, "google_client_id", ""):
        unconfigured = _google_login(_google_claims(sub="sub-unconfigured", email="unconfigured@example.com"))
        assert unconfigured.status_code == 503
        assert "not configured" in unconfigured.json()["detail"].lower()


def test_google_link_requires_secure_authenticated_matching_email():
    import asyncio
    from app.database.mongodb import db_manager

    settings = get_settings()
    email = "linkuser@example.com"
    client.post("/auth/signup", json={"email": email, "password": "LinkPass123!"})
    login = client.post("/auth/login", json={"email": email, "password": "LinkPass123!"})
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    claims = _google_claims(sub="sub-link-1", email=email, name="Linked User")

    with patch.object(settings, "google_client_id", _TEST_GOOGLE_CLIENT_ID):
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims):
            unauth = TestClient(app).post("/auth/google/link", json={"credential": "fake"})
            assert unauth.status_code == 401

            linked = client.post("/auth/google/link", json={"credential": "fake"}, headers=headers)
            assert linked.status_code == 200
            assert set(linked.json()["auth_providers"]) == {"email", "google"}
            assert linked.json()["has_password"] is True

        account = asyncio.run(db_manager.get_one("auth_accounts", "email", email))
        assert account["google_sub"] == "sub-link-1"

        # Google login now uses the linked existing account without changing its user id.
        google_login = _google_login(claims)
        assert google_login.status_code == 200
        assert google_login.json()["user_id"] == login.json()["user_id"]
        assert set(google_login.json()["auth_providers"]) == {"email", "google"}
        assert google_login.json()["has_password"] is True

        # Linking a Google account with a different email is rejected.
        mismatch_claims = _google_claims(sub="sub-link-2", email="other@example.com")
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=mismatch_claims):
            mismatch = client.post("/auth/google/link", json={"credential": "fake"}, headers=headers)
        assert mismatch.status_code == 400
        assert "match" in mismatch.json()["detail"].lower()


def test_google_and_password_metrics_and_voice_commands():
    settings = get_settings()
    email = "metrics-google@example.com"
    with patch.object(settings, "google_client_id", _TEST_GOOGLE_CLIENT_ID):
        res = _google_login(_google_claims(sub="sub-metrics-1", email=email))
        assert res.status_code == 200

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "visionmate_auth_duration_seconds" in metrics.text
    assert 'event="google_auth"' in metrics.text
    assert fnmatch_metric(metrics.text, 'visionmate_auth_duration_seconds_count{event="google_auth",outcome="success"}')

    from app.services.intent_service import _match_deterministic

    for phrase in ["Open account settings", "Open security settings", "Change password"]:
        intent = _match_deterministic(phrase, "/dashboard")
        assert intent is not None
        assert intent["action"] == "navigate"
        assert intent["parameters"]["route"] == "/settings"
        assert intent["parameters"]["section"] == "security"
        assert "password" not in intent["parameters"]


def test_cookie_authenticated_writes_reject_foreign_origin_csrf():
    fresh = TestClient(app)
    email = "csrf-cookie@example.com"
    fresh.post("/auth/signup", json={"email": email, "password": "CsrfPass123!"})
    login = fresh.post("/auth/login", json={"email": email, "password": "CsrfPass123!"})
    assert login.status_code == 200
    assert fresh.cookies.get("visionmate_session")

    blocked = fresh.patch(
        "/auth/change-password",
        json={"current_password": "CsrfPass123!", "new_password": "FreshPass123!", "confirm_password": "FreshPass123!"},
        headers={"Origin": "https://evil.example"},
    )
    assert blocked.status_code == 403
    assert "cross-site" in blocked.json()["detail"].lower()


def fnmatch_metric(text: str, needle: str) -> bool:
    return any(line.startswith(needle) for line in text.splitlines())
