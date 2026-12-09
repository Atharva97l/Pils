"""FastAPI application factory and middleware setup."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.goals import router as goals_router
from app.api.learner import router as learner_router
from app.api.learning import router as learning_router
from app.api.context import router as context_router
from app.api.assistant import router as assistant_router
from app.core.config import settings


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        description="Personalized Intelligence Learning System API",
        version="0.1.0",
        debug=settings.debug,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.include_router(health_router)
    application.include_router(health_router, prefix="/api")
    application.include_router(goals_router)
    application.include_router(learner_router)
    application.include_router(learning_router)
    application.include_router(context_router)
    application.include_router(assistant_router)
    return application


app = create_app()
