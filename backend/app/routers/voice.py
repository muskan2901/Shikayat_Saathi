"""Voice tools for the voice agents (header X-Shikayat-Key) and the voice platform post-call webhook.

The voice agent's LLM fills "dynamic" params, so bodies are coerced leniently: "" → null, numeric strings → int,
JSON strings → objects/arrays. Errors use {"error": {"code", "message", "message_hi"}}.
"""

import json
import secrets
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator
from sqlmodel import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.services import voice_routes as voice_routes_svc
from app.services import voice as svc
from app.services import webhook
from app.voice_keys import voice_api_key, webhook_secret

SessionDep = Annotated[Session, Depends(get_session)]


def require_voice_key(x_shikayat_key: str | None = Header(default=None, alias="X-Shikayat-Key"),
                      settings: Settings = Depends(get_settings)) -> None:
    expected = voice_api_key(settings)
    if not x_shikayat_key or not secrets.compare_digest(x_shikayat_key.encode(), expected.encode()):
        raise svc.VoiceError(401, "unauthorized", "X-Shikayat-Key header missing or wrong. Set it in the voice-agent tool "
                             "headers (print it with: uv run python -m app.voice_keys).",
                             "सिस्टम से जुड़ नहीं पाए, कृपया बाद में कोशिश करें।")


router = APIRouter(prefix="/api/v2/voice", tags=["voice"], dependencies=[Depends(require_voice_key)])
hooks = APIRouter(prefix="/api/v2/webhooks", tags=["webhooks"])


def _blank(v: Any) -> Any:
    if isinstance(v, str) and v.strip().lower() in ("", "null", "none", "undefined"):
        return None
    return v


class Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def _blank_to_none(cls, v: Any) -> Any:
        return _blank(v)


class ResolveIn(Lenient):
    spoken_text: str
    caller_phone: str | None = None
    pincode: str | None = None


class CreateIn(Lenient):
    department: str
    subcategory: str | None = None
    description: str
    summary_en: str | None = None
    language: str | None = None
    caller_phone: str | None = None
    citizen_name: str | None = None
    state_code: int | None = None
    district_code: int | None = None
    area_code: int | None = None
    pincode: str | None = None
    location_text: str | None = None
    landmark: str | None = None
    fields: dict[str, Any] | None = None
    urgency_flags: list[str] | None = None
    incident_at: datetime | None = None
    provider_call_id: str | None = None
    complaint_index: int | None = None
    idempotency_key: str | None = None

    @field_validator("fields", "urgency_flags", mode="before")
    @classmethod
    def _json(cls, v: Any) -> Any:
        v = _blank(v)
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [x.strip() for x in v.split(",") if x.strip()] if not v.strip().startswith("{") else v
        return v

    @field_validator("state_code", "district_code", "area_code", "complaint_index", mode="before")
    @classmethod
    def _int(cls, v: Any) -> Any:
        v = _blank(v)
        if isinstance(v, str) and v.strip().lstrip("-").isdigit():
            return int(v.strip())
        return v


class StatusIn(Lenient):
    caller_phone: str | None = None
    ticket_id: str | None = None


class FollowupIn(Lenient):
    ticket_id: str | None = None
    caller_phone: str | None = None
    text: str | None = None
    provider_call_id: str | None = None


class OfficerAckIn(Lenient):
    ticket_id: str | None = None
    officer_id: str | None = None
    followup_attempt_id: str | None = None
    action_token: str | None = None
    provider_call_id: str | None = None
    action: str | None = None
    note: str | None = None
    remind_after_minutes: int | None = None


class BridgeOutcomeIn(Lenient):
    call_bridge_id: str | None = None
    action_token: str | None = None
    provider_call_id: str | None = None
    outcome: str | None = None
    callback_after_minutes: int | None = None
    note: str | None = None


class CitizenResponseIn(Lenient):
    notification_id: str | None = None
    ticket_id: str | None = None
    action_token: str | None = None
    provider_call_id: str | None = None
    response: str | None = None
    note: str | None = None


class ConnectOfficerIn(Lenient):
    call_bridge_id: str | None = None
    caller_phone: str | None = None
    provider_call_id: str | None = None


@router.post("/resolve_location")
def resolve_location(body: ResolveIn, session: SessionDep):
    return svc.resolve_location(session, body.spoken_text, body.pincode)


@router.post("/create_complaint")
def create_complaint(body: CreateIn, session: SessionDep):
    code, out = svc.create_complaint(session, body.model_dump())
    return JSONResponse(status_code=code, content=out)


@router.post("/get_complaint_status")
def get_complaint_status(body: StatusIn, session: SessionDep):
    return svc.get_complaint_status(session, body.caller_phone, body.ticket_id)


@router.post("/add_complaint_followup", status_code=status.HTTP_201_CREATED)
def add_complaint_followup(body: FollowupIn, session: SessionDep):
    return svc.add_followup(session, ticket_id=body.ticket_id, caller_phone=body.caller_phone, text=body.text,
                            provider_call_id=body.provider_call_id)


@router.post("/officer-ack")
def officer_ack(body: OfficerAckIn, session: SessionDep):
    return svc.officer_ack(session, body.model_dump())


@router.post("/bridge-outcome")
def bridge_outcome(body: BridgeOutcomeIn, session: SessionDep):
    return svc.bridge_outcome(session, body.model_dump())


@router.post("/citizen-response")
def citizen_response(body: CitizenResponseIn, session: SessionDep):
    return svc.citizen_response(session, body.model_dump())


@router.post("/connect_officer")
def connect_officer(body: ConnectOfficerIn, session: SessionDep):
    return svc.connect_officer(session, body.model_dump())


@router.get("/routes")
def voice_routes(request: Request, settings: Settings = Depends(get_settings)):
    """Every route the voice agents call, with full URLs for this host (PUBLIC_API_BASE, else the request's host)."""
    if settings.public_api_base:
        base, source = settings.public_api_base, "PUBLIC_API_BASE"
    else:
        base, source = str(request.base_url), "request host (set PUBLIC_API_BASE to the hosted https URL)"
    try:
        return voice_routes_svc.describe(request.app, base, source)
    except voice_routes_svc.ManifestMissing as exc:
        return JSONResponse(status_code=500, content={"detail": str(exc)})


@hooks.post("/voice/call-events", status_code=status.HTTP_202_ACCEPTED)
async def voice_call_events(request: Request, session: SessionDep,
                            x_shikayat_webhook_secret: str | None = Header(default=None,
                                                                           alias="X-Shikayat-Webhook-Secret"),
                            settings: Settings = Depends(get_settings)):
    expected = webhook_secret(settings)
    if not x_shikayat_webhook_secret or not secrets.compare_digest(x_shikayat_webhook_secret.encode(), expected.encode()):
        return JSONResponse(status_code=401, content={"detail": "X-Shikayat-Webhook-Secret header missing or wrong. "
                                                                "Set it in the voice platform's event subscription."})
    try:
        payload = json.loads(await request.body() or b"{}")
    except json.JSONDecodeError:
        return JSONResponse(status_code=400, content={"detail": "Webhook body is not valid JSON."})
    if not isinstance(payload, dict):
        return JSONResponse(status_code=400, content={"detail": "Webhook body must be a JSON object."})
    try:
        return webhook.process(session, payload)
    except webhook.WebhookPayloadError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})
