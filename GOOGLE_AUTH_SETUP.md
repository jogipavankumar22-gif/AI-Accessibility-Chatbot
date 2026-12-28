# Google Sign-In and Change Password Setup

This guide covers VisionMate's "Continue with Google" sign-in and the Settings "Change Password" feature.

## 1. How it works

- The frontend loads Google Identity Services (GIS) from `https://accounts.google.com/gsi/client`.
- Google returns a signed **ID token** (credential). The frontend sends it to `POST /auth/google` as `{ "credential": "..." }`.
- The backend verifies the token signature, audience (`GOOGLE_CLIENT_ID`), issuer, expiration, `sub`, and verified email with `google-auth`.
- VisionMate does **not** need a Google client secret and does **not** store Google access tokens or refresh tokens.
- If `GOOGLE_CLIENT_ID` (backend) or `VITE_GOOGLE_CLIENT_ID` (frontend) is missing, the Google button is disabled and `POST /auth/google` returns `503`.

## 2. Create a Google OAuth Web Client ID

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project.
2. Configure the **OAuth consent screen**:
   - User type: External (or Internal for a Workspace organization).
   - Add scopes: `openid`, `email`, `profile`.
   - Add test users while the app is in Testing mode.
3. Go to **Credentials -> Create Credentials -> OAuth client ID**.
4. Select **Web application**.
5. Add **Authorized JavaScript origins** (exact origins, no trailing slash):
   - Local: `http://localhost:5173` and `http://127.0.0.1:5173`
   - Production frontend (Vercel), for example: `https://ai-accessibility-chatbot.vercel.app`
6. Redirect URIs are not required for the GIS One Tap / prompt ID-token flow. You may still add your frontend origin if your workflow uses redirect-based Google sign-in.
7. Copy the **Client ID** (it ends with `.apps.googleusercontent.com`). Do not create or use a client secret.

## 3. Environment variables

Both servers must use the **same** Web Client ID.

### Local development

`backend/.env`:

```env
GOOGLE_CLIENT_ID=1234567890-abc123.apps.googleusercontent.com
```

`frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
VITE_GOOGLE_CLIENT_ID=1234567890-abc123.apps.googleusercontent.com
```

Keep all existing variables (`GEMINI_API_KEY`, `GROQ_API_KEY`, `MONGODB_URI`, `AUTH_SECRET_KEY`, `CORS_ORIGINS`, and others). Do not commit real `.env` files.

Restart both the backend and frontend after changing these values. Vite reads `VITE_*` variables at build time, so rebuild or redeploy the frontend after any change.

### Render (backend)

- Add `GOOGLE_CLIENT_ID` in Render Environment Variables (`render.yaml` already declares it with `sync: false`).
- Add the Vercel production origin to `CORS_ORIGINS`.

### Vercel (frontend)

- Add `VITE_GOOGLE_CLIENT_ID` in Project Settings -> Environment Variables.
- Redeploy the frontend after adding or changing it.

## 4. API endpoints

### `POST /auth/google`

Request:

```json
{ "credential": "google-id-token" }
```

Behavior:

- Returns `200` with a VisionMate session token, user id, email, name, `auth_providers`, and `has_password`.
- New Google users are created only in persistent MongoDB (`auth_accounts`) and get default preferences in `users`. No fake password hash is created.
- Existing Google users keep their `user_id`, history, preferences, and BKT data.
- If a password account already has the same email, VisionMate returns `409` and does **not** silently merge accounts.

### `POST /auth/google/link`

Authenticated endpoint for secure account linking. It is not shown in Settings. The endpoint remains available for a dedicated authenticated linking flow initiated from Login (for example, a future confirmation step). Settings never shows a Google connection section.

- Requires a valid VisionMate session.
- Re-verifies the Google ID token.
- The Google email must match the VisionMate account email.
- A Google `sub` already linked to another account returns `409`.

### `PATCH /auth/change-password`

Authenticated endpoint. Request:

```json
{
  "current_password": "current",
  "new_password": "new-password-at-least-8-chars",
  "confirm_password": "new-password-at-least-8-chars"
}
```

- Verifies the current password with the existing PBKDF2-HMAC-SHA256 hashing.
- Rejects mismatched confirmation, short passwords, and reuse of the current password.
- Uses a fresh salt, updates `password_updated_at`, revokes all active sessions, clears the session cookie, and requires sign-in again.
- Google-only accounts cannot use this form; Settings shows a link to Google Account security instead.
- Failed current-password guesses are rate-limited (5 failures per 15 minutes per user/IP in the current server process).

## 5. Database fields

`auth_accounts` documents remain backward compatible. New or optional fields:

| Field | Purpose |
| --- | --- |
| `google_sub` | Google subject ID. Unique partial index; never stores tokens. |
| `auth_providers` | List of providers, for example `["email"]`, `["google"]`, or `["email", "google"]`. |
| `email_verified` | True after a verified Google sign-in or link. |
| `profile_picture` | Optional Google profile image URL. |
| `password_updated_at` | Timestamp of the last password change. |
| `password_hash`, `salt` | Present only for email/password accounts. |

