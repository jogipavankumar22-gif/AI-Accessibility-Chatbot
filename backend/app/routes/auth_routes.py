import hashlib
import hmac
import secrets
import uuid
from fastapi import APIRouter, HTTPException
from app.database.mongodb import db_manager
from app.models.schemas import AccessibilityPreferences, AuthRequest, AuthResponse, utc_now_iso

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
    email = _normalize_email(payload.email)
    if len(payload.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")

    existing = await db_manager.get_one("auth_accounts", "email", email)
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user_id = str(uuid.uuid4())
    salt = secrets.token_hex(16)
    password_hash = _hash_password(payload.password, salt)
    now = utc_now_iso()

    await db_manager.upsert(
        "auth_accounts",
        "email",
        {
            "email": email,
            "user_id": user_id,
            "salt": salt,
            "password_hash": password_hash,
            "name": email.split("@")[0],
            "created_at": now,
        },
    )

    default_prefs = AccessibilityPreferences().model_dump()
    await db_manager.upsert(
        "users",
        "user_id",
        {
            "user_id": user_id,
            "name": email.split("@")[0],
            "email": email,
            "accessibility_preferences": default_prefs,
            "preferred_language": default_prefs["preferred_language"],
            "timestamp": now,
        },
    )

    token = secrets.token_urlsafe(32)
    return AuthResponse(token=token, user_id=user_id, email=email, name=email.split("@")[0])


@router.post("/login", response_model=AuthResponse)
async def login(payload: AuthRequest):
    email = _normalize_email(payload.email)
    account = await db_manager.get_one("auth_accounts", "email", email)
    if not account:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    expected_hash = account.get("password_hash", "")
    actual_hash = _hash_password(payload.password, account.get("salt", ""))
    if not hmac.compare_digest(expected_hash, actual_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = secrets.token_urlsafe(32)
    return AuthResponse(
        token=token,
        user_id=account["user_id"],
        email=email,
        name=account.get("name") or email.split("@")[0],
    )
