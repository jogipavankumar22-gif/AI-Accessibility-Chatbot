import hashlib
import hmac
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.config.settings import get_settings
from app.database.mongodb import db_manager
from app.models.schemas import (
    AccessibilityPreferences,
    AuthRequest,
    AuthResponse,
    ChangePasswordRequest,
    GoogleAuthRequest,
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
from app.utils.metrics import AUTH_DURATION_SECONDS, AUTH_EVENTS_TOTAL

router = APIRouter(prefix="/auth", tags=["Authentication"])

PASSWORD_CHANGE_SUCCESS_MESSAGE = (
    "Your password has been changed successfully. Please sign in again using your new password."
)

_GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class _SlidingWindowLimiter:
    """Bounded in-memory limiter for failed authentication attempts.

    Keys contain only internal identifiers or client IPs, never passwords or tokens.
    In a multi-worker deployment each worker keeps its own window.
    """

    def __init__(self) -> None:
        self._events: Dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, window_seconds: int, now: float) -> deque:
        events = self._events[key]
        cutoff = now - window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        return events

    def check(self, key: str, max_attempts: int, window_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._prune(key, window_seconds, now)
            if len(events) >= max_attempts:
                retry_after = max(1, int(events[0] + window_seconds - now) + 1)
                raise HTTPException(
                    status_code=429,
                    detail="Too many attempts. Please wait a few minutes and try again.",
                    headers={"Retry-After": str(retry_after)},
                )

    def record_failure(self, key: str, window_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            events = self._prune(key, window_seconds, now)
            events.append(now)

    def clear(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)


_password_limiter = _SlidingWindowLimiter()
_google_limiter = _SlidingWindowLimiter()


def _client_host(request: Request) -> str:
    try:
        return str(request.client.host or "unknown")
    except Exception:
        return "unknown"


def _observe_auth_duration(event: str, outcome: str, start: float) -> None:
    AUTH_DURATION_SECONDS.labels(event=event, outcome=outcome).observe(
        max(time.perf_counter() - start, 0.0)
    )


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return dk.hex()


def _normalize_email(email: str) -> str:
    clean = (email or "").strip().lower()
    if "@" not in clean or "." not in clean.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    return clean


def _providers_for(account: Dict[str, Any]) -> List[str]:
    providers: List[str] = []
    stored = account.get("auth_providers")
    if isinstance(stored, list):
        providers = [str(p) for p in stored if p]
    if account.get("password_hash") and "email" not in providers:
        providers.insert(0, "email")
    if account.get("google_sub") and "google" not in providers:
        providers.append("google")
    return providers


def _has_password(account: Dict[str, Any]) -> bool:
    return bool(account.get("password_hash") and account.get("salt"))


def _auth_response_fields(account: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "auth_providers": _providers_for(account),
        "has_password": _has_password(account),
    }


def _verify_google_credential(credential: str, client_id: str) -> Dict[str, Any]:
    """Verify a Google ID token and return its claims. Never leaks verifier details."""
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        idinfo = id_token.verify_oauth2_token(
            credential,
            google_requests.Request(),
            audience=client_id,
        )
    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Google sign-in could not be verified. Please try again.",
        )

    if not isinstance(idinfo, dict):
        raise HTTPException(
            status_code=401,
            detail="Google sign-in could not be verified. Please try again.",
        )

    issuer = str(idinfo.get("iss") or "")
    if issuer not in _GOOGLE_ISSUERS:
        raise HTTPException(
            status_code=401,
            detail="Google sign-in could not be verified. Please try again.",
        )

    email_verified = idinfo.get("email_verified")
    if email_verified is not True and str(email_verified).lower() != "true":
        raise HTTPException(
            status_code=401,
            detail="Google account email is not verified.",
        )

    google_sub = str(idinfo.get("sub") or "").strip()
    raw_email = str(idinfo.get("email") or "").strip()
    if not google_sub or not raw_email:
        raise HTTPException(
            status_code=401,
            detail="Google sign-in could not be verified. Please try again.",
        )

    try:
        email = _normalize_email(raw_email)
    except HTTPException:
        raise HTTPException(status_code=400, detail="Google account email is invalid.")

    return {
        "google_sub": google_sub,
        "email": email,
        "name": str(idinfo.get("name") or email.split("@")[0]).strip(),
        "picture": str(idinfo.get("picture") or ""),
    }


@router.post("/signup", response_model=AuthResponse)
async def signup(payload: AuthRequest):
    start = time.perf_counter()
    db_manager.ensure_persistent_for_auth()
    email = _normalize_email(payload.email)
    if len(payload.password) < 8:
        AUTH_EVENTS_TOTAL.labels(event="signup", outcome="failure").inc()
        _observe_auth_duration("signup", "failure", start)
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters.")
    if len(payload.password) > 128:
        AUTH_EVENTS_TOTAL.labels(event="signup", outcome="failure").inc()
        _observe_auth_duration("signup", "failure", start)
        raise HTTPException(status_code=400, detail="Password must be 128 characters or fewer.")

    existing = await db_manager.get_one("auth_accounts", "email", email)
    if existing:
        AUTH_EVENTS_TOTAL.labels(event="signup", outcome="failure").inc()
        _observe_auth_duration("signup", "failure", start)
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user_id = str(uuid.uuid4())
    salt = secrets.token_hex(16)
    password_hash = _hash_password(payload.password, salt)
    now = utc_now_iso()
    name = email.split("@")[0]

    account_doc = {
        "email": email,
        "user_id": user_id,
        "salt": salt,
        "password_hash": password_hash,
        "name": name,
        "auth_providers": ["email"],
        "created_at": now,
        "updated_at": now,
    }
    await db_manager.upsert("auth_accounts", "email", account_doc)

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
    _observe_auth_duration("signup", "success", start)
    return AuthResponse(
        token="",
        user_id=user_id,
        email=email,
        name=name,
        **_auth_response_fields(account_doc),
    )


@router.post("/login", response_model=AuthResponse)
async def login(payload: AuthRequest, request: Request, response: Response):
    start = time.perf_counter()
    db_manager.ensure_persistent_for_auth()
    email = _normalize_email(payload.email)
    account = await db_manager.get_one("auth_accounts", "email", email)
    if not account or not _has_password(account):
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="failure").inc()
        _observe_auth_duration("login", "failure", start)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    expected_hash = str(account.get("password_hash", ""))
    actual_hash = _hash_password(payload.password, str(account.get("salt", "")))
    if not hmac.compare_digest(expected_hash, actual_hash):
        AUTH_EVENTS_TOTAL.labels(event="login", outcome="failure").inc()
        _observe_auth_duration("login", "failure", start)
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user_id = account["user_id"]
    name = account.get("name") or email.split("@")[0]
    session_info = await create_user_session(user_id=user_id, email=email, name=name)
    set_session_cookie(response, request, session_info["token"], session_info["ttl_seconds"])
    AUTH_EVENTS_TOTAL.labels(event="login", outcome="success").inc()
    _observe_auth_duration("login", "success", start)

    return AuthResponse(
        token=session_info["token"],
        user_id=user_id,
        email=email,
        name=name,
        session_id=session_info["session_id"],
        activity_session_id=session_info["activity_session_id"],
        expires_at=session_info["expires_at"],
        **_auth_response_fields(account),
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
    account = await db_manager.get_one("auth_accounts", "user_id", current_user.user_id)
    fields = _auth_response_fields(account or {})
    return SessionInfoResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        name=current_user.name,
        session_id=current_user.session_id,
        activity_session_id=current_user.activity_session_id,
        expires_at=current_user.expires_at,
        **fields,
    )


