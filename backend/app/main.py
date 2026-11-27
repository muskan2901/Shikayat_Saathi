from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlmodel import Session

from app.config import get_settings
from app.db import engine, init_db
from app.routers import admin, complaints, conversations, health
from app.services.complaints import ComplaintNotFoundError, InvalidTransitionError
from app.services.conversations import ConversationClosedError, ConversationNotFoundError


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.admin_pin import announce

    init_db()
    announce()
    if get_settings().seed_on_startup:
        from app.seed import seed

        with Session(engine) as session:
            seed(session)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description=(
            "Prototype grievance assistant. All tickets are SIMULATED and are "
            "never sent to any government department."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _no_store_api_responses(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            # Complaints and conversations contain citizen data: never keep them in browser/proxy caches.
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ComplaintNotFoundError)
    async def _not_found(_: Request, exc: ComplaintNotFoundError):
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(InvalidTransitionError)
    async def _bad_transition(_: Request, exc: InvalidTransitionError):
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={"detail": str(exc), "current_status": exc.old, "requested_status": exc.new},
        )

    @app.exception_handler(ConversationNotFoundError)
    async def _conversation_not_found(_: Request, exc: ConversationNotFoundError):
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(ConversationClosedError)
    async def _conversation_closed(_: Request, exc: ConversationClosedError):
        return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})

    app.include_router(health.router)
    app.include_router(complaints.router)
    app.include_router(conversations.router)
    app.include_router(admin.router)
    return app


app = create_app()