Legacy accounts without `auth_providers` are treated as email accounts when `password_hash` exists. The `google_sub` unique index is created with a partial filter and index errors are logged without crashing startup.

## 6. Security and accessibility notes

- Token checks: signature, audience, issuer (`accounts.google.com` / `https://accounts.google.com`), expiration, non-empty `sub`, and `email_verified`.
- Verifier errors are replaced with a generic `401` message; internal exception details are not returned. Passwords, tokens, and email addresses are not written to Prometheus labels or logs.
- Google login failures are also rate-limited (20 failures per 15 minutes per client IP).
- Only Login shows the Google button below the form after an "Or continue with" separator. Sign Up has no Google button. The Login button is disabled when `VITE_GOOGLE_CLIENT_ID` is not set. Google sign-in supports both new Google user registration and existing Google user login.
- Settings uses accessible labels, show/hide buttons, requirements text, `role="alert"` errors, and a live status message on success. Voice commands "Open account settings", "Open security settings", and "Change password" only navigate and focus the section; VisionMate never reads or submits password fields by voice.
- CSRF: state-changing requests authenticated only by the session cookie are rejected with `403` when the browser `Origin` is not in `CORS_ORIGINS`. Non-browser clients without an `Origin` header are unaffected. Bearer-token requests remain supported.
- CSP/proxy rules must allow `https://accounts.google.com/gsi/client` and Google sign-in frames.

## 7. Metrics

`GET /metrics` now includes:

- `visionmate_auth_events_total{event="change_password|google_auth|google_link",outcome="success|failure"}` (aggregate counts, no PII)
- `visionmate_auth_duration_seconds{event,outcome}` histogram for auth response time (including login and signup)

The Grafana dashboard adds Section 8: Authentication & Security with password attempts, Google attempts, auth P95 latency, and aggregate auth events. Existing panels are unchanged.

## 8. Manual verification steps (not yet run in this workspace)

Real Google OAuth and live production MongoDB persistence require real credentials and were **not** executed in this workspace. Automated tests mock `verify_oauth2_token`. To verify manually:

1. Set `GOOGLE_CLIENT_ID` and `VITE_GOOGLE_CLIENT_ID` to the same Web Client ID.
2. Start the backend (`cd backend && ./.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000`) and frontend (`cd frontend && npm run dev`).
3. On Login, check that the Google button is enabled and below the OR separator. On Sign Up, confirm no Google button is shown.
4. Sign up with a new Google account. Confirm you land on the dashboard and MongoDB `auth_accounts` has `google_sub`, `auth_providers: ["google"]`, and no `password_hash`.
5. Change preferences, sign out, and sign in with Google again. Confirm the same `user_id` and saved preferences.
6. Confirm Settings has no Google connection section. Check that the authenticated `POST /auth/google/link` endpoint still rejects an unauthenticated request with `401`.
7. Try Google sign-in with an email that already has a password account. Confirm you see a conflict message and no automatic link occurs.
8. Change the password in Settings. Confirm the exact success message appears, you are sent to Login, the old password fails, the new password works, and the old session token returns `401`.
9. Open a Google-only account's Settings. Confirm the password form is absent and the Google Account security link is shown.
10. Check `/metrics` for `visionmate_auth_events_total` and `visionmate_auth_duration_seconds`.

## 9. Troubleshooting

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Google button is disabled | `VITE_GOOGLE_CLIENT_ID` missing at frontend build time | Create `frontend/.env` with `VITE_GOOGLE_CLIENT_ID=<same Web Client ID as backend>`, then rebuild/redeploy the frontend |
| `503 Google sign-in is not configured` | Backend `GOOGLE_CLIENT_ID` missing | Set it in `backend/.env` or Render and restart |
| `401` from `/auth/google` | Token expired, wrong origin/client ID, or invalid token | Check origins and that both client IDs match |
| `409` on `/auth/google` | Email already belongs to a password account | Do not silently merge. Link through the authenticated `/auth/google/link` flow, or use password sign-in |
| Prompt does not open | GIS script blocked by CSP, popup blocker, or third-party cookie settings | Allow `accounts.google.com` and try a normal browser window |
| `429` on password change | Too many wrong current passwords | Wait for the rate-limit window to expire |
| Sessions remain on other devices | Legacy session records or multi-worker limiter only | Confirm MongoDB is connected; revoke happens in `auth_sessions` |

## 10. Known limitations

- Real Google ID-token verification against Google servers was not tested here; tests patch `google.oauth2.id_token.verify_oauth2_token`.
- Live MongoDB Atlas persistence and production HTTPS/cookie behavior were not tested against deployed services in this workspace.
- The rate limiter is in memory per backend worker. For multi-worker production deployments, use a shared store such as Redis or MongoDB for strict global limits.
- `nonce` is not sent because the GIS callback flow here does not use One Tap nonce binding. If you add a nonce in a custom integration, verify it on the backend too.
