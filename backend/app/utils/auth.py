import base64
import hashlib
import hmac
import json
import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, Request, Response
from app.config.settings import get_settings
from app.database.mongodb import db_manager
from app.models.schemas import utc_now_iso
from app.utils.metrics import AUTH_EVENTS_TOTAL, SESSIONS_TOTAL

logger = logging.getLogger("visionmate.auth")

SESSION_COOKIE_NAME = "visionmate_session"
_EPHEMERAL_FALLBACK_SECRET = secrets.token_hex(32)


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    email: str
    name: str
    session_id: str
    activity_session_id: str
    expires_at: str


def _get_signing_secret() -> bytes:
    settings = get_settings()
    configured = settings.effective_auth_secret
    if not configured and settings.app_env.lower() == "production":
        logger.warning(
            "AUTH_SECRET_KEY is not configured in production; using process-ephemeral key."
        )
    secret = configured if configured else _EPHEMERAL_FALLBACK_SECRET
    return secret.encode("utf-8")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode((data + padding).encode("ascii"))


def create_jwt_token(payload: Dict[str, Any]) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_jwt_token(token: str) -> Dict[str, Any]:
    parts = (token or "").strip().split(".")
    if len(parts) != 3:
        raise ValueError("Malformed token")
    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_sig = hmac.new(_get_signing_secret(), signing_input, hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Invalid token signature")
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid token") from exc

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)):
        raise ValueError("Missing expiration")
    if datetime.now(timezone.utc).timestamp() >= float(exp):
        raise ValueError("Session expired")
    return payload


def extract_token_from_request(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def _is_https_request(request: Request) -> bool:
    forwarded = (request.headers.get("x-forwarded-proto") or "").lower()
    return request.url.scheme == "https" or "https" in forwarded


def set_session_cookie(response: Response, request: Request, token: str, ttl_seconds: int) -> None:
    is_https = _is_https_request(request)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=is_https,
        samesite="none" if is_https else "lax",
        max_age=ttl_seconds,
        path="/",
    )


def clear_session_cookie(response: Response, request: Request) -> None:
    is_https = _is_https_request(request)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        httponly=True,
        secure=is_https,
        samesite="none" if is_https else "lax",
        path="/",
    )


