import io
import time
from typing import Dict
from fastapi import HTTPException
from groq import AsyncGroq
from gtts import gTTS
from app.config.prompts import clean_for_tts
from app.config.settings import get_settings
from app.utils.metrics import (
    APP_ERRORS_TOTAL,
    SPEECH_REQUESTS_TOTAL,
    WHISPER_AUDIO_BYTES_TOTAL,
    WHISPER_DURATION_SECONDS,
)


def get_whisper_groq_client() -> AsyncGroq:
    """Groq client retained exclusively for Whisper Speech-to-Text."""
    settings = get_settings()
    if not settings.groq_configured:
        raise HTTPException(
            status_code=503,
            detail=(
                "Speech-to-text requires GROQ_API_KEY in backend/.env "
                "for Whisper transcription."
            ),
        )
    return AsyncGroq(api_key=settings.groq_api_key)

# Map UI language codes to gTTS supported codes
GTTS_LANG_MAP = {
    "en": "en",
    "english": "en",
    "te": "te",
    "telugu": "te",
    "hi": "hi",
    "hindi": "hi",
    "ta": "ta",
    "tamil": "ta",
    "kn": "kn",
    "kannada": "kn",
    "ml": "ml",
    "malayalam": "ml",
    "es": "es",
    "fr": "fr",
}


class SpeechService:
    """Speech-to-Text via Groq Whisper and Text-to-Speech via gTTS."""

    async def speech_to_text(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        language: str = "",
    ) -> Dict[str, str]:
        settings = get_settings()
        client = get_whisper_groq_client()
        model = settings.groq_whisper_model

        kwargs = {
            "file": (filename or "audio.webm", audio_bytes),
            "model": model,
            "response_format": "json",
        }
        if language and len(language) == 2:
            kwargs["language"] = language

        t0 = time.perf_counter()
        WHISPER_AUDIO_BYTES_TOTAL.labels(model=model).inc(len(audio_bytes))
        try:
            transcription = await client.audio.transcriptions.create(**kwargs)
            WHISPER_DURATION_SECONDS.labels(model=model).observe(time.perf_counter() - t0)
            SPEECH_REQUESTS_TOTAL.labels(type="stt", status="success").inc()
            text = getattr(transcription, "text", "") or ""
            return {"text": text.strip(), "model": model}
        except Exception as exc:
            WHISPER_DURATION_SECONDS.labels(model=model).observe(time.perf_counter() - t0)
            SPEECH_REQUESTS_TOTAL.labels(type="stt", status="error").inc()
            APP_ERRORS_TOTAL.labels(feature="voice_assistant", error_type="whisper_error").inc()
            raise HTTPException(
                status_code=502,
                detail=f"Speech-to-text transcription failed: {str(exc)}",
            ) from exc

    def text_to_speech(
        self,
        text: str,
        language: str = "en",
        slow: bool = False,
    ) -> bytes:
        lang_code = GTTS_LANG_MAP.get(language.lower().strip(), "en")
        spoken_text = clean_for_tts(text)[:4500] or text[:4500]
        try:
            tts = gTTS(text=spoken_text, lang=lang_code, slow=slow)
            buf = io.BytesIO()
            tts.write_to_fp(buf)
            SPEECH_REQUESTS_TOTAL.labels(type="tts", status="success").inc()
            return buf.getvalue()
        except Exception as exc:
            SPEECH_REQUESTS_TOTAL.labels(type="tts", status="error").inc()
            APP_ERRORS_TOTAL.labels(feature="voice_assistant", error_type="tts_error").inc()
            raise HTTPException(
                status_code=502,
                detail=f"Text-to-speech generation failed: {str(exc)}",
            ) from exc


speech_service = SpeechService()