@router.patch("/change-password")
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    start = time.perf_counter()
    db_manager.ensure_persistent_for_auth()

    limiter_key = f"pwd:{current_user.user_id}:{_client_host(request)}"
    _password_limiter.check(limiter_key, max_attempts=5, window_seconds=900)

    def failure(detail: str, status_code: int):
        AUTH_EVENTS_TOTAL.labels(event="change_password", outcome="failure").inc()
        _observe_auth_duration("change_password", "failure", start)
        return HTTPException(status_code=status_code, detail=detail)

    if payload.new_password != payload.confirm_password:
        raise failure("New password and confirmation do not match.", 400)
    if len(payload.new_password) < 8:
        raise failure("New password must be at least 8 characters.", 400)
    if len(payload.new_password) > 128:
        raise failure("New password must be 128 characters or fewer.", 400)

    account = await db_manager.get_one("auth_accounts", "user_id", current_user.user_id)
    if not account:
        raise failure("User account not found.", 404)

    if not _has_password(account):
        raise failure(
            "This account is managed through Google. Password change is not available.",
            400,
        )

    salt = str(account.get("salt", ""))
    expected_hash = str(account.get("password_hash", ""))
    actual_hash = _hash_password(payload.current_password, salt)
    if not hmac.compare_digest(expected_hash, actual_hash):
        _password_limiter.record_failure(limiter_key, window_seconds=900)
        raise failure("Current password is incorrect.", 401)

    new_hash = _hash_password(payload.new_password, salt)
    if hmac.compare_digest(expected_hash, new_hash):
        raise failure("New password must be different from your current password.", 400)

    now = utc_now_iso()
    new_salt = secrets.token_hex(16)
    account["salt"] = new_salt
    account["password_hash"] = _hash_password(payload.new_password, new_salt)
    account["password_updated_at"] = now
    account["updated_at"] = now
    providers = _providers_for(account)
    if "email" not in providers:
        providers.insert(0, "email")
    account["auth_providers"] = providers
    await db_manager.upsert("auth_accounts", "email", account)
    _password_limiter.clear(limiter_key)

    # Revoke every active session for this account, including the current one.
    sessions = await db_manager.list_by_user("auth_sessions", current_user.user_id, limit=1000)
    for sess in sessions:
        sess["revoked"] = True
        sess["revoked_at"] = now
        await db_manager.upsert("auth_sessions", "session_id", sess)
        activity_session_id = sess.get("activity_session_id")
        if activity_session_id:
            activity = await db_manager.get_one(
                "activity_sessions", "activity_session_id", activity_session_id
            )
            if activity:
                activity["status"] = "ended"
                activity["ended_at"] = now
                activity["last_active_at"] = now
                await db_manager.upsert(
                    "activity_sessions", "activity_session_id", activity
                )

    clear_session_cookie(response, request)
    AUTH_EVENTS_TOTAL.labels(event="change_password", outcome="success").inc()
    _observe_auth_duration("change_password", "success", start)
    return {
        "success": True,
        "message": PASSWORD_CHANGE_SUCCESS_MESSAGE,
        "auth_providers": providers,
        "has_password": True,
    }


