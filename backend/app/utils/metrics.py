import os
import psutil
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

_PROCESS = psutil.Process(os.getpid())
# Prime cpu_percent so subsequent scrapes return non-blocking delta %
_PROCESS.cpu_percent(interval=None)
psutil.cpu_percent(interval=None)

# --- Existing Core Metrics (Preserved) ---
HTTP_REQUESTS_TOTAL = Counter(
    "visionmate_http_requests_total",
    "Total HTTP requests handled by VisionMate API",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUEST_DURATION = Histogram(
    "visionmate_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

AI_REQUESTS_TOTAL = Counter(
    "visionmate_ai_requests_total",
    "Total AI model invocations",
    ["service", "model", "status"],
)

OCR_REQUESTS_TOTAL = Counter(
    "visionmate_ocr_requests_total",
    "Total OCR extraction requests",
    ["engine", "status"],
)

SPEECH_REQUESTS_TOTAL = Counter(
    "visionmate_speech_requests_total",
    "Total speech-to-text and text-to-speech requests",
    ["type", "status"],
)

VOICE_NAVIGATION_TOTAL = Counter(
    "visionmate_voice_navigation_total",
    "Total voice navigation intent recognitions",
    ["action", "source"],
)

BKT_UPDATES_TOTAL = Counter(
    "visionmate_bkt_updates_total",
    "Total Bayesian Knowledge Tracing skill updates",
    ["skill_id", "outcome"],
)

# --- Extended Metrics: API & Feature Performance ---
FEATURE_REQUESTS_TOTAL = Counter(
    "visionmate_feature_requests_total",
    "Total requests grouped by VisionMate feature",
    ["feature", "status"],
)

AI_QUESTIONS_TOTAL = Counter(
    "visionmate_ai_questions_total",
    "User-submitted AI requests (excluding health, metrics, and static telemetry)",
    ["feature", "status"],
)

FEATURE_DURATION_SECONDS = Histogram(
    "visionmate_feature_duration_seconds",
    "End-to-end backend processing duration per VisionMate feature",
    ["feature"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0, 45.0),
)

APP_ERRORS_TOTAL = Counter(
    "visionmate_app_errors_total",
    "Application and provider-level failures by feature and error type",
    ["feature", "error_type"],
)

# --- Extended Metrics: Provider Latencies ---
GEMINI_DURATION_SECONDS = Histogram(
    "visionmate_gemini_duration_seconds",
    "Google Gemini API call duration in seconds",
    ["feature", "model"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 3.5, 5.0, 10.0, 20.0, 45.0),
)

WHISPER_DURATION_SECONDS = Histogram(
    "visionmate_whisper_duration_seconds",
    "Groq Whisper transcription duration in seconds",
    ["model"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0),
)

WHISPER_AUDIO_BYTES_TOTAL = Counter(
    "visionmate_whisper_audio_bytes_total",
    "Total audio bytes sent to Groq Whisper STT",
    ["model"],
)

OCR_DURATION_SECONDS = Histogram(
    "visionmate_ocr_duration_seconds",
    "OCR extraction and analysis duration in seconds",
    ["engine"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 20.0),
)

BKT_DURATION_SECONDS = Histogram(
    "visionmate_bkt_duration_seconds",
    "Bayesian Knowledge Tracing processing duration in seconds",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5),
)

VOICE_NAV_DURATION_SECONDS = Histogram(
    "visionmate_voice_nav_duration_seconds",
    "Voice navigation intent recognition duration in seconds",
    ["action"],
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 2.5, 5.0),
)

# --- Extended Metrics: LLM Token Usage & Cost ---
GEMINI_TOKENS_TOTAL = Counter(
    "visionmate_gemini_tokens_total",
    "Gemini token usage reported by SDK usage_metadata",
    ["feature", "model", "token_type"],
)

GEMINI_USAGE_MISSING_TOTAL = Counter(
    "visionmate_gemini_usage_missing_total",
    "Gemini responses missing usage_metadata",
    ["feature", "model"],
)

GEMINI_RATE_LIMIT_ERRORS_TOTAL = Counter(
    "visionmate_gemini_rate_limit_errors_total",
    "Gemini 429 rate-limit or quota errors",
    ["feature", "model"],
)

