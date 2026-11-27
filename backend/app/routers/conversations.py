"""Public conversation endpoints. Citizens need no PIN; the session id is an unguessable UUID."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, status
from sqlmodel import Session

from app.ai import get_provider
from app.ai.base import AIProvider
from app.db import get_session
from app.schemas import ConversationDetailOut, ConversationMessageIn, ConversationStart, ConversationTurnOut
from app.services import conversations as svc

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[AIProvider, Depends(get_provider)]
SessionIdPath = Annotated[str, Path(pattern=r"^[0-9a-f]{32}$", description="Conversation session id")]


@router.post("", response_model=ConversationTurnOut, status_code=status.HTTP_201_CREATED)
def start(body: ConversationStart, session: SessionDep, provider: ProviderDep):
    """Start a conversation, optionally with the citizen's first description of the problem."""
    conv, turn = svc.start_conversation(
        session, provider, message=body.message, language=body.language, citizen_name=body.citizen_name
    )
    return svc.turn_response(conv, turn)


@router.get("/{session_id}", response_model=ConversationDetailOut)
def get(session_id: SessionIdPath, session: SessionDep, provider: ProviderDep):
    return svc.detail_response(session, provider, svc.get_conversation(session, session_id))


@router.post("/{session_id}/messages", response_model=ConversationTurnOut)
def send_message(session_id: SessionIdPath, body: ConversationMessageIn, session: SessionDep, provider: ProviderDep):
    conv, turn = svc.post_message(session, provider, session_id, body.text)
    return svc.turn_response(conv, turn)


@router.post("/{session_id}/cancel", response_model=ConversationTurnOut)
def cancel(session_id: SessionIdPath, session: SessionDep, provider: ProviderDep):
    conv, turn = svc.cancel_conversation(session, provider, session_id)
    return svc.turn_response(conv, turn)
