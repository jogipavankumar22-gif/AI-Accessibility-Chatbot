import time
from typing import Any, Dict, Optional
from app.database.mongodb import db_manager
from app.models.schemas import utc_now_iso
from app.utils.metrics import BKT_DURATION_SECONDS, BKT_GUIDANCE_TOTAL

# Standard Bayesian Knowledge Tracing (BKT) parameters
BKT_PARAMS = {
    "p_l0": 0.20,  # Initial knowledge P(L0)
    "p_t": 0.15,   # Learning probability P(T)
    "p_g": 0.20,   # Guess probability P(G)
    "p_s": 0.10,   # Slip probability P(S)
}

SKILL_LABELS: Dict[str, str] = {
    "basic_navigation": "Basic Navigation",
    "camera_operation": "Camera Operation",
    "image_capture": "Image Capture",
    "document_reading": "Document Reading",
    "translation": "Translation",
    "currency_recognition": "Currency Recognition",
    "handwriting_recognition": "Handwriting Recognition",
    "summarization": "Summarization",
    "voice_questions": "Voice Questions",
    "speech_controls": "Speech Controls",
    "accessibility_settings": "Accessibility Settings",
    "history_navigation": "History Navigation",
}

# Events that must NEVER affect mastery probabilities
EXCLUDED_EVENT_TYPES = {
    "microphone_error",
    "transcription_error",
    "network_error",
    "gemini_error",
    "backend_error",
    "unsupported_browser_action",
    "ambiguous_observation",
}


def compute_bkt_next_mastery(
    prior_l: float,
    correct: bool,
    p_t: float = BKT_PARAMS["p_t"],
    p_g: float = BKT_PARAMS["p_g"],
    p_s: float = BKT_PARAMS["p_s"],
) -> float:
    """
    Standard Bayesian Knowledge Tracing update:
      1. Posterior P(L_t | obs)
      2. Learning transition P(L_{t+1}) = P(L_t | obs) + (1 - P(L_t | obs)) * P(T)
    """
    l_clamped = min(max(float(prior_l), 0.001), 0.999)
    if correct:
        num = l_clamped * (1.0 - p_s)
        den = num + (1.0 - l_clamped) * p_g
    else:
        num = l_clamped * p_s
        den = num + (1.0 - l_clamped) * (1.0 - p_g)

    posterior = num / den if den > 0 else l_clamped
    next_l = posterior + (1.0 - posterior) * p_t
    return round(min(max(next_l, 0.0), 1.0), 4)


def get_assistance_level(mastery: float, guidance_preference: str = "adaptive") -> str:
    """Map mastery score to guidance level, respecting explicit user override."""
    pref = (guidance_preference or "adaptive").lower().strip()
    if pref == "detailed":
        return "beginner"
    if pref == "concise":
        return "advanced"
    if mastery < 0.50:
        return "beginner"
    if mastery < 0.85:
        return "intermediate"
    return "advanced"


class BKTService:
    """Manages per-skill Bayesian Knowledge Tracing profiles in MongoDB (or in-memory fallback)."""

    def _default_profile(self, user_id: str, guidance_preference: str = "adaptive") -> Dict[str, Any]:
        now = utc_now_iso()
        skills = {
            skill_id: {
                "skill_id": skill_id,
                "label": label,
                "mastery": BKT_PARAMS["p_l0"],
                "opportunities": 0,
                "assistance_level": get_assistance_level(BKT_PARAMS["p_l0"], guidance_preference),
                "last_updated": now,
            }
            for skill_id, label in SKILL_LABELS.items()
        }
        return {
            "user_id": user_id,
            "guidance_preference": guidance_preference,
            "skills": skills,
            "updated_at": now,
        }

    async def get_profile(self, user_id: str = "default-user") -> Dict[str, Any]:
        user_doc = await db_manager.get_user_preferences(user_id)
        guidance_pref = (
            user_doc.get("accessibility_preferences", {}).get("guidance_mode", "adaptive")
        )
        stored = await db_manager.get_one("bkt_profiles", "user_id", user_id)
        if not stored:
            profile = self._default_profile(user_id, guidance_pref)
            await db_manager.upsert("bkt_profiles", "user_id", profile)
            return self._format_response(profile, guidance_pref)

        # Ensure any newly added skills exist without overwriting stored mastery
        now = utc_now_iso()
        skills = stored.get("skills", {})
        for skill_id, label in SKILL_LABELS.items():
            if skill_id not in skills:
                skills[skill_id] = {
                    "skill_id": skill_id,
                    "label": label,
                    "mastery": BKT_PARAMS["p_l0"],
                    "opportunities": 0,
                    "last_updated": now,
                }
            skills[skill_id]["label"] = label
            skills[skill_id]["assistance_level"] = get_assistance_level(
                skills[skill_id]["mastery"], guidance_pref
            )
        stored["skills"] = skills
        stored["guidance_preference"] = guidance_pref
        return self._format_response(stored, guidance_pref)

    async def observe(
        self,
        user_id: str,
        skill_id: str,
        correct: bool,
        event_type: str = "task_execution",
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        profile_resp = await self.get_profile(user_id)

        if event_type in EXCLUDED_EVENT_TYPES or skill_id not in SKILL_LABELS:
            BKT_DURATION_SECONDS.labels(operation="observe_excluded").observe(time.perf_counter() - t0)
            return profile_resp

        stored = await db_manager.get_one("bkt_profiles", "user_id", user_id)
        if not stored:
            stored = self._default_profile(user_id, profile_resp["guidance_preference"])

        skill = stored["skills"][skill_id]
        new_mastery = compute_bkt_next_mastery(skill["mastery"], correct=correct)
        now = utc_now_iso()
        skill["mastery"] = new_mastery
        skill["opportunities"] = int(skill.get("opportunities", 0)) + 1
        skill["last_updated"] = now
        level = get_assistance_level(new_mastery, profile_resp["guidance_preference"])
        skill["assistance_level"] = level
        stored["updated_at"] = now
        await db_manager.upsert("bkt_profiles", "user_id", stored)
        BKT_GUIDANCE_TOTAL.labels(level=level).inc()
        BKT_DURATION_SECONDS.labels(operation="observe").observe(time.perf_counter() - t0)
        return self._format_response(stored, profile_resp["guidance_preference"])

    async def reset_profile(self, user_id: str = "default-user") -> Dict[str, Any]:
        user_doc = await db_manager.get_user_preferences(user_id)
        guidance_pref = (
            user_doc.get("accessibility_preferences", {}).get("guidance_mode", "adaptive")
        )
        fresh = self._default_profile(user_id, guidance_pref)
        await db_manager.upsert("bkt_profiles", "user_id", fresh)
        return self._format_response(fresh, guidance_pref)

    def _format_response(self, stored: Dict[str, Any], guidance_pref: str) -> Dict[str, Any]:
        return {
            "user_id": stored["user_id"],
            "parameters": dict(BKT_PARAMS),
            "guidance_preference": guidance_pref,
            "skills": stored["skills"],
        }


bkt_service = BKTService()
