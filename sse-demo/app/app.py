"""
app.py
------
FastAPI application factory.

Responsibilities:
  - Register routers.
  - Configure CORS.
  - Start background tasks (queue cleanup) via lifespan context.
  - Set up logging on startup.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.message_router import router as message_router
from app.api.session_router import router as session_router
from app.core.logging_config import setup_logging
from app.core.queue_manager import start_cleanup_task
from app.core.settings import settings


@asynccontextmanager
async def lifespan(application: FastAPI):
    """
    Runs setup code before the server starts accepting requests,
    and teardown code after the server stops.
    """
    setup_logging()
    cleanup_task = start_cleanup_task()
    yield
    # Cancel the cleanup background task on shutdown
    cleanup_task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(
        title="SSE Demo API",
        description=(
            "Demonstrates Server-Sent Events for long-running multi-agent pipelines. "
            "Simulates a 120s pipeline with live status updates to the browser."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Allow the React/Vite dev server and any local test client
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",  # Vite default
            "http://localhost:3000",
            "http://localhost:8080",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"],
        expose_headers=["Content-Type"],  # Required for SSE
    )

    app.include_router(session_router)
    app.include_router(message_router)

    @app.get("/health", tags=["infra"], summary="Health check")
    async def health():
        return {"status": "ok", "env": settings.app_env}

    return app
