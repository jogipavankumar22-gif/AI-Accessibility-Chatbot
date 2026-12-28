import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.config.settings import get_settings
from app.database.mongodb import db_manager
from app.routes import auth_routes, conversation_routes, document_routes, navigation_routes, system_routes, vision_routes
from app.utils.metrics import (
    AI_QUESTIONS_TOTAL,
    APP_ERRORS_TOTAL,
    FEATURE_DURATION_SECONDS,
    FEATURE_REQUESTS_TOTAL,
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS_TOTAL,
)

_FEATURE_BY_PATH = {
    "/chat": ("ai_chat", True),
    "/analyze-image": ("ai_image_assistant", True),
    "/ocr": ("smart_document_reader", True),
    "/translate": ("translator", True),
    "/summarize": ("summarizer", True),
    "/currency-reader": ("currency_reader", True),
    "/handwriting-reader": ("handwriting_reader", True),
    "/speech-to-text": ("voice_assistant", False),
    "/text-to-speech": ("voice_assistant", False),
    "/navigation/intent": ("audio_navigator", False),
    "/navigation/page-overview": ("audio_navigator", False),
    "/camera/guidance": ("ai_image_assistant", False),
    "/bkt/profile": ("bkt", False),
    "/bkt/observe": ("bkt", False),
    "/bkt/reset": ("bkt", False),
    "/history": ("history", False),
    "/preferences": ("preferences", False),
    "/auth/login": ("auth", False),
    "/auth/signup": ("auth", False),
    "/auth/logout": ("auth", False),
    "/auth/me": ("auth", False),
    "/auth/change-password": ("auth", False),
    "/auth/google": ("auth", False),
    "/auth/google/link": ("auth", False),
    "/upload": ("smart_document_reader", False),
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db_manager.connect()
    yield
    await db_manager.disconnect()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        description="Multimodal AI-Powered Accessibility Assistant API",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        path = request.url.path
        HTTP_REQUESTS_TOTAL.labels(
            method=request.method,
            endpoint=path,
            status_code=str(response.status_code),
        ).inc()
        HTTP_REQUEST_DURATION.labels(method=request.method, endpoint=path).observe(duration)

        feature_info = _FEATURE_BY_PATH.get(path)
        if feature_info is None and path.startswith("/history/"):
            feature_info = ("history", False)

        if feature_info is not None:
            feature, is_ai_question = feature_info
            status_label = "success" if response.status_code < 400 else "error"
            FEATURE_REQUESTS_TOTAL.labels(feature=feature, status=status_label).inc()
            FEATURE_DURATION_SECONDS.labels(feature=feature).observe(duration)
            if is_ai_question:
                AI_QUESTIONS_TOTAL.labels(feature=feature, status=status_label).inc()
            if response.status_code >= 500:
                APP_ERRORS_TOTAL.labels(feature=feature, error_type="http_5xx").inc()
            elif response.status_code >= 400:
                APP_ERRORS_TOTAL.labels(feature=feature, error_type="http_4xx").inc()

        return response

    app.include_router(system_routes.router)
    app.include_router(auth_routes.router)
    app.include_router(vision_routes.router)
    app.include_router(document_routes.router)
    app.include_router(conversation_routes.router)
    app.include_router(navigation_routes.router)

    return app


app = create_app()
