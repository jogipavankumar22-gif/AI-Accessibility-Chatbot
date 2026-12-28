from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

HTTP_REQUESTS_TOTAL = Counter(
    "visionmate_http_requests_total",
    "Total HTTP requests handled by VisionMate API",
    ["method", "endpoint", "status_code"],
)

HTTP_REQUEST_DURATION = Histogram(
    "visionmate_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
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


def metrics_response():
    return generate_latest(), CONTENT_TYPE_LATEST
