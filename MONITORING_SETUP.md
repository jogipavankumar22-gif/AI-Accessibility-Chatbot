# VisionMate Monitoring Setup (Prometheus + Grafana)

## Components
- **Backend `/metrics` Endpoint**: FastAPI + `prometheus-client` + `psutil` ([backend/app/utils/metrics.py](backend/app/utils/metrics.py))
- **Prometheus**: Scrapes both local (`host.docker.internal:8000`) and Render (`visionmate-api-p7rk.onrender.com`) backends ([monitoring/prometheus.yml](monitoring/prometheus.yml))
- **Grafana**: Auto-provisions Prometheus datasource and the 7-section **VisionMate Observability Dashboard** ([monitoring/grafana/dashboards/visionmate-dashboard.json](monitoring/grafana/dashboards/visionmate-dashboard.json))

## Starting the Monitoring Stack

1. **Start Docker Desktop** (Windows).
2. **Start the VisionMate Backend**:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
   ```
3. **Start Prometheus & Grafana**:
   ```powershell
   cd monitoring
   docker compose up -d
   ```
4. **Open Dashboards**:
   - **Prometheus**: `http://localhost:9090` (`Status -> Target health` should show `UP`)
   - **Grafana**: `http://localhost:3000` (login `admin` / `admin` → **Dashboards** → **VisionMate Observability Dashboard**)

## Dashboard Sections
1. **Section 1: System Overview** — Backend status, total API requests, AI questions, average latency, error rate %, process CPU, process RAM.
2. **Section 2: API Performance** — RPS, P50/P95/P99 latency, endpoint distribution, feature-wise requests, 4xx/5xx & app errors.
3. **Section 3: System Resources** — Process vs host CPU %, RSS vs VMS memory, peak CPU & peak memory.
4. **Section 4: LLM API Usage & Cost** — Gemini API calls, input/output/total tokens, token usage by feature, estimated cost, rate-limit errors, Gemini vs Whisper latency.
5. **Section 5: RAG and Document Intelligence** — RAG availability status (`Not Applicable: RAG pipeline not implemented`), OCR & document processing latency.
6. **Section 6: BKT and Accessibility** — BKT updates, BKT latency, adaptive guidance distribution, MongoDB status, Speech (STT/TTS) & OCR activity, Voice Navigation.
7. **Section 7: Feature Performance** — Average latency and request outcomes per VisionMate feature.

## Configurable Gemini Pricing (`backend/.env`)
```env
GEMINI_BILLING_TIER=free_tier          # free_tier | paid | unavailable
GEMINI_INPUT_PRICE_PER_1M_USD=0.0
GEMINI_OUTPUT_PRICE_PER_1M_USD=0.0
```
