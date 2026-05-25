"""
session_router.py
-----------------
Provides the /session endpoint.

Returns a fresh UUID that the frontend must supply on every /message
request. This ties SSE queues and rate-limit counters to a logical user
session without requiring full authentication in this demo.
"""

import uuid

from fastapi import APIRouter

from app.models.schemas import SessionResponse

router = APIRouter(prefix="/session", tags=["session"])


@router.post("", response_model=SessionResponse, summary="Create a new session")
async def create_session() -> SessionResponse:
    """
    Generate a new session UUID.

    The client stores this ID and passes it as session_id in every
    subsequent /message request.
    """
    return SessionResponse(session_id=str(uuid.uuid4()))
