import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.config.settings import get_settings
from app.database.mongodb import db_manager
from app.routes import auth_routes, conversation_routes, document_routes, navigation_routes, system_routes, vision_routes
from app.utils.metrics import HTTP_REQUEST_DURATION, HTTP_REQUESTS_TOTAL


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
        return response

    app.include_router(system_routes.router)
    app.include_router(auth_routes.router)
    app.include_router(vision_routes.router)
    app.include_router(document_routes.router)
    app.include_router(conversation_routes.router)
    app.include_router(navigation_routes.router)

    return app


app = create_app()