GEMINI_ESTIMATED_COST_USD_TOTAL = Counter(
    "visionmate_gemini_estimated_cost_usd_total",
    "Estimated Gemini API cost in USD based on configured model pricing",
    ["feature", "model"],
)

GEMINI_PRICING_CONFIGURED = Gauge(
    "visionmate_gemini_pricing_configured",
    "1 if Gemini pricing/tier is configured, 0 if unavailable",
)

# --- Extended Metrics: System Resources (psutil) ---
PROCESS_CPU_PERCENT = Gauge(
    "visionmate_process_cpu_percent",
    "VisionMate backend process CPU utilization percentage",
)

SYSTEM_CPU_PERCENT = Gauge(
    "visionmate_system_cpu_percent",
    "Host system total CPU utilization percentage",
)

PROCESS_MEMORY_RSS_BYTES = Gauge(
    "visionmate_process_memory_rss_bytes",
    "VisionMate backend process resident memory (RSS) in bytes",
)

PROCESS_MEMORY_VMS_BYTES = Gauge(
    "visionmate_process_memory_vms_bytes",
    "VisionMate backend process virtual memory (VMS) in bytes",
)

SYSTEM_MEMORY_USED_PERCENT = Gauge(
    "visionmate_system_memory_used_percent",
    "Host system RAM utilization percentage",
)

# --- Extended Metrics: Infrastructure, RAG & Accessibility ---
MONGODB_UP = Gauge(
    "visionmate_mongodb_up",
    "1 if MongoDB Atlas/local is connected, 0 if running in-memory fallback",
)

RAG_AVAILABLE = Gauge(
    "visionmate_rag_available",
    "1 if a genuine RAG pipeline is implemented, 0 if Not Applicable",
)
RAG_AVAILABLE.set(0)

BKT_GUIDANCE_TOTAL = Counter(
    "visionmate_bkt_guidance_total",
    "Distribution of BKT assistance levels served",
    ["level"],
)

SPEECH_PLAYBACK_EVENTS_TOTAL = Counter(
    "visionmate_speech_playback_events_total",
    "Client-reported speech playback and end-to-end voice events",
    ["event_type"],
)

VOICE_E2E_DURATION_SECONDS = Histogram(
    "visionmate_voice_e2e_duration_seconds",
    "End-to-end voice interaction latency reported by frontend",
    ["action"],
    buckets=(0.25, 0.5, 1.0, 2.0, 3.5, 5.0, 10.0, 20.0),
)

AUTH_EVENTS_TOTAL = Counter(
    "visionmate_auth_events_total",
    "Aggregate authentication and session validation outcomes (no PII)",
    ["event", "outcome"],
)

SESSIONS_TOTAL = Counter(
    "visionmate_sessions_total",
    "Aggregate session lifecycle events (no PII)",
    ["event"],
)

AUTH_DURATION_SECONDS = Histogram(
    "visionmate_auth_duration_seconds",
    "Authentication request processing time in seconds (no PII)",
    ["event", "outcome"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)


def refresh_system_metrics(mongodb_connected: bool, pricing_configured: bool) -> None:
    """Collect live backend process CPU, RAM, MongoDB, and pricing status on scrape."""
    try:
        PROCESS_CPU_PERCENT.set(float(_PROCESS.cpu_percent(interval=None)))
        SYSTEM_CPU_PERCENT.set(float(psutil.cpu_percent(interval=None)))
        mem = _PROCESS.memory_info()
        PROCESS_MEMORY_RSS_BYTES.set(float(mem.rss))
        PROCESS_MEMORY_VMS_BYTES.set(float(mem.vms))
        SYSTEM_MEMORY_USED_PERCENT.set(float(psutil.virtual_memory().percent))
    except Exception:
        pass
    MONGODB_UP.set(1.0 if mongodb_connected else 0.0)
    RAG_AVAILABLE.set(0.0)
    GEMINI_PRICING_CONFIGURED.set(1.0 if pricing_configured else 0.0)


def metrics_response():
    return generate_latest(), CONTENT_TYPE_LATEST
