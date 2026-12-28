import hashlib
import hmac
import secrets
import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from app.database.mongodb import db_manager
from app.models.schemas import (
    AccessibilityPreferences,
    AuthRequest,
    AuthResponse,
    SessionInfoResponse,
    utc_now_iso,
)
from app.utils.auth import (
    AuthenticatedUser,
    clear_session_cookie,
    create_user_session,
    extract_token_from_request,
    get_current_user,
    revoke_session,
    set_session_cookie,
    verify_jwt_token,
)
from app.utils.metrics import AUTH_EVENTS_TOTAL

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return dk.hex()


def _normalize_email(email: str) -> str:
    clean = email.strip().lower()
    if "@" not in clean or "." not in clean.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return clean


@router.post("/signup", response_model=AuthResponse)
async def signup(payload: AuthRequest):
    db_manager.ensure_persistent_for_auth()
    email = _normalize_email(payload.email)
    if len(payload.password) < 8:
        AUTH_EVENTS_TOTAL.labels(event="signup", outcome="failure").inc()
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")

    existing = await db_manager.get_one("auth_accounts", "email", email)
    if existing:
        AUTH_EVENTS_TOTAL.labels(event="signup", outcome="failure").inc()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user_id = str(uuid.uuid4())
    salt = secrets.token_hex(16)
    password_hash = _hash_password(payload.password, salt)
    now = utc_now_iso()
    name = email.split("@")[0]

    await db_manager.upsert(
        "auth_accounts",
        "email",
        {
            "email": email,
            "user_id": user_id,
            "salt": salt,
            "password_hash": password_hash,
            "name": name,
            "created_at": now,
        },
    )

    default_prefs = AccessibilityPreferences().model_dump()
    await db_manager.upsert(
        "users",
        "user_id",
        {
            "user_id": user_id,
            "name": name,
            "email": email,
            "accessibility_preferences": default_prefs,
            "preferred_language": default_prefs["preferred_language"],
            "timestamp": now,
        },
    )

    AUTH_EVENTS_TOTAL.labels(event="signup", outcome="success").inc()
    return AuthResponse(token="", user_id=user_id, email=email, name=name)


@router.post("/login", response_model=AuthResponse)
async def login(payload: AuthRequest, request: Request, response: Response):
    db_manager.ensure_persistent_for_auth()
    email = _normalize_email(payload.email)
    account = await db_manager.get_one("auth_accounts", "email", email)
    if not account:
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="failure").inc()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    expected_hash = account.get("password_hash", "")
    actual_hash = _hash_password(payload.password, account.get("salt", ""))
    if not hmac.compare_digest(expected_hash, actual_hash):
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="failure").inc()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user_id = account["user_id"]
    name = account.get("name") or email.split("@")[0]
    session_info = await create_user_session(user_id=user_id, email=email, name=name)
    set_session_cookie(response, request, session_info["token"], session_info["ttl_seconds"])
    AUTH_EVENTS_TOTAL.labels(event="login", outcome="success").inc()

    return AuthResponse(
        token=session_info["token"],
        user_id=user_id,
        email=email,
        name=name,
        session_id=session_info["session_id"],
        activity_session_id=session_info["activity_session_id"],
        expires_at=session_info["expires_at"],
    )


@router.post("/logout")
async def logout(request: Request, response: Response):
    token = extract_token_from_request(request)
    revoked = False
    if token:
        try:
            payload = verify_jwt_token(token)
            sid = str(payload.get("sid") or "")
            if sid:
                revoked = await revoke_session(sid)
        except ValueError:
            pass
    clear_session_cookie(response, request)
    AUTH_EVENTS_TOTAL.labels(event="logout", outcome="success").inc()
    return {"logged_out": True, "revoked": revoked}


@router.get("/me", response_model=SessionInfoResponse)
async def get_session_me(current_user: AuthenticatedUser = Depends(get_current_user)):
    return SessionInfoResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        name=current_user.name,
        session_id=current_user.session_id,
        activity_session_id=current_user.activity_session_id,
        expires_at=current_user.expires_at,
    )
