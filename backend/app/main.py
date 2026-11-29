import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlmodel import Session

from app import admin_pin, demo_accounts, voice_keys
from app.authz import ComplaintOutOfScopeError
from app.config import get_settings
from app.db import engine, init_db
from app.routers import admin, auth, complaints, console, conversations, health, voice
from app.seed import seed
from app.seed.backfill import backfill
from app.seed.demo_complaints import seed_demo_complaints
from app.seed.national import seed_reference
from app.services import followups, call_sync
from app.services.complaints import ComplaintNotFoundError, InvalidTransitionError
from app.services.console import ConsoleError
from app.services.conversations import ConversationClosedError, ConversationNotFoundError
from app.services.masked_call import CallCheckError
from app.services.voice import VoiceError

log = logging.getLogger(__name__)


def _seed_all() -> None:
    settings = get_settings()
    with Session(engine) as session:
        seed_reference(session)
        demo_accounts.seed_demo_accounts(session, settings)
        seed(session)
        if settings.seed_demo_complaints:
            seed_demo_complaints(session)
        backfill(session)


async def _followup_loop(interval: int) -> None:
    """Background follow-up engine. A failed pass is logged with its traceback and retried next interval."""
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(_run_followups_once)
        except SQLAlchemyError:
            log.exception("Follow-up engine pass failed on a database error; retrying in %s s", interval)
        except Exception:  # noqa: BLE001 - supervisor loop: log with traceback and keep the scheduler alive
            log.exception("Follow-up engine pass failed unexpectedly; retrying in %s s", interval)


def _run_followups_once() -> None:
    with Session(engine) as session:
        followups.run(session)


async def _call_sync_loop(interval: int) -> None:
    """Pull finished voice calls every interval. A failed pass is logged with its traceback and retried."""
    while True:
        try:
            await asyncio.to_thread(_run_call_sync_once)
        except SQLAlchemyError:
            log.exception("Call sync failed on a database error; retrying in %s s", interval)
        except Exception:  # noqa: BLE001 - supervisor loop: log with traceback and keep the sync alive
            log.exception("Call sync failed unexpectedly; retrying in %s s", interval)
        await asyncio.sleep(interval)


def _run_call_sync_once() -> None:
    with Session(engine) as session:
        call_sync.sync(session)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    init_db()
    admin_pin.announce()
    voice_keys.announce()
    if settings.seed_on_startup:
        _seed_all()
        demo_accounts.announce()
    task = None
    if settings.followup_scheduler_enabled:
        task = asyncio.create_task(_followup_loop(max(5, settings.followup_interval_seconds)))
    sync_task = None
    if (settings.call_sync_enabled and settings.voice_api_base and settings.voice_api_key
            and settings.voice_citizen_line_agent_id):
        sync_task = asyncio.create_task(_call_sync_loop(max(30, settings.call_sync_interval_seconds)))
        log.info("Call sync on: every %s s", settings.call_sync_interval_seconds)
    yield
    for t in (task, sync_task):
        if t is not None:
            t.cancel()
            with suppress(asyncio.CancelledError):
                await t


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

    @app.exception_handler(VoiceError)
    async def _voice_error(_: Request, exc: VoiceError):
        return JSONResponse(status_code=exc.status_code, content=exc.body())

    @app.exception_handler(ConsoleError)
    async def _console_error(_: Request, exc: ConsoleError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(CallCheckError)
    async def _call_check(_: Request, exc: CallCheckError):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})

    @app.exception_handler(ComplaintOutOfScopeError)
    async def _out_of_scope(_: Request, exc: ComplaintOutOfScopeError):
        return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)})

    @app.exception_handler(OperationalError)
    async def _db_down(request: Request, exc: OperationalError):
        log.error("Database error on %s %s", request.method, request.url.path, exc_info=exc)
        if request.url.path.startswith("/api/v2/voice/"):
            return JSONResponse(status_code=503, content={"error": {
                "code": "db_unavailable", "message": "The complaint database is not responding. Try again in a minute.",
                "message_hi": "अभी हमारा सिस्टम जवाब नहीं दे रहा, कृपया एक मिनट बाद फिर कोशिश करें।"}})
        return JSONResponse(status_code=503, content={
            "detail": "The complaint database is not responding. Try again in a minute."})

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        if not request.url.path.startswith("/api/v2/voice/"):
            return await request_validation_exception_handler(request, exc)
        fields = [".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()]
        msg = "; ".join(f"{f or 'body'}: {e.get('msg')}" for f, e in zip(fields, exc.errors(), strict=False))
        return JSONResponse(status_code=422, content={"error": {
            "code": "validation_error", "message": f"Invalid request: {msg}", "fields": fields,
            "message_hi": "कुछ जानकारी सही नहीं आई, कृपया दोबारा पूछकर कोशिश करें।"}})

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(console.router)
    app.include_router(console.legacy_router)
    app.include_router(console.admin_router)
    app.include_router(console.voice_admin_router)
    app.include_router(voice.router)
    app.include_router(voice.hooks)
    app.include_router(complaints.router)
    app.include_router(conversations.router)
    app.include_router(admin.router)
    return app


app = create_app()