@router.post("/google", response_model=AuthResponse)
async def google_auth(payload: GoogleAuthRequest, request: Request, response: Response):
    start = time.perf_counter()
    db_manager.ensure_persistent_for_auth()
    settings = get_settings()
    client_id = (settings.google_client_id or "").strip()

    def failure(detail: str, status_code: int):
        AUTH_EVENTS_TOTAL.labels(event="google_auth", outcome="failure").inc()
        _observe_auth_duration("google_auth", "failure", start)
        return HTTPException(status_code=status_code, detail=detail)

    if not settings.google_configured or not client_id:
        raise failure("Google sign-in is not configured on this server.", 503)

    limiter_key = f"google:{_client_host(request)}"
    try:
        _google_limiter.check(limiter_key, max_attempts=20, window_seconds=900)
    except HTTPException:
        raise failure("Too many Google sign-in attempts. Please wait and try again.", 429)

    try:
        info = _verify_google_credential(payload.credential, client_id)
    except HTTPException as exc:
        _google_limiter.record_failure(limiter_key, window_seconds=900)
        raise failure(str(exc.detail), exc.status_code)

    google_sub = info["google_sub"]
    email = info["email"]
    name = info["name"]
    picture = info["picture"]
    now = utc_now_iso()

    account = await db_manager.get_one("auth_accounts", "google_sub", google_sub)
    if not account:
        by_email = await db_manager.get_one("auth_accounts", "email", email)
        if by_email:
            # Never silently merge a Google identity into an existing account.
            raise failure(
                "An account with this email already exists. Sign in with your password, "
                "then connect Google from Settings.",
                409,
            )
        user_id = str(uuid.uuid4())
        account = {
            "email": email,
            "user_id": user_id,
            "google_sub": google_sub,
            "email_verified": True,
            "name": name,
            "profile_picture": picture,
            "auth_providers": ["google"],
            "created_at": now,
            "updated_at": now,
        }
        await db_manager.upsert("auth_accounts", "email", account)

        default_prefs = AccessibilityPreferences().model_dump()
        existing_user = await db_manager.get_one("users", "user_id", user_id)
        if not existing_user:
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
    else:
        user_id = account["user_id"]
        providers = _providers_for(account)
        if "google" not in providers:
            providers.append("google")
        account["auth_providers"] = providers
        account["email_verified"] = True
        if picture and not account.get("profile_picture"):
            account["profile_picture"] = picture
        if not account.get("name") and name:
            account["name"] = name
        account["updated_at"] = now
        await db_manager.upsert("auth_accounts", "email", account)

    session_info = await create_user_session(
        user_id=user_id,
        email=email,
        name=account.get("name") or name,
    )
    set_session_cookie(response, request, session_info["token"], session_info["ttl_seconds"])
    _google_limiter.clear(limiter_key)
    AUTH_EVENTS_TOTAL.labels(event="google_auth", outcome="success").inc()
    _observe_auth_duration("google_auth", "success", start)

    return AuthResponse(
        token=session_info["token"],
        user_id=user_id,
        email=email,
        name=account.get("name") or name,
        session_id=session_info["session_id"],
        activity_session_id=session_info["activity_session_id"],
        expires_at=session_info["expires_at"],
        **_auth_response_fields(account),
    )


