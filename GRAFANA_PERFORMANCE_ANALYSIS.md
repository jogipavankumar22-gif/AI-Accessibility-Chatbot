# VisionMate – Grafana Performance Analysis Report

## Test Environment & Workload Summary

- **Backend**: FastAPI (`uvicorn app.main:app --port 8000`) with `psutil==7.2.2`, `prometheus-client>=0.21.0`, `google-genai==3.12.0` (`gemini-3.5-flash-lite`), and `groq>=0.15.0` (`whisper-large-v3-turbo`).
- **Monitoring Stack**: Prometheus (`prom/prometheus:latest` on `:9090`, 5s local scrape interval) + Grafana (`grafana/grafana:latest` on `:3000`, 5s auto-refresh).
- **Test Duration**: `35.35 seconds` active workload window (followed by a 7s scrape wait, evaluated over a 15-minute Prometheus window).
- **Test Workload Executed**:
  - 3 AI Chatbot questions (`/chat`)
  - 1 AI Image Assistant scene analysis (`/analyze-image`)
  - 1 Smart Document Reader OCR + structured explanation (`/ocr`)
  - 1 Long Document Summarization (`/summarize`, ~4,000+ chars)
  - 2 Multilingual Translations (`/translate` → Telugu and Hindi)
  - 1 Currency Reader (`/currency-reader`) and 1 Handwriting Reader (`/handwriting-reader`)
  - 1 Groq Whisper Speech-to-Text (`/speech-to-text`) and 1 gTTS Text-to-Speech (`/text-to-speech`)
  - 2 Voice Navigation commands (`/navigation/intent`: `"Open Settings"`, `"Open History"`)
  - 2 BKT skill observations (`/bkt/observe`: `basic_navigation`, `document_reading`)
  - 1 Controlled failure test (`/upload` with unsupported `.exe` returning HTTP `400`)

---

## Mandatory Monitoring Parameters Analysis

### 1. API Requests Monitoring
- **Definition**: Measures total HTTP traffic, user-submitted AI requests, requests per second (RPS), feature-wise request distribution, and HTTP status codes.
- **Purpose in VisionMate**: Distinguishes real user AI interactions from `/health` probes and `/metrics` scrapes, helping identify which accessibility tools are most used.
- **Actual Metric Names**:
  - `visionmate_http_requests_total{method, endpoint, status_code}` (Counter)
  - `visionmate_feature_requests_total{feature, status}` (Counter)
  - `visionmate_ai_questions_total{feature, status}` (Counter)
- **PromQL Queries**:
  - Total User/API Requests: `sum(increase(visionmate_http_requests_total{job=~"$job",endpoint!~"/metrics|/health"}[$__range])) or vector(0)`
  - AI Questions Submitted: `sum(increase(visionmate_ai_questions_total{job=~"$job"}[$__range])) or vector(0)`
  - Feature-Wise Requests: `sum by (feature) (increase(visionmate_feature_requests_total{job=~"$job",feature=~"$feature"}[$__range]))`
- **Grafana Panel Types**: Stat (`Total API Requests`, `AI Questions Submitted`), Time series (`Requests per Second`, `HTTP Requests by Endpoint & Status`), Bar chart (`Feature-Wise Requests`).
- **Actual Observed Values**:
  - Total HTTP Requests (cumulative across Render + local): `1,550`
  - AI Questions Submitted in workload: `10` (`ai_chat`: 3, `translator`: 2, `ai_image_assistant`: 1, `smart_document_reader`: 1, `summarizer`: 1, `currency_reader`: 1, `handwriting_reader`: 1)
- **Observations & Interpretation**: Separating `visionmate_ai_questions_total` from `visionmate_http_requests_total` prevents Prometheus 5s scrapes (`/metrics`) from inflating user traffic metrics.

---

### 2. Response Time Monitoring
- **Definition**: Measures backend processing latency quantiles (Average, P50, P95, P99) and provider-specific call durations (Gemini, Groq Whisper, OCR, BKT, Voice Navigation).
- **Purpose in VisionMate**: Visually impaired users rely on timely spoken responses; high tail latency (P95/P99) degrades conversational flow.
- **Actual Metric Names**:
  - `visionmate_http_request_duration_seconds` (Histogram)
  - `visionmate_feature_duration_seconds{feature}` (Histogram)
  - `visionmate_gemini_duration_seconds{feature, model}` (Histogram)
  - `visionmate_whisper_duration_seconds{model}` (Histogram)
  - `visionmate_ocr_duration_seconds{engine}` (Histogram)
  - `visionmate_bkt_duration_seconds{operation}` (Histogram)
  - `visionmate_voice_nav_duration_seconds{action}` (Histogram)
