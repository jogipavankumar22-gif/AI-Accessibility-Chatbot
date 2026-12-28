# VisionMate – Secure User Session Management & Personalized History

## Root Cause Summary
Previously, VisionMate's History, Preferences, and BKT profiles were shared across accounts because:
1. [backend/app/routes/auth_routes.py](backend/app/routes/auth_routes.py) issued random bearer tokens without signing, storing, or validating sessions on protected routes.
2. [frontend/src/services/api.js](frontend/src/services/api.js) never attached `Authorization` headers or `credentials: 'include'`, and hardcoded `user_id: 'default-user'` across preferences, BKT, and intent requests.
3. Protected backend routes defaulted `user_id` to `"default-user"` and lacked `Depends(get_current_user)` and ownership checks on single-record lookups and deletes (`DELETE /history/{item_id}`, `conversation_service.handle_chat()`).
4. [frontend/src/context/AccessibilityContext.jsx](frontend/src/context/AccessibilityContext.jsx) stored preferences in a single global `visionmate_preferences_v1` key and did not reload or reset state when switching accounts.

---

## 1. Authentication Architecture
- **Password Hashing**: PBKDF2-HMAC-SHA256 (`100,000` iterations) with per-user 16-byte random salt and constant-time `hmac.compare_digest` verification ([backend/app/routes/auth_routes.py](backend/app/routes/auth_routes.py)).
- **Session Tokens**: Signed HS256 JWT (`auth_secret_key` in [backend/app/config/settings.py](backend/app/config/settings.py), ephemeral 256-bit fallback if unset) paired with server-side session records in MongoDB (`auth_sessions`).
- **Transport**: Issued via both `HttpOnly` cookie (`visionmate_session`, `SameSite=None; Secure` on HTTPS and `SameSite=Lax` on local HTTP) and `Authorization: Bearer <token>` header.
- **Endpoints**:
  - `POST /auth/signup` — validates email & password (>= 8 chars), creates persistent `user_id`, initializes default preferences, does not auto-login.
  - `POST /auth/login` — verifies credentials, creates `auth_sessions` + `activity_sessions`, sets `HttpOnly` cookie, returns session metadata.
  - `POST /auth/logout` — revokes `auth_sessions` record, ends `activity_sessions`, clears `HttpOnly` cookie.
  - `GET /auth/me` — validates active session and returns current user/session metadata.

---

## 2. Session Lifecycle & Logout Cleanup
- **Creation**: Login generates unique `session_id` and `activity_session_id` with configurable `session_ttl_hours` (default `24h`).
- **Validation**: `get_current_user` ([backend/app/utils/auth.py](backend/app/utils/auth.py)) verifies JWT signature, expiration, non-revocation, and `user_id != "default-user"`, and updates `last_active_at`.
- **Expiration & Revocation**: Expired or revoked tokens return HTTP `401`, triggering `setUnauthorizedHandler` in the frontend to clear local session state and redirect to `/login`.
- **Account Switching & Logout**: `AuthContext.logout()` ([frontend/src/context/AuthContext.jsx](frontend/src/context/AuthContext.jsx)) aborts all in-flight API requests (`cancelPendingUserRequests()`), increments `sessionEpoch` to discard delayed responses, stops TTS (`globalSpeechManager.stop()`), stops microphone/auto-listening, clears in-memory preferences, BKT profiles, `reopenPayload`, and `activeMedia`, and calls `POST /auth/logout`. Persistent MongoDB records are preserved.

---

## 3. User-Specific History & Data Ownership Enforcement
- **Backend Derivation**: Every protected endpoint derives `user_id` and `session_id` exclusively from `Depends(get_current_user)`. Frontend-supplied `user_id` values are ignored.
- **Activity Tracking**: Meaningful user-initiated AI interactions (`ai_chat`, `ai_image_assistant`, `smart_document_reader`, `translator`, `currency_reader`, `handwriting_reader`, `summarizer`, `voice_assistant`) are logged in `activity_history` with `record_id`, `user_id`, `session_id`, `conversation_id`, `resource_id`, `feature`, `title`, sanitized input/output summaries, `status`, and timestamps. Raw audio, passwords, and emergency contacts are never logged in `activity_history`. Health checks, metrics scrapes, and empty auto-listening are excluded.
- **IDOR Prevention**: Single-item reads, updates, and deletes use `db_manager.get_one_for_user` and `db_manager.delete_one_for_user`, querying `{key_field: key_val, "user_id": user_id}`. Cross-user conversation/image/document access returns `403` or `404`.
- **Conversation Sessions**: Added `GET /conversations`, `GET /conversations/{id}`, `PATCH /conversations/{id}` (rename), `DELETE /conversations/{id}`, `GET /images/{id}`, `GET /documents/{id}`, and `DELETE /history` (clear personal history).