@router.post("/google/link")
async def link_google_account(
    payload: GoogleAuthRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    """Securely link a Google identity to the signed-in account after re-verifying the token."""
    db_manager.ensure_persistent_for_auth()
    settings = get_settings()
    client_id = (settings.google_client_id or "").strip()
    if not settings.google_configured or not client_id:
        raise HTTPException(status_code=503, detail="Google sign-in is not configured on this server.")

    try:
        info = _verify_google_credential(payload.credential, client_id)
    except HTTPException as exc:
        AUTH_EVENTS_TOTAL.labels(event="google_link", outcome="failure").inc()
        raise HTTPException(status_code=exc.status_code, detail=str(exc.detail))

    account = await db_manager.get_one("auth_accounts", "user_id", current_user.user_id)
    if not account:
        raise HTTPException(status_code=404, detail="User account not found.")

    if info["email"] != str(account.get("email") or "").strip().lower():
        AUTH_EVENTS_TOTAL.labels(event="google_link", outcome="failure").inc()
        raise HTTPException(
            status_code=400,
            detail="The Google account email must match the email of your VisionMate account.",
        )

    existing_sub = account.get("google_sub")
    if existing_sub and existing_sub != info["google_sub"]:
        AUTH_EVENTS_TOTAL.labels(event="google_link", outcome="failure").inc()
        raise HTTPException(
            status_code=409,
            detail="A different Google account is already linked to this account.",
        )

    owner = await db_manager.get_one("auth_accounts", "google_sub", info["google_sub"])
    if owner and owner.get("user_id") != current_user.user_id:
        AUTH_EVENTS_TOTAL.labels(event="google_link", outcome="failure").inc()
        raise HTTPException(
            status_code=409,
            detail="This Google account is already linked to another VisionMate account.",
        )

    now = utc_now_iso()
    providers = _providers_for(account)
    if "google" not in providers:
        providers.append("google")
    account["google_sub"] = info["google_sub"]
    account["email_verified"] = True
    account["auth_providers"] = providers
    if info["picture"] and not account.get("profile_picture"):
        account["profile_picture"] = info["picture"]
    account["updated_at"] = now
    await db_manager.upsert("auth_accounts", "email", account)

    AUTH_EVENTS_TOTAL.labels(event="google_link", outcome="success").inc()
    return {
        "success": True,
        "auth_providers": providers,
        "has_password": _has_password(account),
    }