- **PromQL Queries**:
  - Average Response Time: `(sum(rate(visionmate_http_request_duration_seconds_sum{job=~"$job",endpoint!~"/metrics|/health"}[$__rate_interval])) / clamp_min(sum(rate(visionmate_http_request_duration_seconds_count{job=~"$job",endpoint!~"/metrics|/health"}[$__rate_interval])), 1e-9)) or vector(0)`
  - P95 Latency: `histogram_quantile(0.95, sum by (le) (rate(visionmate_http_request_duration_seconds_bucket{job=~"$job",endpoint!~"/metrics|/health"}[$__rate_interval])))`
- **Grafana Panel Types**: Stat (`Average Response Time`), Time series (`Response Time Quantiles P50/P95/P99`, `Gemini vs Groq Whisper Latency`, `OCR & Document Processing Latency`, `Average Latency by Feature`).
- **Actual Observed Values**:
  - Overall HTTP P95 Latency (15m window including fast local endpoints): `0.040s` (`~40 ms`)
  - Full 17-request multimodal workload duration: `35.35s` total (dominated by external Gemini multimodal & Whisper network round-trips).
- **Bottlenecks & Improvements**: External LLM/OCR network calls (`1.5s–3.5s` each) dominate latency compared to local BKT (`< 5 ms`) and deterministic intent routing (`< 5 ms`). Using `gemini-3.5-flash-lite` and deterministic intent matching minimizes latency.

---

### 3. Error Rate Monitoring
- **Definition**: Tracks failed HTTP requests (`4xx`/`5xx`), overall error percentage, and application/provider-level failures (Gemini, Whisper, OCR, TTS, BKT, MongoDB).
- **Purpose in VisionMate**: Ensures silent or partial AI/speech failures are detected immediately even when the backend process remains up.
- **Actual Metric Names**:
  - `visionmate_http_requests_total{status_code=~"4..|5.."}` (Counter)
  - `visionmate_app_errors_total{feature, error_type}` (Counter)
  - `visionmate_gemini_rate_limit_errors_total{feature, model}` (Counter)
- **PromQL Queries**:
  - Error Rate (%): `(100 * sum(increase(visionmate_http_requests_total{job=~"$job",status_code=~"4..|5..",endpoint!~"/metrics|/health"}[$__range])) / clamp_min(sum(increase(visionmate_http_requests_total{job=~"$job",endpoint!~"/metrics|/health"}[$__range])), 1)) or vector(0)`
  - Errors by Feature & Type: `sum by (feature, error_type) (increase(visionmate_app_errors_total{job=~"$job",feature=~"$feature"}[$__rate_interval]))`
- **Grafana Panel Types**: Gauge (`Error Rate (%)`), Time series (`HTTP 4xx / 5xx & Application Errors`), Stat (`Rate-Limit 429 Errors`).
- **Actual Observed Values**:
  - Controlled `.exe` upload failure recorded `1` error (`visionmate_app_errors_total{error_type="http_4xx",feature="smart_document_reader"} = 1.0`).
  - Zero `5xx` or Gemini `429` errors during the workload.
  - Zero-denominator handling via `clamp_min(..., 1)` and `or vector(0)` prevents `NaN` during idle periods.

---

### 4. CPU Usage Monitoring
- **Definition**: Measures backend Python process CPU utilization separately from host system CPU utilization using `psutil`.
- **Purpose in VisionMate**: Identifies local CPU bottlenecks during image preprocessing (`Pillow`), PDF text extraction (`pypdf`), and camera frame analysis (`numpy`).
- **Actual Metric Names**:
  - `visionmate_process_cpu_percent` (Gauge)
  - `visionmate_system_cpu_percent` (Gauge)
- **PromQL Queries**:
  - Current Process CPU: `avg(visionmate_process_cpu_percent{job=~"$job"}) or vector(0)`
  - Peak Process CPU: `max_over_time(visionmate_process_cpu_percent{job=~"$job"}[$__range]) or vector(0)`
- **Grafana Panel Types**: Stat (`Process CPU Usage`, `Peak Process CPU`), Time series (`CPU Utilization (Backend Process vs Host)`).
- **Actual Observed Values**:
  - Steady-state / post-workload Process CPU: `0.9%`
  - Peak Process CPU during active workload: `27.8%`
