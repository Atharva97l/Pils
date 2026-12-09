"""FastAPI application factory and middleware setup."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Mount

from app.api.health import router as health_router
from app.api.goals import router as goals_router
from app.api.learner import router as learner_router
from app.api.learning import router as learning_router
from app.api.context import router as context_router
from app.api.assistant import router as assistant_router
from app.api.companion import router as companion_router
from app.core.config import settings
from app.mcp_server import build_mcp_asgi_app, server as mcp_server


@asynccontextmanager
async def lifespan(_application: FastAPI):
    # A mounted MCP sub-application does not receive its own lifespan events.
    async with mcp_server.session_manager.run():
        yield


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.app_name,
        description="Personalized Intelligence Learning System API",
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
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
    application.include_router(companion_router)
    # Keep MCP distinct from REST routes and mount it after them, since a root
    # mount also serves the SDK's OAuth and .well-known discovery endpoints.
    application.mount("/", build_mcp_asgi_app(), name="mcp")
    return application


app = create_app()