---

## 4. Personalized BKT & Accessibility Settings
- **BKT Isolation**: `GET /bkt/profile`, `POST /bkt/observe`, and `POST /bkt/reset` scope exclusively to `current_user.user_id`. New users start with `P(L0)=0.20` across all 12 skills.
- **Settings Isolation**: `GET /preferences` and `PUT /preferences` store and load per-user preferences in MongoDB (`users` collection). Frontend `localStorage` caches are keyed per user (`visionmate_preferences_v2_<userId>`), and the legacy shared key `visionmate_preferences_v1` is removed on mount.

---

## 5. MongoDB Schema & Legacy Data Quarantine
- **Collections & Indexes** ([backend/app/database/mongodb.py](backend/app/database/mongodb.py)):
  - `auth_accounts`: unique `email`, unique `user_id`
  - `auth_sessions`: unique `session_id`, `user_id`, `expires_at`
  - `activity_sessions`: unique `activity_session_id`, `(user_id, created_at)`
  - `users`: unique `user_id`
  - `bkt_profiles`: unique `user_id`
  - `conversations`: unique `conversation_id`, `(user_id, timestamp)`, `(user_id, conversation_id)`
  - `analyzed_images`: unique `image_id`, `(user_id, timestamp)`
  - `documents`: unique `document_id`, `(user_id, timestamp)`
  - `activity_history`: unique `record_id`, `(user_id, created_at)`, `(user_id, conversation_id)`, `(user_id, session_id)`
- **Legacy Quarantine**: `db_manager.quarantine_legacy_records()` runs on MongoDB startup and marks records with missing/`"default-user"` ownership as `legacy_unowned: True` without deleting them. All user queries exclude `legacy_unowned` records.

---

## 6. Prometheus & Grafana Preservation
- Added aggregate counters `visionmate_auth_events_total{event, outcome}` and `visionmate_sessions_total{event}` in [backend/app/utils/metrics.py](backend/app/utils/metrics.py) with **zero PII labels** (no `user_id`, `email`, or `session_id`).

---

## 7. Modified Files
- Backend: `app/config/settings.py`, `app/utils/auth.py`, `app/utils/metrics.py`, `app/models/schemas.py`, `app/database/mongodb.py`, `app/routes/auth_routes.py`, `app/routes/conversation_routes.py`, `app/routes/vision_routes.py`, `app/routes/document_routes.py`, `app/routes/navigation_routes.py`, `app/routes/system_routes.py`, `app/services/conversation_service.py`, `app/services/vector_service.py`, `tests/test_api.py`.
- Frontend: `src/services/api.js`, `src/context/AuthContext.jsx`, `src/context/AccessibilityContext.jsx`, `src/context/AudioNavigationContext.jsx`, `src/pages/HistoryPage.jsx`, `src/pages/VisionPage.jsx`.

---

## 8. Verified Test Results
- `backend/.venv/Scripts/python.exe -m pytest tests/test_api.py -v`: **23 passed**, including:
  - Unauthenticated access rejection (`401`) across private endpoints.
  - Full User A vs User B isolation (history, settings, BKT, IDOR `403`/`404` rejections, logout revocation, re-login persistence, and personal history clear).
  - Expired JWT session rejection (`401`) and legacy `"default-user"` record quarantine.
  - Persistent MongoDB enforcement (`503` when MongoDB is unavailable outside test fallback, preventing temporary in-memory account creation) and stable `AUTH_SECRET_KEY` JWT verification.
  - Aggregate Prometheus `/metrics` verification with zero PII.

## 9. Deployment Configuration Requirements (Render + MongoDB Atlas)
1. Set `MONGODB_URI` in Render Environment Variables to a valid `mongodb+srv://...` MongoDB Atlas connection string (and ensure MongoDB Atlas **Network Access** allows Render's IP / `0.0.0.0/0`).
2. Set `MONGODB_DB_NAME=visionmate` in Render (configured in `render.yaml`).
3. Set `AUTH_SECRET_KEY` in Render (`generateValue: true` in `render.yaml`) so JWT signing keys remain stable across restarts and redeployments.
4. Verify `GET /health` returns `"database_connected": true`, `"database_mode": "mongodb"`, and `"auth_secret_configured": true`.