- **Observations**: Local CPU remains low because heavy LLM/STT inference is offloaded to Google Gemini and Groq Cloud.

---

### 5. Memory Usage Monitoring
- **Definition**: Measures backend process Resident Set Size (RSS) and Virtual Memory Size (VMS) in bytes (displayed in MiB in Grafana) alongside host RAM utilization.
- **Purpose in VisionMate**: Tracks memory growth during image/PDF uploads and prevents OOM crashes on Render's 512 MiB free tier.
- **Actual Metric Names**:
  - `visionmate_process_memory_rss_bytes` (Gauge)
  - `visionmate_process_memory_vms_bytes` (Gauge)
  - `visionmate_system_memory_used_percent` (Gauge)
- **PromQL Queries**:
  - Current Process RSS: `avg(visionmate_process_memory_rss_bytes{job=~"$job"}) or vector(0)`
  - Peak Process RSS: `max_over_time(visionmate_process_memory_rss_bytes{job=~"$job"}[$__range]) or vector(0)`
- **Grafana Panel Types**: Stat (`Process Memory (RSS)`, `Peak Process Memory (RSS)`), Time series (`Backend Memory Utilization (RSS vs VMS)`).
- **Actual Observed Values**:
  - Observed Process RSS: `142,725,120`–`142,782,464` bytes (`~136.1 MiB`), safely within Render's `512 MiB` limit.

---

### 6. RAG Performance Monitoring
- **Status**: **Not Applicable – RAG pipeline not implemented.**
- **Inspection Findings**: `backend/app/services/vector_service.py` provides a standalone `/documents/search` endpoint using hashed/cosine similarity, while contextual document Q&A (`conversation_service.py`) passes OCR-extracted text directly into Gemini prompts without document chunking, retrieval ranking, or LLM-grounded RAG orchestration.
- **Actual Metric & Panel**:
  - `visionmate_rag_available = 0` (Gauge)
  - Grafana Section 5 displays `RAG Availability Status: Not Implemented` and an info card stating `"RAG Performance – Not Applicable: RAG pipeline not implemented."`, alongside real OCR (`visionmate_ocr_duration_seconds`) and Document Reader/Summarizer latency panels.

---

### 7. LLM API Usage & Cost Monitoring
- **Definition**: Tracks Gemini API calls, provider-reported token counts (`input`, `output`, `total`, `cached`, `thoughts`) from `response.usage_metadata`, missing metadata counts, rate-limit errors, and configurable estimated USD cost, plus Groq Whisper STT duration and volume.
- **Purpose in VisionMate**: Provides accurate token accounting and budget visibility without estimating from character lengths.
- **Actual Metric Names**:
  - `visionmate_ai_requests_total{service, model, status}` (Counter)
  - `visionmate_gemini_tokens_total{feature, model, token_type}` (Counter)
  - `visionmate_gemini_usage_missing_total{feature, model}` (Counter)
  - `visionmate_gemini_estimated_cost_usd_total{feature, model}` (Counter)
  - `visionmate_gemini_pricing_configured` (Gauge)
  - `visionmate_whisper_duration_seconds{model}` (Histogram), `visionmate_whisper_audio_bytes_total{model}` (Counter)
- **Actual Observed Values** (from `gemini-3.5-flash-lite` `usage_metadata`):
  - Input Tokens: `11,849`
  - Output Tokens: `1,306`
  - Total Tokens: `13,155`
  - Estimated Cost: `$0.000000` (operating on configured `free_tier`; configurable via `GEMINI_INPUT_PRICE_PER_1M_USD` and `GEMINI_OUTPUT_PRICE_PER_1M_USD` in `backend/.env`).
- **Observations**: Multimodal OCR and image analysis consume more input tokens (`1,642`–`2,813` per call) than text-only chat (`~445` avg per call) due to image tokenization.

---

## Capturing Dashboard Screenshots
1. Start the backend (`cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000`) and monitoring stack (`cd monitoring; docker compose up -d`).
2. Open `http://localhost:3000/d/visionmate-observability/visionmate-observability-dashboard` in Chrome.
3. Select the time range (`Last 15 minutes`) and capture screenshots of Sections 1–7 for your academic report.

## Limitations
- End-to-end browser microphone/TTS client latency (`visionmate_voice_e2e_duration_seconds`) is instrumented in Prometheus but requires live browser audio interaction to populate.
- In-memory metrics reset when the backend process restarts (or when Render free tier spins down).
