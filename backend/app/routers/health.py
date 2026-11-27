from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlmodel import Session

from app.config import Settings, get_settings
from app.db import db_is_healthy, get_session

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    database: str
    ai_provider: str
    simulated: bool


@router.get("/health", response_model=HealthResponse)
def health(
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    db_ok = db_is_healthy(session)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        database="ok" if db_ok else "error",
        ai_provider=settings.ai_provider,
        # This prototype never submits anything to a real government system.
        simulated=True,
    )
