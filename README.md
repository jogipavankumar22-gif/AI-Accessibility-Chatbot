<div align="center">

# VisionMate

### Multimodal AI Accessibility Assistant with BKT-Based Adaptive Audio Navigation

[![Live App](https://img.shields.io/badge/Live%20App-Vercel-0F2347?style=for-the-badge&logo=vercel)](https://ai-accessibility-chatbot.vercel.app/)
[![Backend API](https://img.shields.io/badge/Backend%20API-Render-0D9488?style=for-the-badge&logo=render)](https://visionmate-api-p7rk.onrender.com/health)
[![FastAPI](https://img.shields.io/badge/FastAPI-Python%203-009688?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React%2018-Vite%20%2B%20Tailwind-14B8A6?style=for-the-badge&logo=react)](https://react.dev/)
[![Prometheus](https://img.shields.io/badge/Prometheus-Metrics-E6522C?style=for-the-badge&logo=prometheus)](https://prometheus.io/)
[![Grafana](https://img.shields.io/badge/Grafana-Dashboard-F46800?style=for-the-badge&logo=grafana)](https://grafana.com/)

VisionMate is a full-stack multimodal AI accessibility platform built for blind and visually impaired users, people with reading difficulties, and anyone needing hands-free assistance understanding images, documents, and everyday information.

</div>

---

## Key Features

- **BKT-Based Adaptive Audio Navigation**: Global voice controller (`Alt+M` Mic, `Alt+R` Repeat, `Alt+H` Help, `Esc` Stop/Cancel) with opt-in 3-second auto-listening, deterministic + Gemini intent recognition, and Bayesian Knowledge Tracing (`P(L0)=0.20, P(T)=0.15, P(G)=0.20, P(S)=0.10`) across 12 independent skills.
- **Centralized Global Speech Manager**: Single-voice TTS playback (`gTTS` + browser `speechSynthesis` fallback) with Play, Pause, Resume, Stop, and Speed (`0.75x–1.5x`) controls, preventing overlapping audio and stale async playback.
- **Smart Document Reader**: Upload images or PDFs with dual display modes (**Formatted View** for receipts, forms, and notices + **Original OCR Text**), Copy buttons, Summarize, Translate, Read Aloud, and contextual follow-up Q&A.
- **AI Image Assistant & Blind-Friendly Camera Guidance**: Real-time pixel-based lighting, blur, and framing cues before capture, detailed scene descriptions, object purposes, and follow-up visual Q&A.
- **Multilingual Support**: English, Telugu, Hindi, Tamil, Kannada, and Malayalam across chat, voice commands, translation, and speech playback.
- **Additional Accessibility Tools**: Smart Currency Reader, Handwritten Text Reader, Long Document Summarizer, and Emergency SOS (confirmation-gated).
- **Authentication & Personalization**: Sign In (`/login`) and Sign Up (`/signup`) with salted PBKDF2-SHA256 hashing, persistent accessibility preferences (text size, spacing, high contrast, simplified reading), and conversation history.

---

## Architecture & Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | React 18, Vite, Tailwind CSS v4, Lucide React, React Router, Vitest + Testing Library |
| **Backend** | Python, FastAPI, Pydantic Settings, Pytest |
| **Primary AI & Vision** | Google Gemini (`google-genai` SDK, `gemini-3.5-flash-lite`) |
| **Speech-to-Text** | Groq Whisper (`whisper-large-v3-turbo`) |
| **Text-to-Speech** | `gTTS` + Browser `speechSynthesis` fallback |
| **Database** | MongoDB (`motor` async driver with automatic in-memory fallback) |
| **Monitoring & Tracing** | Prometheus (`/metrics`), Grafana provisioning & dashboard, optional Langfuse |

---

## Real-Time Monitoring with Prometheus & Grafana

VisionMate integrates **Prometheus** and **Grafana** for real-time observability of API reliability, AI inference, speech services, voice navigation, and BKT learning updates.

### Exported Prometheus Metrics (`/metrics`)

| Metric | Labels | Purpose |
| --- | --- | --- |
| `visionmate_http_requests_total` | `method`, `endpoint`, `status_code` | Total HTTP request volume and error rates |
| `visionmate_http_request_duration_seconds` | `method`, `endpoint` | API response latency histogram (`p95`) |
| `visionmate_ai_requests_total` | `service`, `model`, `status` | Gemini AI invocations across chat, vision, OCR, translation, currency, and summarization |
| `visionmate_ocr_requests_total` | `engine`, `status` | OCR extraction reliability |
| `visionmate_speech_requests_total` | `type`, `status` | Speech-to-Text (Whisper) and Text-to-Speech (`gTTS`) success/failure rates |
| `visionmate_voice_navigation_total` | `action`, `source` | Voice navigation intent recognition (`deterministic` vs `gemini`) |
| `visionmate_bkt_updates_total` | `skill_id`, `outcome` | Bayesian Knowledge Tracing mastery updates per skill |

### Start Prometheus & Grafana Stack

```powershell
# 1. Start the FastAPI backend on port 8000
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# 2. In a second terminal, start Prometheus (:9090) and Grafana (:3000)
cd monitoring
docker compose up -d
```

- **Prometheus UI**: `http://localhost:9090` (configured via [monitoring/prometheus.yml](monitoring/prometheus.yml))
- **Grafana Dashboard**: `http://localhost:3000` (default login `admin` / `admin`; auto-provisions **VisionMate Observability Dashboard** from [monitoring/grafana/dashboards/visionmate-dashboard.json](monitoring/grafana/dashboards/visionmate-dashboard.json))

---

## Application Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/01-signin.png" alt="VisionMate Sign In Page" />
      <br />
      <strong>Sign In (<code>/login</code>)</strong>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/02-signup.png" alt="VisionMate Sign Up Page" />
      <br />
      <strong>Create Account (<code>/signup</code>)</strong>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/03-api-docs.png" alt="VisionMate FastAPI Swagger Docs" />
      <br />
      <strong>FastAPI Interactive Endpoints (<code>/docs</code>)</strong>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/04-prometheus-metrics.png" alt="VisionMate Prometheus Metrics" />
      <br />
      <strong>Live Prometheus Metrics (<code>/metrics</code>)</strong>
    </td>
  </tr>
</table>

---

## Running Locally

### 1. Backend (FastAPI)

```powershell
cd backend
copy .env.example .env
# Edit backend/.env and set GEMINI_API_KEY and GROQ_API_KEY (for Whisper STT)
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## Running Tests

### Backend Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_api.py -v
```

### Frontend Tests & Production Build
```powershell
cd frontend
npm test -- --run
npm run build
```

---

## Deployment

- **Frontend (Vercel)**: `https://ai-accessibility-chatbot.vercel.app/` (configured with `frontend/vercel.json`, `VITE_API_BASE_URL`, and optional `VITE_GOOGLE_CLIENT_ID`)
- **Backend (Render)**: `https://visionmate-api-p7rk.onrender.com/health` (configured with `render.yaml`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `CORS_ORIGINS`, and optional `GOOGLE_CLIENT_ID`)
- **Google Sign-In & Change Password setup**: see [GOOGLE_AUTH_SETUP.md](GOOGLE_AUTH_SETUP.md). No Google client secret is required for the ID-token flow.

See [VOICE_COMMANDS.md](VOICE_COMMANDS.md) for the complete voice command reference and [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for phase-by-phase progress.