async def create_user_session(
    user_id: str,
    email: str,
    name: str,
    ttl_hours: Optional[int] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    hours = ttl_hours if ttl_hours is not None else settings.session_ttl_hours
    now_dt = datetime.now(timezone.utc)
    exp_dt = now_dt + timedelta(hours=hours)
    now_iso = now_dt.isoformat()
    exp_iso = exp_dt.isoformat()

    session_id = str(uuid.uuid4())
    activity_session_id = str(uuid.uuid4())

    await db_manager.upsert(
        "auth_sessions",
        "session_id",
        {
            "session_id": session_id,
            "user_id": user_id,
            "email": email,
            "name": name,
            "activity_session_id": activity_session_id,
            "created_at": now_iso,
            "last_active_at": now_iso,
            "expires_at": exp_iso,
            "revoked": False,
            "revoked_at": None,
        },
    )

    await db_manager.upsert(
        "activity_sessions",
        "activity_session_id",
        {
            "activity_session_id": activity_session_id,
            "session_id": session_id,
            "user_id": user_id,
            "created_at": now_iso,
            "last_active_at": now_iso,
            "ended_at": None,
            "status": "active",
        },
    )

    jwt_payload = {
        "sub": user_id,
        "email": email,
        "name": name,
        "sid": session_id,
        "asid": activity_session_id,
        "iat": int(now_dt.timestamp()),
        "exp": int(exp_dt.timestamp()),
    }
    token = create_jwt_token(jwt_payload)
    SESSIONS_TOTAL.labels(event="created").inc()
    return {
        "token": token,
        "session_id": session_id,
        "activity_session_id": activity_session_id,
        "expires_at": exp_iso,
        "ttl_seconds": int(hours * 3600),
    }


async def revoke_session(session_id: str) -> bool:
    if not session_id:
        return False
    session = await db_manager.get_one("auth_sessions", "session_id", session_id)
    if not session:
        return False
    now_iso = utc_now_iso()
    session["revoked"] = True
    session["revoked_at"] = now_iso
    await db_manager.upsert("auth_sessions", "session_id", session)

    asid = session.get("activity_session_id")
    if asid:
        act = await db_manager.get_one("activity_sessions", "activity_session_id", asid)
        if act:
            act["status"] = "ended"
            act["ended_at"] = now_iso
            act["last_active_at"] = now_iso
            await db_manager.upsert("activity_sessions", "activity_session_id", act)

    SESSIONS_TOTAL.labels(event="revoked").inc()
    return True


async def get_current_user(request: Request) -> AuthenticatedUser:
    auth_header = request.headers.get("Authorization", "")
    token = extract_token_from_request(request)
    if not token:
        AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="missing").inc()
        raise HTTPException(status_code=401, detail="Authentication required. Please sign in.")

    # CSRF guard: cookie-authenticated state-changing requests must come from an allowed origin.
    used_cookie = not auth_header.lower().startswith("bearer ")
    if used_cookie and request.method.upper() not in ("GET", "HEAD", "OPTIONS"):
        origin = (request.headers.get("origin") or "").strip()
        if origin:
            allowed_origins = get_settings().cors_origin_list
            if origin not in allowed_origins:
                AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="csrf_blocked").inc()
                raise HTTPException(status_code=403, detail="Cross-site request blocked.")

    try:
        payload = verify_jwt_token(token)
    except ValueError as exc:
        msg = str(exc)
        outcome = "expired" if "expired" in msg.lower() else "invalid"
        AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome=outcome).inc()
        if outcome == "expired":
            SESSIONS_TOTAL.labels(event="expired").inc()
        raise HTTPException(status_code=401, detail=f"Session invalid or expired: {msg}")

    session_id = str(payload.get("sid") or "")
    user_id = str(payload.get("sub") or "")
    if not session_id or not user_id or user_id == "default-user":
        AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="invalid").inc()
        raise HTTPException(status_code=401, detail="Invalid authentication session.")

    session = await db_manager.get_one("auth_sessions", "session_id", session_id)
    if not session or session.get("user_id") != user_id:
        AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="missing").inc()
        raise HTTPException(status_code=401, detail="Session not found. Please sign in again.")

    if session.get("revoked"):
        AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="revoked").inc()
        raise HTTPException(status_code=401, detail="Session has been signed out.")

    expires_at_str = str(session.get("expires_at") or "")
    if expires_at_str:
        try:
            exp_dt = datetime.fromisoformat(expires_at_str)
            if datetime.now(timezone.utc) >= exp_dt:
                AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="expired").inc()
                SESSIONS_TOTAL.labels(event="expired").inc()
                raise HTTPException(status_code=401, detail="Session has expired. Please sign in again.")
        except HTTPException:
            raise
        except Exception:
            pass

    now_iso = utc_now_iso()
    session["last_active_at"] = now_iso
    await db_manager.upsert("auth_sessions", "session_id", session)

    asid = str(session.get("activity_session_id") or payload.get("asid") or "")
    if asid:
        act = await db_manager.get_one("activity_sessions", "activity_session_id", asid)
        if act and act.get("status") == "active":
            act["last_active_at"] = now_iso
            await db_manager.upsert("activity_sessions", "activity_session_id", act)

    AUTH_EVENTS_TOTAL.labels(event="session_validation", outcome="success").inc()
    return AuthenticatedUser(
        user_id=user_id,
        email=str(session.get("email") or payload.get("email") or ""),
        name=str(session.get("name") or payload.get("name") or ""),
        session_id=session_id,
        activity_session_id=asid,
        expires_at=expires_at_str,
    )
